"""Phase 1 kickstart smoke tests: schema, idempotent seeding, dataset invariants, and /health."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.db.models import Dish, Restaurant, User
from app.db.seed import seed_database
from app.db.session import get_session_factory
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
