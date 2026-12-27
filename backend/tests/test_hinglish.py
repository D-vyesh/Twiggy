"""B2 Hinglish ordering tests: confirmation gate, guardrail aliases, prompt & multi-turn MCP flow."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.agent.llm_client import LLMStepComplete, LLMStreamItem, LLMTextDelta
from app.agent.orchestrator import GenieAgent, is_affirmative_confirmation
from app.main import create_app
from app.services.guardrails import normalize_allergens, normalize_diet

StepHandler = Callable[
    [list[dict[str, Any]], list[dict[str, Any]], int], tuple[str, list[dict[str, Any]]]
]


class ScriptedHinglishLLM:
    def __init__(self, handler: StepHandler) -> None:
        self._handler = handler
        self.recorded_messages: list[list[dict[str, Any]]] = []
        self.call_count = 0

    async def stream_step(
        self, *, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> AsyncIterator[LLMStreamItem]:
        self.call_count += 1
        snapshot = json.loads(json.dumps(messages))
        self.recorded_messages.append(snapshot)
        text, tool_calls = self._handler(snapshot, tools, self.call_count)
        if text:
            yield LLMTextDelta(delta=text)
        yield LLMStepComplete(
            content=text,
            tool_calls=tool_calls,
            prompt_tokens=100,
            completion_tokens=40,
            total_tokens=140,
        )


def _tc(call_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
    }


@pytest_asyncio.fixture
async def live_app(seeded_db: str) -> AsyncIterator[FastAPI]:
    app = create_app()
    started = asyncio.Event()
    stop = asyncio.Event()

    async def _runner() -> None:
        try:
            async with app.router.lifespan_context(app):
                started.set()
                await stop.wait()
        finally:
            started.set()

    task = asyncio.create_task(_runner())
    await started.wait()
    if task.done():
        task.result()
    try:
        yield app
    finally:
        stop.set()
        await task


@pytest.mark.parametrize(
    "phrase",
    [
        "haan",
        "haan ji",
        "Haan order kar do",
        "theek hai, confirm karo",
        "bilkul bhej do",
        "pakka mangwa lo",
        "chalo order karo",
    ],
)
def test_hinglish_affirmative_confirmations_accepted(phrase: str) -> None:
    assert is_affirmative_confirmation(phrase) is True


@pytest.mark.parametrize(
    "phrase",
    [
        "nahi, order mat kar do",
        "ji nahi",
        "ruko, do kar do",
        "do plate kar do",
        "2 kar do",
        "3 plate kar do",
        "char kar do",
        "kam mirchi kar do",
        "kam teekha kar do",
        "rehne do yaar",
        "paneer hatao aur dusra lagao",
        "ek aur add kar do",
        "haan par kam teekha badal do",
    ],
)
def test_hinglish_negations_and_edits_block_confirmation(phrase: str) -> None:
    assert is_affirmative_confirmation(phrase) is False


def test_hinglish_diet_and_allergen_alias_normalization() -> None:
    assert normalize_diet("Shakahari") == "veg"
    assert normalize_diet("shuddh shakahari") == "veg"
    assert normalize_diet("maansahari") == "nonveg"
    assert normalize_diet("andahari") == "eggetarian"

    assert normalize_allergens(["moongfali", "doodh", "kaju", "jhinga", "anda", "maida"]) == [
        "dairy",
        "egg",
        "gluten",
        "peanut",
        "shellfish",
        "tree_nut",
    ]


@pytest.mark.asyncio
async def test_hinglish_multiturn_order_edit_and_confirmation_flow_over_mcp(
    live_app: FastAPI,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=live_app), base_url="http://testserver"
    ) as ac:
        tok_resp = await ac.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 600},
        )
        assert tok_resp.status_code == 200
        token = tok_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        state: dict[str, str] = {}

        def _handler(
            msgs: list[dict[str, Any]], _tools: list[dict[str, Any]], _step: int
        ) -> tuple[str, list[dict[str, Any]]]:
            last = msgs[-1]
            user_msgs = [m["content"] for m in msgs if m["role"] == "user"]
            turn = len(user_msgs)

            if turn == 1:
                if last["role"] == "user":
                    return (
                        "",
                        [
                            _tc(
                                "h1_search",
                                "search_restaurants",
                                {
                                    "veg_only": True,
                                    "max_price": 300,
                                    "min_spice_level": 3,
                                    "max_eta_minutes": 30,
                                    "limit": 5,
                                },
                            )
                        ],
                    )
                payload = json.loads(last["content"])
                if "restaurants" in payload:
                    dish_id = payload["restaurants"][0]["matching_dishes"][0]["id"]
                    state["dish_id"] = dish_id
                    return ("", [_tc("h1_add", "add_to_cart", {"dish_id": dish_id, "quantity": 1})])
                if "subtotal" in payload:
                    return ("", [_tc("h1_prev", "preview_order", {})])
                state["conf_1"] = payload["confirmation_id"]
                return ("Cart preview ready hai! Order place karne ke liye 'haan' bolein.", [])

            if turn == 2:
                # "do kar do" -> edit quantity=2, must NOT place order
                if last["role"] == "user":
                    return (
                        "",
                        [
                            _tc(
                                "h2_edit",
                                "add_to_cart",
                                {"dish_id": state["dish_id"], "quantity": 2, "set_quantity": True},
                            )
                        ],
                    )
                payload = json.loads(last["content"])
                if "subtotal" in payload:
                    return ("", [_tc("h2_prev", "preview_order", {})])
                state["conf_2"] = payload["confirmation_id"]
                return ("Quantity 2 kar di hai! Confirm karne ke liye 'haan' bolein.", [])

            # Turn 3: "haan order kar do" -> places order with conf_2
            if last["role"] == "user":
                return ("", [_tc("h3_place", "place_order", {"confirmation_id": state["conf_2"]})])
            order_payload = json.loads(last["content"])
            return (f"Order {order_payload['id']} place ho gaya hai!", [])

        scripted = ScriptedHinglishLLM(_handler)
        live_app.state.genie_agent = GenieAgent(llm_client=scripted)

        t1 = (
            await ac.post(
                "/api/chat",
                headers=headers,
                json={"message": "Kuch teekha 300 ke andar jo 30 min mein aa jaye"},
            )
        ).json()
        assert "Bilingual English & Hinglish" in scripted.recorded_messages[0][0]["content"]
        assert t1["cart"]["item_count"] == 1
        assert t1["active_preview"] is not None
        sid = t1["session_id"]

        t2 = (
            await ac.post(
                "/api/chat",
                headers=headers,
                json={"session_id": sid, "message": "do kar do"},
            )
        ).json()
        assert t2["cart"]["item_count"] == 2
        assert t2["active_preview"]["confirmation_id"] == state["conf_2"]
        assert t2["latest_order"] is None

        t3 = (
            await ac.post(
                "/api/chat",
                headers=headers,
                json={"session_id": sid, "message": "haan order kar do"},
            )
        ).json()
        assert t3["latest_order"] is not None
        assert t3["latest_order"]["status"] == "PLACED"
        assert t3["latest_order"]["items"][0]["quantity"] == 2
        assert t3["cart"]["item_count"] == 0
