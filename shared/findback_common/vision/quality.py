"""Face quality score in [0, 1]. Used to:
  * refuse bad enrolment photos (blurry, tiny, profile view)
  * ignore bad video frames (motion blur) before matching -> fewer false alarms
"""
import cv2
import numpy as np


def sharpness(gray: np.ndarray) -> float:
    """Variance of the Laplacian: low value = blurry image."""
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def frontalness(landmarks: np.ndarray) -> float:
    """1.0 when the nose is centred between the eyes, -> 0 for a profile view."""
    r_eye, l_eye, nose = landmarks[0], landmarks[1], landmarks[2]
    eye_dist = np.linalg.norm(l_eye - r_eye) + 1e-6
    offset = abs(nose[0] - (r_eye[0] + l_eye[0]) / 2) / eye_dist
    return float(max(0.0, 1.0 - 2.0 * offset))


def face_quality(aligned_bgr: np.ndarray, landmarks: np.ndarray, face_width: int) -> float:
    gray = cv2.cvtColor(aligned_bgr, cv2.COLOR_BGR2GRAY)
    sharp = min(1.0, sharpness(gray) / 150.0)
    size = min(1.0, face_width / 112.0)
    front = frontalness(landmarks)
    return round(0.4 * sharp + 0.3 * size + 0.3 * front, 4)