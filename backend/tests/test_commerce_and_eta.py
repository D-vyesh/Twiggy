"""M2 Commerce API tests: filters, ETA calculation, cart CRUD, lifecycle simulator, cancellation."""

from __future__ import annotations

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.models import Order, User
from app.db.session import get_session_factory
from app.services.auth_service import ensure_utc
from app.services.order_service import cancel_order, compute_simulated_status, track_order


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_intent_1_search_filters_and_eta(client: AsyncClient) -> None:
    """Verify Intent #1: spicy veg under ₹300 arriving in <=30 min, no peanuts, Bengaluru."""
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 300},
        )
    ).json()["token"]

    resp = await client.get(
        "/api/restaurants",
        headers=_headers(token),
        params={
            "city": "Bengaluru",
            "veg_only": True,
            "max_price": 300,
            "min_spice_level": 3,
            "max_eta_minutes": 30,
        },
    )
    assert resp.status_code == 200
    restaurants = resp.json()
    assert len(restaurants) > 0

    for rest in restaurants:
        assert rest["city"] == "Bengaluru"
        assert rest["is_open"] is True
        assert rest["estimated_eta_minutes"] <= 30
        assert len(rest["matching_dishes"]) > 0
        for dish in rest["matching_dishes"]:
            assert dish["veg_type"] == "veg"
            assert "peanut" not in dish["allergens"]
            assert dish["price"] <= 300
            assert dish["spice_level"] >= 3
            assert dish["eta_minutes"] <= 30
            assert dish["eta_minutes"] == dish["prep_minutes"] + rest["travel_minutes"]


@pytest.mark.asyncio
async def test_exact_dataset_ids_menu_and_cart_crud(client: AsyncClient) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    menu_resp = await client.get("/api/restaurants/R001/menu", headers=_headers(token))
    assert menu_resp.status_code == 200
    menu = menu_resp.json()
    assert menu["restaurant"]["id"] == "R001"
    assert len(menu["dishes"]) == 25
    assert any(d["id"] == "D0001" for d in menu["dishes"])

    # Add D0001 qty 1, then increment by 2 -> total qty 3
    r1 = await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 1},
    )
    assert r1.status_code == 200
    assert r1.json()["item_count"] == 1

    r2 = await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 2},
    )
    assert r2.status_code == 200
    assert r2.json()["item_count"] == 3

    # Update quantity to 2
    r3 = await client.patch(
        "/api/cart/items/D0001",
        headers=_headers(token),
        json={"quantity": 2},
    )
    assert r3.status_code == 200
    assert r3.json()["item_count"] == 2

    # Different restaurant item blocked unless replace_cart=true
    diff_resp = await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0026", "quantity": 1},
    )
    assert diff_resp.status_code == 400
    assert diff_resp.json()["code"] == "CART_RESTAURANT_MISMATCH"

    replace_resp = await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0026", "quantity": 1, "replace_cart": True},
    )
    assert replace_resp.status_code == 200
    assert replace_resp.json()["restaurant_id"] == "R002"
    assert replace_resp.json()["item_count"] == 1

    # Quantity 0 removes item cleanly
    remove_resp = await client.patch(
        "/api/cart/items/D0026",
        headers=_headers(token),
        json={"quantity": 0},
    )
    assert remove_resp.status_code == 200
    assert remove_resp.json()["item_count"] == 0


@pytest.mark.asyncio
async def test_deterministic_order_lifecycle_and_cancellation_rules(
    client: AsyncClient, seeded_db: str
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 1},
    )
    preview = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    placed = (
        await client.post(
            "/api/orders",
            headers=_headers(token),
            json={"confirmation_id": preview["confirmation_id"]},
        )
    ).json()
    order_id = placed["id"]
    assert placed["status"] == "PLACED"

    # Cart is emptied upon placement
    cart_after = (await client.get("/api/cart", headers=_headers(token))).json()
    assert cart_after["item_count"] == 0

    # Verify deterministic stage transitions without sleeping
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        order = await session.get(Order, order_id)
        assert order is not None
        user = await session.scalar(select(User).where(User.id == order.user_id))
        assert user is not None

        t0 = ensure_utc(order.placed_at)
        assert compute_simulated_status(order, t0 + timedelta(seconds=5)) == "PLACED"
        assert compute_simulated_status(order, t0 + timedelta(seconds=20)) == "ACCEPTED"
        assert compute_simulated_status(order, t0 + timedelta(seconds=50)) == "PREPARING"
        assert compute_simulated_status(order, t0 + timedelta(seconds=90)) == "OUT_FOR_DELIVERY"
        assert compute_simulated_status(order, t0 + timedelta(seconds=150)) == "DELIVERED"

        # Cancellation blocked once OUT_FOR_DELIVERY
        with pytest.raises(Exception) as exc_info:
            await cancel_order(session, user, order_id, now=t0 + timedelta(seconds=95))
        assert getattr(exc_info.value, "code", None) == "ORDER_NOT_CANCELLABLE"

        # Tracking at t0 + 150s advances persisted status to DELIVERED
        tracked = await track_order(session, user, order_id, now=t0 + timedelta(seconds=150))
        assert tracked.status == "DELIVERED"
        assert tracked.progress_percent == 100

    # New order cancelled immediately while PLACED succeeds
    await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 1},
    )
    preview2 = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    order2 = (
        await client.post(
            "/api/orders",
            headers=_headers(token),
            json={"confirmation_id": preview2["confirmation_id"]},
        )
    ).json()
    cancel_resp = await client.post(
        f"/api/orders/{order2['id']}/cancel",
        headers=_headers(token),
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"
