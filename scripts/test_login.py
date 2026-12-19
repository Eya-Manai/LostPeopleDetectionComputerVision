"""Diagnose login problems: checks the password in the DATABASE and through the API.

    python scripts/test_login.py
"""
import sys
from pathlib import Path

import bcrypt
import httpx
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings
from findback_common.db import session_scope
from findback_common.orm import User

cfg = get_settings()
email, password = cfg.admin_email.strip().lower(), cfg.admin_password
print(f".env      : email={email!r}  password has {len(password)} characters")
print(f"database  : {cfg.database_url.split('@')[-1]}")

# 1) directly in the database
with session_scope() as s:
    users = list(s.scalars(select(User)))
    print(f"users     : {[u.email for u in users] or 'NONE'}")
    user = next((u for u in users if u.email == email), None)
    if user is None:
        sys.exit("\n-> PROBLEM: no user with this email. Run: python scripts/reset_admin.py")
    ok_db = bcrypt.checkpw(password.encode(), user.password_hash.encode())
print(f"1) password correct in database : {ok_db}")
if not ok_db:
    sys.exit("\n-> PROBLEM: the stored password differs from .env. Run: python scripts/reset_admin.py")

# 2) through the API, exactly like Swagger does
try:
    r = httpx.post("http://localhost:8000/auth/login", data={"username": email, "password": password}, timeout=10)
except httpx.ConnectError:
    sys.exit("2) API: cannot connect to http://localhost:8000 -> is uvicorn running?")
print(f"2) API login                    : HTTP {r.status_code} {r.text[:120]}")
if r.status_code == 200:
    print("\n-> OK: login works. In Swagger, type the password by hand (keyboard layout!) or copy it from .env")
else:
    print("\n-> PROBLEM: database is fine but the API refuses. The API on port 8000 is probably an OLD process "
          "or uses another database. Stop it (Ctrl+C / taskkill) and start it again.")