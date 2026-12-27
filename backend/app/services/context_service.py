"""Time-of-day (IST) & live city weather recommendation service (B4).

Uses the keyless Open-Meteo Forecast API with an in-memory TTL cache and a fast
deterministic fallback so offline/CI environments and slow networks never block requests.
Every recommended dish is strictly checked against M5 diet, allergen, and open guardrails.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings, normalize_city_coords
from app.db.models import Restaurant, User
from app.schemas.suggestions import (
    ContextualSuggestionsOut,
    MealSlot,
    SuggestedDishOut,
    WeatherCategory,
    WeatherSnapshotOut,
)
from app.services.eta_service import compute_distance_and_travel, compute_eta_from_travel
from app.services.guardrails import check_diet_compatibility, find_allergen_conflicts

logger = logging.getLogger(__name__)

# Fixed IST (+05:30) avoids tzdata OS dependency on Windows while staying exact for India
IST = timezone(timedelta(hours=5, minutes=30))
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

_RAINY_WMO_CODES: frozenset[int] = frozenset(
    {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
)

_WMO_DESCRIPTIONS: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Misty",
    48: "Foggy",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Light rain",
    63: "Moderate rain",
    65: "Heavy rain",
    80: "Rain showers",
    81: "Heavy showers",
    82: "Violent showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Severe thunderstorm",
}

# Realistic seasonal fallback profiles per supported city if Open-Meteo is unreachable
_FALLBACK_CITY_WEATHER: dict[str, tuple[float, int, int]] = {
    # city: (temperature_c, humidity_percent, wmo_code)
    "Bengaluru": (24.0, 62, 2),
    "Mumbai": (29.5, 74, 2),
    "Delhi": (19.5, 58, 1),
    "Hyderabad": (27.0, 52, 0),
    "Pune": (25.0, 55, 2),
    "Chennai": (31.5, 72, 1),
}


@dataclass(frozen=True)
class _MealSlotProfile:
    slot: MealSlot
    label: str
    cuisines: tuple[str, ...]
    prefer_max_spice: int | None = None
    prefer_fast_eta: bool = False


_MEAL_SLOTS: dict[MealSlot, _MealSlotProfile] = {
    "breakfast": _MealSlotProfile(
        slot="breakfast",
        label="Morning Breakfast",
        cuisines=("South Indian", "Healthy", "Desserts"),
        prefer_max_spice=2,
        prefer_fast_eta=True,
    ),
    "lunch": _MealSlotProfile(
        slot="lunch",
        label="Afternoon Lunch",
        cuisines=("North Indian", "Biryani", "South Indian", "Healthy"),
    ),
    "evening_snack": _MealSlotProfile(
        slot="evening_snack",
        label="Evening Snacks",
        cuisines=("Street Food", "South Indian", "Chinese", "Desserts"),
        prefer_fast_eta=True,
    ),
    "dinner": _MealSlotProfile(
        slot="dinner",
        label="Dinner Picks",
        cuisines=("Biryani", "North Indian", "Chinese", "Seafood"),
    ),
    "late_night": _MealSlotProfile(
        slot="late_night",
        label="Late-Night Cravings",
        cuisines=("Biryani", "Street Food", "Chinese"),
        prefer_fast_eta=True,
    ),
}


# Per-city TTL cache: city_lower -> (expires_monotonic, WeatherSnapshotOut)
_weather_cache: dict[str, tuple[float, WeatherSnapshotOut]] = {}


def clear_weather_cache() -> None:
    """Clear the in-memory weather cache (used by automated tests)."""
    _weather_cache.clear()


def to_ist(now: datetime | None = None) -> datetime:
    base = now if now is not None else datetime.now(UTC)
    if base.tzinfo is None:
        base = base.replace(tzinfo=UTC)
    return base.astimezone(IST)


def get_meal_slot(now_ist: datetime) -> _MealSlotProfile:
    hour = now_ist.hour
    if 6 <= hour < 11:
        return _MEAL_SLOTS["breakfast"]
    if 11 <= hour < 16:
        return _MEAL_SLOTS["lunch"]
    if 16 <= hour < 19:
        return _MEAL_SLOTS["evening_snack"]
    if 19 <= hour < 23:
        return _MEAL_SLOTS["dinner"]
    return _MEAL_SLOTS["late_night"]


def classify_weather(
    weather_code: int,
    temperature_c: float,
    *,
    is_night: bool = False,
) -> tuple[WeatherCategory, str, Literal["sun", "rain", "cloud", "partly_cloudy", "moon"]]:
    condition = _WMO_DESCRIPTIONS.get(
        weather_code, "Rainy" if weather_code in _RAINY_WMO_CODES else "Partly cloudy"
    )
    if weather_code in _RAINY_WMO_CODES:
        return "rainy", condition, "rain"
    if temperature_c >= 32.0:
        return "hot", condition, "moon" if is_night else "sun"
    if temperature_c <= 21.0:
        return "cool", condition, "moon" if is_night else "cloud"
    icon: Literal["sun", "rain", "cloud", "partly_cloudy", "moon"] = (
        "moon" if is_night else ("sun" if weather_code in {0, 1} else "partly_cloudy")
    )
    return "pleasant", condition, icon


def _build_fallback_weather(city: str, now_ist: datetime) -> WeatherSnapshotOut:
    canonical_city, _, _ = normalize_city_coords(city)
    base_temp, humidity, code = _FALLBACK_CITY_WEATHER.get(canonical_city, (26.0, 60, 2))
    is_night = now_ist.hour >= 19 or now_ist.hour < 6
    adjusted_temp = round(base_temp - (2.0 if is_night else 0.0), 1)
    category, condition, icon = classify_weather(code, adjusted_temp, is_night=is_night)
    return WeatherSnapshotOut(
        city=canonical_city,
        temperature_c=adjusted_temp,
        humidity_percent=humidity,
        weather_code=code,
        condition=condition,
        weather_category=category,
        icon=icon,
        source="fallback",
    )


async def fetch_city_weather(
    city: str,
    *,
    now: datetime | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> WeatherSnapshotOut:
    """Fetch live city weather via Open-Meteo with TTL cache and deterministic fallback."""
    settings = get_settings()
    now_ist = to_ist(now)
    canonical_city, lat, lng = normalize_city_coords(city)
    cache_key = canonical_city.lower()
    is_night = now_ist.hour >= 19 or now_ist.hour < 6

    cached = _weather_cache.get(cache_key)
    if cached is not None and cached[0] > time.monotonic():
        return cached[1]

    if not settings.weather_fetch_enabled:
        return _build_fallback_weather(canonical_city, now_ist)

    params = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lng:.4f}",
        "current": "temperature_2m,relative_humidity_2m,weather_code",
        "timezone": "Asia/Kolkata",
    }

    try:
        if http_client is not None:
            resp = await http_client.get(OPEN_METEO_URL, params=params, timeout=2.5)
        else:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(OPEN_METEO_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()
        current = payload.get("current") or {}
        temp_c = round(float(current["temperature_2m"]), 1)
        code = int(current.get("weather_code", 2))
        raw_humidity = current.get("relative_humidity_2m")
        humidity = round(float(raw_humidity)) if raw_humidity is not None else None
        category, condition, icon = classify_weather(code, temp_c, is_night=is_night)
        snapshot = WeatherSnapshotOut(
            city=canonical_city,
            temperature_c=temp_c,
            humidity_percent=humidity,
            weather_code=code,
            condition=condition,
            weather_category=category,
            icon=icon,
            source="open-meteo",
        )
        _weather_cache[cache_key] = (
            time.monotonic() + max(60, int(settings.weather_cache_ttl_sec)),
            snapshot,
        )
        return snapshot
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        logger.debug("Open-Meteo lookup failed for %s (%s); using fallback.", canonical_city, exc)
        fallback = _build_fallback_weather(canonical_city, now_ist)
        # Cache fallback briefly (60s) to avoid hammering an unreachable upstream
        _weather_cache[cache_key] = (time.monotonic() + 60.0, fallback)
        return fallback


def _weather_craving_preferences(
    weather: WeatherSnapshotOut, meal: _MealSlotProfile
) -> tuple[list[str], int | None, int | None, str, str]:
    """Combine weather + IST meal slot into ranked cuisines, spice targets, headline & reason."""
    cuisines: list[str] = []
    min_spice: int | None = None
    max_spice: int | None = meal.prefer_max_spice

    if weather.weather_category == "rainy":
        weather_cuisines = ["Street Food", "Biryani", "North Indian", "Chinese"]
        min_spice = 3
        max_spice = None
        headline = f"Rainy {weather.city} · Hot & Spicy {meal.label}"
        reason = (
            f"It's {weather.temperature_c:.0f}°C with {weather.condition.lower()} in {weather.city} — "
            "perfect weather for hot, comforting spicy dishes."
        )
    elif weather.weather_category == "hot":
        weather_cuisines = ["Healthy", "Desserts", "South Indian"]
        max_spice = 2
        headline = f"Beat the {weather.temperature_c:.0f}°C Heat · Light {meal.label}"
        reason = (
            f"Warm {weather.temperature_c:.0f}°C weather in {weather.city} — "
            "stick to light, refreshing, and low-spice favorites."
        )
    elif weather.weather_category == "cool":
        weather_cuisines = ["North Indian", "Biryani", "Chinese", "South Indian"]
        min_spice = 2
        headline = f"Cool {weather.temperature_c:.0f}°C {weather.city} · Warm {meal.label}"
        reason = (
            f"Crisp {weather.temperature_c:.0f}°C weather in {weather.city} — "
            "great time for warm, hearty meals."
        )
    else:
        weather_cuisines = list(meal.cuisines)
        headline = f"{meal.label} in {weather.city} · {weather.temperature_c:.0f}°C"
        reason = (
            f"Pleasant {weather.temperature_c:.0f}°C ({weather.condition.lower()}) in {weather.city} — "
            f"curated for {meal.label.lower()}."
        )

    for c in [*weather_cuisines, *meal.cuisines]:
        if c not in cuisines:
            cuisines.append(c)

    return cuisines[:4], min_spice, max_spice, headline, reason


async def get_contextual_suggestions(
    db: AsyncSession,
    user: User,
    *,
    city: str | None = None,
    now: datetime | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> ContextualSuggestionsOut:
    """Compute time-of-day + live weather suggestions strictly respecting M5 guardrails."""
    now_ist = to_ist(now)
    target_city, user_lat, user_lng = normalize_city_coords(city or user.city)
    if city is None or city.strip().lower() == user.city.strip().lower():
        user_lat, user_lng = user.lat, user.lng

    meal = get_meal_slot(now_ist)
    weather = await fetch_city_weather(target_city, now=now_ist, http_client=http_client)
    cuisines, min_spice, max_spice, headline, reason = _weather_craving_preferences(weather, meal)

    restaurants = list(
        (
            await db.scalars(
                select(Restaurant)
                .options(selectinload(Restaurant.dishes))
                .where(
                    func.lower(Restaurant.city) == target_city.lower(),
                    Restaurant.is_open.is_(True),
                )
            )
        ).all()
    )

    cuisine_rank = {c.lower(): idx for idx, c in enumerate(cuisines)}
    user_fav_cuisines = {c.lower() for c in (getattr(user, "favorite_cuisines", None) or [])}
    user_health = set(getattr(user, "health_conditions", None) or [])
    user_custom_allergens = getattr(user, "custom_allergens", None) or []
    user_spice = getattr(user, "spice_preference", None)
    user_max_eta = getattr(user, "preferred_max_eta_minutes", None)
    scored_candidates: list[tuple[float, SuggestedDishOut]] = []

    for rest in restaurants:
        _, travel_mins = compute_distance_and_travel(user_lat, user_lng, rest.lat, rest.lng)
        rest_cuisine_lower = rest.cuisine.lower()
        c_idx = cuisine_rank.get(rest_cuisine_lower)

        for dish in rest.dishes:
            diet_ok, _ = check_diet_compatibility(user.diet, dish)
            if not diet_ok:
                continue
            if find_allergen_conflicts(
                user.allergens, dish, custom_allergens=user_custom_allergens
            ):
                continue

            eta = compute_eta_from_travel(dish.prep_minutes, travel_mins)
            score = dish.rating * 0.5 + rest.rating * 0.3

            tag = meal.label
            if c_idx is not None:
                score += 4.0 - (c_idx * 0.6)
                tag = f"{weather.condition} · {rest.cuisine}"
            if rest_cuisine_lower in user_fav_cuisines:
                score += 1.5
                if c_idx is None:
                    tag = f"Favorite · {rest.cuisine}"
            if "diabetes" in user_health and rest_cuisine_lower == "desserts":
                score -= 3.5
            if "diabetes" in user_health and rest_cuisine_lower == "healthy":
                score += 1.2
            if ("gerd_acidity" in user_health or user_spice == "mild") and dish.spice_level <= 2:
                score += 1.1
            elif ("gerd_acidity" in user_health or user_spice == "mild") and dish.spice_level >= 4:
                score -= 2.0
            elif user_spice in {"spicy", "extra_spicy"} and dish.spice_level >= 3:
                score += 1.0
            if min_spice is not None and dish.spice_level >= min_spice:
                score += 1.6
                if weather.weather_category == "rainy":
                    tag = "Rainy-day spicy pick"
            elif max_spice is not None and dish.spice_level <= max_spice:
                score += 1.4
                if weather.weather_category == "hot":
                    tag = "Light & cooling"
                elif meal.slot == "breakfast":
                    tag = "Light morning pick"

            if dish.price <= user.default_budget:
                score += 1.1
            if (meal.prefer_fast_eta and eta <= 30) or (
                user_max_eta is not None and eta <= user_max_eta
            ):
                score += 1.0

            scored_candidates.append(
                (
                    score,
                    SuggestedDishOut(
                        dish_id=dish.id,
                        dish_name=dish.name,
                        restaurant_id=rest.id,
                        restaurant_name=rest.name,
                        cuisine=rest.cuisine,
                        veg_type=dish.veg_type,
                        jain_friendly=dish.jain_friendly,
                        spice_level=dish.spice_level,
                        price=dish.price,
                        eta_minutes=eta,
                        rating=dish.rating,
                        reason_tag=tag,
                        image_url=dish.image_url or "",
                    ),
                )
            )

    scored_candidates.sort(key=lambda pair: (-pair[0], pair[1].eta_minutes, pair[1].price))

    # Pick up to 4 diverse safe dishes (max 1 per restaurant)
    suggested_dishes: list[SuggestedDishOut] = []
    seen_restaurants: set[str] = set()
    for _, item in scored_candidates:
        if item.restaurant_id in seen_restaurants:
            continue
        seen_restaurants.add(item.restaurant_id)
        suggested_dishes.append(item)
        if len(suggested_dishes) >= 4:
            break

    top_cuisine = cuisines[0] if cuisines else "Indian"
    prompt_1 = (
        f"Suggest something good for {weather.condition.lower()} {meal.label.lower()} "
        f"in {target_city} under ₹{user.default_budget}"
    )
    if weather.weather_category == "rainy":
        prompt_2 = f"Order something hot and spicy under ₹{user.default_budget} for this rainy weather"
    elif weather.weather_category == "hot":
        prompt_2 = f"Order something light and refreshing under ₹{user.default_budget} to beat the heat"
    else:
        prompt_2 = f"Order top-rated {top_cuisine} for {meal.label.lower()} under ₹{user.default_budget}"

    hour_12 = now_ist.strftime("%I:%M %p IST").lstrip("0")
    return ContextualSuggestionsOut(
        city=target_city,
        meal_slot=meal.slot,
        meal_slot_label=meal.label,
        local_time_label=hour_12,
        weather=weather,
        headline=headline,
        reason=reason,
        suggested_cuisines=cuisines,
        suggested_dishes=suggested_dishes,
        suggested_prompts=[prompt_1, prompt_2],
    )


async def get_prompt_weather_context(user: User, *, now: datetime | None = None) -> str:
    """Compact 3-line IST time & weather block for Genie's system prompt (non-blocking)."""
    now_ist = to_ist(now)
    meal = get_meal_slot(now_ist)
    weather = await fetch_city_weather(user.city, now=now_ist)
    cuisines, _, _, headline, reason = _weather_craving_preferences(weather, meal)
    time_str = now_ist.strftime("%I:%M %p IST").lstrip("0")
    return (
        f"Local Time: {time_str} ({meal.label})\n"
        f"Current Weather in {weather.city}: {weather.temperature_c:.0f}°C, {weather.condition} "
        f"({weather.weather_category})\n"
        f"Contextual Craving Cue: {headline} — {reason} Recommended cuisines: {', '.join(cuisines)}."
    )
