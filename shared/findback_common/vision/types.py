"""Data contracts used by the vision code. No I/O here."""
from dataclasses import dataclass, field

import numpy as np

BBox = tuple[int, int, int, int]  # (x1, y1, x2, y2) in pixels


@dataclass
class DetectedFace:
    bbox: BBox
    det_score: float
    landmarks: np.ndarray            # 5x2: right eye, left eye, nose, right mouth, left mouth
    raw: np.ndarray                  # the 15-value YuNet row (needed by SFace alignCrop)
    embedding: np.ndarray | None = None   # 128-D, L2-normalised
    quality: float = 0.0
    aligned: np.ndarray | None = field(default=None, repr=False)  # 112x112 BGR

    @property
    def width(self) -> int:
        return self.bbox[2] - self.bbox[0]