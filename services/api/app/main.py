
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from findback_common.config import get_settings
from findback_common.db import get_engine, session_scope
from findback_common.orm import Authority, User

from .routers import auth, cameras, detections, files, persons, search, videos, ws
from .security import hash_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("api")
cfg = get_settings()


def bootstrap_admin():
    """First start: create the admin account from ADMIN_EMAIL / ADMIN_PASSWORD (.env)."""
    with session_scope() as s:
        if s.scalar(select(User).limit(1)):
            return
        authority = s.scalar(select(Authority).order_by(Authority.id).limit(1))
        if authority is None:
            authority = Authority(name="Demo Authority")
            s.add(authority)
            s.flush()
        s.add(User(email=cfg.admin_email.lower(), password_hash=hash_password(cfg.admin_password),
                   role="admin", authority_id=authority.id))
        log.warning("created first admin %s - change the password!", cfg.admin_email)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for sub in ("snapshots", "reference", "consents", "videos/uploads"):
        (cfg.data_dir / sub).mkdir(parents=True, exist_ok=True)
    bootstrap_admin()
    await ws.hub.start()          # start listening to Redis for live alerts
    yield
    await ws.hub.stop()


app = FastAPI(title="FindBack API", version="1.0", lifespan=lifespan,
              description="Missing / wanted person detection - human-in-the-loop review.")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in cfg.cors_origins.split(",")],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["X-Faces", "X-Persons"])

for r in (auth.router, persons.router, cameras.router, detections.router, search.router,
          videos.router, files.router, ws.router):
    app.include_router(r)


@app.get("/health", tags=["health"])
def health():
    with get_engine().connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ok"}