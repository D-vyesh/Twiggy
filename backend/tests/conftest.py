"""Pytest fixtures providing an isolated, seeded async test database and ASGI client."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.db.seed import seed_database
from app.db.session import dispose_db, get_session_factory, init_db
from app.main import create_app
from app.services.context_service import clear_weather_cache
from app.services.email_service import set_email_sender


@pytest.fixture(autouse=True)
def isolate_external_services_in_tests(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep automated tests offline & deterministic regardless of local .env credentials."""
    settings = get_settings()
    monkeypatch.setattr(settings, "weather_fetch_enabled", False)
    monkeypatch.setattr(settings, "resend_api_key", "")
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    monkeypatch.setattr(settings, "auth_allow_direct_signup", None)
    set_email_sender(None)
    clear_weather_cache()
    yield
    set_email_sender(None)
    clear_weather_cache()


@pytest.fixture(scope="session")
def seeded_template_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Seed one template SQLite DB per pytest session so every test gets an instant clean clone."""
    template_path = tmp_path_factory.mktemp("db_template") / "template_twiggy.db"
    db_url = f"sqlite+aiosqlite:///{template_path.as_posix()}"

    async def _build() -> None:
        await dispose_db()
        await init_db(db_url)
        factory = get_session_factory(db_url)
        async with factory() as session:
            await seed_database(session)
        await dispose_db()

    asyncio.run(_build())
    return template_path


@pytest_asyncio.fixture
async def seeded_db(tmp_path: Path, seeded_template_db: Path) -> AsyncIterator[str]:
    """Copy the seeded template DB into a fresh per-test file for full isolation at ~5ms cost."""
    db_file = tmp_path / "test_twiggy.db"
    shutil.copy2(seeded_template_db, db_file)
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    await dispose_db()
    get_session_factory(db_url)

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
