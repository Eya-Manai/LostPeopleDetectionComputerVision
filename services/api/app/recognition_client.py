import httpx
from fastapi import HTTPException

from findback_common.config import get_settings

cfg = get_settings()


def detect_faces(image_bytes: bytes, filename: str = "img.jpg") -> list[dict]:
    try:
        r = httpx.post(f"{cfg.recognition_url}/v1/faces",
                       files={"image": (filename, image_bytes, "application/octet-stream")}, timeout=20)
    except httpx.HTTPError as e:
        raise HTTPException(503, f"recognition-service unavailable: {e}")
    if r.status_code == 400:
        raise HTTPException(400, r.json().get("detail", "Invalid image"))
    r.raise_for_status()
    return r.json()["faces"]