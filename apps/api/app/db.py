from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """One session per request. Endpoints call db.commit() themselves, so a failed
    commit surfaces as an error response instead of being lost after the response is sent."""
    with SessionLocal() as db:
        yield db
