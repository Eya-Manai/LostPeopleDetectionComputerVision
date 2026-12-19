"""Face recognition with ArcFace (InsightFace, ResNet-50 trained on WebFace600K).

Bigger and much more accurate than SFace: 512-D embedding, ~170 MB model.
Same interface as FaceEmbedder, so the rest of the project does not change.

Pipeline for one face:
  1. similarity transform: the 5 YuNet landmarks -> ArcFace's fixed 5-point template (112x112)
  2. normalise pixels to [-1, 1], BGR -> RGB, HWC -> NCHW
  3. ONNX forward pass -> 512 numbers -> L2-normalise
"""
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

from .quality import face_quality
from .types import DetectedFace

# Where the 5 landmarks must land in a 112x112 ArcFace input (image-left eye first, like YuNet)
ARCFACE_TEMPLATE = np.array([
    [38.2946, 51.6963],   # eye on the image left
    [73.5318, 51.5014],   # eye on the image right
    [56.0252, 71.7366],   # nose tip
    [41.5493, 92.3655],   # mouth corner, image left
    [70.7299, 92.2041],   # mouth corner, image right
], dtype=np.float32)


def align_arcface(image: np.ndarray, landmarks: np.ndarray) -> np.ndarray:
    """Rotate + scale + translate the face so the landmarks match the template."""
    M, _ = cv2.estimateAffinePartial2D(landmarks.astype(np.float32), ARCFACE_TEMPLATE, method=cv2.LMEDS)
    return cv2.warpAffine(image, M, (112, 112), borderValue=0.0)


class ArcFaceEmbedder:
    def __init__(self, model_path: str | Path):
        if not Path(model_path).exists():
            raise FileNotFoundError(f"ArcFace model not found: {model_path}")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4                                # leave cores for the other services
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")   # no busy-waiting
        self.session = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def embed(self, image: np.ndarray, face: DetectedFace) -> DetectedFace:
        aligned = align_arcface(image, face.landmarks)
        blob = cv2.dnn.blobFromImage(aligned, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
        feat = self.session.run(None, {self.input_name: blob})[0].flatten().astype(np.float32)
        feat /= (np.linalg.norm(feat) + 1e-9)
        face.aligned = aligned
        face.embedding = feat
        face.quality = face_quality(aligned, face.landmarks, face.width)
        return face