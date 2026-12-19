"""Watch-list management: persons, reference photos (enrolment), consent forms."""
import hashlib
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from findback_common.config import get_settings
from findback_common.db import get_session
from findback_common.orm import Detection, Person, PersonPhoto, User

from ..audit import audit
from ..recognition_client import detect_faces
from ..schemas import PersonIn, PersonOut, PersonPatch, PhotoOut
from ..security import ADMIN, ANY, OPERATOR

router = APIRouter(prefix="/persons", tags=["persons"])
cfg = get_settings()

MAX_UPLOAD = 8 * 1024 * 1024
MIN_ENROL_QUALITY = 0.35
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def _get(s: Session, person_id: int) -> Person:
    p = s.get(Person, person_id, options=[selectinload(Person.photos)])
    if p is None:
        raise HTTPException(404, "Person not found")
    return p


@router.get("", response_model=list[PersonOut])
def list_persons(status: str | None = None, category: str | None = None, q: str | None = None,
                 s: Session = Depends(get_session), _: User = Depends(ANY)):
    stmt = select(Person).options(selectinload(Person.photos)).order_by(Person.created_at.desc())
    if status:
        stmt = stmt.where(Person.status == status)
    if category:
        stmt = stmt.where(Person.category == category)
    if q:
        stmt = stmt.where(or_(Person.full_name.ilike(f"%{q}%"), Person.person_code.ilike(f"%{q}%")))
    return s.scalars(stmt).all()


@router.post("", response_model=PersonOut, status_code=201)
def create_person(body: PersonIn, s: Session = Depends(get_session), user: User = Depends(OPERATOR)):
    if s.scalar(select(Person).where(Person.person_code == body.person_code)):
        raise HTTPException(409, f"person_code {body.person_code} already exists")
    p = Person(**body.model_dump(), authority_id=user.authority_id)
    s.add(p)
    s.flush()
    audit(s, user, "person.create", "person", p.id, code=p.person_code)
    s.refresh(p)
    return _get(s, p.id)


@router.get("/{person_id}", response_model=PersonOut)
def get_person(person_id: int, s: Session = Depends(get_session), _: User = Depends(ANY)):
    return _get(s, person_id)


@router.patch("/{person_id}", response_model=PersonOut)
def update_person(person_id: int, body: PersonPatch, s: Session = Depends(get_session),
                  user: User = Depends(OPERATOR)):
    p = _get(s, person_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(p, k, v)
    audit(s, user, "person.update", "person", p.id, **{k: str(v) for k, v in changes.items()})
    return p


@router.delete("/{person_id}", status_code=204)
def delete_person(person_id: int, s: Session = Depends(get_session), user: User = Depends(ADMIN)):
    """Right to erasure: removes DB rows AND every file (photos, consent, snapshots)."""
    p = _get(s, person_id)
    for d in s.scalars(select(Detection).where(Detection.person_id == p.id)):
        for rel in (d.snapshot_path, d.face_crop_path):
            if rel:
                (cfg.data_dir / rel).unlink(missing_ok=True)
    shutil.rmtree(cfg.reference_dir / p.person_code, ignore_errors=True)
    if p.consent_path:
        (cfg.data_dir / p.consent_path).unlink(missing_ok=True)
    audit(s, user, "person.delete", "person", p.id, code=p.person_code)
    s.delete(p)


@router.post("/{person_id}/photos", response_model=PhotoOut, status_code=201)
def add_photo(person_id: int, file: UploadFile = File(...), s: Session = Depends(get_session),
              user: User = Depends(OPERATOR)):
    p = _get(s, person_id)
    ext = Path(file.filename or "x.jpg").suffix.lower()
    if ext not in IMG_EXT:
        raise HTTPException(415, f"Unsupported file type {ext}")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Image larger than 8 MB")

    sha = hashlib.sha256(data).hexdigest()
    if s.scalar(select(PersonPhoto).where(PersonPhoto.person_id == p.id, PersonPhoto.sha256 == sha)):
        raise HTTPException(409, "This exact photo is already enrolled for this person")

    faces = detect_faces(data, file.filename or "img.jpg")
    if len(faces) == 0:
        raise HTTPException(422, "No face found. Use a front-facing, well-lit photo.")
    if len(faces) > 1:
        raise HTTPException(422, f"{len(faces)} faces found. Crop the photo so only this person is visible.")
    face = faces[0]
    if face["quality"] < MIN_ENROL_QUALITY:
        raise HTTPException(422, f"Photo quality too low ({face['quality']:.2f} < {MIN_ENROL_QUALITY}): "
                                 "blurry, too small or not frontal.")

    folder = cfg.reference_dir / p.person_code
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sha[:16]}{ext}"
    path.write_bytes(data)

    photo = PersonPhoto(person_id=p.id, file_path=str(path.relative_to(cfg.data_dir)).replace("\\", "/"),
                        sha256=sha, embedding=face["embedding"], quality=face["quality"])
    s.add(photo)
    s.flush()
    audit(s, user, "photo.add", "person", p.id, photo_id=photo.id, quality=face["quality"])
    return photo


@router.delete("/{person_id}/photos/{photo_id}", status_code=204)
def delete_photo(person_id: int, photo_id: int, s: Session = Depends(get_session),
                 user: User = Depends(OPERATOR)):
    photo = s.get(PersonPhoto, photo_id)
    if photo is None or photo.person_id != person_id:
        raise HTTPException(404, "Photo not found")
    (cfg.data_dir / photo.file_path).unlink(missing_ok=True)
    audit(s, user, "photo.delete", "person", person_id, photo_id=photo_id)
    s.delete(photo)


@router.post("/{person_id}/consent", response_model=PersonOut)
def upload_consent(person_id: int, file: UploadFile = File(...), s: Session = Depends(get_session),
                   user: User = Depends(OPERATOR)):
    p = _get(s, person_id)
    ext = Path(file.filename or "x.pdf").suffix.lower()
    if ext not in {".pdf", ".jpg", ".jpeg", ".png"}:
        raise HTTPException(415, "Consent must be PDF or image")
    folder = cfg.data_dir / "consents"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{p.person_code}{ext}").write_bytes(file.file.read(MAX_UPLOAD))
    p.consent_path = f"consents/{p.person_code}{ext}"
    audit(s, user, "consent.upload", "person", p.id)
    return p


@router.get("/{person_id}/similar", tags=["persons"])
def similar_persons(person_id: int, threshold: float = Query(0.5), s: Session = Depends(get_session),
                    _: User = Depends(ANY)):
    """Data-quality check: are two watch-list entries possibly the same human?"""
    from sqlalchemy import text
    rows = s.execute(text("""
        SELECT b.person_id, MAX(1 - (a.embedding <=> b.embedding)) AS sim
        FROM person_photos a JOIN person_photos b ON a.person_id = :pid AND b.person_id <> :pid
        GROUP BY b.person_id HAVING MAX(1 - (a.embedding <=> b.embedding)) >= :t
        ORDER BY sim DESC"""), {"pid": person_id, "t": threshold})
    return [{"person_id": r.person_id, "similarity": round(float(r.sim), 3)} for r in rows]