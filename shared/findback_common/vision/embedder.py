
from pathlib import Path

import cv2
import numpy as np

from .quality import face_quality
from .types import DetectedFace

EMBEDDING_DIM = 128


class FaceEmbedder:
    def __init__(self, model_path: str | Path):
        if not Path(model_path).exists():
            raise FileNotFoundError(f"SFace model not found: {model_path}")
        self.net = cv2.FaceRecognizerSF.create(str(model_path), "")

    def embed(self, image: np.ndarray, face: DetectedFace) -> DetectedFace:
        aligned = self.net.alignCrop(image, face.raw)
        feat = self.net.feature(aligned).flatten().astype(np.float32)
        feat /= (np.linalg.norm(feat) + 1e-9)
        face.aligned = aligned
        face.embedding = feat
        face.quality = face_quality(aligned, face.landmarks, face.width)
        return face


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / ((np.linalg.norm(a) * np.linalg.norm(b)) + 1e-9))