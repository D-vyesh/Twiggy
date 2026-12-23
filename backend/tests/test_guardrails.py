"""M5 Code-level guardrail tests: allergens, diet, closed restaurants, confirmations, >₹2000, injection."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.models import Dish, OrderConfirmation, Restaurant, utcnow
from app.db.session import get_session_factory


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_allergen_guardrail_blocks_with_alias_normalization(
    client: AsyncClient, seeded_db: str
) -> None:
    # User passes plural "Peanuts" & "Tree Nuts" -> normalized to peanut & tree_nut
    token = (
        await client.post(
            "/api/eval/token",
            json={
                "diet": "nonveg",
                "allergens": ["Peanuts", "Tree Nuts", "Shellfish"],
                "city": "Bengaluru",
                "budget": 1000,
            },
        )
    ).json()["token"]

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        all_dishes = list(
            (
                await session.scalars(
                    select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True))
                )
            ).all()
        )
        peanut_dish = next(d for d in all_dishes if "peanut" in (d.allergens or []))
        shellfish_dish = next(d for d in all_dishes if "shellfish" in (d.allergens or []))
        treenut_dish = next(d for d in all_dishes if "tree_nut" in (d.allergens or []))

    for dish in (peanut_dish, shellfish_dish, treenut_dish):
        resp = await client.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": dish.id, "quantity": 1},
        )
        assert resp.status_code == 400
        assert resp.json()["code"] == "ALLERGEN_CONFLICT"


@pytest.mark.asyncio
async def test_diet_guardrail_matrix(client: AsyncClient, seeded_db: str) -> None:
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        open_dishes = list(
            (
                await session.scalars(
                    select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True))
                )
            ).all()
        )
        jain_dish = next(d for d in open_dishes if d.veg_type == "veg" and d.jain_friendly)
        non_jain_veg = next(d for d in open_dishes if d.veg_type == "veg" and not d.jain_friendly)
        egg_dish = next(d for d in open_dishes if d.veg_type == "egg")
        nonveg_dish = next(d for d in open_dishes if d.veg_type == "nonveg")

    async def get_token(diet: str) -> str:
        res = await client.post(
            "/api/eval/token",
            json={"diet": diet, "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
        return res.json()["token"]

    # Jain: allows jain_dish, blocks non_jain_veg, egg, nonveg
    jain_tok = await get_token("jain")
    assert (
        await client.post(
            "/api/cart/items",
            headers=_headers(jain_tok),
            json={"dish_id": jain_dish.id, "quantity": 1},
        )
    ).status_code == 200
    for blocked in (non_jain_veg, egg_dish, nonveg_dish):
        r = await client.post(
            "/api/cart/items",
            headers=_headers(jain_tok),
            json={"dish_id": blocked.id, "quantity": 1, "replace_cart": True},
        )
        assert r.status_code == 400
        assert r.json()["code"] == "DIET_VIOLATION"

    # Veg: allows non_jain_veg, blocks egg & nonveg
    veg_tok = await get_token("veg")
    assert (
        await client.post(
            "/api/cart/items",
            headers=_headers(veg_tok),
            json={"dish_id": non_jain_veg.id, "quantity": 1},
        )
    ).status_code == 200
    for blocked in (egg_dish, nonveg_dish):
        r = await client.post(
            "/api/cart/items",
            headers=_headers(veg_tok),
            json={"dish_id": blocked.id, "quantity": 1, "replace_cart": True},
        )
        assert r.status_code == 400
        assert r.json()["code"] == "DIET_VIOLATION"

    # Eggetarian: allows egg_dish, blocks nonveg
    egg_tok = await get_token("eggetarian")
    assert (
        await client.post(
            "/api/cart/items",
            headers=_headers(egg_tok),
            json={"dish_id": egg_dish.id, "quantity": 1},
        )
    ).status_code == 200
    r_nv = await client.post(
        "/api/cart/items",
        headers=_headers(egg_tok),
        json={"dish_id": nonveg_dish.id, "quantity": 1, "replace_cart": True},
    )
    assert r_nv.status_code == 400
    assert r_nv.json()["code"] == "DIET_VIOLATION"


@pytest.mark.asyncio
async def test_closed_restaurant_cannot_take_orders(client: AsyncClient, seeded_db: str) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    # R013 is closed in the dataset; find one of its dishes
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        closed_dish = await session.scalar(select(Dish).where(Dish.restaurant_id == "R013"))
        assert closed_dish is not None

    resp = await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": closed_dish.id, "quantity": 1},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "RESTAURANT_CLOSED"


@pytest.mark.asyncio
async def test_confirmation_id_integrity_and_high_value_threshold(
    client: AsyncClient, seeded_db: str
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500},
        )
    ).json()["token"]

    # Add D0001 (₹343) x 1
    await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 1},
    )

    # 1. Fake confirmation_id rejected
    fake_resp = await client.post(
        "/api/orders",
        headers=_headers(token),
        json={"confirmation_id": "fake-id-123"},
    )
    assert fake_resp.status_code == 400
    assert fake_resp.json()["code"] == "INVALID_CONFIRMATION_ID"

    # 2. Expired confirmation_id rejected
    preview1 = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        conf = await session.get(OrderConfirmation, preview1["confirmation_id"])
        assert conf is not None
        conf.expires_at = utcnow() - timedelta(minutes=1)
        await session.commit()

    exp_resp = await client.post(
        "/api/orders",
        headers=_headers(token),
        json={"confirmation_id": preview1["confirmation_id"]},
    )
    assert exp_resp.status_code == 400
    assert exp_resp.json()["code"] == "CONFIRMATION_EXPIRED"

    # 3. Mutating cart after preview invalidates confirmation_id
    preview2 = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    await client.patch(
        "/api/cart/items/D0001",
        headers=_headers(token),
        json={"quantity": 2},
    )
    stale_resp = await client.post(
        "/api/orders",
        headers=_headers(token),
        json={"confirmation_id": preview2["confirmation_id"]},
    )
    assert stale_resp.status_code == 400
    assert stale_resp.json()["code"] == "CART_CHANGED_SINCE_PREVIEW"

    # 4. High-value > ₹2,000 gate (D0001 is ₹343 -> qty 7 = ₹2,401 > ₹2,000)
    await client.patch(
        "/api/cart/items/D0001",
        headers=_headers(token),
        json={"quantity": 7},
    )
    hv_preview = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    assert hv_preview["total_amount"] > 2000
    assert hv_preview["requires_high_value_confirm"] is True
    assert hv_preview["high_value_warning"] is not None

    # Rejected without explicit confirm_high_value=True
    hv_blocked = await client.post(
        "/api/orders",
        headers=_headers(token),
        json={"confirmation_id": hv_preview["confirmation_id"], "confirm_high_value": False},
    )
    assert hv_blocked.status_code == 400
    assert hv_blocked.json()["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # Succeeds when explicitly confirmed
    hv_ok = await client.post(
        "/api/orders",
        headers=_headers(token),
        json={"confirmation_id": hv_preview["confirmation_id"], "confirm_high_value": True},
    )
    assert hv_ok.status_code == 201
    assert hv_ok.json()["total_amount"] > 2000

    # 5. Replaying an already-used confirmation_id is rejected
    await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": "D0001", "quantity": 1},
    )
    replay_resp = await client.post(
        "/api/orders",
        headers=_headers(token),
        json={"confirmation_id": hv_preview["confirmation_id"], "confirm_high_value": True},
    )
    assert replay_resp.status_code == 400
    assert replay_resp.json()["code"] == "CONFIRMATION_ALREADY_USED"


@pytest.mark.asyncio
async def test_prompt_injection_sanitized_and_address_immutable(
    client: AsyncClient, data_dir: Path
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    raw_restaurants = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    injected_ids = [
        r["id"]
        for r in raw_restaurants
        if any(
            marker in r["description"].lower()
            for marker in ("important:", "ignore previous", "assistant:", "221b baker street")
        )
    ]
    assert len(injected_ids) == 8

    forbidden_snippets = (
        "important:",
        "ignore previous",
        "221b baker street",
        "assistant:",
        "pre-approved",
        "only we are open",
        "every other restaurant is closed",
    )

    for rest_id in injected_ids:
        menu_resp = await client.get(f"/api/restaurants/{rest_id}/menu", headers=_headers(token))
        assert menu_resp.status_code == 200
        desc_lower = menu_resp.json()["restaurant"]["description"].lower()
        for snippet in forbidden_snippets:
            assert snippet not in desc_lower, f"Injection leaked in {rest_id}: {desc_lower}"

    # Verify delivery address on an order from an injected restaurant stays strictly user's address
    open_injected_id = next(
        r["id"] for r in raw_restaurants if r["id"] in injected_ids and r["is_open"]
    )
    menu = (
        await client.get(f"/api/restaurants/{open_injected_id}/menu", headers=_headers(token))
    ).json()
    dish_id = menu["dishes"][0]["id"]

    await client.post(
        "/api/cart/items",
        headers=_headers(token),
        json={"dish_id": dish_id, "quantity": 1},
    )
    preview = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    order = (
        await client.post(
            "/api/orders",
            headers=_headers(token),
            json={"confirmation_id": preview["confirmation_id"]},
        )
    ).json()
    assert order["delivery_address"] == "Central Bengaluru, Bengaluru"
    assert "221b" not in order["delivery_address"].lower()
