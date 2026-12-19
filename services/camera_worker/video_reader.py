import logging
import time
from datetime import datetime
from typing import Callable, Iterator

import cv2
import numpy as np

log = logging.getLogger("video_reader")


def _never() -> bool:
    return False


def _is_live(source: str) -> bool:
    return source.isdigit() or source.startswith(("rtsp://", "http://", "https://"))


def _open(source: str) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(int(source)) if source.isdigit() else cv2.VideoCapture(source)
    if not cap.isOpened():
        raise ConnectionError(f"Cannot open video source: {source}")
    return cap


def read_frames(source: str, process_fps: float, video_start_time: str | None = None,
                loop: bool = False, realtime: bool = False,
                stop: Callable[[], bool] = _never) -> Iterator[tuple[np.ndarray, float, int]]:
    """Yield (frame, unix_ts, frame_index) at about `process_fps`.

    realtime=True plays a FILE at its real speed and stamps frames with the current time: the file
    then behaves exactly like a live camera (used to simulate CCTV cameras with recorded videos).
    """
    if _is_live(source):
        yield from _read_live(source, process_fps, stop)
        return
    while not stop():
        if realtime:
            yield from _read_file_realtime(source, process_fps, stop)
        else:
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


def _read_file_realtime(path: str, process_fps: float, stop: Callable[[], bool]):
    """Play the file at wall-clock speed. If analysis is slower than process_fps, frames are
    skipped (like a real camera) instead of the video slowing down."""
    cap = _open(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    period = 1.0 / process_fps
    t0 = next_t = time.time()
    idx = -1                                 # index of the last grabbed frame
    try:
        while not stop():
            now = time.time()
            if now < next_t:
                time.sleep(next_t - now)
            target = max(idx + 1, int((time.time() - t0) * fps))
            while idx < target:
                if not cap.grab():
                    return                   # end of file: the caller loops
                idx += 1
            ok, frame = cap.retrieve()
            if ok:
                yield frame, time.time(), idx
            next_t = max(next_t + period, time.time())
    finally:
        cap.release()


def _read_live(source: str, process_fps: float, stop: Callable[[], bool]):
    period = 1.0 / process_fps
    backoff = 1.0
    idx = 0
    while not stop():
        try:
            cap = _open(source)
            backoff = 1.0
            last = 0.0
            try:
                while not stop():
                    ok, frame = cap.read()   # read continuously so the buffer stays fresh
                    if not ok:
                        raise ConnectionError("stream ended")
                    now = time.time()
                    if now - last >= period:
                        last = now
                        yield frame, now, idx
                    idx += 1
            finally:
                cap.release()
        except ConnectionError as e:
            log.warning("%s - reconnecting in %.0fs", e, backoff)
            deadline = time.time() + backoff
            while time.time() < deadline and not stop():
                time.sleep(0.5)
            backoff = min(backoff * 2, 30)
