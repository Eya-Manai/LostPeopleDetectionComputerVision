from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from findback_common.db import get_session
from findback_common.orm import AuditLog, User

from ..audit import audit
from ..schemas import Token, UserIn, UserOut
from ..security import ADMIN, ANY, create_token, hash_password, verify_password

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), s: Session = Depends(get_session)):
    user = s.scalar(select(User).where(User.email == form.username.lower()))
    if user is None or not verify_password(form.password, user.password_hash):
        audit(s, None, "auth.login_failed", "user", None, email=form.username)
        s.commit()  # keep the audit row even though we raise (raise -> rollback)
        raise HTTPException(401, "Wrong email or password")
    audit(s, user, "auth.login", "user", user.id)
    return Token(access_token=create_token(user), role=user.role, email=user.email)


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(ANY)):
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(s: Session = Depends(get_session), _: User = Depends(ADMIN)):
    return s.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserIn, s: Session = Depends(get_session), admin: User = Depends(ADMIN)):
    if s.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already used")
    u = User(email=body.email.lower(), password_hash=hash_password(body.password), role=body.role,
             authority_id=admin.authority_id)
    s.add(u)
    s.flush()
    audit(s, admin, "user.create", "user", u.id, role=u.role)
    return u


@router.get("/audit")
def audit_log(limit: int = 200, s: Session = Depends(get_session), _: User = Depends(ADMIN)):
    rows = s.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 1000)))
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "entity": a.entity,
             "entity_id": a.entity_id, "details": a.details, "created_at": a.created_at} for a in rows]