
import json
import time
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from findback_common.bus import STREAM_VIDEO_JOBS, connect
from findback_common.config import get_settings
from findback_common.db import get_session
from findback_common.orm import Camera, User

from ..audit import audit
from ..schemas import VideoJob
from ..security import ANY, OPERATOR

router = APIRouter(prefix="/videos", tags=["videos"])
cfg = get_settings()
_r = connect(cfg.redis_url, decode_responses=True)
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


@router.post("", response_model=VideoJob, status_code=202)
def upload_video(file: UploadFile = File(...), camera_code: str = Form(...),
                 start_time: str | None = Form(None), s: Session = Depends(get_session),
                 user: User = Depends(OPERATOR)):
    ext = Path(file.filename or "v.mp4").suffix.lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(415, f"Unsupported video type {ext}")
    if not s.scalar(select(Camera).where(Camera.camera_code == camera_code)):
        raise HTTPException(404, f"Unknown camera {camera_code} (it defines WHERE the video was filmed)")
    try:
        start = datetime.fromisoformat(start_time).isoformat() if start_time else datetime.now().astimezone().isoformat()
    except ValueError:
        raise HTTPException(422, "start_time must be ISO 8601, e.g. 2026-12-17T10:00:00+01:00")

    job_id = uuid.uuid4().hex[:12]
    folder = cfg.data_dir / "videos" / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{job_id}{ext}"
    with path.open("wb") as out:
        while chunk := file.file.read(1024 * 1024):
            out.write(chunk)

    job = {"id": job_id, "filename": file.filename or path.name,
           "path": str(path.relative_to(cfg.data_dir)).replace("\\", "/"), "camera_code": camera_code,
           "start_time": start, "status": "queued", "progress": 0, "frames": 0, "faces": 0,
           "created": time.time()}
    _r.hset(f"video_job:{job_id}", mapping={k: str(v) for k, v in job.items()})
    _r.zadd("video_jobs:index", {job_id: job["created"]})
    _r.xadd(STREAM_VIDEO_JOBS, {"job": json.dumps(job)})
    audit(s, user, "video.upload", "video", job_id, camera=camera_code, filename=job["filename"])
    return VideoJob(**job)


@router.get("", response_model=list[VideoJob])
def list_jobs(_: User = Depends(ANY)):
    out = []
    for jid in _r.zrevrange("video_jobs:index", 0, 49):
        j = _r.hgetall(f"video_job:{jid}")
        if j:
            out.append(VideoJob(id=j["id"], filename=j["filename"], camera_code=j["camera_code"],
                                start_time=j["start_time"], status=j["status"],
                                progress=float(j.get("progress", 0)), frames=int(j.get("frames", 0)),
                                faces=int(j.get("faces", 0))))
    return out