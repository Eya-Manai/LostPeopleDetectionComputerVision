
import logging
import time
from datetime import datetime
from typing import Iterator

import cv2
import numpy as np

log = logging.getLogger("video_reader")


def _is_live(source: str) -> bool:
    return source.isdigit() or source.startswith(("rtsp://", "http://", "https://"))


def _open(source: str) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(int(source)) if source.isdigit() else cv2.VideoCapture(source)
    if not cap.isOpened():
        raise ConnectionError(f"Cannot open video source: {source}")
    return cap


def read_frames(source: str, process_fps: float, video_start_time: str | None = None,
                loop: bool = False) -> Iterator[tuple[np.ndarray, float, int]]:
    if _is_live(source):
        yield from _read_live(source, process_fps)
    else:
        while True:
            yield from _read_file(source, process_fps, video_start_time)
            if not loop:
                return


def _read_file(path: str, process_fps: float, video_start_time: str | None):
    cap = _open(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(fps / process_fps))
    start = datetime.fromisoformat(video_start_time).timestamp() if video_start_time else time.time()
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    log.info("file %s: %.1f fps, %d frames, analysing 1 frame out of %d", path, fps, total, step)
    idx = 0
    while True:
        ok = cap.grab()                      # grab() is cheap: no decoding
        if not ok:
            break
        if idx % step == 0:
            ok, frame = cap.retrieve()
            if ok:
                yield frame, start + idx / fps, idx
        idx += 1
    cap.release()


def _read_live(source: str, process_fps: float):
    period = 1.0 / process_fps
    backoff = 1.0
    idx = 0
    while True:
        try:
            cap = _open(source)
            backoff = 1.0
            last = 0.0
            while True:
                ok, frame = cap.read()       # read continuously so the buffer stays fresh
                if not ok:
                    raise ConnectionError("stream ended")
                now = time.time()
                if now - last >= period:
                    last = now
                    yield frame, now, idx
                idx += 1
        except ConnectionError as e:
            log.warning("%s - reconnecting in %.0fs", e, backoff)
            time.sleep(backoff)
            backoff = min(backoff * 2, 30)