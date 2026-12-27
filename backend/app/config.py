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

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "bom": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "delhi ncr": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "pune": "Pune",
    "poona": "Pune",
    "chennai": "Chennai",
    "madras": "Chennai",
}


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
    public_app_url: str = "http://localhost:5173"
    allowed_oauth_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000,"
        "https://twiggy.divyesh.site,https://ttwiggy.divyesh.site"
    )

    # Google OAuth 2.0 (Authorization Code + PKCE)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""

    # Resend transactional email OTP settings
    resend_api_key: str = ""
    resend_from_email: str = "Twiggy Genie <onboarding@resend.dev>"
    auth_otp_ttl_minutes: int = 10
    auth_otp_resend_cooldown_sec: int = 60
    auth_otp_max_attempts: int = 5
    auth_otp_hourly_limit: int = 6
    auth_otp_secret: str = ""
    auth_allow_direct_signup: bool | None = None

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

    @property
    def allowed_oauth_origin_list(self) -> list[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.allowed_oauth_origins.split(",")
            if origin.strip()
        ]
        pub = self.public_app_url.strip().rstrip("/")
        if pub and pub not in origins:
            origins.insert(0, pub)
        return origins

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    @property
    def resend_configured(self) -> bool:
        return bool(self.resend_api_key.strip())

    @property
    def direct_signup_allowed(self) -> bool:
        if self.auth_allow_direct_signup is not None:
            return self.auth_allow_direct_signup
        if self.resend_configured:
            return False
        return self.app_env.strip().lower() not in {"staging", "production"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


def resolve_supported_city(city: str | None) -> str | None:
    """Resolve a city name or common Indian alias into one of Twiggy's 6 supported cities."""
    if not city:
        return None
    cleaned = " ".join(city.strip().lower().replace(",", " ").split())
    if not cleaned:
        return None
    if cleaned in CITY_ALIASES:
        return CITY_ALIASES[cleaned]
    for canonical in CITY_COORDINATES:
        if canonical.lower() == cleaned:
            return canonical
    return None


def normalize_city_coords(city: str | None) -> tuple[str, float, float]:
    """Return canonical city name and default (lat, lng) coordinates."""
    canonical = resolve_supported_city(city)
    if canonical is not None:
        lat, lng = CITY_COORDINATES[canonical]
        return canonical, lat, lng
    lat, lng = CITY_COORDINATES[DEFAULT_CITY]
    return DEFAULT_CITY, lat, lng
