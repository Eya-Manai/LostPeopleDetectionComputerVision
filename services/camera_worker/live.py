"""Live camera pipeline: SMOOTH video for the dashboard, AI analysis at its own pace.

    reader thread  : reads the source at LIVE_FPS (15), draws the latest boxes, publishes every frame
    analysis loop  : takes the NEWEST frame, runs person detection + face recognition in parallel,
                     updates the boxes (as fast as the CPU allows, at most LIVE_ANALYSIS_FPS per camera)

Between two analyses the boxes keep moving with each track's velocity, so they follow people instead of
jumping 4 times per second.
"""
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import redis

from drawing import LIVE_WIDTH, annotate, context, crop, jpg
from findback_common.bus import (FACES_MAXLEN, FRAME_KEY, HEARTBEAT_KEY, LABELS_KEY, LIVE_CHANNEL, STATS_KEY,
                                 STREAM_FACES, FaceObservation)
from findback_common.config import get_settings
from findback_common.vision.tracker import IoUTracker
from video_reader import read_frames

log = logging.getLogger("live")
cfg = get_settings()
MAX_EXTRAPOLATION_S = 0.5    # do not push a box further than this ahead of its last analysis
STALE_S = 1.2                # analysis stalled for longer -> hide the boxes rather than show wrong ones


class MovingBoxes:
    """Last analysed boxes + a smoothed velocity per track, to place them on newer frames."""

    def __init__(self):
        self.ts = 0.0
        self.boxes: dict[int, tuple[np.ndarray, np.ndarray]] = {}    # track -> (bbox, velocity px/s)

    def update(self, ids: list[int], bboxes: list[tuple], ts: float) -> None:
        new = {}
        for tid, b in zip(ids, bboxes):
            b = np.asarray(b, np.float32)
            old = self.boxes.get(tid)
            v = np.zeros(4, np.float32)
            if old is not None and ts > self.ts:
                v = 0.5 * old[1] + 0.5 * (b - old[0]) / (ts - self.ts)
                limit = (b[2] - b[0]) * 2.0                  # px/s: ignore jumps from a track swap
                v = np.clip(v, -limit, limit)
            new[tid] = (b, v)
        self.boxes, self.ts = new, ts

    def at(self, t: float) -> list[tuple[int, tuple]]:
        if t - self.ts > STALE_S:
            return []
        dt = min(max(t - self.ts, 0.0), MAX_EXTRAPOLATION_S)
        return [(tid, tuple(int(x) for x in b + v * dt)) for tid, (b, v) in self.boxes.items()]


class LiveCamera:
    def __init__(self, analyzer, code: str, source: str, stop: threading.Event):
        self.a, self.code, self.source, self.stop = analyzer, code, source, stop
        self.lock = threading.Lock()
        self.new_frame = threading.Event()
        self.latest: tuple[np.ndarray, float] | None = None
        self.reader_error: Exception | None = None
        self.reader_done = False
        self.faces, self.persons = MovingBoxes(), MovingBoxes()
        self.labels: dict[int, dict] = {}
        self.counts = {"faces": 0, "persons": 0}
        self.vfps = self.afps = 0.0     # measured video / analysis rates
        self._last_hb = self._last_log = 0.0

    def should_stop(self) -> bool:
        return self.stop.is_set() or not self.a.running()

    # ------------------------------------------------------------------ video
    def _read(self):
        try:
            last = time.time()
            for frame, ts, _ in read_frames(self.source, cfg.live_fps, None, loop=True, realtime=True,
                                            stop=self.should_stop):
                with self.lock:
                    self.latest = (frame, ts)
                self.new_frame.set()
                self.publish(frame, ts)
                now = time.time()
                self.vfps = 0.9 * self.vfps + 0.1 * (1 / max(now - last, 1e-3))
                last = now
        except Exception as e:          # bad file / stream: reported by the analysis loop
            self.reader_error = e
        finally:
            self.reader_done = True
            self.new_frame.set()

    def publish(self, frame: np.ndarray, ts: float) -> None:
        h, w = frame.shape[:2]
        scale = min(1.0, LIVE_WIDTH / w)
        img = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_LINEAR) if scale < 1 else frame.copy()
        with self.lock:
            faces, persons, labels = self.faces.at(ts), self.persons.at(ts), self.labels
            counts = dict(self.counts)
        annotate(img, scale, faces, persons, labels)
        data = jpg(img, 72)
        header = {"code": self.code, "ts": round(ts, 3), "vfps": round(self.vfps, 1),
                  "afps": round(self.afps, 1), **counts}
        try:
            p = self.a.r.pipeline(transaction=False)
            p.publish(LIVE_CHANNEL.format(self.code), json.dumps(header).encode() + b"\n" + data)
            p.set(FRAME_KEY.format(self.code), data, ex=10)          # snapshot for late joiners / map
            p.set(STATS_KEY.format(self.code), json.dumps(header), ex=10)
            if ts - self._last_hb > 5:
                p.set(HEARTBEAT_KEY.format(self.code), int(ts), ex=30)
                self._last_hb = ts
            p.execute()
        except redis.RedisError as e:
            log.warning("[%s] redis: %s", self.code, e)

    # ------------------------------------------------------------------ analysis
    def run(self) -> None:
        reader = threading.Thread(target=self._read, name=f"read-{self.code}", daemon=True)
        reader.start()
        face_tracker = IoUTracker()
        person_tracker = IoUTracker(iou_threshold=0.25, max_age_s=1.0)
        detector = self.a.person_detector()
        min_period = 1.0 / cfg.live_analysis_fps
        last_ts = 0.0
        with ThreadPoolExecutor(1, thread_name_prefix=f"reco-{self.code}") as pool:
            while not self.should_stop():
                self.new_frame.wait(1.0)
                self.new_frame.clear()
                if self.reader_done:
                    if self.reader_error:
                        raise self.reader_error
                    return
                with self.lock:
                    if self.latest is None or self.latest[1] == last_ts:
                        continue
                    frame, ts = self.latest
                last_ts = ts
                t0 = time.time()

                future = pool.submit(self.a.faces, frame)           # HTTP to recognition-service ...
                persons = detector.detect(frame) if detector else []  # ... while YOLOX runs here
                faces = future.result()

                face_ids = face_tracker.update([tuple(f["bbox"]) for f in faces], ts)
                person_ids = person_tracker.update([b for b, _ in persons], ts)
                for f, tid in zip(faces, face_ids):
                    obs = FaceObservation(
                        camera_code=self.code, ts=ts, track_id=tid, bbox=tuple(f["bbox"]),
                        det_score=f["det_score"], quality=f["quality"],
                        embedding=np.asarray(f["embedding"], dtype=np.float32),
                        crop_jpg=jpg(crop(frame, f["bbox"])), frame_jpg=jpg(context(frame, f["bbox"]), 75))
                    self.a.r.xadd(STREAM_FACES, obs.to_fields(), maxlen=FACES_MAXLEN, approximate=True)
                try:
                    labels = {int(k): json.loads(v) for k, v in self.a.r.hgetall(LABELS_KEY.format(self.code)).items()}
                except (redis.RedisError, ValueError):
                    labels = {}

                with self.lock:
                    self.faces.update(face_ids, [f["bbox"] for f in faces], ts)
                    self.persons.update(person_ids, [b for b, _ in persons], ts)
                    self.labels = labels
                    self.counts = {"faces": len(faces), "persons": len(persons)}
                took = time.time() - t0
                self.afps = 0.8 * self.afps + 0.2 * (1 / max(took, min_period))
                if time.time() - self._last_log > 30:
                    self._last_log = time.time()
                    log.info("[%s] video %.1f fps, analysis %.1f fps, %d people, %d faces",
                             self.code, self.vfps, self.afps, len(persons), len(faces))
                if took < min_period:
                    self.stop.wait(min_period - took)
        reader.join(timeout=3)
