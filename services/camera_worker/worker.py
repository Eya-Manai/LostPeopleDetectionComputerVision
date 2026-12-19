
import json
import logging
import os
import signal
import socket
import sys
import time

import cv2
import httpx
import numpy as np
import redis

from findback_common.bus import FACES_MAXLEN, STREAM_FACES, STREAM_VIDEO_JOBS, FaceObservation, connect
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
    x1, y1, x2, y2 = bbox
    pw, ph = int((x2 - x1) * pad), int((y2 - y1) * pad)
    h, w = frame.shape[:2]
    return frame[max(0, y1 - ph):min(h, y2 + ph), max(0, x1 - pw):min(w, x2 + pw)]


def _context(frame: np.ndarray, bbox, width: int = 640) -> np.ndarray:
    """Down-scaled full frame with the face boxed: shows the reviewer WHERE it happened."""
    scale = width / frame.shape[1]
    small = cv2.resize(frame, (width, int(frame.shape[0] * scale)))
    x1, y1, x2, y2 = (int(v * scale) for v in bbox)
    cv2.rectangle(small, (x1, y1), (x2, y2), (0, 0, 255), 2)
    return small


class Analyzer:
    def __init__(self):
        self.r = connect(cfg.redis_url)
        self.http = httpx.Client(base_url=cfg.recognition_url, timeout=15)

    def faces(self, frame: np.ndarray) -> list[dict]:
        for attempt in range(5):
            try:
                resp = self.http.post("/v1/faces", files={"image": ("f.jpg", _jpg(frame, 90), "image/jpeg")})
                resp.raise_for_status()
                return resp.json()["faces"]
            except httpx.HTTPError as e:
                log.warning("recognition-service error (%s), retry %d", e, attempt + 1)
                time.sleep(1 + attempt)
        return []

    def process(self, source: str, camera_code: str, start_time: str | None, loop: bool,
                progress=None) -> tuple[int, int]:
        tracker = IoUTracker()
        n_frames = n_faces = 0
        last_hb = 0.0
        total = _frame_count(source)
        for frame, ts, idx in read_frames(source, cfg.process_fps, start_time, loop):
            if not _running:
                break
            faces = self.faces(frame)
            ids = tracker.update([tuple(f["bbox"]) for f in faces], ts)
            for f, tid in zip(faces, ids):
                obs = FaceObservation(
                    camera_code=camera_code, ts=ts, track_id=tid, bbox=tuple(f["bbox"]),
                    det_score=f["det_score"], quality=f["quality"],
                    embedding=np.asarray(f["embedding"], dtype=np.float32),
                    crop_jpg=_jpg(_crop(frame, f["bbox"])), frame_jpg=_jpg(_context(frame, f["bbox"]), 75))
                self.r.xadd(STREAM_FACES, obs.to_fields(), maxlen=FACES_MAXLEN, approximate=True)
            n_frames += 1
            n_faces += len(faces)
            if time.time() - last_hb > 5:
                self.r.set(f"camera:heartbeat:{camera_code}", int(time.time()), ex=30)
                last_hb = time.time()
                log.info("[%s] frames=%d faces=%d", camera_code, n_frames, n_faces)
                if progress and total:
                    progress(min(1.0, idx / total), n_frames, n_faces)
        return n_frames, n_faces


def _frame_count(source: str) -> int:
    if source.isdigit() or "://" in source:
        return 0
    cap = cv2.VideoCapture(source)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    return n


def run_camera(a: Analyzer):
    log.info("camera %s reading %s at %.1f fps", cfg.camera_code, cfg.source, cfg.process_fps)
    frames, faces = a.process(cfg.source, cfg.camera_code, cfg.video_start_time, cfg.loop_video)
    log.info("finished: frames=%d faces=%d", frames, faces)


def run_jobs(a: Analyzer):
    group, consumer = "video-workers", f"vw-{socket.gethostname()}"
    try:
        a.r.xgroup_create(STREAM_VIDEO_JOBS, group, id="0", mkstream=True)
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise
    log.info("waiting for video jobs...")
    while _running:
        resp = a.r.xreadgroup(group, consumer, {STREAM_VIDEO_JOBS: ">"}, count=1, block=3000)
        if not resp:
            continue
        msg_id, fields = resp[0][1][0]
        job = json.loads(fields[b"job"])
        key = f"video_job:{job['id']}"
        path = str(cfg.data_dir / job["path"])
        a.r.hset(key, mapping={"status": "processing"})

        def progress(p, fr, fa):
            a.r.hset(key, mapping={"progress": round(p, 3), "frames": fr, "faces": fa})

        try:
            fr, fa = a.process(path, job["camera_code"], job["start_time"], False, progress)
            a.r.hset(key, mapping={"status": "done", "progress": 1, "frames": fr, "faces": fa})
            log.info("job %s done: %d frames, %d faces", job["id"], fr, fa)
        except Exception as e:
            log.exception("job %s failed", job["id"])
            a.r.hset(key, mapping={"status": f"failed: {e}"[:200]})
        a.r.xack(STREAM_VIDEO_JOBS, group, msg_id)


def main() -> int:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    a = Analyzer()
    if os.getenv("MODE", "camera") == "jobs":
        run_jobs(a)
    else:
        run_camera(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())