
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from findback_common.config import get_settings
from findback_common.orm import User

from ..security import current_user_query

router = APIRouter(tags=["files"])
cfg = get_settings()
ALLOWED_ROOTS = ("snapshots/", "reference/", "enroll/", "consents/")


@router.get("/files/{rel_path:path}")
def get_file(rel_path: str, _: User = Depends(current_user_query)):
    if not rel_path.startswith(ALLOWED_ROOTS):
        raise HTTPException(404)
    root = cfg.data_dir.resolve()
    path = (root / rel_path).resolve()
    if root not in path.parents or not path.is_file():   # blocks ../../etc/passwd
        raise HTTPException(404)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})