"""Person (whole body) detection with YOLOX (Megvii, Apache-2.0, COCO class 0 = person).
Works with any YOLOX ONNX export (nano 416, tiny 416, s 640): the input size is read from the model.

Used only for the LIVE VIEW: it draws a tracked box around every person, even when the face is too
small to be recognised. Identification itself stays face-based (detector.py + arcface.py).
"""
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

STRIDES = (8, 16, 32)


def _grids(size: int) -> tuple[np.ndarray, np.ndarray]:
    grids, strides = [], []
    for s in STRIDES:
        n = size // s
        xv, yv = np.meshgrid(np.arange(n), np.arange(n))
        grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
        strides.append(np.full((n * n, 1), s))
    return np.concatenate(grids).astype(np.float32), np.concatenate(strides).astype(np.float32)


class PersonDetector:
    def __init__(self, model_path: str | Path, score_threshold: float = 0.45, nms_threshold: float = 0.45,
                 threads: int = 4):
        if not Path(model_path).exists():
            raise FileNotFoundError(f"YOLOX model not found: {model_path}")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads        # several cameras share the CPU
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")   # no busy-waiting
        self.sess = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        self.size = int(self.sess.get_inputs()[0].shape[2])
        self.score_threshold, self.nms_threshold = score_threshold, nms_threshold
        self.grid, self.stride = _grids(self.size)

    def detect(self, image: np.ndarray) -> list[tuple[tuple[int, int, int, int], float]]:
        """-> [((x1, y1, x2, y2), score)] in image coordinates. Thread-safe."""
        h, w = image.shape[:2]
        r = min(self.size / h, self.size / w)
        canvas = np.full((self.size, self.size, 3), 114, np.uint8)            # letterbox, YOLOX style
        canvas[:int(h * r), :int(w * r)] = cv2.resize(image, (int(w * r), int(h * r)))
        blob = canvas.transpose(2, 0, 1)[None].astype(np.float32)     # BGR, 0-255, no normalisation
        out = self.sess.run(None, {self.inp: blob})[0][0]

        scores = out[:, 4] * out[:, 5]                               # objectness * P(person)
        keep = scores > self.score_threshold
        if not keep.any():
            return []
        out, scores = out[keep], scores[keep]
        xy = (out[:, :2] + self.grid[keep]) * self.stride[keep]
        wh = np.exp(out[:, 2:4]) * self.stride[keep]
        boxes = np.concatenate([xy - wh / 2, wh], 1) / r              # x, y, w, h in the image
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), self.score_threshold, self.nms_threshold)
        res = []
        for i in np.array(idx).flatten():
            x, y, bw, bh = boxes[i]
            res.append(((max(0, int(x)), max(0, int(y)), min(w, int(x + bw)), min(h, int(y + bh))),
                        float(scores[i])))
        return res
