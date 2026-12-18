from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=5)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def _new_session() -> Session:
    get_engine()
    assert _SessionLocal is not None   # get_engine() always creates it
    return _SessionLocal()


@contextmanager
def session_scope() -> Iterator[Session]:
    """`with session_scope() as s:` - commits on success, rolls back on error."""
    s = _new_session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_session() -> Iterator[Session]:
    """FastAPI dependency (used in Step 8)."""
    with session_scope() as s:
        yield s