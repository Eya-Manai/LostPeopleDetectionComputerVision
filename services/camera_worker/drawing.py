"""Image helpers: JPEG encoding, face crops, and the boxes drawn on the live view."""
import cv2
import numpy as np

LIVE_WIDTH = 960                      # live view resolution sent to the dashboard
COLORS = {"alert": (60, 60, 235), "match": (0, 170, 255), "unknown": (110, 210, 80)}   # BGR
PERSON_COLOR = (230, 170, 60)          # BGR: people nobody recognised (cyan-blue)


def jpg(img: np.ndarray, quality: int = 85) -> bytes:
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()


def crop(frame: np.ndarray, bbox, pad: float = 0.25) -> np.ndarray:
    x1, y1, x2, y2 = bbox
    pw, ph = int((x2 - x1) * pad), int((y2 - y1) * pad)
    h, w = frame.shape[:2]
    return frame[max(0, y1 - ph):min(h, y2 + ph), max(0, x1 - pw):min(w, x2 + pw)]


def context(frame: np.ndarray, bbox, width: int = 640) -> np.ndarray:
    """Down-scaled full frame with the face boxed: shows the reviewer WHERE it happened."""
    scale = width / frame.shape[1]
    small = cv2.resize(frame, (width, int(frame.shape[0] * scale)))
    x1, y1, x2, y2 = (int(v * scale) for v in bbox)
    cv2.rectangle(small, (x1, y1), (x2, y2), (0, 0, 255), 2)
    return small


def _corners(img, x1, y1, x2, y2, color, t=2):
    """CCTV-style corner brackets instead of a full rectangle: lighter on crowded scenes."""
    L = max(6, min(x2 - x1, y2 - y1) // 4)
    for (ax, ay, dx, dy) in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
        cv2.line(img, (ax, ay), (ax + dx * L, ay), color, t, cv2.LINE_AA)
        cv2.line(img, (ax, ay), (ax, ay + dy * L), color, t, cv2.LINE_AA)


def _tag(img, x1, y1, y2, text, color):
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
    ty = y1 - 5 if y1 - th - 9 > 0 else y2 + th + 5
    cv2.rectangle(img, (x1, ty - th - 4), (x1 + tw + 8, ty + 4), color, -1)
    cv2.putText(img, text, (x1 + 4, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)


def _inside(face_bbox, person_bbox) -> bool:
    cx, cy = (face_bbox[0] + face_bbox[2]) / 2, (face_bbox[1] + face_bbox[3]) / 2
    return person_bbox[0] <= cx <= person_bbox[2] and person_bbox[1] <= cy <= person_bbox[3]


def annotate(img: np.ndarray, scale: float, faces: list[tuple[int, tuple]], persons: list[tuple[int, tuple]],
             labels: dict[int, dict]) -> np.ndarray:
    """Draw on `img` (already resized by `scale`). faces/persons = [(track_id, bbox in source pixels)].
    People: corner brackets "P12" (coloured like their face once recognised).
    Faces: green = unknown, orange = possible match (voting), red = ALERT."""
    face_labels = [(b, labels.get(tid, {})) for tid, b in faces]
    for pid, bbox in persons:
        lab = next((l for fb, l in face_labels if l and _inside(fb, bbox)), {})
        state = lab.get("state")
        color = COLORS[state] if state in ("match", "alert") else PERSON_COLOR
        x1, y1, x2, y2 = (int(v * scale) for v in bbox)
        _corners(img, x1, y1, x2, y2, color, 3 if state == "alert" else 2)
        if state in ("match", "alert"):
            _tag(img, x1, y1, y2, f"P{pid} {lab.get('name') or lab.get('person_code')}", color)
        elif y2 - y1 >= 70:                      # far-away people: brackets only, labels would pile up
            _tag(img, x1, y1, y2, f"P{pid}", color)

    for tid, bbox in faces:
        x1, y1, x2, y2 = (int(v * scale) for v in bbox)
        lab = labels.get(tid, {})
        state = lab.get("state", "unknown")
        color = COLORS.get(state, COLORS["unknown"])
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3 if state == "alert" else 1, cv2.LINE_AA)
        if state != "unknown":
            _tag(img, x1, y1, y2, f"{lab.get('name') or lab.get('person_code')} {lab.get('sim', 0) * 100:.0f}%", color)
    return img
