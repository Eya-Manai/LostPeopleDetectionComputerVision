
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings
from findback_common.db import session_scope
from findback_common.orm import Camera, Detection, Person

cfg = get_settings()

with session_scope() as s:
    rows = s.execute(
        select(Detection, Person, Camera)
        .join(Person, Person.id == Detection.person_id)
        .join(Camera, Camera.id == Detection.camera_id)
        .order_by(Detection.detected_at.desc())
        .limit(20)
    ).all()

    if not rows:
        print("no detections yet")
    for d, p, c in rows:
        when = d.detected_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
        print(f"{when}  {p.person_code:<12} at {c.camera_code} ({c.address})  "
              f"score={d.score:.2f} hits={d.hits}  [{d.status}]")
        print(f"      evidence: {cfg.data_dir / d.snapshot_path}")