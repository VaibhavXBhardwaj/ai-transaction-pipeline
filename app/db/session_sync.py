"""
Sync SQLAlchemy engine + session factory.

Celery tasks run in a sync worker process -- mixing async SQLAlchemy into
Celery adds complexity (event loop management per task) for no real benefit
here, so workers use this plain sync session instead. Alembic migrations
also use this sync engine.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

sync_engine = create_engine(
    settings.DATABASE_URL_SYNC,
    pool_pre_ping=True,
)

SyncSessionLocal = sessionmaker(bind=sync_engine, expire_on_commit=False)


def get_sync_db():
    """Context-manager-style session for use inside Celery tasks."""
    db = SyncSessionLocal()
    try:
        yield db
    finally:
        db.close()
