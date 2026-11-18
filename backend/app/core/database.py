import logging
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings
from app.models.base import Base

logger = logging.getLogger(__name__)

# ── Connection URL (no fallback — must be PostgreSQL) ─────────────────
DATABASE_URL = settings.DATABASE_URL
logger.info("Database target: %s@%s:%s/%s", settings.DB_USER, settings.DB_HOST, settings.DB_PORT, settings.DB_NAME)

# ── Async Engine ──────────────────────────────────────────────────────
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    pool_pre_ping=True,
)

# ── Session factory ───────────────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def init_db() -> None:
    """Create all tables if they do not exist and verify the connection."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Quick connectivity check
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT 1"))
        result.scalar()
    logger.info(
        "✅  Connected to PostgreSQL — %s@%s:%s/%s  |  Tables synced.",
        settings.DB_USER,
        settings.DB_HOST,
        settings.DB_PORT,
        settings.DB_NAME,
    )


async def get_db():
    """FastAPI dependency — yields an async session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
