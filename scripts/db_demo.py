
import hashlib
import sys
from pathlib import Path

import cv2
from sqlalchemy import select, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings
from findback_common.db import session_scope
from findback_common.orm import Person, PersonPhoto
from findback_common.vision.detector import FaceDetector
from findback_common.vision.factory import create_embedder

cfg = get_settings()
detector = FaceDetector(cfg.models_dir / cfg.detector_model, cfg.det_score_threshold, min_face=cfg.min_face_size)
embedder = create_embedder(cfg)
IMG_EXT = {".jpg", ".jpeg", ".png"}


def face_of(path: Path):
    img = cv2.imread(str(path))
    faces = detector.detect(img) if img is not None else []
    if len(faces) != 1:
        print(f"   skip {path.name}: {len(faces)} faces (need exactly 1)")
        return None
    return embedder.embed(img, faces[0])


def enroll():
    root = cfg.data_dir / "enroll"
    for person_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        code = person_dir.name.upper()
        with session_scope() as s:
            person = s.scalar(select(Person).where(Person.person_code == code))
            if person is None:
                person = Person(person_code=code, category="wanted" if code.startswith("WANTED") else "missing")
                s.add(person)
                s.flush()                       # sends the INSERT -> person.id is now known
                print(f"{code}: new person id={person.id}")
            else:
                print(f"{code}: exists id={person.id}")

            for img in sorted(person_dir.iterdir()):
                if img.suffix.lower() not in IMG_EXT:
                    continue
                sha = hashlib.sha256(img.read_bytes()).hexdigest()
                if s.scalar(select(PersonPhoto).where(PersonPhoto.person_id == person.id, PersonPhoto.sha256 == sha)):
                    print(f"   {img.name}: already enrolled")
                    continue
                f = face_of(img)
                if f is None:
                    continue
                s.add(PersonPhoto(person_id=person.id, sha256=sha, quality=f.quality,
                                  file_path=str(img.relative_to(cfg.data_dir)).replace("\\", "/"),
                                  embedding=f.embedding.tolist()))
                print(f"   {img.name}: enrolled (quality {f.quality:.2f})")


SEARCH_SQL = text("""
    SELECT p.person_code, p.category,
           MAX(1 - (pp.embedding <=> CAST(:emb AS vector))) AS similarity,
           COUNT(*) AS photos
    FROM person_photos pp
    JOIN persons p ON p.id = pp.person_id
    WHERE p.status = 'active'
    GROUP BY p.id
    ORDER BY similarity DESC
    LIMIT 5
""")


def search(photo: str):
    img = cv2.imread(photo)
    faces = detector.detect(img) if img is not None else []
    if not faces:
        sys.exit(f"no face in {photo}")
    f = embedder.embed(img, max(faces, key=lambda f: f.width))
    vec = "[" + ",".join(f"{x:.6f}" for x in f.embedding) + "]"
    with session_scope() as s:
        rows = s.execute(SEARCH_SQL, {"emb": vec}).all()
    print(f"\nwho is in {photo}?  (threshold {cfg.match_threshold})\n")
    print(f"{'person':<14}{'category':<10}{'similarity':>11}{'photos':>8}")
    for r in rows:
        mark = "  <-- MATCH" if r.similarity >= cfg.match_threshold else ""
        print(f"{r.person_code:<14}{r.category:<10}{r.similarity:>11.3f}{r.photos:>8}{mark}")
    if not rows or rows[0].similarity < cfg.match_threshold:
        print("\nnobody from the watch-list")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "enroll":
        enroll()
    elif len(sys.argv) == 3 and sys.argv[1] == "search":
        search(sys.argv[2])
    else:
        sys.exit(__doc__)