from collections.abc import AsyncGenerator

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()

# The application uses SQLAlchemy's async engine and the asyncpg dependency.
# Normalize generic PostgreSQL URLs (and sync-driver URLs) to asyncpg so
# SQLAlchemy does not try to import the synchronous psycopg driver.
database_url = make_url(settings.database_url)
if database_url.drivername in {
    "postgres",
    "postgresql",
    "postgresql+psycopg",
    "postgresql+psycopg2",
}:
    database_url = database_url.set(drivername="postgresql+asyncpg")

engine = create_async_engine(
    database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
