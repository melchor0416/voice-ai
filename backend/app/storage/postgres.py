import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine: AsyncEngine | None = None
SessionLocal: async_sessionmaker[AsyncSession] | None = None


def _asyncpg_connect_args(database_url: str) -> dict:
    """Railway TCP proxy Postgres expects TLS; asyncpg ignores sslmode in the URL."""
    if any(marker in database_url for marker in ("rlwy.net", "railway.app")):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return {"ssl": ctx}
    return {}


async def init_db() -> None:
    global engine, SessionLocal
    engine = create_async_engine(
        settings.database_url,
        echo=settings.db_echo,
        connect_args=_asyncpg_connect_args(settings.database_url),
        pool_pre_ping=True,  # validate connections before use (survives 24/7 idle drops)
        pool_recycle=1800,  # recycle connections every 30 min
        pool_size=10,
        max_overflow=20,
    )
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def close_db() -> None:
    global engine
    if engine:
        await engine.dispose()
        engine = None


@asynccontextmanager
async def db_session() -> AsyncIterator[AsyncSession]:
    """Open a DB session — safe for WebSockets (no stale import of SessionLocal)."""
    if SessionLocal is None:
        raise RuntimeError("Database not initialized")
    async with SessionLocal() as session:
        yield session


async def get_session() -> AsyncSession:
    async with db_session() as session:
        yield session
