"""Quick health check: does the database match the model?

    python scripts/check_db.py
"""
import sys
from pathlib import Path

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings
from findback_common.db import session_scope

cfg = get_settings()

with session_scope() as s:
    column_type = s.execute(text("""
        SELECT format_type(atttypid, atttypmod)
        FROM pg_attribute
        WHERE attrelid = 'person_photos'::regclass AND attname = 'embedding'
    """)).scalar()
    persons = s.execute(text("SELECT count(*) FROM persons")).scalar()
    photos = s.execute(text("SELECT count(*) FROM person_photos")).scalar()
    cameras = s.execute(text("SELECT count(*) FROM cameras")).scalar()

print(f"model in .env      : {cfg.recognizer} -> {cfg.embedding_dim} numbers")
print(f"database column    : {column_type}")
print(f"persons / photos   : {persons} / {photos}")
print(f"cameras            : {cameras}")

if column_type != f"vector({cfg.embedding_dim})":
    print("\nMISMATCH: change vector(...) in db/schema.sql, then: docker compose down -v ; docker compose up -d")
else:
    print("\nOK: the database matches the model")