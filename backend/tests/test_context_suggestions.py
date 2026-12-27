"""B4 Time-of-day (IST) & live weather contextual suggestion tests."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Dish, Restaurant
from app.db.session import get_session_factory
from app.services.context_service import (
    clear_weather_cache,
    fetch_city_weather,
    get_meal_slot,
    to_ist,
)


@pytest.mark.parametrize(
    ("ist_hour", "expected_slot"),
    [
        (8, "breakfast"),
        (13, "lunch"),
        (17, "evening_snack"),
        (20, "dinner"),
        (1, "late_night"),
        (23, "late_night"),
    ],
)
def test_ist_meal_slot_classification(ist_hour: int, expected_slot: str) -> None:
    # IST = UTC + 5:30 -> construct UTC time matching target IST hour
    utc_dt = datetime(2026, 12, 27, 0, 0, tzinfo=UTC)
    ist_dt = to_ist(utc_dt).replace(hour=ist_hour, minute=15)
    assert get_meal_slot(ist_dt).slot == expected_slot


@pytest.mark.asyncio
async def test_open_meteo_fetch_classification_cache_and_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "weather_fetch_enabled", True)
    clear_weather_cache()

    calls = 0

    def _rainy_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "current": {
                    "temperature_2m": 22.4,
                    "relative_humidity_2m": 88,
                    "weather_code": 63,
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_rainy_handler)) as mock_http:
        w1 = await fetch_city_weather("Bengaluru", http_client=mock_http)
        w2 = await fetch_city_weather("Bengaluru", http_client=mock_http)

    assert calls == 1  # second call served from TTL cache
    assert w1.source == "open-meteo"
    assert w1.weather_category == "rainy"
    assert w1.condition == "Moderate rain"
    assert w1.icon == "rain"
    assert w2.temperature_c == 22.4

    # Hot weather classification
    clear_weather_cache()

    def _hot_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"current": {"temperature_2m": 36.2, "relative_humidity_2m": 42, "weather_code": 0}},
        )

    noon_ist = to_ist(datetime(2026, 12, 27, 7, 0, tzinfo=UTC))  # 12:30 PM IST
    async with httpx.AsyncClient(transport=httpx.MockTransport(_hot_handler)) as mock_http:
        hot = await fetch_city_weather("Chennai", now=noon_ist, http_client=mock_http)
    assert hot.weather_category == "hot"
    assert hot.icon == "sun"

    # Network failure falls back gracefully without crashing
    clear_weather_cache()

    def _error_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("simulated timeout")

    async with httpx.AsyncClient(transport=httpx.MockTransport(_error_handler)) as mock_http:
        fallback = await fetch_city_weather("Delhi", now=noon_ist, http_client=mock_http)
    assert fallback.source == "fallback"
    assert fallback.city == "Delhi"
    assert fallback.weather_category == "cool"


@pytest.mark.asyncio
async def test_context_suggestions_endpoint_strictly_enforces_guardrails(
    client: AsyncClient, seeded_db: str
) -> None:
    tok_resp = await client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["peanut", "dairy"], "city": "Bengaluru", "budget": 500},
    )
    assert tok_resp.status_code == 200
    headers = {"Authorization": f"Bearer {tok_resp.json()['token']}"}

    resp = await client.get("/api/suggestions/context", headers=headers)
    assert resp.status_code == 200
    body = resp.json()

    assert body["city"] == "Bengaluru"
    assert body["meal_slot"] in {"breakfast", "lunch", "evening_snack", "dinner", "late_night"}
    assert body["weather"]["city"] == "Bengaluru"
    assert len(body["suggested_cuisines"]) >= 1
    assert len(body["suggested_prompts"]) >= 2

    # Ground-truth DB check: every suggested dish MUST be open, Jain-friendly veg, and allergen-free
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        for item in body["suggested_dishes"]:
            dish = await session.scalar(select(Dish).where(Dish.id == item["dish_id"]))
            rest = await session.scalar(
                select(Restaurant).where(Restaurant.id == item["restaurant_id"])
            )
            assert dish is not None and rest is not None
            assert rest.is_open is True
            assert rest.city == "Bengaluru"
            assert dish.veg_type == "veg"
            assert dish.jain_friendly is True
            assert "peanut" not in (dish.allergens or [])
            assert "dairy" not in (dish.allergens or [])

    # City override parameter works cleanly too
    mumbai_resp = await client.get("/api/suggestions/context?city=Mumbai", headers=headers)
    assert mumbai_resp.status_code == 200
    assert mumbai_resp.json()["city"] == "Mumbai"
