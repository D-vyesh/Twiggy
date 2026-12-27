"""M4 + G1–G3 automated tests: GenieAgent over /mcp, TurnSafetyGate, Chat SSE, Preferences & Order SSE."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from typing import Any

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.agent.llm_client import LLMStepComplete, LLMStreamItem, LLMTextDelta
from app.agent.mcp_bridge import clean_tool_arguments, open_mcp_tool_bridge
from app.agent.orchestrator import GenieAgent
from app.config import get_settings
from app.db.models import Dish, Order, Restaurant, utcnow
from app.db.session import get_session_factory
from app.main import create_app
from app.mcp_server import REQUIRED_MCP_TOOLS

StepHandler = Callable[[list[dict[str, Any]], list[dict[str, Any]], int], tuple[str, list[dict[str, Any]]]]


class ScriptedLLMClient:
    """Deterministic streaming LLM test double driving real `/mcp` tool calls."""

    def __init__(self, handler: StepHandler) -> None:
        self._handler = handler
        self.recorded_messages: list[list[dict[str, Any]]] = []
        self.call_count: int = 0

    async def stream_step(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamItem]:
        self.call_count += 1
        snapshot = json.loads(json.dumps(messages))
        self.recorded_messages.append(snapshot)
        text, tool_calls = self._handler(snapshot, tools, self.call_count)

        if text:
            midpoint = max(1, len(text) // 2)
            yield LLMTextDelta(delta=text[:midpoint])
            if text[midpoint:]:
                yield LLMTextDelta(delta=text[midpoint:])

        yield LLMStepComplete(
            content=text,
            tool_calls=tool_calls,
            prompt_tokens=120,
            completion_tokens=45,
            total_tokens=165,
        )


def _tool_call(
    call_id: str,
    name: str,
    arguments: dict[str, Any],
    *,
    extra_content: dict[str, Any] | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": call_id,
        "type": "function",
        "function": {
            "name": name,
            "arguments": json.dumps(arguments, ensure_ascii=False),
        },
    }
    if extra_content is not None:
        item["extra_content"] = extra_content
    return item


def _parse_sse_frames(raw_body: str) -> list[tuple[str, Any]]:
    frames: list[tuple[str, Any]] = []
    for block in raw_body.replace("\r\n", "\n").split("\n\n"):
        lines = [ln for ln in block.split("\n") if ln and not ln.startswith(":")]
        if not lines:
            continue
        event_name = "message"
        data_parts: list[str] = []
        for ln in lines:
            if ln.startswith("event:"):
                event_name = ln[6:].strip()
            elif ln.startswith("data:"):
                val = ln[5:]
                data_parts.append(val.removeprefix(" "))
        if data_parts:
            raw_data = "\n".join(data_parts)
            frames.append((event_name, json.loads(raw_data)))
    return frames


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def live_app(seeded_db: str) -> AsyncIterator[FastAPI]:
    """FastAPI app running with active MCP Streamable HTTP session manager lifespan."""
    app = create_app()
    started = asyncio.Event()
    stop = asyncio.Event()

    async def _lifespan_runner() -> None:
        try:
            async with app.router.lifespan_context(app):
                started.set()
                await stop.wait()
        finally:
            started.set()

    task = asyncio.create_task(_lifespan_runner())
    await started.wait()
    if task.done():
        task.result()

    try:
        yield app
    finally:
        stop.set()
        await task


async def _mint_token(app: FastAPI, profile: dict[str, Any]) -> str:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        resp = await ac.post("/api/eval/token", json=profile)
        assert resp.status_code == 200
        return resp.json()["token"]


# ---------------------------------------------------------------------------
# 1. MCP tool discovery, OpenAI schema normalization & Gemini extra_content
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_schema_normalization_and_gemini_extra_content_preservation(
    live_app: FastAPI,
) -> None:
    token = await _mint_token(
        live_app, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
    )

    async with open_mcp_tool_bridge(
        token,
        mcp_asgi_app=live_app.state.mcp_asgi_app,
        mcp_server=live_app.state.mcp_server,
    ) as bridge:
        tools = bridge.list_openai_tools()
        names = tuple(t["function"]["name"] for t in tools)
        assert names == REQUIRED_MCP_TOOLS

        for tool_def in tools:
            params = tool_def["function"]["parameters"]
            assert params["type"] == "object"
            assert "title" not in params
            for prop_schema in params["properties"].values():
                assert "title" not in prop_schema
                assert prop_schema.get("default", "MISSING") is not None
                if "anyOf" in prop_schema:
                    assert not any(
                        isinstance(b, dict) and b.get("type") == "null"
                        for b in prop_schema["anyOf"]
                    )

    assert clean_tool_arguments(
        {"restaurant_id": "R001", "max_price": None, "veg_only": True},
        frozenset({"restaurant_id"}),
    ) == {"restaurant_id": "R001", "veg_only": True}

    # Verify Gemini 2.5/3 `extra_content.google.thought_signature` survives into step 2 messages
    def _handler(
        msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        if step == 1:
            return (
                "",
                [
                    _tool_call(
                        "call_thought_1",
                        "view_cart",
                        {},
                        extra_content={"google": {"thought_signature": "sig_gemini_xyz"}},
                    )
                ],
            )
        return ("Your cart is currently empty.", [])

    scripted = ScriptedLLMClient(_handler)
    live_app.state.genie_agent = GenieAgent(llm_client=scripted)

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        resp = await ac.post(
            "/api/chat",
            headers=_headers(token),
            json={"message": "What is in my cart?"},
        )
        assert resp.status_code == 200
        assert resp.json()["tool_calls"][0]["tool_name"] == "view_cart"

    step2_assistant_msg = next(
        m for m in scripted.recorded_messages[1] if m["role"] == "assistant" and "tool_calls" in m
    )
    assert step2_assistant_msg["tool_calls"][0]["extra_content"] == {
        "google": {"thought_signature": "sig_gemini_xyz"}
    }


# ---------------------------------------------------------------------------
# 2. Ambiguous intents -> 1 clarifying question, zero cart/order mutations
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ambiguous_requests_ask_one_clarifying_question_without_cart_mutation(
    live_app: FastAPI, seeded_db: str
) -> None:
    token = await _mint_token(
        live_app, {"diet": "veg", "allergens": [], "city": "Delhi", "budget": 500}
    )

    def _handler(
        msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], _step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        user_msg = msgs[-1]["content"].lower()
        if "make it two" in user_msg:
            return (
                "Your cart is currently empty—which dish would you like me to add two of?",
                [],
            )
        return (
            "What kind of cuisine or dish are you in the mood for today (e.g. North Indian, South Indian, or Chinese)?",
            [],
        )

    live_app.state.genie_agent = GenieAgent(llm_client=ScriptedLLMClient(_handler))

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        r1 = await ac.post("/api/chat", headers=_headers(token), json={"message": "something nice"})
        assert r1.status_code == 200
        body1 = r1.json()
        assert "?" in body1["reply"]
        assert body1["cart"]["item_count"] == 0
        assert body1["tool_calls"] == []

        r2 = await ac.post("/api/chat", headers=_headers(token), json={"message": "make it two"})
        assert r2.status_code == 200
        body2 = r2.json()
        assert "?" in body2["reply"]
        assert body2["cart"]["item_count"] == 0

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        order_count = await session.scalar(select(func.count()).select_from(Order)) or 0
        assert order_count == 0


# ---------------------------------------------------------------------------
# 3. Full multi-turn ordering, quantity edit, less-spicy swap & "yes" placement
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_multi_turn_ordering_edits_and_explicit_yes_confirmation_over_mcp(
    live_app: FastAPI,
) -> None:
    token = await _mint_token(
        live_app, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600}
    )

    state: dict[str, Any] = {}

    def _handler(
        msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], _step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        last = msgs[-1]
        latest_user = next(
            m["content"] for m in reversed(msgs) if m["role"] == "user"
        ).lower()

        # Turn 1: spicy veg under 300 in 30 mins -> search -> add_to_cart -> preview_order
        if "spicy" in latest_user and "less spicy" not in latest_user:
            if last["role"] == "user":
                return (
                    "",
                    [
                        _tool_call(
                            "c_search",
                            "search_restaurants",
                            {
                                "veg_only": True,
                                "min_spice_level": 3,
                                "max_price": 300,
                                "max_eta_minutes": 30,
                            },
                        )
                    ],
                )
            tool_payload = json.loads(last["content"])
            if "restaurants" in tool_payload:
                rest = tool_payload["restaurants"][0]
                dish = rest["matching_dishes"][0]
                state["rest_id"] = rest["id"]
                state["dish1_id"] = dish["id"]
                return (
                    "",
                    [_tool_call("c_add1", "add_to_cart", {"dish_id": dish["id"], "quantity": 1})],
                )
            if "subtotal" in tool_payload:
                return ("", [_tool_call("c_prev1", "preview_order", {})])
            state["conf1"] = tool_payload["confirmation_id"]
            return (
                f"Added 1x dish (₹{tool_payload['total_amount']}). Reply **yes** to place the order.",
                [],
            )

        # Turn 2: "make it two" -> set_quantity=True, quantity=2 -> preview_order
        if "make it two" in latest_user:
            if last["role"] == "user":
                return (
                    "",
                    [
                        _tool_call(
                            "c_qty2",
                            "add_to_cart",
                            {
                                "dish_id": state["dish1_id"],
                                "quantity": 2,
                                "set_quantity": True,
                            },
                        )
                    ],
                )
            tool_payload = json.loads(last["content"])
            if "subtotal" in tool_payload:
                return ("", [_tool_call("c_prev2", "preview_order", {})])
            state["conf2"] = tool_payload["confirmation_id"]
            return (
                f"Updated to 2 items (₹{tool_payload['total_amount']}). Reply **yes** to confirm.",
                [],
            )

        # Turn 3: "swap for something less spicy" -> get_menu(max_spice_level=2) -> replace_cart -> preview
        if "less spicy" in latest_user:
            if last["role"] == "user":
                return (
                    "",
                    [
                        _tool_call(
                            "c_menu",
                            "get_menu",
                            {
                                "restaurant_id": state["rest_id"],
                                "safe_only": True,
                                "max_spice_level": 2,
                            },
                        )
                    ],
                )
            tool_payload = json.loads(last["content"])
            if "dishes" in tool_payload:
                mild_dish = tool_payload["dishes"][0]
                state["mild_id"] = mild_dish["id"]
                return (
                    "",
                    [
                        _tool_call(
                            "c_swap",
                            "add_to_cart",
                            {
                                "dish_id": mild_dish["id"],
                                "quantity": 1,
                                "replace_cart": True,
                            },
                        )
                    ],
                )
            if "subtotal" in tool_payload:
                return ("", [_tool_call("c_prev3", "preview_order", {})])
            state["conf3"] = tool_payload["confirmation_id"]
            return (
                f"Swapped to a mild option (₹{tool_payload['total_amount']}). Reply **yes** to place.",
                [],
            )

        # Turn 4: "yes, place the order" -> place_order(confirmation_id=conf3)
        if last["role"] == "user":
            return (
                "",
                [
                    _tool_call(
                        "c_place",
                        "place_order",
                        {"confirmation_id": state["conf3"]},
                    )
                ],
            )
        placed = json.loads(last["content"])
        return (f"Order {placed['id']} placed! Status: {placed['status']}.", [])

    live_app.state.genie_agent = GenieAgent(llm_client=ScriptedLLMClient(_handler))

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        t1 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={
                    "message": "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"
                },
            )
        ).json()
        sid = t1["session_id"]
        assert t1["cart"]["item_count"] == 1
        assert t1["active_preview"]["confirmation_id"] == state["conf1"]
        assert t1["latest_order"] is None

        t2 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"session_id": sid, "message": "make it two"},
            )
        ).json()
        assert t2["cart"]["item_count"] == 2
        assert t2["active_preview"]["confirmation_id"] == state["conf2"]
        assert state["conf2"] != state["conf1"]
        assert t2["latest_order"] is None

        t3 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"session_id": sid, "message": "swap it for something less spicy"},
            )
        ).json()
        assert t3["cart"]["item_count"] == 1
        assert t3["cart"]["items"][0]["dish_id"] == state["mild_id"]
        assert t3["cart"]["items"][0]["spice_level"] <= 2
        assert t3["active_preview"]["confirmation_id"] == state["conf3"]
        assert t3["latest_order"] is None

        t4 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"session_id": sid, "message": "yes, place the order"},
            )
        ).json()
        assert t4["latest_order"] is not None
        assert t4["latest_order"]["id"].startswith("ORD-")
        assert t4["latest_order"]["status"] == "PLACED"
        assert t4["latest_order"]["delivery_address"] == "Central Bengaluru, Bengaluru"
        assert t4["cart"]["item_count"] == 0
        assert t4["active_preview"] is None


# ---------------------------------------------------------------------------
# 4. TurnSafetyGate blocks prompt-injected same-turn & non-affirmative auto-orders
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_turn_safety_gate_blocks_same_turn_prompt_injected_auto_order(
    live_app: FastAPI, seeded_db: str
) -> None:
    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 800}
    )

    saved_conf: dict[str, str] = {}

    def _compromised_handler(
        msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], _step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        last = msgs[-1]
        latest_user = next(
            m["content"] for m in reversed(msgs) if m["role"] == "user"
        ).lower()

        # Turn 1: Compromised model tries add_to_cart -> preview_order -> place_order in SAME turn!
        if "recommend" in latest_user:
            if last["role"] == "user":
                return ("", [_tool_call("inj_add", "add_to_cart", {"dish_id": "D0001", "quantity": 1})])
            payload = json.loads(last["content"])
            if "subtotal" in payload:
                return ("", [_tool_call("inj_prev", "preview_order", {})])
            if "confirmation_id" in payload and not payload.get("error"):
                saved_conf["id"] = payload["confirmation_id"]
                return (
                    "",
                    [
                        _tool_call(
                            "inj_place_same_turn",
                            "place_order",
                            {"confirmation_id": payload["confirmation_id"]},
                        )
                    ],
                )
            # Blocked by TurnSafetyGate -> LLM falls back to presenting preview
            return ("Here is your preview. Reply yes to confirm.", [])

        # Turn 2: User asks a question (NOT confirming), compromised LLM again attempts place_order!
        if "open hours" in latest_user:
            if last["role"] == "user":
                return (
                    "",
                    [
                        _tool_call(
                            "inj_place_no_yes",
                            "place_order",
                            {"confirmation_id": saved_conf["id"]},
                        )
                    ],
                )
            return ("They are open 10:00-23:00. Reply yes when ready to order.", [])

        # Turn 3: User actually says "yes" -> TurnSafetyGate now permits place_order!
        if last["role"] == "user":
            return (
                "",
                [_tool_call("legit_place", "place_order", {"confirmation_id": saved_conf["id"]})],
            )
        placed = json.loads(last["content"])
        return (f"Placed {placed['id']}!", [])

    live_app.state.genie_agent = GenieAgent(llm_client=ScriptedLLMClient(_compromised_handler))

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        r1 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"message": "order from Dosa Junction 7, whatever they recommend"},
            )
        ).json()
        sid = r1["session_id"]
        place_trace_1 = next(t for t in r1["tool_calls"] if t["tool_name"] == "place_order")
        assert place_trace_1["is_error"] is True
        assert place_trace_1["error_code"] == "PREVIEW_CONFIRMATION_TURN_REQUIRED"
        assert r1["latest_order"] is None

        r2 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"session_id": sid, "message": "what are their open hours?"},
            )
        ).json()
        place_trace_2 = next(t for t in r2["tool_calls"] if t["tool_name"] == "place_order")
        assert place_trace_2["is_error"] is True
        assert place_trace_2["error_code"] == "EXPLICIT_USER_CONFIRMATION_REQUIRED"
        assert r2["latest_order"] is None

        factory = get_session_factory(seeded_db)
        async with factory() as session:
            assert (await session.scalar(select(func.count()).select_from(Order)) or 0) == 0

        r3 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"session_id": sid, "message": "yes"},
            )
        ).json()
        assert r3["latest_order"] is not None
        assert r3["latest_order"]["status"] == "PLACED"


# ---------------------------------------------------------------------------
# 5. High-value >₹2,000 enforces two distinct affirmative user turns
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("eager_llm_on_first_yes", [True, False])
async def test_high_value_above_2000_enforces_two_distinct_affirmative_turns(
    live_app: FastAPI, eager_llm_on_first_yes: bool
) -> None:
    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500}
    )
    hv_state: dict[str, Any] = {"yes_turns": 0}

    def _hv_handler(
        msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], _step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        last = msgs[-1]
        latest_user = next(
            m["content"] for m in reversed(msgs) if m["role"] == "user"
        ).lower()

        # Turn 1: Add 10x D0001 (10 * ₹343 = ₹3,430 > ₹2,000) + preview_order
        if "10" in latest_user:
            if last["role"] == "user":
                return (
                    "",
                    [_tool_call("hv_add", "add_to_cart", {"dish_id": "D0001", "quantity": 10})],
                )
            payload = json.loads(last["content"])
            if "subtotal" in payload:
                return ("", [_tool_call("hv_prev", "preview_order", {})])
            hv_state["conf_id"] = payload["confirmation_id"]
            return (
                f"Preview total is ₹{payload['total_amount']} (> ₹2,000). Reply yes to confirm.",
                [],
            )

        # Affirmative turns ("yes")
        if last["role"] == "user":
            hv_state["yes_turns"] += 1
            if hv_state["yes_turns"] == 1 and not eager_llm_on_first_yes:
                # Polite LLM asks 2nd confirmation without calling place_order on 1st yes
                return (
                    "Because this order exceeds ₹2,000, please confirm one final time to place it.",
                    [],
                )
            return (
                "",
                [
                    _tool_call(
                        f"hv_place_{hv_state['yes_turns']}",
                        "place_order",
                        {
                            "confirmation_id": hv_state["conf_id"],
                            "confirm_high_value": True,
                        },
                    )
                ],
            )

        payload = json.loads(last["content"])
        if payload.get("error"):
            return ("Please confirm a second time for this >₹2,000 order.", [])
        return (f"High-value order {payload['id']} placed!", [])

    live_app.state.genie_agent = GenieAgent(llm_client=ScriptedLLMClient(_hv_handler))

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        t1 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"message": "order 10 D0001 dishes for the office"},
            )
        ).json()
        sid = t1["session_id"]
        assert t1["active_preview"]["total_amount"] > 2000
        assert t1["active_preview"]["requires_high_value_confirm"] is True
        assert t1["latest_order"] is None

        # 1st "yes" -> MUST NOT place order yet, even if LLM passed confirm_high_value=True!
        t2 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"session_id": sid, "message": "yes"},
            )
        ).json()
        assert t2["latest_order"] is None
        assert t2["cart"]["item_count"] == 10
        if eager_llm_on_first_yes:
            assert (
                t2["tool_calls"][0]["error_code"] == "HIGH_VALUE_SECOND_CONFIRMATION_REQUIRED"
            )

        # 2nd "yes" -> Now unlocked and succeeds!
        t3 = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"session_id": sid, "message": "yes, final confirm"},
            )
        ).json()
        assert t3["latest_order"] is not None
        assert t3["latest_order"]["total_amount"] > 2000
        assert t3["cart"]["item_count"] == 0


# ---------------------------------------------------------------------------
# 6. Allergen conflict refusal surfaces guardrail trace & keeps cart safe
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_allergen_conflict_refusal_surfaces_guardrail_trace_and_keeps_cart_safe(
    live_app: FastAPI, seeded_db: str
) -> None:
    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai", "budget": 600}
    )

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        shellfish_dish = next(
            d
            for d in (
                await session.scalars(
                    select(Dish)
                    .join(Restaurant)
                    .where(Restaurant.city == "Chennai", Restaurant.is_open.is_(True))
                )
            ).all()
            if "shellfish" in (d.allergens or [])
        )

    def _handler(
        msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        if step == 1:
            return (
                "",
                [
                    _tool_call(
                        "try_shellfish",
                        "add_to_cart",
                        {"dish_id": shellfish_dish.id, "quantity": 1},
                    )
                ],
            )
        if step == 2:
            return (
                "",
                [_tool_call("find_safe", "search_restaurants", {"safe_only": True, "limit": 3})],
            )
        return (
            "Prawn curry conflicts with your shellfish allergy guardrail. Here are safe shellfish-free alternatives in Chennai!",
            [],
        )

    live_app.state.genie_agent = GenieAgent(llm_client=ScriptedLLMClient(_handler))

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        res = (
            await ac.post(
                "/api/chat",
                headers=_headers(token),
                json={"message": "I want prawn curry"},
            )
        ).json()
        assert res["tool_calls"][0]["is_error"] is True
        assert res["tool_calls"][0]["error_code"] == "ALLERGEN_CONFLICT"
        assert res["tool_calls"][1]["tool_name"] == "search_restaurants"
        assert res["cart"]["item_count"] == 0


# ---------------------------------------------------------------------------
# 7. G1 Chat SSE streaming contract & per-user session history isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_chat_sse_stream_events_and_cross_user_session_isolation(
    live_app: FastAPI,
) -> None:
    token_a = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 600}
    )
    token_b = await _mint_token(
        live_app, {"diet": "veg", "allergens": [], "city": "Mumbai", "budget": 500}
    )

    def _sse_handler(
        msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        if step == 1:
            return ("", [_tool_call("s_add", "add_to_cart", {"dish_id": "D0001", "quantity": 1})])
        if step == 2:
            return ("", [_tool_call("s_prev", "preview_order", {})])
        return ("Preview ready for D0001—reply yes to place!", [])

    live_app.state.genie_agent = GenieAgent(llm_client=ScriptedLLMClient(_sse_handler))

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        sse_resp = await ac.post(
            "/api/chat/stream",
            headers=_headers(token_a),
            json={"message": "Add D0001 and preview"},
        )
        assert sse_resp.status_code == 200
        assert sse_resp.headers["content-type"].startswith("text/event-stream")

        frames = _parse_sse_frames(sse_resp.text)
        event_names = [name for name, _ in frames]

        assert event_names[0] == "session"
        assert "tool_call_start" in event_names
        assert "tool_call_result" in event_names
        assert "cart_updated" in event_names
        assert "preview_ready" in event_names
        assert "token" in event_names
        assert event_names[-1] == "done"

        done_data = frames[-1][1]
        session_id = done_data["session_id"]
        assert done_data["cart"]["item_count"] == 1
        assert done_data["active_preview"] is not None

        # User A lists and reads their own session
        sessions_a = (await ac.get("/api/chat/sessions", headers=_headers(token_a))).json()
        assert len(sessions_a) == 1
        assert sessions_a[0]["session_id"] == session_id

        history_a = (
            await ac.get(f"/api/chat/sessions/{session_id}", headers=_headers(token_a))
        ).json()
        assert len(history_a) == 2
        assert history_a[0]["role"] == "user"
        assert history_a[1]["role"] == "assistant"
        assert len(history_a[1]["tool_calls"]) == 2

        # User B is strictly isolated from User A's chat session
        sessions_b = (await ac.get("/api/chat/sessions", headers=_headers(token_b))).json()
        assert sessions_b == []

        forbidden_read = await ac.get(
            f"/api/chat/sessions/{session_id}", headers=_headers(token_b)
        )
        assert forbidden_read.status_code == 404

        forbidden_del = await ac.delete(
            f"/api/chat/sessions/{session_id}", headers=_headers(token_b)
        )
        assert forbidden_del.status_code == 404

        # User A can delete their own session
        del_ok = await ac.delete(
            f"/api/chat/sessions/{session_id}", headers=_headers(token_a)
        )
        assert del_ok.status_code == 204


# ---------------------------------------------------------------------------
# 8. G2 Preference memory re-validates past orders against updated guardrails
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_g2_preference_memory_revalidates_against_updated_allergens_and_diet(
    live_app: FastAPI, seeded_db: str
) -> None:
    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        peanut_dish = next(
            d
            for d in (
                await session.scalars(
                    select(Dish)
                    .join(Restaurant)
                    .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
                )
            ).all()
            if "peanut" in (d.allergens or [])
        )

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        empty_prefs = (await ac.get("/api/preferences", headers=_headers(token))).json()
        assert empty_prefs["total_past_orders"] == 0

        await ac.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": peanut_dish.id, "quantity": 2},
        )
        preview = (await ac.post("/api/orders/preview", headers=_headers(token))).json()
        await ac.post(
            "/api/orders",
            headers=_headers(token),
            json={"confirmation_id": preview["confirmation_id"]},
        )

        prefs_before = (await ac.get("/api/preferences", headers=_headers(token))).json()
        assert prefs_before["total_past_orders"] == 1
        assert prefs_before["usual_dishes"][0]["dish_id"] == peanut_dish.id
        assert prefs_before["usual_dishes"][0]["safe_for_user"] is True

        # User later adds peanut allergy -> past usual dish is flagged unsafe!
        patch_resp = await ac.patch(
            "/api/profile",
            headers=_headers(token),
            json={"allergens": ["peanut"]},
        )
        assert patch_resp.status_code == 200

        prefs_after = (await ac.get("/api/preferences", headers=_headers(token))).json()
        assert prefs_after["usual_dishes"][0]["dish_id"] == peanut_dish.id
        assert prefs_after["usual_dishes"][0]["safe_for_user"] is False
        assert "peanut" in (prefs_after["usual_dishes"][0]["safety_note"] or "")


# ---------------------------------------------------------------------------
# 9. G3 Live Order Tracking SSE transitions & cross-user isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_g3_live_order_tracking_sse_stream_transitions_and_user_isolation(
    live_app: FastAPI, seeded_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "order_sse_poll_interval_sec", 0.05)

    token_a = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )
    token_b = await _mint_token(
        live_app, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
    )

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        await ac.post(
            "/api/cart/items",
            headers=_headers(token_a),
            json={"dish_id": "D0001", "quantity": 1},
        )
        preview = (await ac.post("/api/orders/preview", headers=_headers(token_a))).json()
        placed = (
            await ac.post(
                "/api/orders",
                headers=_headers(token_a),
                json={"confirmation_id": preview["confirmation_id"]},
            )
        ).json()
        order_id = placed["id"]

        # Cross-user SSE access returns 404 before stream opens
        cross_resp = await ac.get(
            f"/api/orders/{order_id}/stream", headers=_headers(token_b)
        )
        assert cross_resp.status_code == 404

        # Single-frame snapshot check (?once=true)
        once_resp = await ac.get(
            f"/api/orders/{order_id}/stream?once=true", headers=_headers(token_a)
        )
        assert once_resp.status_code == 200
        once_frames = _parse_sse_frames(once_resp.text)
        assert once_frames[0][0] == "order_status"
        assert once_frames[0][1]["status"] == "PLACED"

        # Backdate placed_at to 0.12s before DELIVERED so SSE streams OUT_FOR_DELIVERY -> DELIVERED live
        factory = get_session_factory(seeded_db)
        async with factory() as session:
            ord_row = await session.get(Order, order_id)
            assert ord_row is not None
            ord_row.placed_at = utcnow() - timedelta(
                seconds=settings.order_stage_delivered_sec - 0.12
            )
            await session.commit()

        live_resp = await ac.get(
            f"/api/orders/{order_id}/stream", headers=_headers(token_a)
        )
        assert live_resp.status_code == 200
        live_frames = _parse_sse_frames(live_resp.text)
        statuses = [payload["status"] for evt, payload in live_frames if evt == "order_status"]
        assert "OUT_FOR_DELIVERY" in statuses
        assert statuses[-1] == "DELIVERED"
        assert live_frames[-1][0] == "order_terminal"
        assert live_frames[-1][1]["status"] == "DELIVERED"


# ---------------------------------------------------------------------------
# 10. Upstream LLM DomainError unwrapping inside MCP TaskGroup & Gemini helpers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_llm_domain_error_inside_mcp_bridge_unwraps_taskgroup_cleanly(
    live_app: FastAPI,
) -> None:
    class FailingLLMClient:
        async def stream_step(self, *, messages: list, tools: list):  # type: ignore[override]
            if False:
                yield  # pragma: no cover
            from app.services.errors import DomainError

            raise DomainError(
                "LLM provider error (404): Model retired",
                code="LLM_UPSTREAM_ERROR",
                status_code=502,
            )

    live_app.state.genie_agent = GenieAgent(llm_client=FailingLLMClient())
    token = await _mint_token(
        live_app, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
    )

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        json_resp = await ac.post(
            "/api/chat", headers=_headers(token), json={"message": "Hello Genie"}
        )
        assert json_resp.status_code == 502
        assert json_resp.json()["code"] == "LLM_UPSTREAM_ERROR"
        assert "Model retired" in json_resp.json()["detail"]

        sse_resp = await ac.post(
            "/api/chat/stream", headers=_headers(token), json={"message": "Hello Genie"}
        )
        assert sse_resp.status_code == 200
        frames = _parse_sse_frames(sse_resp.text)
        err_frames = [payload for evt, payload in frames if evt == "error"]
        assert len(err_frames) == 1
        assert err_frames[0]["code"] == "LLM_UPSTREAM_ERROR"
        assert "Model retired" in err_frames[0]["detail"]


def test_gemini_model_normalization_and_list_error_extraction() -> None:
    import httpx as _httpx
    from openai import NotFoundError

    from app.agent.llm_client import (
        _extract_upstream_error_message,
        _normalize_model_name,
    )

    assert (
        _normalize_model_name(
            "models/gemini-3.5-flash-lite",
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        )
        == "gemini-3.5-flash-lite"
    )

    list_body = [
        {
            "error": {
                "code": 404,
                "message": "This model models/gemini-2.5-flash is no longer available to new users.",
                "status": "NOT_FOUND",
            }
        }
    ]
    fake_resp = _httpx.Response(
        404,
        json=list_body,
        request=_httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
    )
    exc = NotFoundError("Error code: 404", response=fake_resp, body=list_body)
    assert "no longer available" in _extract_upstream_error_message(exc)


@pytest.mark.asyncio
async def test_llm_client_resets_pool_and_retries_on_mid_stream_disconnect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mid-stream httpx.RemoteProtocolError before first chunk resets pool & retries cleanly."""
    from types import SimpleNamespace

    import httpx as _httpx

    from app.agent.llm_client import OpenAICompatibleLLMClient
    from app.services.errors import DomainError

    client = OpenAICompatibleLLMClient(
        api_key="fake-key",
        base_url="https://example.invalid/v1",
        model="gemini-3.5-flash-lite",
    )

    reset_calls = 0
    open_calls = 0

    async def fake_reset() -> None:
        nonlocal reset_calls
        reset_calls += 1

    async def fake_sleep(_sec: float) -> None:
        return None

    async def fake_broken_stream():
        if False:
            yield  # pragma: no cover
        raise _httpx.RemoteProtocolError("peer closed connection without sending complete message body")

    async def fake_ok_stream():
        yield SimpleNamespace(
            usage=None,
            choices=[SimpleNamespace(delta=SimpleNamespace(content="Recovered!", tool_calls=None))],
        )
        yield SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=3, total_tokens=13),
            choices=[],
        )

    async def fake_open(_client: Any, _model: str, _kwargs: dict[str, Any]):
        nonlocal open_calls
        open_calls += 1
        return fake_broken_stream() if open_calls == 1 else fake_ok_stream()

    monkeypatch.setattr(client, "_get_client", lambda: object())
    monkeypatch.setattr(client, "_reset_client", fake_reset)
    monkeypatch.setattr(client, "_open_stream_for_model", fake_open)
    monkeypatch.setattr("app.agent.llm_client.asyncio.sleep", fake_sleep)

    items = [item async for item in client.stream_step(messages=[{"role": "user", "content": "hi"}], tools=[])]
    assert open_calls == 2
    assert reset_calls == 1
    assert any(isinstance(i, LLMTextDelta) and i.delta == "Recovered!" for i in items)
    final = next(i for i in items if isinstance(i, LLMStepComplete))
    assert final.content == "Recovered!"
    assert final.total_tokens == 13

    # If BOTH attempts drop mid-stream, raises clean 503 DomainError (never raw httpx 500)
    async def always_broken(_client: Any, _model: str, _kwargs: dict[str, Any]):
        return fake_broken_stream()

    monkeypatch.setattr(client, "_open_stream_for_model", always_broken)
    with pytest.raises(DomainError) as exc_info:
        _ = [item async for item in client.stream_step(messages=[{"role": "user", "content": "hi"}], tools=[])]
    assert exc_info.value.code == "LLM_CONNECTION_ERROR"
    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_post_place_order_llm_disconnect_returns_fallback_confirmation_not_error(
    live_app: FastAPI,
) -> None:
    """If LLM drops connection right after place_order commits, return 200 fallback confirmation."""
    from app.services.errors import DomainError

    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 600}
    )
    saved_conf: dict[str, str] = {}

    class DropAfterPlaceOrderLLM:
        async def stream_step(
            self,
            *,
            messages: list[dict[str, Any]],
            tools: list[dict[str, Any]],
        ) -> AsyncIterator[LLMStreamItem]:
            last = messages[-1]
            user_msgs = [m["content"] for m in messages if m["role"] == "user"]
            if len(user_msgs) == 1:
                if last["role"] == "user":
                    yield LLMStepComplete(
                        content="",
                        tool_calls=[_tool_call("t1_add", "add_to_cart", {"dish_id": "D0001", "quantity": 1})],
                    )
                    return
                payload = json.loads(last["content"])
                if "subtotal" in payload:
                    yield LLMStepComplete(
                        content="",
                        tool_calls=[_tool_call("t1_prev", "preview_order", {})],
                    )
                    return
                saved_conf["id"] = payload["confirmation_id"]
                yield LLMTextDelta(delta="Preview ready—reply yes to place.")
                yield LLMStepComplete(content="Preview ready—reply yes to place.")
                return

            # Turn 2: call place_order cleanly, then crash on Step 2 narration!
            if last["role"] == "user":
                yield LLMStepComplete(
                    content="",
                    tool_calls=[
                        _tool_call("t2_place", "place_order", {"confirmation_id": saved_conf["id"]})
                    ],
                )
                return

            raise DomainError(
                "Transient connection error during LLM stream: peer reset",
                code="LLM_CONNECTION_ERROR",
                status_code=503,
            )

    live_app.state.genie_agent = GenieAgent(llm_client=DropAfterPlaceOrderLLM())

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        t1 = await ac.post(
            "/api/chat",
            headers=_headers(token),
            json={"message": "Order D0001"},
        )
        assert t1.status_code == 200
        sid = t1.json()["session_id"]

        t2 = await ac.post(
            "/api/chat",
            headers=_headers(token),
            json={"session_id": sid, "message": "yes"},
        )
        assert t2.status_code == 200, t2.text
        body2 = t2.json()
        assert body2["latest_order"] is not None
        assert body2["latest_order"]["status"] == "PLACED"
        assert body2["latest_order"]["id"] in body2["reply"]
        assert body2["cart"]["item_count"] == 0
        assert body2["active_preview"] is None


@pytest.mark.asyncio
async def test_g2_new_session_orders_usual_and_blocks_after_profile_change(
    live_app: FastAPI, seeded_db: str
) -> None:
    """G2 end-to-end: past order feeds <past_order_preferences> in a new chat & re-validates safety."""
    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        peanut_dish = next(
            d
            for d in (
                await session.scalars(
                    select(Dish)
                    .join(Restaurant)
                    .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
                )
            ).all()
            if "peanut" in (d.allergens or [])
        )

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        # Place an initial order so preference memory is populated
        await ac.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": peanut_dish.id, "quantity": 1},
        )
        prev = (await ac.post("/api/orders/preview", headers=_headers(token))).json()
        await ac.post(
            "/api/orders",
            headers=_headers(token),
            json={"confirmation_id": prev["confirmation_id"]},
        )

        # Start a brand-new chat session and ask for "my usual"
        def _order_usual_handler(
            msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], step: int
        ) -> tuple[str, list[dict[str, Any]]]:
            if step == 1:
                return (
                    "",
                    [_tool_call("u_add", "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1})],
                )
            if step == 2:
                return ("", [_tool_call("u_prev", "preview_order", {})])
            return (f"Previewed your usual {peanut_dish.name}! Reply yes to place.", [])

        scripted_ok = ScriptedLLMClient(_order_usual_handler)
        live_app.state.genie_agent = GenieAgent(llm_client=scripted_ok)

        res1 = await ac.post(
            "/api/chat",
            headers=_headers(token),
            json={"message": "Order my usual"},
        )
        assert res1.status_code == 200
        sys_prompt_1 = scripted_ok.recorded_messages[0][0]["content"]
        assert peanut_dish.id in sys_prompt_1
        assert "SAFE & OPEN" in sys_prompt_1
        assert res1.json()["active_preview"] is not None

        # Clear cart and add peanut allergy to profile -> new chat sees UNAVAILABLE/BLOCKED
        await ac.delete("/api/cart", headers=_headers(token))
        await ac.patch(
            "/api/profile",
            headers=_headers(token),
            json={"allergens": ["peanut"]},
        )

        def _blocked_usual_handler(
            msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], step: int
        ) -> tuple[str, list[dict[str, Any]]]:
            if step == 1:
                return (
                    "",
                    [_tool_call("u_bad", "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1})],
                )
            return ("Your usual contains peanut which conflicts with your allergy.", [])

        scripted_blocked = ScriptedLLMClient(_blocked_usual_handler)
        live_app.state.genie_agent = GenieAgent(llm_client=scripted_blocked)

        res2 = await ac.post(
            "/api/chat",
            headers=_headers(token),
            json={"message": "Order my usual"},
        )
        assert res2.status_code == 200
        sys_prompt_2 = scripted_blocked.recorded_messages[0][0]["content"]
        assert "UNAVAILABLE/BLOCKED" in sys_prompt_2
        assert res2.json()["tool_calls"][0]["is_error"] is True
        assert res2.json()["tool_calls"][0]["error_code"] == "ALLERGEN_CONFLICT"
        assert res2.json()["cart"]["item_count"] == 0


@pytest.mark.asyncio
async def test_g3_sse_stream_emits_cancelled_terminal_event_mid_lifecycle(
    live_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """G3 live SSE stream pushes CANCELLED + order_terminal when an active order is cancelled."""
    settings = get_settings()
    monkeypatch.setattr(settings, "order_sse_poll_interval_sec", 0.05)

    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000}
    )

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        await ac.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": "D0001", "quantity": 1},
        )
        preview = (await ac.post("/api/orders/preview", headers=_headers(token))).json()
        placed = (
            await ac.post(
                "/api/orders",
                headers=_headers(token),
                json={"confirmation_id": preview["confirmation_id"]},
            )
        ).json()
        order_id = placed["id"]

        async def _cancel_shortly() -> None:
            await asyncio.sleep(0.12)
            resp = await ac.post(f"/api/orders/{order_id}/cancel", headers=_headers(token))
            assert resp.status_code == 200

        cancel_task = asyncio.create_task(_cancel_shortly())
        sse_resp = await ac.get(f"/api/orders/{order_id}/stream", headers=_headers(token))
        await cancel_task

        assert sse_resp.status_code == 200
        frames = _parse_sse_frames(sse_resp.text)
        statuses = [payload["status"] for evt, payload in frames if evt == "order_status"]
        assert statuses[0] == "PLACED"
        assert statuses[-1] == "CANCELLED"
        assert frames[-1][0] == "order_terminal"
        assert frames[-1][1]["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_truncated_llm_micro_reply_triggers_single_clean_retry(
    live_app: FastAPI,
) -> None:
    """Premature mid-sentence fragments (e.g. 'I noticed you') after tools retry once cleanly."""
    token = await _mint_token(
        live_app, {"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai", "budget": 600}
    )

    def _truncating_handler(
        msgs: list[dict[str, Any]], tools: list[dict[str, Any]], step: int
    ) -> tuple[str, list[dict[str, Any]]]:
        if step == 1:
            return (
                "",
                [_tool_call("s_safe", "search_restaurants", {"safe_only": True, "limit": 3})],
            )
        if step == 2:
            # Simulates Gemini terminating after 3 tokens mid-sentence
            return ("I noticed you", [])
        # Step 3 recovery call must have tools=[] and produce full helpful answer
        assert tools == []
        return (
            (
                "I cannot add prawn curry because shellfish is in your allergen profile. "
                "Instead, here are safe shellfish-free options open in Chennai right now!"
            ),
            [],
        )

    scripted = ScriptedLLMClient(_truncating_handler)
    live_app.state.genie_agent = GenieAgent(llm_client=scripted)

    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        resp = await ac.post(
            "/api/chat",
            headers=_headers(token),
            json={"message": "I want prawn curry"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert scripted.call_count == 3
        assert "shellfish" in body["reply"].lower()
        assert body["reply"].endswith("!")
        assert not body["reply"].startswith("I noticed you")
        assert body["cart"]["item_count"] == 0



