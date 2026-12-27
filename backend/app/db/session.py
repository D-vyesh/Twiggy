"""Async SQLAlchemy engine and session management (SQLite local + Neon PostgreSQL prod)."""

from __future__ import annotations

import ssl
from collections.abc import AsyncIterator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_settings
from app.db.models import Base

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _prepare_database_url(raw_url: str) -> tuple[str, dict]:
    """Normalize Neon/Postgres URLs for asyncpg and return (url, connect_args)."""
    url = raw_url.strip()
    connect_args: dict = {}

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+asyncpg" not in url:
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    if url.startswith("postgresql+asyncpg://"):
        parts = urlsplit(url)
        query_items = dict(parse_qsl(parts.query, keep_blank_values=True))
        sslmode = query_items.pop("sslmode", None)
        query_items.pop("channel_binding", None)
        if sslmode and sslmode.lower() not in {"disable", "allow"}:
            connect_args["ssl"] = ssl.create_default_context()
        clean_query = urlencode(query_items)
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, clean_query, parts.fragment))

    return url, connect_args


def get_engine(database_url: str | None = None) -> AsyncEngine:
    global _engine, _session_factory
    if _engine is None:
        raw_url = database_url or get_settings().database_url
        prepared_url, connect_args = _prepare_database_url(raw_url)
        _engine = create_async_engine(
            prepared_url,
            echo=False,
            future=True,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _engine


def get_session_factory(database_url: str | None = None) -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        get_engine(database_url)
    assert _session_factory is not None
    return _session_factory


def _ensure_additive_columns(sync_conn) -> None:
    """Idempotently add additive columns to pre-existing SQLite/PostgreSQL tables."""
    inspector = inspect(sync_conn)
    existing_tables = set(inspector.get_table_names())
    for table_name in ("restaurants", "dishes"):
        if table_name not in existing_tables:
            continue
        cols = {col["name"] for col in inspector.get_columns(table_name)}
        if "image_url" not in cols:
            sync_conn.execute(
                text(
                    f"ALTER TABLE {table_name} ADD COLUMN image_url VARCHAR(500) NOT NULL DEFAULT ''"
                )
            )


async def init_db(database_url: str | None = None) -> None:
    """Create all ORM tables if they do not already exist and ensure additive columns."""
    engine = get_engine(database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_additive_columns)


async def dispose_db() -> None:
    """Dispose the active engine (used on shutdown and test teardown)."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a scoped AsyncSession."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session
