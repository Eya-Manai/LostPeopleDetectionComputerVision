"""Camera worker. Three modes (env MODE):

    camera (default) : one camera from .env (SOURCE, CAMERA_CODE). Live, unless VIDEO_START_TIME is set
                       (then the file is analysed as a recording, as fast as possible).
    fleet            : every active camera of the database, each in its own thread (npm run cameras).
    jobs             : analyse the videos uploaded in the dashboard (npm run video-worker).
"""
import json
import logging
import os

# One worker runs many cameras: by default every OpenCV call and every video decoder would start one
# thread per CPU core, and hundreds of threads fighting for 16 cores make everything 10x slower.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "threads;2")
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import httpx
import numpy as np
import redis

from drawing import context, crop, jpg
from findback_common.bus import FACES_MAXLEN, STREAM_FACES, STREAM_VIDEO_JOBS, FaceObservation, connect
from findback_common.config import get_settings
from findback_common.perf import disable_power_throttling
from findback_common.vision.tracker import IoUTracker
from live import LiveCamera
from video_reader import read_frames

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("camera-worker")
logging.getLogger("httpx").setLevel(logging.WARNING)   # do not log every HTTP request
cfg = get_settings()
cv2.setNumThreads(1)
_running = True


def _stop(*_):
    global _running
    _running = False


class Analyzer:
    """Shared by every camera thread: Redis + recognition-service client + the person detector."""

    def __init__(self):
        self.r = connect(cfg.redis_url)
        self.http = httpx.Client(base_url=cfg.recognition_url, timeout=15)
        self._persons = None
        self._persons_lock = threading.Lock()

    @staticmethod
    def running() -> bool:
        return _running

    def person_detector(self):
        """Loaded on first use, shared by all camera threads (ONNX Runtime sessions are thread-safe)."""
        if not cfg.person_model:
            return None
        with self._persons_lock:
            if self._persons is None:
                from findback_common.vision.persons import PersonDetector
                try:
                    self._persons = PersonDetector(cfg.models_dir / cfg.person_model, threads=2)
                except FileNotFoundError as e:
                    log.warning("%s - live view without person boxes", e)
                    self._persons = False
        return self._persons or None

    def faces(self, frame: np.ndarray) -> list[dict]:
        for attempt in range(5):
            if not _running:
                return []
            try:
                resp = self.http.post("/v1/faces", files={"image": ("f.jpg", jpg(frame, 90), "image/jpeg")})
                resp.raise_for_status()
                return resp.json()["faces"]
            except httpx.HTTPError as e:
                log.warning("recognition-service error (%s), retry %d", e, attempt + 1)
                time.sleep(1 + attempt)
        return []

    def process_recording(self, source: str, camera_code: str, start_time: str | None,
                          progress=None) -> tuple[int, int]:
        """Analyse a recorded video as fast as possible; timestamps = start_time + position in the file."""
        tracker = IoUTracker()
        n_frames = n_faces = 0
        last_log = 0.0
        total = _frame_count(source)
        for frame, ts, idx in read_frames(source, cfg.process_fps, start_time, loop=False,
                                          stop=lambda: not _running):
            faces = self.faces(frame)
            ids = tracker.update([tuple(f["bbox"]) for f in faces], ts)
            for f, tid in zip(faces, ids):
                obs = FaceObservation(
                    camera_code=camera_code, ts=ts, track_id=tid, bbox=tuple(f["bbox"]),
                    det_score=f["det_score"], quality=f["quality"],
                    embedding=np.asarray(f["embedding"], dtype=np.float32),
                    crop_jpg=jpg(crop(frame, f["bbox"])), frame_jpg=jpg(context(frame, f["bbox"]), 75))
                self.r.xadd(STREAM_FACES, obs.to_fields(), maxlen=FACES_MAXLEN, approximate=True)
            n_frames += 1
            n_faces += len(faces)
            if time.time() - last_log > 5:
                last_log = time.time()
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


def resolve_source(src: str) -> str:
    """'0' = webcam, rtsp:// or http:// = stream, anything else = a file (relative to DATA_DIR)."""
    src = src.strip()
    if src.isdigit() or "://" in src:
        return src
    p = Path(src)
    if p.is_absolute() and p.exists():
        return str(p)
    rel = src.lstrip("/\\")
    rel = rel[len("data/"):] if rel.startswith("data/") else rel
    return str(cfg.data_dir / rel)


class CameraThread(threading.Thread):
    """Keeps one live camera running; restarts it after errors (stream down, file missing...)."""

    def __init__(self, a: Analyzer, code: str, source: str):
        super().__init__(name=f"cam-{code}", daemon=True)
        self.a, self.code, self.source, self.stop_event = a, code, source, threading.Event()

    def run(self):
        path = resolve_source(self.source)
        log.info("[%s] starting on %s", self.code, path)
        while _running and not self.stop_event.is_set():
            try:
                if not (path.isdigit() or "://" in path) and not Path(path).is_file():
                    raise FileNotFoundError(path)
                LiveCamera(self.a, self.code, path, self.stop_event).run()
            except Exception as e:
                log.warning("[%s] %s - retrying in 30s", self.code, e)
                self.stop_event.wait(30)
        log.info("[%s] stopped", self.code)


def run_camera(a: Analyzer):
    if cfg.video_start_time:           # a recording with a known start time: analyse it, no live view
        log.info("analysing recording %s as camera %s", cfg.source, cfg.camera_code)
        frames, faces = a.process_recording(cfg.source, cfg.camera_code, cfg.video_start_time)
        log.info("finished: frames=%d faces=%d", frames, faces)
        return
    t = CameraThread(a, cfg.camera_code, cfg.source)
    t.start()
    while _running and t.is_alive():
        time.sleep(0.5)
    t.stop_event.set()


class CameraProcess:
    """One OS process per camera: Python threads share one interpreter lock (GIL), so 6 cameras in one
    process could not use more than ~3 cores. Separate processes use the whole CPU."""

    def __init__(self, code: str, source: str):
        self.code, self.source = code, source
        env = {**os.environ, "MODE": "camera", "CAMERA_CODE": code, "SOURCE": source, "VIDEO_START_TIME": ""}
        self.proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve())], env=env)

    def alive(self) -> bool:
        return self.proc.poll() is None

    def stop(self) -> None:
        if self.alive():
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def run_fleet(a: Analyzer):
    """Run EVERY active camera of the database, one process each. Cameras added, removed,
    deactivated or re-pointed in the dashboard are picked up within 10 s."""
    from sqlalchemy import select
    from findback_common.db import session_scope
    from findback_common.orm import Camera

    running: dict[str, CameraProcess] = {}
    try:
        while _running:
            try:
                with session_scope() as s:
                    wanted = {c.camera_code: c.source_url for c in s.scalars(
                        select(Camera).where(Camera.active.is_(True), Camera.source_url.is_not(None)))}
            except Exception as e:
                log.warning("database unavailable (%s)", e)
                wanted = {code: p.source for code, p in running.items()}
            for code, p in list(running.items()):
                if wanted.get(code) != p.source or not p.alive():
                    p.stop()
                    del running[code]
                    log.info("[%s] stopped", code)
            for code, src in wanted.items():
                if code not in running:
                    log.info("[%s] starting process for %s", code, src)
                    running[code] = CameraProcess(code, src)
            for _ in range(20):
                if not _running:
                    break
                time.sleep(0.5)
    finally:
        for p in running.values():
            p.stop()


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
            fr, fa = a.process_recording(path, job["camera_code"], job["start_time"], progress)
            a.r.hset(key, mapping={"status": "done", "progress": 1, "frames": fr, "faces": fa})
            log.info("job %s done: %d frames, %d faces", job["id"], fr, fa)
        except Exception as e:
            log.exception("job %s failed", job["id"])
            a.r.hset(key, mapping={"status": f"failed: {e}"[:200]})
        a.r.xack(STREAM_VIDEO_JOBS, group, msg_id)


def main() -> int:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    disable_power_throttling()
    a = Analyzer()
    mode = os.getenv("MODE", "camera")
    if mode == "jobs":
        run_jobs(a)
    elif mode == "fleet":
        run_fleet(a)
    else:
        run_camera(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
