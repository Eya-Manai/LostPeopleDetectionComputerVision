
import json
from dataclasses import dataclass

import numpy as np
import redis

STREAM_FACES = "faces"            # one message per detected face
STREAM_DETECTIONS = "detections"  # one message per confirmed-by-voting alert
CHANNEL_ALERTS = "alerts"         # pub/sub fan-out to dashboards
STREAM_VIDEO_JOBS = "video_jobs"  # uploaded videos waiting to be analysed
FACES_MAXLEN = 5000               # cap memory: old frames are useless anyway

# live view: the camera worker stores its latest annotated frame, the matcher labels the tracks
FRAME_KEY = "camera:frame:{}"     # JPEG with the face boxes drawn, per camera_code
LABELS_KEY = "camera:labels:{}"   # hash track_id -> json {state, person_code, name, sim}
HEARTBEAT_KEY = "camera:heartbeat:{}"
STATS_KEY = "camera:stats:{}"      # json header of the latest frame {code, ts, vfps, afps, faces, persons}
LIVE_CHANNEL = "live:{}"           # pub/sub: every live frame = json header + b"\n" + JPEG


@dataclass
class FaceObservation:
    camera_code: str
    ts: float                 # unix seconds, the moment the frame was captured
    track_id: int
    bbox: tuple[int, int, int, int]
    det_score: float
    quality: float
    embedding: np.ndarray     # float32[512] with ArcFace, L2-normalised
    crop_jpg: bytes           # face crop
    frame_jpg: bytes          # down-scaled full frame with the box drawn (context for the reviewer)

    def to_fields(self) -> dict[bytes, bytes]:
        meta = {
            "camera_code": self.camera_code, "ts": self.ts, "track_id": self.track_id,
            "bbox": list(map(int, self.bbox)), "det_score": round(float(self.det_score), 4),
            "quality": round(float(self.quality), 4),
        }
        return {
            b"meta": json.dumps(meta).encode(),
            b"embedding": self.embedding.astype(np.float32).tobytes(),
            b"crop": self.crop_jpg,
            b"frame": self.frame_jpg,
        }

    @classmethod
    def from_fields(cls, f: dict[bytes, bytes]) -> "FaceObservation":
        meta = json.loads(f[b"meta"])
        return cls(
            camera_code=meta["camera_code"], ts=float(meta["ts"]), track_id=int(meta["track_id"]),
            bbox=tuple(meta["bbox"]), det_score=float(meta["det_score"]), quality=float(meta["quality"]),
            embedding=np.frombuffer(f[b"embedding"], dtype=np.float32).copy(),
            crop_jpg=f[b"crop"], frame_jpg=f[b"frame"],
        )


def connect(url: str, **kw) -> redis.Redis:
    """All services connect the same way. socket_timeout must be LONGER than any
    XREADGROUP block=... we use (max 5 s), otherwise blocking reads time out."""
    return redis.Redis.from_url(url, socket_timeout=30, socket_connect_timeout=5,
                                health_check_interval=30, retry_on_timeout=True, **kw)