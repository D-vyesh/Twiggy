"""Pytest fixtures providing an isolated, seeded async test database and ASGI client."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db.seed import seed_database
from app.db.session import dispose_db, get_session_factory, init_db
from app.main import create_app


@pytest_asyncio.fixture
async def seeded_db(tmp_path: Path) -> AsyncIterator[str]:
    """Create a fresh SQLite DB per test, seed dataset, and dispose cleanly."""
    db_file = tmp_path / "test_twiggy.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    await dispose_db()
    await init_db(db_url)
    factory = get_session_factory(db_url)
    async with factory() as session:
        await seed_database(session)

    yield db_url

    await dispose_db()


@pytest_asyncio.fixture
async def client(seeded_db: str) -> AsyncIterator[AsyncClient]:
    """Async HTTPX client bound directly to the FastAPI ASGI app."""
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.fixture
def data_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data"
