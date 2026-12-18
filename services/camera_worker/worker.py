
import logging
import signal
import sys
import time

import cv2
import httpx
import numpy as np

from findback_common.bus import FACES_MAXLEN, STREAM_FACES, FaceObservation, connect
from findback_common.config import get_settings
from findback_common.vision.tracker import IoUTracker
from video_reader import read_frames

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("camera-worker")
logging.getLogger("httpx").setLevel(logging.WARNING)   # do not log every HTTP request
cfg = get_settings()
_running = True


def _stop(*_):
    global _running
    _running = False


def _jpg(img: np.ndarray, quality: int = 85) -> bytes:
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()


def _crop(frame: np.ndarray, bbox, pad: float = 0.25) -> np.ndarray:
    """The face with a margin around it (evidence: 'seen by camera')."""
    x1, y1, x2, y2 = bbox
    pw, ph = int((x2 - x1) * pad), int((y2 - y1) * pad)
    h, w = frame.shape[:2]
    return frame[max(0, y1 - ph):min(h, y2 + ph), max(0, x1 - pw):min(w, x2 + pw)]


def _context(frame: np.ndarray, bbox, width: int = 640) -> np.ndarray:
    """Down-scaled full frame with the face boxed (evidence: WHERE it happened)."""
    scale = width / frame.shape[1]
    small = cv2.resize(frame, (width, int(frame.shape[0] * scale)))
    x1, y1, x2, y2 = (int(v * scale) for v in bbox)
    cv2.rectangle(small, (x1, y1), (x2, y2), (0, 0, 255), 2)
    return small


def ask_recognition(http: httpx.Client, frame: np.ndarray) -> list[dict]:
    """Send one frame to the recognition service, get the faces back (retry if it is down)."""
    for attempt in range(5):
        try:
            resp = http.post("/v1/faces", files={"image": ("f.jpg", _jpg(frame, 90), "image/jpeg")})
            resp.raise_for_status()
            return resp.json()["faces"]
        except httpx.HTTPError as e:
            log.warning("recognition-service error (%s), retry %d", e, attempt + 1)
            time.sleep(1 + attempt)
    return []


def main() -> int:
    signal.signal(signal.SIGINT, _stop)      # Ctrl+C stops cleanly
    signal.signal(signal.SIGTERM, _stop)
    r = connect(cfg.redis_url)
    http = httpx.Client(base_url=cfg.recognition_url, timeout=15)
    tracker = IoUTracker()
    log.info("camera %s reading %s at %.1f fps", cfg.camera_code, cfg.source, cfg.process_fps)

    n_frames = n_faces = 0
    last_hb = 0.0
    for frame, ts, _idx in read_frames(cfg.source, cfg.process_fps, cfg.video_start_time, cfg.loop_video):
        if not _running:
            break
        faces = ask_recognition(http, frame)
        ids = tracker.update([tuple(f["bbox"]) for f in faces], ts)
        for f, tid in zip(faces, ids):
            obs = FaceObservation(
                camera_code=cfg.camera_code, ts=ts, track_id=tid, bbox=tuple(f["bbox"]),
                det_score=f["det_score"], quality=f["quality"],
                embedding=np.asarray(f["embedding"], dtype=np.float32),
                crop_jpg=_jpg(_crop(frame, f["bbox"])), frame_jpg=_jpg(_context(frame, f["bbox"]), 75))
            r.xadd(STREAM_FACES, obs.to_fields(), maxlen=FACES_MAXLEN, approximate=True)
        n_frames += 1
        n_faces += len(faces)

        if time.time() - last_hb > 5:            # heartbeat: "camera online" for the dashboard
            r.set(f"camera:heartbeat:{cfg.camera_code}", int(time.time()), ex=30)
            last_hb = time.time()
            log.info("[%s] frames=%d faces=%d", cfg.camera_code, n_frames, n_faces)

    log.info("finished: frames=%d faces=%d", n_frames, n_faces)
    return 0


if __name__ == "__main__":
    sys.exit(main())