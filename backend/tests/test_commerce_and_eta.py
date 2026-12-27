"""M2 Commerce API tests: filters, ETA calculation, cart CRUD, lifecycle simulator, cancellation."""

from __future__ import annotations

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.models import Dish, Order, Restaurant, User, utcnow
from app.db.session import get_session_factory
from app.services.auth_service import ensure_utc
from app.services.eta_service import (
    MIN_TRAVEL_MINUTES,
    compute_delivery_eta,
    compute_distance_and_travel,
    compute_eta_from_travel,
    compute_travel_minutes,
    haversine_km,
)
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


@pytest.mark.asyncio
async def test_search_filters_cuisine_rating_price_band_spice_and_query(
    client: AsyncClient,
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    # Cuisine filter (case-insensitive exact & partial match, plus unknown cuisine)
    south = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"cuisine": "south indian"},
        )
    ).json()
    assert len(south) > 0
    assert all(r["cuisine"] == "South Indian" for r in south)

    indian = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"cuisine": "indian"},
        )
    ).json()
    assert len(indian) >= len(south)
    assert all("indian" in r["cuisine"].lower() for r in indian)

    none_cuisine = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"cuisine": "Martian"},
        )
    ).json()
    assert none_cuisine == []

    # Rating filter
    all_open = (await client.get("/api/restaurants", headers=_headers(token))).json()
    high_rated = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"min_rating": 4.5},
        )
    ).json()
    assert 0 < len(high_rated) < len(all_open)
    assert all(r["rating"] >= 4.5 for r in high_rated)

    # Price band exact & upper-bound filters, plus impossible max_price
    band_1 = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"price_band": 1},
        )
    ).json()
    assert len(band_1) > 0
    assert all(r["price_band"] == 1 for r in band_1)

    max_band_2 = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"max_price_band": 2},
        )
    ).json()
    assert len(max_band_2) >= len(band_1)
    assert all(r["price_band"] <= 2 for r in max_band_2)

    too_cheap = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"max_price": 50},
        )
    ).json()
    assert too_cheap == []

    # Spice level range filter
    mild = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"min_spice_level": 1, "max_spice_level": 2},
        )
    ).json()
    assert len(mild) > 0
    for rest in mild:
        assert len(rest["matching_dishes"]) > 0
        assert all(1 <= d["spice_level"] <= 2 for d in rest["matching_dishes"])

    # Query filter: by restaurant ID, restaurant name, and dish name
    by_id = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"query": "R001"},
        )
    ).json()
    assert [r["id"] for r in by_id] == ["R001"]

    by_name = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"query": "Chaat Hub 1"},
        )
    ).json()
    assert [r["id"] for r in by_name] == ["R001"]

    by_dish = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"query": "Mysore Masala Dosa"},
        )
    ).json()
    assert len(by_dish) > 0
    assert any(
        "mysore masala dosa" in d["name"].lower()
        for r in by_dish
        for d in r["matching_dishes"]
    )


@pytest.mark.asyncio
async def test_isolated_veg_and_jain_filters_for_nonveg_user(client: AsyncClient) -> None:
    """Ensure veg_only and jain_only filter properly even when user profile diet is nonveg."""
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    veg_rests = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"veg_only": True},
        )
    ).json()
    assert len(veg_rests) > 0
    for rest in veg_rests:
        assert len(rest["matching_dishes"]) > 0
        assert all(d["veg_type"] == "veg" for d in rest["matching_dishes"])

    jain_rests = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"jain_only": True},
        )
    ).json()
    assert len(jain_rests) > 0
    for rest in jain_rests:
        assert len(rest["matching_dishes"]) > 0
        assert all(d["veg_type"] == "veg" and d["jain_friendly"] for d in rest["matching_dishes"])

    # Menu-level veg_only & jain_only filters on R001
    full_menu = (await client.get("/api/restaurants/R001/menu", headers=_headers(token))).json()
    veg_menu = (
        await client.get(
            "/api/restaurants/R001/menu",
            headers=_headers(token),
            params={"veg_only": True},
        )
    ).json()
    jain_menu = (
        await client.get(
            "/api/restaurants/R001/menu",
            headers=_headers(token),
            params={"jain_only": True},
        )
    ).json()

    assert len(full_menu["dishes"]) == 25
    assert 0 < len(veg_menu["dishes"]) < len(full_menu["dishes"])
    assert all(d["veg_type"] == "veg" for d in veg_menu["dishes"])
    assert all(d["veg_type"] == "veg" and d["jain_friendly"] for d in jain_menu["dishes"])
    assert len(jain_menu["dishes"]) <= len(veg_menu["dishes"])


@pytest.mark.asyncio
async def test_include_closed_toggle_and_closed_restaurant_menu(client: AsyncClient) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    open_only = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"city": "Bengaluru", "limit": 50},
        )
    ).json()
    open_ids = {r["id"] for r in open_only}
    assert "R013" not in open_ids
    assert "R091" not in open_ids
    assert all(r["is_open"] is True for r in open_only)

    with_closed = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"city": "Bengaluru", "include_closed": True, "limit": 50},
        )
    ).json()
    closed_ids = {r["id"] for r in with_closed if not r["is_open"]}
    assert {"R013", "R091"}.issubset(closed_ids)

    # Closed restaurant menu is readable and clearly flagged is_open=False
    closed_menu = await client.get("/api/restaurants/R013/menu", headers=_headers(token))
    assert closed_menu.status_code == 200
    assert closed_menu.json()["restaurant"]["is_open"] is False
    assert len(closed_menu.json()["dishes"]) == 25

    # Unknown restaurant returns 404
    missing = await client.get("/api/restaurants/R999/menu", headers=_headers(token))
    assert missing.status_code == 404
    assert missing.json()["code"] == "RESTAURANT_NOT_FOUND"


def test_eta_service_unit_calculations() -> None:
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == pytest.approx(0.0)
    # Bengaluru to Mumbai is roughly 840-850 km
    blr_bom = haversine_km(12.9716, 77.5946, 19.0760, 72.8777)
    assert 830.0 < blr_bom < 860.0

    # Minimum travel floor applies for very short distances
    assert compute_travel_minutes(0.0) == MIN_TRAVEL_MINUTES
    assert compute_travel_minutes(0.5) == MIN_TRAVEL_MINUTES
    assert compute_travel_minutes(10.0) == 25

    dist_km, travel_min = compute_distance_and_travel(12.9716, 77.5946, 12.9716, 77.5946)
    assert dist_km == 0.0
    assert travel_min == MIN_TRAVEL_MINUTES
    assert compute_eta_from_travel(15, travel_min) == 15 + MIN_TRAVEL_MINUTES
    assert compute_delivery_eta(15, 10.0) == 40


@pytest.mark.asyncio
async def test_distance_sensitivity_and_cross_city_centroid_eta(client: AsyncClient) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    r001_menu = (await client.get("/api/restaurants/R001/menu", headers=_headers(token))).json()
    r001_lat = r001_menu["restaurant"]["lat"]
    r001_lng = r001_menu["restaurant"]["lng"]

    # Place user right at R001 -> 0.0 km and minimum travel time (4 min)
    await client.patch(
        "/api/profile",
        headers=_headers(token),
        json={"lat": r001_lat, "lng": r001_lng},
    )
    near = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"query": "R001"},
        )
    ).json()[0]
    assert near["distance_km"] == 0.0
    assert near["travel_minutes"] == MIN_TRAVEL_MINUTES

    # Move user ~11 km north -> distance, travel_minutes, and ETA strictly increase
    await client.patch(
        "/api/profile",
        headers=_headers(token),
        json={"lat": r001_lat + 0.1, "lng": r001_lng},
    )
    far = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"query": "R001"},
        )
    ).json()[0]
    assert far["distance_km"] > 10.0
    assert far["travel_minutes"] > near["travel_minutes"]
    assert far["estimated_eta_minutes"] > near["estimated_eta_minutes"]

    # Cross-city search uses Mumbai centroid instead of Bengaluru coords (~845 km)
    mumbai_rests = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"city": "Mumbai", "max_eta_minutes": 45},
        )
    ).json()
    assert len(mumbai_rests) > 0
    assert all(r["city"] == "Mumbai" for r in mumbai_rests)
    assert all(r["distance_km"] < 20.0 for r in mumbai_rests)
    assert all(r["estimated_eta_minutes"] <= 45 for r in mumbai_rests)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("restaurant_id", "city"),
    [
        ("R036", "Chennai"),
        ("R049", "Bengaluru"),
        ("R076", "Hyderabad"),
    ],
)
async def test_catalog_menu_cart_preview_order_eta_parity(
    client: AsyncClient, restaurant_id: str, city: str
) -> None:
    """Verify exact ETA parity across search, menu, cart, preview, and order (no rounding drift)."""
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": city, "budget": 2000},
        )
    ).json()["token"]

    search_rest = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"city": city, "query": restaurant_id},
        )
    ).json()[0]
    menu = (
        await client.get(f"/api/restaurants/{restaurant_id}/menu", headers=_headers(token))
    ).json()
    assert search_rest["travel_minutes"] == menu["restaurant"]["travel_minutes"]

    # Pick two dishes with distinct prep_minutes to test both single-dish parity and max-prep cart
    dishes_sorted = sorted(menu["dishes"], key=lambda d: d["prep_minutes"])
    fast_dish = dishes_sorted[0]
    slow_dish = dishes_sorted[-1]
    assert fast_dish["prep_minutes"] < slow_dish["prep_minutes"]
    assert fast_dish["eta_minutes"] == fast_dish["prep_minutes"] + menu["restaurant"]["travel_minutes"]

    # Single dish in cart -> cart ETA must match menu dish ETA exactly
    cart1 = (
        await client.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": fast_dish["id"], "quantity": 1},
        )
    ).json()
    assert cart1["estimated_eta_minutes"] == fast_dish["eta_minutes"]

    # Add slower dish -> cart, preview, and order ETA must equal slow_dish.eta_minutes (max prep)
    cart2 = (
        await client.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": slow_dish["id"], "quantity": 1},
        )
    ).json()
    assert cart2["estimated_eta_minutes"] == slow_dish["eta_minutes"]

    preview = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    assert preview["eta_minutes"] == slow_dish["eta_minutes"]

    order = (
        await client.post(
            "/api/orders",
            headers=_headers(token),
            json={"confirmation_id": preview["confirmation_id"]},
        )
    ).json()
    assert order["eta_minutes"] == slow_dish["eta_minutes"]


@pytest.mark.asyncio
async def test_cart_delete_item_endpoint_and_cumulative_quantity_cap(client: AsyncClient) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000},
        )
    ).json()["token"]

    await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 30},
    )
    await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0002", "quantity": 1},
    )

    # Cumulative add exceeding 50 is rejected without mutating existing cart quantity
    cap_resp = await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 25},
    )
    assert cap_resp.status_code == 400
    assert cap_resp.json()["code"] == "INVALID_QUANTITY"

    # DELETE /api/cart/items/{dish_id} removes only that dish
    del_resp = await client.delete("/api/cart/items/D0001", headers=_headers(token))
    assert del_resp.status_code == 200
    assert [i["dish_id"] for i in del_resp.json()["items"]] == ["D0002"]

    # Deleting a dish not in cart returns 404
    missing_del = await client.delete("/api/cart/items/D0001", headers=_headers(token))
    assert missing_del.status_code == 404
    assert missing_del.json()["code"] == "CART_ITEM_NOT_FOUND"


@pytest.mark.asyncio
async def test_closed_restaurant_blocked_across_all_mutation_stages(
    client: AsyncClient, seeded_db: str
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    factory = get_session_factory(seeded_db)

    # 1. Already closed restaurant (R013) blocked at add_to_cart
    async with factory() as session:
        closed_dish = await session.scalar(select(Dish).where(Dish.restaurant_id == "R013"))
        assert closed_dish is not None
    r_add = await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": closed_dish.id, "quantity": 1},
    )
    assert r_add.status_code == 400
    assert r_add.json()["code"] == "RESTAURANT_CLOSED"

    # 2. Add dish from open R001, then close R001 -> update_cart_item & preview_order must block
    assert (
        await client.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": "D0001", "quantity": 1},
        )
    ).status_code == 200

    async with factory() as session:
        r001 = await session.get(Restaurant, "R001")
        assert r001 is not None
        r001.is_open = False
        await session.commit()

    r_patch = await client.patch(
        "/api/cart/items/D0001",
        headers=_headers(token),
        json={"quantity": 2},
    )
    assert r_patch.status_code == 400
    assert r_patch.json()["code"] == "RESTAURANT_CLOSED"

    r_preview = await client.post("/api/orders/preview", headers=_headers(token))
    assert r_preview.status_code == 400
    assert r_preview.json()["code"] == "RESTAURANT_CLOSED"

    # 3. Re-open R001, mint confirmation_id, then close R001 before place_order -> must block!
    async with factory() as session:
        r001 = await session.get(Restaurant, "R001")
        assert r001 is not None
        r001.is_open = True
        await session.commit()

    preview = (await client.post("/api/orders/preview", headers=_headers(token))).json()

    async with factory() as session:
        r001 = await session.get(Restaurant, "R001")
        assert r001 is not None
        r001.is_open = False
        await session.commit()

    r_place = await client.post(
        "/api/orders",
        headers=_headers(token),
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert r_place.status_code == 400
    assert r_place.json()["code"] == "RESTAURANT_CLOSED"
    assert (await client.get("/api/orders", headers=_headers(token))).json() == []


@pytest.mark.asyncio
async def test_http_order_lifecycle_all_stages_and_cancellations(
    client: AsyncClient, seeded_db: str
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 2000},
        )
    ).json()["token"]
    factory = get_session_factory(seeded_db)

    async def _place_fresh_order() -> str:
        await client.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": "D0001", "quantity": 1},
        )
        prev = (await client.post("/api/orders/preview", headers=_headers(token))).json()
        placed = (
            await client.post(
                "/api/orders",
                headers=_headers(token),
                json={"confirmation_id": prev["confirmation_id"]},
            )
        ).json()
        return placed["id"]

    # 1. Verify all 5 simulated lifecycle stages via HTTP GET /api/orders/{id} and /api/orders
    order_id = await _place_fresh_order()
    stage_schedule = [
        (5, "PLACED", 15),
        (20, "ACCEPTED", 35),
        (50, "PREPARING", 60),
        (90, "OUT_FOR_DELIVERY", 85),
        (150, "DELIVERED", 100),
    ]
    for elapsed_sec, expected_status, expected_progress in stage_schedule:
        async with factory() as session:
            row = await session.get(Order, order_id)
            assert row is not None
            row.placed_at = utcnow() - timedelta(seconds=elapsed_sec)
            await session.commit()

        tracked = (await client.get(f"/api/orders/{order_id}", headers=_headers(token))).json()
        assert tracked["status"] == expected_status
        assert tracked["progress_percent"] == expected_progress

    listed = (await client.get("/api/orders", headers=_headers(token))).json()
    assert listed[0]["id"] == order_id
    assert listed[0]["status"] == "DELIVERED"

    # Cancellation blocked in DELIVERED
    deliv_cancel = await client.post(f"/api/orders/{order_id}/cancel", headers=_headers(token))
    assert deliv_cancel.status_code == 400
    assert deliv_cancel.json()["code"] == "ORDER_NOT_CANCELLABLE"

    # 2. Cancellation succeeds in ACCEPTED and PREPARING; double-cancel rejected
    for elapsed_sec in (20, 50):
        oid = await _place_fresh_order()
        async with factory() as session:
            row = await session.get(Order, oid)
            assert row is not None
            row.placed_at = utcnow() - timedelta(seconds=elapsed_sec)
            await session.commit()

        c1 = await client.post(f"/api/orders/{oid}/cancel", headers=_headers(token))
        assert c1.status_code == 200
        assert c1.json()["status"] == "CANCELLED"
        assert c1.json()["progress_percent"] == 0

        c2 = await client.post(f"/api/orders/{oid}/cancel", headers=_headers(token))
        assert c2.status_code == 400
        assert c2.json()["code"] == "ORDER_ALREADY_CANCELLED"

    # 3. Late cancel attempt in OUT_FOR_DELIVERY fails AND syncs persisted status in DB
    oid_ofd = await _place_fresh_order()
    async with factory() as session:
        row = await session.get(Order, oid_ofd)
        assert row is not None
        row.placed_at = utcnow() - timedelta(seconds=95)
        await session.commit()

    c_ofd = await client.post(f"/api/orders/{oid_ofd}/cancel", headers=_headers(token))
    assert c_ofd.status_code == 400
    assert c_ofd.json()["code"] == "ORDER_NOT_CANCELLABLE"
    async with factory() as session:
        synced = await session.get(Order, oid_ofd)
        assert synced is not None and synced.status == "OUT_FOR_DELIVERY"


@pytest.mark.asyncio
async def test_cross_city_menu_and_cart_eta_uses_target_city_centroid(
    client: AsyncClient,
) -> None:
    """Switching city in Explore/MCP should keep realistic local ETA across search, menu, and cart."""
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    mumbai_rests = (
        await client.get(
            "/api/restaurants",
            headers=_headers(token),
            params={"city": "Mumbai", "limit": 5},
        )
    ).json()
    assert len(mumbai_rests) > 0
    rest = mumbai_rests[0]

    menu = (
        await client.get(f"/api/restaurants/{rest['id']}/menu", headers=_headers(token))
    ).json()
    assert menu["restaurant"]["distance_km"] == rest["distance_km"]
    assert menu["restaurant"]["travel_minutes"] == rest["travel_minutes"]
    assert menu["restaurant"]["distance_km"] < 25.0
    assert menu["restaurant"]["estimated_eta_minutes"] < 90

    dish = menu["dishes"][0]
    cart = (
        await client.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": dish["id"], "quantity": 1},
        )
    ).json()
    assert cart["estimated_eta_minutes"] == dish["eta_minutes"]
    assert cart["estimated_eta_minutes"] < 90
