"""Application settings and domain constants."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]

# Approximate city centers for realistic distance-based ETA when only city is provided
CITY_COORDINATES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
}

DEFAULT_CITY = "Bengaluru"


class Settings(BaseSettings):
    """Typed environment settings loaded from root or backend .env."""

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Default local zero-config SQLite file inside backend/
    database_url: str = f"sqlite+aiosqlite:///{(BACKEND_ROOT / 'twiggy.db').as_posix()}"

    # LLM provider config (OpenAI-compatible: Gemini, Groq, OpenRouter)
    llm_provider: str = "gemini"
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str = ""
    llm_model: str = "gemini-3.5-flash-lite"
    llm_temperature: float = 0.2

    # Genie agent & MCP bridge settings
    agent_max_steps: int = 10
    agent_history_limit: int = 16
    mcp_server_url: str = ""
    order_sse_poll_interval_sec: float = 1.5

    # B4 Contextual weather & time-of-day suggestion settings (Open-Meteo, no API key required)
    weather_fetch_enabled: bool = True
    weather_cache_ttl_sec: int = 900

    # Guardrail & confirmation settings
    session_ttl_days: int = 45
    confirmation_ttl_minutes: int = 10
    high_value_order_threshold: int = 2000

    # Deterministic order lifecycle simulator thresholds (seconds since placed_at)
    order_stage_accepted_sec: int = 15
    order_stage_preparing_sec: int = 40
    order_stage_out_for_delivery_sec: int = 80
    order_stage_delivered_sec: int = 120

    # Dataset & production single-origin SPA / startup seeding settings
    data_dir: Path = REPO_ROOT / "data"
    frontend_dist_dir: Path = REPO_ROOT / "frontend" / "dist"
    serve_frontend: bool = True
    auto_seed_on_startup: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def normalize_city_coords(city: str | None) -> tuple[str, float, float]:
    """Return canonical city name and default (lat, lng) coordinates."""
    if city:
        cleaned = city.strip().lower()
        for canonical, coords in CITY_COORDINATES.items():
            if canonical.lower() == cleaned:
                return canonical, coords[0], coords[1]
    lat, lng = CITY_COORDINATES[DEFAULT_CITY]
    return DEFAULT_CITY, lat, lng
