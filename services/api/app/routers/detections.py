
import shutil
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from findback_common.config import get_settings
from findback_common.db import get_session
from findback_common.orm import Camera, Detection, Person, PersonPhoto, User

from ..audit import audit
from ..schemas import DetectionOut, ReviewIn
from ..security import ADMIN, ANY, OPERATOR

router = APIRouter(prefix="/detections", tags=["detections"])
cfg = get_settings()


def _query():
    return (select(Detection, Person, Camera, PersonPhoto.file_path)
            .join(Person, Person.id == Detection.person_id)
            .join(Camera, Camera.id == Detection.camera_id)
            .outerjoin(PersonPhoto, PersonPhoto.id == Detection.best_photo_id))


def _out(d: Detection, p: Person, c: Camera, ref: str | None) -> DetectionOut:
    return DetectionOut(
        id=d.id, person_id=p.id, person_code=p.person_code, full_name=p.full_name, category=p.category,
        camera_id=c.id, camera_code=c.camera_code, camera_name=c.name, address=c.address, lat=c.lat,
        lon=c.lon, score=d.score, hits=d.hits, snapshot_path=d.snapshot_path,
        face_crop_path=d.face_crop_path, reference_photo_path=ref, detected_at=d.detected_at,
        status=d.status, reviewed_by=d.reviewed_by, reviewed_at=d.reviewed_at, review_note=d.review_note)


@router.get("", response_model=list[DetectionOut])
def list_detections(status: str | None = None, person_id: int | None = None, camera_id: int | None = None,
                    since: datetime | None = None, until: datetime | None = None,
                    limit: int = Query(100, le=500), offset: int = 0,
                    s: Session = Depends(get_session), _: User = Depends(ANY)):
    stmt = _query().order_by(Detection.detected_at.desc()).limit(limit).offset(offset)
    if status:
        stmt = stmt.where(Detection.status == status)
    if person_id:
        stmt = stmt.where(Detection.person_id == person_id)
    if camera_id:
        stmt = stmt.where(Detection.camera_id == camera_id)
    if since:
        stmt = stmt.where(Detection.detected_at >= since)
    if until:
        stmt = stmt.where(Detection.detected_at <= until)
    return [_out(*row) for row in s.execute(stmt)]


@router.get("/stats")
def stats(s: Session = Depends(get_session), _: User = Depends(ANY)):
    by_status = dict(s.execute(select(Detection.status, func.count()).group_by(Detection.status)).all())
    per_day = s.execute(select(func.date(Detection.detected_at).label("day"), func.count())
                        .group_by("day").order_by("day")).all()
    per_camera = s.execute(select(Camera.camera_code, func.count()).join(Detection)
                           .group_by(Camera.camera_code)).all()
    reviewed = by_status.get("confirmed", 0) + by_status.get("rejected", 0)
    return {
        "persons_active": s.scalar(select(func.count()).select_from(Person).where(Person.status == "active")),
        "photos": s.scalar(select(func.count()).select_from(PersonPhoto)),
        "cameras": s.scalar(select(func.count()).select_from(Camera)),
        "detections_by_status": by_status,
        # precision measured from human reviews = confirmed / (confirmed + rejected)
        "review_precision": round(by_status.get("confirmed", 0) / reviewed, 3) if reviewed else None,
        "per_day": [{"day": str(d), "count": c} for d, c in per_day],
        "per_camera": [{"camera_code": c, "count": n} for c, n in per_camera],
    }


@router.get("/{det_id}", response_model=DetectionOut)
def get_detection(det_id: uuid.UUID, s: Session = Depends(get_session), _: User = Depends(ANY)):
    row = s.execute(_query().where(Detection.id == det_id)).first()
    if row is None:
        raise HTTPException(404, "Detection not found")
    return _out(*row)


@router.post("/{det_id}/review", response_model=DetectionOut)
def review(det_id: uuid.UUID, body: ReviewIn, s: Session = Depends(get_session),
           user: User = Depends(OPERATOR)):
    d = s.get(Detection, det_id)
    if d is None:
        raise HTTPException(404, "Detection not found")
    d.status, d.review_note = body.status, body.note
    d.reviewed_by, d.reviewed_at = user.id, datetime.now(timezone.utc)
    if body.status == "confirmed" and body.mark_person_found:
        s.get(Person, d.person_id).status = "found"
    audit(s, user, f"detection.{body.status}", "detection", d.id, note=body.note,
          mark_person_found=body.mark_person_found)
    s.flush()
    return get_detection(det_id, s, user)

def _erase_files(d: Detection) -> int:
    """Delete the scene snapshot and face crop of one alert from disk."""
    n = 0
    for rel in (d.snapshot_path, d.face_crop_path):
        if rel:
            f = cfg.data_dir / rel
            if f.exists():
                f.unlink()
                n += 1
    return n


@router.delete("", status_code=200)
def delete_detections(status: str | None = None, s: Session = Depends(get_session), user: User = Depends(ADMIN)):
    """Erase alerts AND their photos (scene snapshot + face crop).
    No `status` = erase every alert, and wipe the whole snapshots folder (also leftover files)."""
    stmt = select(Detection)
    if status:
        stmt = stmt.where(Detection.status == status)
    rows = list(s.scalars(stmt))
    files = sum(_erase_files(d) for d in rows)
    s.execute(delete(Detection).where(Detection.id.in_([d.id for d in rows])))
    if not status:
        if cfg.snapshots_dir.exists():
            files += sum(1 for f in cfg.snapshots_dir.rglob("*") if f.is_file())
            shutil.rmtree(cfg.snapshots_dir, ignore_errors=True)
        cfg.snapshots_dir.mkdir(parents=True, exist_ok=True)
    audit(s, user, "detection.delete_all", "detection", None, status=status, count=len(rows), files=files)
    return {"deleted": len(rows), "files": files}


@router.delete("/{det_id}", status_code=204)
def delete_detection(det_id: uuid.UUID, s: Session = Depends(get_session), user: User = Depends(ADMIN)):
    """Erase one alert and its photos."""
    d = s.get(Detection, det_id)
    if d is None:
        raise HTTPException(404, "Detection not found")
    _erase_files(d)
    audit(s, user, "detection.delete", "detection", d.id)
    s.delete(d)
