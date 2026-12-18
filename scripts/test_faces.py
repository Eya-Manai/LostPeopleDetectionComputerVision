
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings
from findback_common.vision.detector import FaceDetector
from findback_common.vision.embedder import FaceEmbedder, cosine

cfg = get_settings()
detector = FaceDetector(cfg.models_dir / cfg.detector_model, cfg.det_score_threshold, min_face=cfg.min_face_size)
embedder = FaceEmbedder(cfg.models_dir / cfg.recognizer_model)


def biggest_face(path: str):
    img = cv2.imread(path)
    if img is None:
        sys.exit(f"cannot read {path}")
    print(f"{path}: image size {img.shape[1]}x{img.shape[0]}")
    faces = detector.detect(img)
    print(f"   {len(faces)} face(s)")
    stem = Path(path).with_suffix("")
    for i, f in enumerate(faces):
        embedder.embed(img, f)
        x1, y1, x2, y2 = f.bbox
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 4)
        for (lx, ly) in f.landmarks.astype(int):               # 5 landmarks = green dots
            cv2.circle(img, (lx, ly), 8, (0, 255, 0), -1)
        cv2.putText(img, f"#{i} q={f.quality:.2f}", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 255), 3)
        cv2.imwrite(f"{stem}_aligned_{i}.jpg", cv2.resize(f.aligned, (224, 224)))  # what SFace sees
        print(f"   #{i} box={f.bbox} det_score={f.det_score:.2f} quality={f.quality:.2f}")
        print(f"      landmarks (r_eye, l_eye, nose, r_mouth, l_mouth) = {f.landmarks.astype(int).tolist()}")
    cv2.imwrite(f"{stem}_boxes.jpg", img)
    print(f"   -> saved {stem}_boxes.jpg and {stem}_aligned_*.jpg")
    return max(faces, key=lambda f: f.width) if faces else None


if len(sys.argv) != 3:
    sys.exit("usage: python scripts/test_faces.py <photo1> <photo2>")

a, b = biggest_face(sys.argv[1]), biggest_face(sys.argv[2])
if a is None or b is None:
    missing = sys.argv[1] if a is None else sys.argv[2]
    sys.exit(f"\ncannot compare: no face found in {missing}")
if a and b:
    sim = cosine(a.embedding, b.embedding)
    verdict = "SAME person" if sim >= cfg.match_threshold else "DIFFERENT people"
    print(f"\ncosine similarity = {sim:.3f}  (threshold {cfg.match_threshold}) -> {verdict}")