import redis
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from findback_common.bus import connect
from findback_common.config import get_settings
from findback_common.db import get_session
from findback_common.orm import Camera, User

from ..audit import audit
from ..schemas import CameraIn, CameraOut
from ..security import ADMIN, ANY

router = APIRouter(prefix="/cameras", tags=["cameras"])
cfg = get_settings()
_r = connect(cfg.redis_url)


def _out(c: Camera) -> CameraOut:
    try:
        online = bool(_r.exists(f"camera:heartbeat:{c.camera_code}"))
    except redis.RedisError:
        online = False
    return CameraOut.model_validate(c).model_copy(update={"online": online})


@router.get("", response_model=list[CameraOut])
def list_cameras(s: Session = Depends(get_session), _: User = Depends(ANY)):
    return [_out(c) for c in s.scalars(select(Camera).order_by(Camera.camera_code))]


@router.post("", response_model=CameraOut, status_code=201)
def create_camera(body: CameraIn, s: Session = Depends(get_session), user: User = Depends(ADMIN)):
    if s.scalar(select(Camera).where(Camera.camera_code == body.camera_code)):
        raise HTTPException(409, "camera_code already exists")
    c = Camera(**body.model_dump())
    s.add(c)
    s.flush()
    audit(s, user, "camera.create", "camera", c.id, code=c.camera_code)
    return _out(c)


@router.put("/{camera_id}", response_model=CameraOut)
def update_camera(camera_id: int, body: CameraIn, s: Session = Depends(get_session),
                  user: User = Depends(ADMIN)):
    c = s.get(Camera, camera_id)
    if c is None:
        raise HTTPException(404, "Camera not found")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    audit(s, user, "camera.update", "camera", c.id)
    return _out(c)