"""Pydantic v2 schemas for B4 time-of-day and live city weather suggestions."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MealSlot = Literal["breakfast", "lunch", "evening_snack", "dinner", "late_night"]
WeatherCategory = Literal["rainy", "hot", "cool", "pleasant"]


class WeatherSnapshotOut(BaseModel):
    """Current weather snapshot for a city (Open-Meteo with deterministic fallback)."""

    city: str
    temperature_c: float
    humidity_percent: int | None = None
    weather_code: int
    condition: str
    weather_category: WeatherCategory
    icon: Literal["sun", "rain", "cloud", "partly_cloudy", "moon"]
    source: Literal["open-meteo", "fallback"]


class SuggestedDishOut(BaseModel):
    """Guardrail-verified open dish recommended for current time-of-day and weather."""

    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    price: int
    eta_minutes: int
    rating: float
    reason_tag: str
    image_url: str = ""


class ContextualSuggestionsOut(BaseModel):
    """Full contextual suggestion bundle for Explore & Genie Chat (B4)."""

    city: str
    meal_slot: MealSlot
    meal_slot_label: str
    local_time_label: str
    weather: WeatherSnapshotOut
    headline: str
    reason: str
    suggested_cuisines: list[str] = Field(default_factory=list)
    suggested_dishes: list[SuggestedDishOut] = Field(default_factory=list)
    suggested_prompts: list[str] = Field(default_factory=list)
