"""Compare EVERY photo in a folder with every other one (similarity matrix).

    python scripts/compare_all.py data/test_images
"""
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings
from findback_common.vision.detector import FaceDetector
from findback_common.vision.embedder import cosine
from findback_common.vision.factory import create_embedder

cfg = get_settings()
detector = FaceDetector(cfg.models_dir / cfg.detector_model, cfg.det_score_threshold, min_face=cfg.min_face_size)
embedder = create_embedder(cfg)
print(f"model: {cfg.recognizer} ({cfg.embedding_dim}-D)\n")

folder = Path(sys.argv[1] if len(sys.argv) > 1 else "data/test_images")
photos = sorted(p for p in folder.iterdir()
                if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
                and not p.stem.startswith("_") and "_boxes" not in p.stem and "_aligned" not in p.stem)

faces = {}
print(f"{'photo':<14}{'face px':>8}{'eye dist':>9}{'det':>6}{'quality':>8}")
for p in photos:
    img = cv2.imread(str(p))
    found = detector.detect(img) if img is not None else []
    if not found:
        print(f"{p.stem:<14}  NO FACE")
        continue
    f = embedder.embed(img, max(found, key=lambda f: f.width))
    eye = int(((f.landmarks[1] - f.landmarks[0]) ** 2).sum() ** 0.5)
    print(f"{p.stem:<14}{f.width:>8}{eye:>9}{f.det_score:>6.2f}{f.quality:>8.2f}   ({len(found)} face(s) in photo)")
    faces[p.stem] = f

names = list(faces)
print("\nsimilarity matrix (>= %.2f = same person)\n" % cfg.match_threshold)
print(" " * 10 + "".join(f"{n[:8]:>9}" for n in names))
for a in names:
    row = "".join(f"{cosine(faces[a].embedding, faces[b].embedding):>9.2f}" for b in names)
    print(f"{a[:10]:<10}{row}")

# face sheet: the aligned 112x112 faces the model really compared, side by side
tiles = []
for n in names:
    tile = cv2.resize(faces[n].aligned, (224, 224))
    tile = cv2.copyMakeBorder(tile, 0, 30, 0, 0, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    cv2.putText(tile, n[:14], (6, 246), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    tiles.append(tile)
if tiles:
    sheet_path = folder / f"_faces_{cfg.recognizer}.jpg"
    cv2.imwrite(str(sheet_path), np.hstack(tiles))
    print(f"\nface sheet saved: {sheet_path}")