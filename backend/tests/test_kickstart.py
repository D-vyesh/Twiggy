"""Phase 1 kickstart smoke tests: schema, idempotent seeding, dataset invariants, and /health."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.config import get_settings
from app.db.models import Dish, Restaurant, User
from app.db.seed import seed_database
from app.db.session import get_session_factory
from app.main import create_app
from app.mcp_server import REQUIRED_MCP_TOOLS


@pytest.mark.asyncio
async def test_seed_counts_and_exact_dataset_ids(seeded_db: str) -> None:
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        rest_count = await session.scalar(select(func.count()).select_from(Restaurant))
        dish_count = await session.scalar(select(func.count()).select_from(Dish))
        closed_count = await session.scalar(
            select(func.count()).select_from(Restaurant).where(Restaurant.is_open.is_(False))
        )
        user_count = await session.scalar(select(func.count()).select_from(User))

        r001 = await session.get(Restaurant, "R001")
        r013 = await session.get(Restaurant, "R013")
        d0001 = await session.get(Dish, "D0001")

    assert rest_count == 120
    assert dish_count == 3000
    assert closed_count == 9
    assert user_count == 2
    assert r001 is not None and r001.is_open is True
    assert r013 is not None and r013.is_open is False
    assert d0001 is not None and d0001.restaurant_id == "R001"


@pytest.mark.asyncio
async def test_seed_is_idempotent(seeded_db: str) -> None:
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        counts = await seed_database(session)

    assert counts == {"restaurants": 120, "dishes": 3000, "users": 2}


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["restaurants_count"] == 120
    assert body["open_restaurants_count"] == 111
    assert body["closed_restaurants_count"] == 9
    assert body["dishes_count"] == 3000
    assert body["mcp_endpoint"] == "/mcp"
    assert body["mcp_tools_count"] == 8


def test_required_mcp_tool_names_contract() -> None:
    assert REQUIRED_MCP_TOOLS == (
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    )


@pytest.mark.asyncio
async def test_single_origin_spa_serving_and_api_404_isolation(
    seeded_db: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_dist = tmp_path / "dist"
    assets_dir = fake_dist / "assets"
    assets_dir.mkdir(parents=True)
    (fake_dist / "index.html").write_text("<html><body>Twiggy SPA</body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('twiggy');", encoding="utf-8")

    monkeypatch.setenv("FRONTEND_DIST_DIR", str(fake_dist))
    monkeypatch.setenv("SERVE_FRONTEND", "true")
    get_settings.cache_clear()
    try:
        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
            root_resp = await ac.get("/")
            assert root_resp.status_code == 200
            assert "Twiggy SPA" in root_resp.text

            spa_route_resp = await ac.get("/orders/123")
            assert spa_route_resp.status_code == 200
            assert "Twiggy SPA" in spa_route_resp.text

            asset_resp = await ac.get("/assets/app.js")
            assert asset_resp.status_code == 200
            assert "twiggy" in asset_resp.text

            api_404 = await ac.get("/api/does-not-exist")
            assert api_404.status_code == 404
            assert api_404.json() == {"detail": "Not Found"}

            mcp_unauth = await ac.get("/mcp")
            assert mcp_unauth.status_code == 401
            assert mcp_unauth.json()["code"] == "MISSING_TOKEN"

            mcp_404 = await ac.get("/mcp/does-not-exist")
            assert mcp_404.status_code == 404
            assert mcp_404.json() == {"detail": "Not Found"}
    finally:
        get_settings.cache_clear()
