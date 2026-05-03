"""
Async database engine and session factory.
DATABASE_URL env var switches between SQLite (local) and PostgreSQL (Render).
"""

import os
from collections.abc import AsyncGenerator
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlalchemy.orm import sessionmaker

load_dotenv()

# ── URL resolution ─────────────────────────────────────────────────────────────

_raw_url = os.getenv("DATABASE_URL", "sqlite:///./data/connection_maker.db")

# SQLite: sqlmodel uses aiosqlite for async — swap the driver
if _raw_url.startswith("sqlite:///"):
    _path = _raw_url[len("sqlite:///"):]
    # Ensure the data directory exists
    Path(_path).parent.mkdir(parents=True, exist_ok=True)
    DATABASE_URL = f"sqlite+aiosqlite:///{_path}"

# PostgreSQL: swap psycopg2 driver for asyncpg
elif _raw_url.startswith("postgresql://") or _raw_url.startswith("postgres://"):
    DATABASE_URL = _raw_url.replace("postgresql://", "postgresql+asyncpg://", 1).replace(
        "postgres://", "postgresql+asyncpg://", 1
    )

# Already has an async driver prefix
else:
    DATABASE_URL = _raw_url

# ── Engine ─────────────────────────────────────────────────────────────────────

_connect_args: dict = {}
if "sqlite" in DATABASE_URL:
    _connect_args = {"check_same_thread": False}

engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    echo=os.getenv("DB_ECHO", "false").lower() == "true",
    connect_args=_connect_args,
)

# ── Session factory ───────────────────────────────────────────────────────────

AsyncSessionLocal = sessionmaker(  # type: ignore[call-overload]
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — yields a database session per request."""
    async with AsyncSessionLocal() as session:
        yield session


# ── Table creation ─────────────────────────────────────────────────────────────

async def init_db() -> None:
    """Create all tables on startup. Safe to call multiple times (CREATE IF NOT EXISTS)."""
    # Import all models to register them with SQLModel metadata
    import api.db.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    print(f"Database initialized: {DATABASE_URL}")
