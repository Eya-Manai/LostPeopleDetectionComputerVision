import json

import redis
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from findback_common.bus import FRAME_KEY, HEARTBEAT_KEY, STATS_KEY, connect
from findback_common.config import get_settings
from findback_common.db import get_session
from findback_common.orm import Camera, User

from ..audit import audit
from ..schemas import CameraIn, CameraOut
from ..security import ADMIN, ANY, current_user_query

router = APIRouter(prefix="/cameras", tags=["cameras"])
cfg = get_settings()
_r = connect(cfg.redis_url)


def _out(c: Camera) -> CameraOut:
    try:
        online = bool(_r.exists(HEARTBEAT_KEY.format(c.camera_code)))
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

@router.get("/{camera_code}/frame.jpg", responses={200: {"content": {"image/jpeg": {}}}, 204: {}})
def live_frame(camera_code: str, _: User = Depends(current_user_query)):
    """Latest analysed frame of a running camera, boxes drawn (the dashboard polls it ~5x/s).
    204 = the camera worker is not sending frames. Auth: Bearer header or ?token= (for <img>)."""
    try:
        jpg, stats = _r.mget(FRAME_KEY.format(camera_code), STATS_KEY.format(camera_code))
    except redis.RedisError:
        raise HTTPException(503, "Redis unavailable")
    if jpg is None:
        return Response(status_code=204)
    st = json.loads(stats) if stats else {}
    return Response(jpg, media_type="image/jpeg", headers={
        "Cache-Control": "no-store", "X-Faces": str(st.get("faces", 0)), "X-Persons": str(st.get("persons", 0))})
