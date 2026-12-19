
import sys
from pathlib import Path

import bcrypt
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings
from findback_common.db import session_scope
from findback_common.orm import Authority, User

cfg = get_settings()
email = cfg.admin_email.strip().lower()
pw_hash = bcrypt.hashpw(cfg.admin_password.encode(), bcrypt.gensalt()).decode()

with session_scope() as s:
    print("users in the database before:", [(u.email, u.role) for u in s.scalars(select(User))])
    user = s.scalar(select(User).where(User.email == email))
    if user is None:
        authority = s.scalar(select(Authority).order_by(Authority.id).limit(1))
        user = User(email=email, password_hash=pw_hash, role="admin",
                    authority_id=authority.id if authority else None)
        s.add(user)
        print(f"created admin {email}")
    else:
        user.password_hash = pw_hash
        user.role = "admin"
        print(f"password of {email} reset")

print(f"\nlog in with:\n   username: {email}\n   password: the ADMIN_PASSWORD written in .env "
      f"({len(cfg.admin_password)} characters)")