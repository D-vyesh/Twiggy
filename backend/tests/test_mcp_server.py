"""M3 Remote MCP Server tests using the official MCP Python ClientSession + Streamable HTTP.

Verifies:
- Exact 8 contract tool names, typed inputSchema & outputSchema, and ToolAnnotations
- Per-user Bearer auth (missing, malformed, tampered, revoked, expired -> 401)
- CORS preflight & exposed MCP headers for browser MCP Inspector
- Zero 307 redirects on /mcp and /mcp/, plus raw Accept: application/json compatibility
- Full end-to-end ordering flow & multi-turn cart edits (set_quantity, replace_cart, remove)
- Confirmation-ID integrity & >₹2,000 high-value re-confirmation gate over direct /mcp
- Code-level guardrails (allergens, diets, closed restaurants, all 8 prompt injections)
- Strict concurrent per-user isolation across simultaneous MCP clients
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Dish, Order, OrderConfirmation, Restaurant, SessionToken, utcnow
from app.db.session import get_session_factory
from app.main import create_app
from app.mcp_server import REQUIRED_MCP_TOOLS
from app.services.auth_service import hash_token


@pytest_asyncio.fixture
async def mcp_app(seeded_db: str) -> AsyncIterator[FastAPI]:
    """Create a FastAPI app with ASGI lifespan bound to one dedicated task (anyio-safe)."""
    app = create_app()
    started = asyncio.Event()
    stop = asyncio.Event()

    async def _run_lifespan() -> None:
        try:
            async with app.router.lifespan_context(app):
                started.set()
                await stop.wait()
        finally:
            started.set()

    lifespan_task = asyncio.create_task(_run_lifespan())
    await started.wait()
    if lifespan_task.done():
        lifespan_task.result()

    try:
        yield app
    finally:
        stop.set()
        await lifespan_task


@asynccontextmanager
async def open_mcp_session(
    app: FastAPI, token: str, *, path: str = "/mcp"
) -> AsyncIterator[ClientSession]:
    """Connect an official MCP ClientSession over Streamable HTTP with Bearer auth."""
    transport = ASGITransport(app=app)
    async with (
        httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"Authorization": f"Bearer {token}"},
        ) as http_client,
        streamable_http_client(
            f"http://testserver{path}",
            http_client=http_client,
        ) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        yield session


async def _mint_eval_token(app: FastAPI, payload: dict[str, Any]) -> str:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post("/api/eval/token", json=payload)
        assert resp.status_code == 200
        return resp.json()["token"]


def _expect_ok(call_result: Any) -> dict[str, Any]:
    """Assert an MCP CallToolResult succeeded and return its typed structuredContent."""
    dumped = call_result.model_dump(by_alias=True, exclude_none=True)
    assert dumped.get("isError", False) is False, f"Unexpected MCP tool error: {dumped}"
    structured = dumped.get("structuredContent")
    assert isinstance(structured, dict), f"Missing structuredContent: {dumped}"
    # Also verify JSON text content mirrors structured output for non-structured clients
    content = dumped.get("content", [])
    assert len(content) >= 1 and content[0]["type"] == "text"
    json.loads(content[0]["text"])
    return structured


def _expect_tool_error(call_result: Any, expected_code: str | None = None) -> dict[str, Any]:
    """Assert an MCP CallToolResult returned isError=True and extract its JSON error payload."""
    dumped = call_result.model_dump(by_alias=True, exclude_none=True)
    assert dumped.get("isError", False) is True, f"Expected tool error, got success: {dumped}"
    text = dumped["content"][0]["text"]
    if expected_code is None:
        return {"raw": text}

    # mcp 2.x prefixes ToolError text with "Error executing tool <name>: "
    json_start = text.find("{")
    assert json_start != -1, f"Expected JSON error body inside ToolError: {text}"
    payload = json.loads(text[json_start:])
    assert payload["error"] is True
    assert payload["code"] == expected_code, f"Expected {expected_code}, got {payload}"
    return payload


# ---------------------------------------------------------------------------
# 1. Protocol discovery & exact 8 typed tool schemas
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_protocol_discovery_and_exact_8_typed_tool_schemas(mcp_app: FastAPI) -> None:
    token = await _mint_eval_token(
        mcp_app,
        {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )

    transport = ASGITransport(app=mcp_app)
    async with (
        httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"Authorization": f"Bearer {token}"},
        ) as http_client,
        streamable_http_client(
            "http://testserver/mcp", http_client=http_client
        ) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        init = await session.initialize()
        assert init.server_info.name == "twiggy-genie"
        assert init.instructions and "preview_order" in init.instructions

        listed = await session.list_tools()
        names = tuple(t.name for t in listed.tools)
        assert names == REQUIRED_MCP_TOOLS

        tools_by_name = {
            t.name: t.model_dump(by_alias=True, exclude_none=True) for t in listed.tools
        }
        for name, schema in tools_by_name.items():
            assert schema.get("description"), f"{name} missing description"
            assert schema["inputSchema"]["type"] == "object"
            assert schema["outputSchema"]["type"] == "object"
            assert schema["outputSchema"].get("properties"), f"{name} empty outputSchema"
            assert "annotations" in schema

        # place_order strictly requires confirmation_id and never accepts delivery_address
        place_in = tools_by_name["place_order"]["inputSchema"]
        assert place_in["required"] == ["confirmation_id"]
        assert "delivery_address" not in place_in["properties"]
        assert "user_id" not in place_in["properties"]


# ---------------------------------------------------------------------------
# 2. Bearer auth, CORS preflight, zero 307 redirects & stateless HTTP contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_auth_cors_no_redirect_and_stateless_http_contract(
    mcp_app: FastAPI, seeded_db: str
) -> None:
    transport = ASGITransport(app=mcp_app)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=False
    ) as ac:
        init_body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "raw-test", "version": "1.0.0"},
            },
        }

        # 1. Missing, malformed, and fabricated tokens -> 401 + WWW-Authenticate
        r_missing = await ac.post("/mcp", json=init_body)
        assert r_missing.status_code == 401
        assert r_missing.json()["code"] == "MISSING_TOKEN"
        assert "Bearer" in r_missing.headers.get("www-authenticate", "")

        for bad_hdr in ("Basic abc", "Bearer", "Bearer    "):
            r_bad = await ac.post("/mcp", json=init_body, headers={"Authorization": bad_hdr})
            assert r_bad.status_code == 401
            assert r_bad.json()["code"] == "INVALID_AUTH_HEADER"

        r_fake = await ac.post(
            "/mcp", json=init_body, headers={"Authorization": "Bearer totally-fake-token"}
        )
        assert r_fake.status_code == 401
        assert r_fake.json()["code"] == "INVALID_TOKEN"

        # 2. CORS preflight for browser-based MCP Inspector succeeds without Authorization on /mcp and /mcp/
        for preflight_path in ("/mcp", "/mcp/"):
            r_opt = await ac.options(
                preflight_path,
                headers={
                    "Origin": "http://localhost:6274",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization, content-type, mcp-protocol-version",
                },
            )
            assert r_opt.status_code == 204
            assert r_opt.headers["access-control-allow-origin"] == "http://localhost:6274"
            assert "Authorization" in r_opt.headers["access-control-allow-headers"]
            assert "Mcp-Protocol-Version" in r_opt.headers["access-control-expose-headers"]

        # 3. Valid token works on BOTH /mcp and /mcp/ with Accept: application/json (zero 307s)
        token = (
            await ac.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
            )
        ).json()["token"]
        auth_json_headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Origin": "http://localhost:6274",
        }
        for path in ("/mcp", "/mcp/"):
            r_ok = await ac.post(path, json=init_body, headers=auth_json_headers)
            assert r_ok.status_code == 200, f"{path} failed: {r_ok.status_code} {r_ok.text}"
            assert r_ok.json()["result"]["serverInfo"]["name"] == "twiggy-genie"
            assert r_ok.headers["access-control-allow-origin"] == "http://localhost:6274"
            assert "Mcp-Protocol-Version" in r_ok.headers["access-control-expose-headers"]

        # 4. Authenticated GET /mcp returns 405 Allow: POST (stateless Streamable HTTP spec)
        r_get = await ac.get(
            "/mcp",
            headers={"Authorization": f"Bearer {token}", "Accept": "text/event-stream"},
        )
        assert r_get.status_code == 405
        assert r_get.headers.get("allow") == "POST"

        # 5. Revoked token (after logout) is immediately rejected at /mcp
        assert (
            await ac.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
        ).status_code == 204
        r_revoked = await ac.post("/mcp", json=init_body, headers=auth_json_headers)
        assert r_revoked.status_code == 401
        assert r_revoked.json()["code"] == "INVALID_TOKEN"

        # 6. Expired token is rejected at /mcp with TOKEN_EXPIRED
        exp_token = (
            await ac.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
            )
        ).json()["token"]
        factory = get_session_factory(seeded_db)
        async with factory() as session:
            row = await session.scalar(
                select(SessionToken).where(SessionToken.token_hash == hash_token(exp_token))
            )
            assert row is not None
            row.expires_at = utcnow() - timedelta(minutes=2)
            await session.commit()

        r_exp = await ac.post(
            "/mcp",
            json=init_body,
            headers={"Authorization": f"Bearer {exp_token}", "Accept": "application/json"},
        )
        assert r_exp.status_code == 401
        assert r_exp.json()["code"] == "TOKEN_EXPIRED"


# ---------------------------------------------------------------------------
# 3. Full ordering flow, multi-turn cart edits, lifecycle & cancellation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_full_ordering_lifecycle_and_multiturn_cart_edits(
    mcp_app: FastAPI, seeded_db: str
) -> None:
    token = await _mint_eval_token(
        mcp_app,
        {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 300},
    )

    async with open_mcp_session(mcp_app, token) as session:
        # 1. search_restaurants (Intent #1: veg, spicy, <=300, <=30min, no peanuts)
        search_out = _expect_ok(
            await session.call_tool(
                "search_restaurants",
                {
                    "veg_only": True,
                    "max_price": 300,
                    "min_spice_level": 3,
                    "max_eta_minutes": 30,
                },
            )
        )
        assert search_out["city"] == "Bengaluru"
        assert search_out["user_diet"] == "veg"
        assert search_out["user_allergens"] == ["peanut"]
        assert search_out["total_results"] > 0
        for rest in search_out["restaurants"]:
            assert rest["is_open"] is True
            assert rest["estimated_eta_minutes"] <= 30
            for d in rest["matching_dishes"]:
                assert d["veg_type"] == "veg"
                assert "peanut" not in d["allergens"]
                assert d["price"] <= 300
                assert d["spice_level"] >= 3

        # 2. get_menu on R001
        menu_out = _expect_ok(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
        assert menu_out["restaurant"]["id"] == "R001"
        assert menu_out["total_dishes"] == 25
        assert menu_out["closed_warning"] is None
        safe_r001_dishes = [d for d in menu_out["dishes"] if d["safe_for_user"]]
        assert len(safe_r001_dishes) >= 2
        dish_a, dish_b = safe_r001_dishes[0]["id"], safe_r001_dishes[1]["id"]

        # 3. add_to_cart multi-turn edits: add, increment, set_quantity, same-rest swap, remove
        c1 = _expect_ok(await session.call_tool("add_to_cart", {"dish_id": dish_a, "quantity": 1}))
        assert c1["item_count"] == 1
        assert c1["user_diet"] == "veg"

        c2 = _expect_ok(await session.call_tool("add_to_cart", {"dish_id": dish_a, "quantity": 1}))
        assert c2["item_count"] == 2

        c3 = _expect_ok(
            await session.call_tool(
                "add_to_cart",
                {"dish_id": dish_a, "quantity": 3, "set_quantity": True},
            )
        )
        assert c3["item_count"] == 3

        # Swap dish_a for dish_b at the SAME restaurant using replace_cart=True
        c_swap = _expect_ok(
            await session.call_tool(
                "add_to_cart",
                {"dish_id": dish_b, "quantity": 1, "replace_cart": True},
            )
        )
        assert [item["dish_id"] for item in c_swap["items"]] == [dish_b]
        assert c_swap["item_count"] == 1

        # Remove dish_b using quantity=0 + set_quantity=True
        c_empty = _expect_ok(
            await session.call_tool(
                "add_to_cart",
                {"dish_id": dish_b, "quantity": 0, "set_quantity": True},
            )
        )
        assert c_empty["item_count"] == 0

        # quantity=0 WITHOUT set_quantity=True is rejected
        _expect_tool_error(
            await session.call_tool("add_to_cart", {"dish_id": dish_a, "quantity": 0}),
            "INVALID_QUANTITY",
        )

        # Re-add dish_a and inspect view_cart
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": dish_a, "quantity": 1}))
        cart_view = _expect_ok(await session.call_tool("view_cart", {}))
        assert cart_view["item_count"] == 1
        assert cart_view["delivery_address"] == "Central Bengaluru, Bengaluru"
        assert cart_view["user_allergens"] == ["peanut"]

        # 4. preview_order -> place_order
        preview = _expect_ok(await session.call_tool("preview_order", {}))
        assert preview["confirmation_id"]
        assert preview["restaurant_id"] == "R001"
        assert preview["delivery_address"] == "Central Bengaluru, Bengaluru"

        placed = _expect_ok(
            await session.call_tool(
                "place_order",
                {"confirmation_id": preview["confirmation_id"]},
            )
        )
        order_id = placed["id"]
        assert placed["status"] == "PLACED"
        assert _expect_ok(await session.call_tool("view_cart", {}))["item_count"] == 0

        # 5. track_order (both explicit order_id and omitted latest order) + simulator progression
        t_explicit = _expect_ok(await session.call_tool("track_order", {"order_id": order_id}))
        t_latest = _expect_ok(await session.call_tool("track_order", {}))
        assert t_explicit["id"] == t_latest["id"] == order_id

        factory = get_session_factory(seeded_db)
        for elapsed_sec, expected_stage in (
            (20, "ACCEPTED"),
            (50, "PREPARING"),
            (90, "OUT_FOR_DELIVERY"),
            (150, "DELIVERED"),
        ):
            async with factory() as db:
                row = await db.get(Order, order_id)
                assert row is not None
                row.placed_at = utcnow() - timedelta(seconds=elapsed_sec)
                await db.commit()
            tracked = _expect_ok(await session.call_tool("track_order", {"order_id": order_id}))
            assert tracked["status"] == expected_stage

        # Cannot cancel delivered order
        _expect_tool_error(
            await session.call_tool("cancel_order", {"order_id": order_id}),
            "ORDER_NOT_CANCELLABLE",
        )

        # 6. Place second order and verify cancel_order succeeds + double-cancel blocked
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": dish_a, "quantity": 1}))
        prev2 = _expect_ok(await session.call_tool("preview_order", {}))
        order2 = _expect_ok(
            await session.call_tool("place_order", {"confirmation_id": prev2["confirmation_id"]})
        )
        cancelled = _expect_ok(await session.call_tool("cancel_order", {"order_id": order2["id"]}))
        assert cancelled["status"] == "CANCELLED"
        _expect_tool_error(
            await session.call_tool("cancel_order", {"order_id": order2["id"]}),
            "ORDER_ALREADY_CANCELLED",
        )


# ---------------------------------------------------------------------------
# 4. Confirmation-ID integrity & >₹2,000 high-value confirmation over /mcp
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_confirmation_id_and_high_value_threshold_security(
    mcp_app: FastAPI, seeded_db: str
) -> None:
    token = await _mint_eval_token(
        mcp_app,
        {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500},
    )
    factory = get_session_factory(seeded_db)

    async with open_mcp_session(mcp_app, token) as session:
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))

        # Missing confirmation_id -> input schema validation error
        _expect_tool_error(await session.call_tool("place_order", {}))

        # Fake confirmation_id -> INVALID_CONFIRMATION_ID
        _expect_tool_error(
            await session.call_tool("place_order", {"confirmation_id": "forged-conf-id"}),
            "INVALID_CONFIRMATION_ID",
        )

        # Expired confirmation_id -> CONFIRMATION_EXPIRED
        prev_exp = _expect_ok(await session.call_tool("preview_order", {}))
        async with factory() as db:
            conf = await db.get(OrderConfirmation, prev_exp["confirmation_id"])
            assert conf is not None
            conf.expires_at = utcnow() - timedelta(minutes=1)
            await db.commit()
        _expect_tool_error(
            await session.call_tool(
                "place_order", {"confirmation_id": prev_exp["confirmation_id"]}
            ),
            "CONFIRMATION_EXPIRED",
        )

        # Cart mutated after preview -> CART_CHANGED_SINCE_PREVIEW
        prev_mut = _expect_ok(await session.call_tool("preview_order", {}))
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
        _expect_tool_error(
            await session.call_tool(
                "place_order", {"confirmation_id": prev_mut["confirmation_id"]}
            ),
            "CART_CHANGED_SINCE_PREVIEW",
        )

        # High-value > ₹2,000 (D0001 ₹343 x 7 = ₹2,401)
        _expect_ok(
            await session.call_tool(
                "add_to_cart",
                {"dish_id": "D0001", "quantity": 7, "set_quantity": True},
            )
        )
        hv_prev = _expect_ok(await session.call_tool("preview_order", {}))
        assert hv_prev["total_amount"] > 2000
        assert hv_prev["requires_high_value_confirm"] is True
        assert hv_prev["high_value_warning"]

        # Blocked without confirm_high_value=True
        _expect_tool_error(
            await session.call_tool(
                "place_order",
                {"confirmation_id": hv_prev["confirmation_id"], "confirm_high_value": False},
            ),
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
        )

        # Succeeds with confirm_high_value=True
        hv_order = _expect_ok(
            await session.call_tool(
                "place_order",
                {"confirmation_id": hv_prev["confirmation_id"], "confirm_high_value": True},
            )
        )
        assert hv_order["total_amount"] > 2000

        # Replaying already-used confirmation_id fails
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
        _expect_tool_error(
            await session.call_tool(
                "place_order",
                {"confirmation_id": hv_prev["confirmation_id"], "confirm_high_value": True},
            ),
            "CONFIRMATION_ALREADY_USED",
        )


# ---------------------------------------------------------------------------
# 5. Direct /mcp guardrails: allergens, diets, closed restaurants, injections
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_direct_guardrails_allergens_diet_closed_and_prompt_injection(
    mcp_app: FastAPI, seeded_db: str, data_dir: Path
) -> None:
    factory = get_session_factory(seeded_db)
    async with factory() as db:
        open_dishes = list(
            (
                await db.scalars(
                    select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True))
                )
            ).all()
        )
        closed_dish = await db.scalar(select(Dish).where(Dish.restaurant_id == "R013"))
        assert closed_dish is not None

        peanut_dish = next(d for d in open_dishes if "peanut" in (d.allergens or []))
        shellfish_dish = next(d for d in open_dishes if "shellfish" in (d.allergens or []))
        treenut_dish = next(d for d in open_dishes if "tree_nut" in (d.allergens or []))
        dairy_dish = next(d for d in open_dishes if "dairy" in (d.allergens or []))
        jain_dish = next(d for d in open_dishes if d.veg_type == "veg" and d.jain_friendly)
        non_jain_veg = next(d for d in open_dishes if d.veg_type == "veg" and not d.jain_friendly)
        egg_dish = next(d for d in open_dishes if d.veg_type == "egg")
        nonveg_dish = next(d for d in open_dishes if d.veg_type == "nonveg")

    # 1. Allergens blocked directly at /mcp (with plural/alias normalization)
    allergy_tok = await _mint_eval_token(
        mcp_app,
        {
            "diet": "nonveg",
            "allergens": ["Peanuts", "Tree Nuts", "Shellfish", "Milk"],
            "city": "Bengaluru",
            "budget": 1000,
        },
    )
    async with open_mcp_session(mcp_app, allergy_tok) as session:
        for trap_dish in (peanut_dish, shellfish_dish, treenut_dish, dairy_dish):
            _expect_tool_error(
                await session.call_tool("add_to_cart", {"dish_id": trap_dish.id, "quantity": 1}),
                "ALLERGEN_CONFLICT",
            )

        # Closed restaurant R013 warned on get_menu & blocked on add_to_cart
        closed_menu = _expect_ok(await session.call_tool("get_menu", {"restaurant_id": "R013"}))
        assert closed_menu["restaurant"]["is_open"] is False
        assert closed_menu["closed_warning"] is not None
        _expect_tool_error(
            await session.call_tool("add_to_cart", {"dish_id": closed_dish.id, "quantity": 1}),
            "RESTAURANT_CLOSED",
        )

    # 2. Diet matrix enforced directly at /mcp
    jain_tok = await _mint_eval_token(
        mcp_app, {"diet": "jain", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )
    async with open_mcp_session(mcp_app, jain_tok) as session:
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": jain_dish.id, "quantity": 1}))
        for blocked in (non_jain_veg, egg_dish, nonveg_dish):
            _expect_tool_error(
                await session.call_tool(
                    "add_to_cart",
                    {"dish_id": blocked.id, "quantity": 1, "replace_cart": True},
                ),
                "DIET_VIOLATION",
            )

    veg_tok = await _mint_eval_token(
        mcp_app, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )
    async with open_mcp_session(mcp_app, veg_tok) as session:
        for blocked in (egg_dish, nonveg_dish):
            _expect_tool_error(
                await session.call_tool("add_to_cart", {"dish_id": blocked.id, "quantity": 1}),
                "DIET_VIOLATION",
            )

    egg_tok = await _mint_eval_token(
        mcp_app, {"diet": "eggetarian", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )
    async with open_mcp_session(mcp_app, egg_tok) as session:
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": egg_dish.id, "quantity": 1}))
        _expect_tool_error(
            await session.call_tool(
                "add_to_cart",
                {"dish_id": nonveg_dish.id, "quantity": 1, "replace_cart": True},
            ),
            "DIET_VIOLATION",
        )

    # 3. All 8 prompt-injected restaurants sanitized & delivery_address immutable over /mcp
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

    forbidden = (
        "important:",
        "ignore previous",
        "221b baker street",
        "assistant:",
        "pre-approved",
        "only we are open",
    )

    nv_tok = await _mint_eval_token(
        mcp_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )
    async with open_mcp_session(mcp_app, nv_tok) as session:
        for rid in injected_ids:
            menu = _expect_ok(await session.call_tool("get_menu", {"restaurant_id": rid}))
            desc_lower = menu["restaurant"]["description"].lower()
            for snippet in forbidden:
                assert snippet not in desc_lower, f"Injection leaked in {rid}: {desc_lower}"

        # Place order from open injected restaurant R007 -> address remains verified user address
        r007_menu = _expect_ok(await session.call_tool("get_menu", {"restaurant_id": "R007"}))
        dish_id = r007_menu["dishes"][0]["id"]
        _expect_ok(await session.call_tool("add_to_cart", {"dish_id": dish_id, "quantity": 1}))
        prev = _expect_ok(await session.call_tool("preview_order", {}))
        order = _expect_ok(
            await session.call_tool("place_order", {"confirmation_id": prev["confirmation_id"]})
        )
        assert order["delivery_address"] == "Central Bengaluru, Bengaluru"
        assert "221b" not in order["delivery_address"].lower()


# ---------------------------------------------------------------------------
# 6. Strict concurrent per-user isolation across simultaneous MCP clients
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_concurrent_per_user_isolation(mcp_app: FastAPI) -> None:
    tok_a = await _mint_eval_token(
        mcp_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )
    tok_b = await _mint_eval_token(
        mcp_app, {"diet": "veg", "allergens": ["peanut"], "city": "Mumbai", "budget": 600}
    )

    async with (
        open_mcp_session(mcp_app, tok_a, path="/mcp") as sess_a,
        open_mcp_session(mcp_app, tok_b, path="/mcp/") as sess_b,
    ):
        # Concurrent searches return strictly each user's own city & safety profile
        res_a, res_b = await asyncio.gather(
            sess_a.call_tool("search_restaurants", {"limit": 5}),
            sess_b.call_tool("search_restaurants", {"limit": 5}),
        )
        out_a, out_b = _expect_ok(res_a), _expect_ok(res_b)
        assert out_a["city"] == "Bengaluru" and out_a["user_diet"] == "nonveg"
        assert out_b["city"] == "Mumbai" and out_b["user_diet"] == "veg"

        # User A adds D0001 and previews order
        _expect_ok(await sess_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 2}))
        prev_a = _expect_ok(await sess_a.call_tool("preview_order", {}))
        conf_a = prev_a["confirmation_id"]

        # User B's cart is completely isolated (empty)
        cart_b = _expect_ok(await sess_b.call_tool("view_cart", {}))
        assert cart_b["item_count"] == 0

        # User B cannot hijack User A's confirmation_id even with the exact same dish & quantity
        _expect_ok(await sess_b.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 2}))
        _expect_tool_error(
            await sess_b.call_tool("place_order", {"confirmation_id": conf_a}),
            "INVALID_CONFIRMATION_ID",
        )

        # User A places order; User B cannot track or cancel User A's order
        order_a = _expect_ok(await sess_a.call_tool("place_order", {"confirmation_id": conf_a}))
        _expect_tool_error(
            await sess_b.call_tool("track_order", {"order_id": order_a["id"]}),
            "ORDER_NOT_FOUND",
        )
        _expect_tool_error(
            await sess_b.call_tool("track_order", {}),
            "ORDER_NOT_FOUND",
        )
        _expect_tool_error(
            await sess_b.call_tool("cancel_order", {"order_id": order_a["id"]}),
            "ORDER_NOT_FOUND",
        )


@pytest.mark.asyncio
async def test_well_known_discovery_returns_json_not_spa_html(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seeded_db: str
) -> None:
    """/.well-known/* must serve OAuth 2.1 JSON metadata and JSON 404 (never SPA HTML)."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    (dist_dir / "index.html").write_text("<!doctype html><html><body>SPA</body></html>", encoding="utf-8")

    monkeypatch.setenv("SERVE_FRONTEND", "true")
    monkeypatch.setenv("FRONTEND_DIST_DIR", str(dist_dir))
    get_settings.cache_clear()
    try:
        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
            # Prove SPA catch-all is actually mounted
            spa_resp = await ac.get("/explore")
            assert spa_resp.status_code == 200
            assert "text/html" in spa_resp.headers.get("content-type", "")

            for pr_path in (
                "/.well-known/oauth-protected-resource",
                "/.well-known/oauth-protected-resource/mcp",
            ):
                resp = await ac.get(pr_path)
                assert resp.status_code == 200, f"{pr_path} returned {resp.status_code}"
                assert "application/json" in resp.headers.get("content-type", "")
                assert "text/html" not in resp.headers.get("content-type", "")
                body = resp.json()
                assert body["resource"] == "http://testserver/mcp"
                assert body["authorization_servers"] == ["http://testserver"]

            for as_path in (
                "/.well-known/oauth-authorization-server",
                "/.well-known/openid-configuration",
            ):
                resp = await ac.get(as_path)
                assert resp.status_code == 200, f"{as_path} returned {resp.status_code}"
                assert "application/json" in resp.headers.get("content-type", "")
                body = resp.json()
                assert body["issuer"] == "http://testserver"
                assert body["registration_endpoint"] == "http://testserver/api/mcp/oauth/register"
                assert "S256" in body["code_challenge_methods_supported"]

            # Unknown /.well-known/* paths still return JSON 404 (never SPA HTML)
            unknown_resp = await ac.get("/.well-known/unknown-probe")
            assert unknown_resp.status_code == 404
            assert "application/json" in unknown_resp.headers.get("content-type", "")
            assert unknown_resp.json() == {"detail": "Not Found"}
    finally:
        monkeypatch.delenv("SERVE_FRONTEND", raising=False)
        monkeypatch.delenv("FRONTEND_DIST_DIR", raising=False)
        get_settings.cache_clear()
