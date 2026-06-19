"""
SQLAlchemy async engine + session factory.

FastAPI route handlers use the async session (non-blocking, good for
concurrent request handling). Celery tasks run sync code, so they use a
separate sync engine defined in app/db/session_sync.py.
"""

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=(settings.ENVIRONMENT == "development"),
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class all ORM models inherit from."""
    pass


async def get_db():
    """FastAPI dependency -- yields a DB session, closes it after the request."""
    async with AsyncSessionLocal() as session:
        yield session
