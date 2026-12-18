"""Face detection with YuNet (OpenCV DNN, ~230 KB ONNX, runs in real time on CPU).

Output per face (15 floats): x, y, w, h, 5 landmarks (x,y)*5, score.
"""
from pathlib import Path

import cv2
import numpy as np

from .types import DetectedFace


class FaceDetector:
    def __init__(self, model_path: str | Path, score_threshold: float = 0.8,
                 nms_threshold: float = 0.3, max_side: int = 960, min_face: int = 40):
        if not Path(model_path).exists():
            raise FileNotFoundError(f"YuNet model not found: {model_path}")
        self.max_side = max_side
        self.min_face = min_face
        self.net = cv2.FaceDetectorYN.create(str(model_path), "", (320, 320),
                                             score_threshold, nms_threshold, 5000)

    def detect(self, image: np.ndarray) -> list[DetectedFace]:
        h, w = image.shape[:2]
        scale = min(1.0, self.max_side / max(h, w))       # big 4K frames are down-scaled for speed
        small = cv2.resize(image, (int(w * scale), int(h * scale))) if scale < 1 else image
        self.net.setInputSize((small.shape[1], small.shape[0]))
        _, rows = self.net.detect(small)
        if rows is None:
            return []

        faces = []
        for row in rows:
            row = row.copy()
            row[:14] /= scale                              # back to original resolution
            x, y, bw, bh = row[:4]
            if min(bw, bh) < self.min_face:
                continue
            x1, y1 = max(0, int(x)), max(0, int(y))
            x2, y2 = min(w, int(x + bw)), min(h, int(y + bh))
            faces.append(DetectedFace(
                bbox=(x1, y1, x2, y2), det_score=float(row[14]),
                landmarks=row[4:14].reshape(5, 2), raw=row,
            ))
        return faces