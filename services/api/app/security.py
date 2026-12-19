
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from findback_common.config import get_settings
from findback_common.db import get_session
from findback_common.orm import User

cfg = get_settings()
oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
ALGO = "HS256"


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=cfg.jwt_expire_minutes)
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp}, cfg.jwt_secret, algorithm=ALGO)


def user_from_token(token: str | None, s: Session) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = jwt.decode(token, cfg.jwt_secret, algorithms=[ALGO])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = s.get(User, int(payload["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return user


def current_user(token: str | None = Depends(oauth2), s: Session = Depends(get_session)) -> User:
    return user_from_token(token, s)


def current_user_query(token: str | None = Query(None), header_token: str | None = Depends(oauth2),
                       s: Session = Depends(get_session)) -> User:
    """For <img src> and WebSocket, which cannot send an Authorization header."""
    return user_from_token(header_token or token, s)


def require(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(roles)}")
        return user
    return dep


ANY = require("admin", "operator", "viewer")
OPERATOR = require("admin", "operator")
ADMIN = require("admin")