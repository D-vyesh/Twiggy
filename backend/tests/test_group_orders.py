"""B3 Group Orders tests: shared links, merged multi-user guardrails, confirmation gate & SSE."""

from __future__ import annotations

import asyncio
import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db.models import Restaurant
from app.db.session import get_session_factory
from app.services.guardrails import merge_group_allergens, merge_group_diets


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _parse_sse(raw: str) -> list[tuple[str, dict]]:
    frames: list[tuple[str, dict]] = []
    for block in raw.replace("\r\n", "\n").split("\n\n"):
        lines = [ln for ln in block.split("\n") if ln and not ln.startswith(":")]
        if not lines:
            continue
        evt = "message"
        data_lines: list[str] = []
        for ln in lines:
            if ln.startswith("event:"):
                evt = ln[6:].strip()
            elif ln.startswith("data:"):
                data_lines.append(ln[5:].removeprefix(" "))
        if data_lines:
            frames.append((evt, json.loads("\n".join(data_lines))))
    return frames


def test_group_guardrail_merge_helpers() -> None:
    assert merge_group_diets(["nonveg", "veg"]) == "veg"
    assert merge_group_diets(["nonveg", "eggetarian", "jain"]) == "jain"
    assert merge_group_diets(["nonveg", "eggetarian"]) == "eggetarian"
    assert merge_group_allergens([["peanuts"], ["dairy", "tree nuts"], []]) == [
        "dairy",
        "peanut",
        "tree_nut",
    ]


@pytest.mark.asyncio
async def test_group_order_shared_strict_merges_diets_blocks_conflicts_and_places_real_order(
    client: AsyncClient, seeded_db: str
) -> None:
    # Find an open restaurant with at least 1 non-veg dish and 1 Jain-friendly peanut-free veg dish
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        open_rests = list(
            (
                await session.scalars(
                    select(Restaurant)
                    .options(selectinload(Restaurant.dishes))
                    .where(Restaurant.is_open.is_(True))
                )
            ).all()
        )
        chosen_rest = None
        nonveg_dish = None
        safe_jain_dish = None
        for r in open_rests:
            nv = next((d for d in r.dishes if d.veg_type == "nonveg"), None)
            jn = next(
                (
                    d
                    for d in r.dishes
                    if d.veg_type == "veg"
                    and d.jain_friendly
                    and "peanut" not in (d.allergens or [])
                ),
                None,
            )
            if nv and jn:
                chosen_rest = r
                nonveg_dish = nv
                safe_jain_dish = jn
                break
        assert chosen_rest is not None and nonveg_dish is not None and safe_jain_dish is not None

    host_tok = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": chosen_rest.city, "budget": 1000},
        )
    ).json()["token"]
    friend_tok = (
        await client.post(
            "/api/eval/token",
            json={"diet": "jain", "allergens": ["peanut"], "city": chosen_rest.city, "budget": 600},
        )
    ).json()["token"]

    # 1. Host creates a shared_strict group order
    created = await client.post(
        "/api/group-orders",
        headers=_headers(host_tok),
        json={
            "restaurant_id": chosen_rest.id,
            "title": "Friday Team Lunch",
            "safety_mode": "shared_strict",
        },
    )
    assert created.status_code == 201
    group = created.json()
    code = group["share_code"]
    assert group["merged_diet"] == "nonveg"
    assert group["is_host"] is True

    # Non-member cannot add items before joining
    before_join = await client.post(
        f"/api/group-orders/{code}/items",
        headers=_headers(friend_tok),
        json={"dish_id": safe_jain_dish.id, "quantity": 1},
    )
    assert before_join.status_code == 403
    assert before_join.json()["code"] == "GROUP_NOT_A_MEMBER"

    # 2. Host adds a non-veg dish while alone (valid for nonveg host)
    add_nv = await client.post(
        f"/api/group-orders/{code}/items",
        headers=_headers(host_tok),
        json={"dish_id": nonveg_dish.id, "quantity": 1},
    )
    assert add_nv.status_code == 200
    nv_item_id = add_nv.json()["items"][0]["id"]

    # 3. Jain + Peanut-allergic friend joins via share code -> merged policy tightens to jain + peanut!
    joined = await client.post(f"/api/group-orders/{code}/join", headers=_headers(friend_tok))
    assert joined.status_code == 200
    jbody = joined.json()
    assert jbody["merged_diet"] == "jain"
    assert "peanut" in jbody["merged_allergens"]
    assert jbody["has_conflicts"] is True
    assert jbody["conflict_count"] == 1

    # Preview MUST fail with GROUP_SAFETY_CONFLICT while the non-veg dish remains in the shared cart
    blocked_prev = await client.post(
        f"/api/group-orders/{code}/preview", headers=_headers(host_tok)
    )
    assert blocked_prev.status_code == 400
    assert blocked_prev.json()["code"] == "GROUP_SAFETY_CONFLICT"

    # Adding another non-veg dish is now hard-blocked at add time too
    blocked_add = await client.post(
        f"/api/group-orders/{code}/items",
        headers=_headers(host_tok),
        json={"dish_id": nonveg_dish.id, "quantity": 1},
    )
    assert blocked_add.status_code == 400
    assert blocked_add.json()["code"] == "DIET_VIOLATION"

    # Friend cannot remove host's item (403 GROUP_FORBIDDEN)
    forbid_rm = await client.patch(
        f"/api/group-orders/{code}/items/{nv_item_id}",
        headers=_headers(friend_tok),
        json={"quantity": 0},
    )
    assert forbid_rm.status_code == 403
    assert forbid_rm.json()["code"] == "GROUP_FORBIDDEN"

    # 4. Host removes conflicting dish; both host and friend add the safe Jain dish
    rm_ok = await client.patch(
        f"/api/group-orders/{code}/items/{nv_item_id}",
        headers=_headers(host_tok),
        json={"quantity": 0},
    )
    assert rm_ok.status_code == 200
    assert rm_ok.json()["has_conflicts"] is False

    await client.post(
        f"/api/group-orders/{code}/items",
        headers=_headers(host_tok),
        json={"dish_id": safe_jain_dish.id, "quantity": 2},
    )
    f_add = await client.post(
        f"/api/group-orders/{code}/items",
        headers=_headers(friend_tok),
        json={"dish_id": safe_jain_dish.id, "quantity": 1},
    )
    assert f_add.status_code == 200
    assert f_add.json()["item_count"] == 3

    # Non-host cannot preview or place the group order
    friend_prev = await client.post(
        f"/api/group-orders/{code}/preview", headers=_headers(friend_tok)
    )
    assert friend_prev.status_code == 403
    assert friend_prev.json()["code"] == "GROUP_HOST_ONLY"

    # 5. Host previews & places the group order (handles >2000 threshold automatically if triggered)
    prev_resp = await client.post(f"/api/group-orders/{code}/preview", headers=_headers(host_tok))
    assert prev_resp.status_code == 200
    preview = prev_resp.json()
    conf_id = preview["confirmation_id"]

    # Fake confirmation ID rejected
    bad_place = await client.post(
        f"/api/group-orders/{code}/place",
        headers=_headers(host_tok),
        json={"confirmation_id": "fake-conf-id", "confirm_high_value": True},
    )
    assert bad_place.status_code == 400
    assert bad_place.json()["code"] == "INVALID_CONFIRMATION_ID"

    # Valid confirmation ID places real Order aggregating 2 + 1 = 3 qty of safe_jain_dish!
    placed_resp = await client.post(
        f"/api/group-orders/{code}/place",
        headers=_headers(host_tok),
        json={
            "confirmation_id": conf_id,
            "confirm_high_value": preview["requires_high_value_confirm"],
        },
    )
    assert placed_resp.status_code == 201
    placed_body = placed_resp.json()
    assert placed_body["group_order"]["status"] == "PLACED"
    assert placed_body["order"]["status"] == "PLACED"
    assert placed_body["order"]["items"][0]["dish_id"] == safe_jain_dish.id
    assert placed_body["order"]["items"][0]["quantity"] == 3

    # Real order is now trackable via standard /api/orders/{id}
    track_resp = await client.get(
        f"/api/orders/{placed_body['order']['id']}", headers=_headers(host_tok)
    )
    assert track_resp.status_code == 200
    assert track_resp.json()["id"] == placed_body["order"]["id"]


@pytest.mark.asyncio
async def test_group_order_individual_mode_and_live_sse_updates(
    client: AsyncClient, seeded_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "order_sse_poll_interval_sec", 0.05)

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        open_rests = list(
            (
                await session.scalars(
                    select(Restaurant)
                    .options(selectinload(Restaurant.dishes))
                    .where(Restaurant.is_open.is_(True))
                )
            ).all()
        )
        chosen_rest = next(
            r
            for r in open_rests
            if any(d.veg_type == "nonveg" for d in r.dishes)
            and any(d.veg_type == "veg" for d in r.dishes)
        )
        nv_dish = next(d for d in chosen_rest.dishes if d.veg_type == "nonveg")
        veg_dish = next(d for d in chosen_rest.dishes if d.veg_type == "veg")

    host_tok = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": chosen_rest.city, "budget": 1000},
        )
    ).json()["token"]
    veg_tok = (
        await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": chosen_rest.city, "budget": 600},
        )
    ).json()["token"]

    # Individual mode lets host add non-veg while veg friend can only add veg
    created = (
        await client.post(
            "/api/group-orders",
            headers=_headers(host_tok),
            json={
                "restaurant_id": chosen_rest.id,
                "title": "Mixed Diet Dinner",
                "safety_mode": "individual",
            },
        )
    ).json()
    code = created["share_code"]

    await client.post(f"/api/group-orders/{code}/join", headers=_headers(veg_tok))
    r1 = await client.post(
        f"/api/group-orders/{code}/items",
        headers=_headers(host_tok),
        json={"dish_id": nv_dish.id, "quantity": 1},
    )
    assert r1.status_code == 200

    # Veg friend is still blocked from adding a non-veg dish for themselves
    r_bad = await client.post(
        f"/api/group-orders/{code}/items",
        headers=_headers(veg_tok),
        json={"dish_id": nv_dish.id, "quantity": 1},
    )
    assert r_bad.status_code == 400
    assert r_bad.json()["code"] == "DIET_VIOLATION"

    # Live SSE stream receives friend's item add and then host cancel terminal frame
    async def _mutate_then_cancel() -> None:
        await asyncio.sleep(0.08)
        ok = await client.post(
            f"/api/group-orders/{code}/items",
            headers=_headers(veg_tok),
            json={"dish_id": veg_dish.id, "quantity": 1},
        )
        assert ok.status_code == 200
        await asyncio.sleep(0.08)
        can = await client.post(f"/api/group-orders/{code}/cancel", headers=_headers(host_tok))
        assert can.status_code == 200

    mut_task = asyncio.create_task(_mutate_then_cancel())
    sse_resp = await client.get(f"/api/group-orders/{code}/stream", headers=_headers(host_tok))
    await mut_task

    assert sse_resp.status_code == 200
    frames = _parse_sse(sse_resp.text)
    assert frames[0][0] == "group_updated"
    assert any(f[1]["item_count"] == 2 for f in frames if f[0] == "group_updated")
    assert frames[-1][0] == "group_terminal"
    assert frames[-1][1]["status"] == "CANCELLED"
