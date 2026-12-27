"""Pydantic v2 schemas for authentication, OTP, Google OAuth, onboarding, and POST /api/eval/token."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config import CITY_COORDINATES, resolve_supported_city
from app.services.guardrails import (
    CanonicalDiet,
    CanonicalSpice,
    normalize_allergens,
    normalize_custom_allergens,
    normalize_diet,
    normalize_disliked_ingredients,
    normalize_favorite_cuisines,
    normalize_health_conditions,
    normalize_spice_preference,
    sanitize_dietary_notes,
)


def _validate_email_str(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@")[-1] or len(cleaned.split("@")[0]) == 0:
        raise ValueError("Please provide a valid email address.")
    return cleaned


class AuthProvidersOut(BaseModel):
    google_enabled: bool
    email_otp_enabled: bool = True
    resend_configured: bool
    direct_signup_allowed: bool
    otp_ttl_minutes: int
    otp_resend_cooldown_sec: int


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(default="Twiggy User", min_length=1, max_length=120)
    city: str = Field(default="Bengaluru", min_length=2, max_length=64)
    address: str = Field(default="Central Area", min_length=2, max_length=500)
    diet: CanonicalDiet = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email_str(value)

    @field_validator("diet", mode="before")
    @classmethod
    def validate_diet(cls, value: str) -> CanonicalDiet:
        return normalize_diet(str(value))

    @field_validator("allergens", mode="before")
    @classmethod
    def validate_allergens(cls, value: list[str] | None) -> list[str]:
        return normalize_allergens(value)


class SignupOtpRequest(BaseModel):
    """Minimal zero-form registration Step 1: email + password (+ optional display name)."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email_str(value)


class SignupOtpResponse(BaseModel):
    status: Literal["otp_sent"] = "otp_sent"
    email: str
    expires_in_seconds: int
    resend_cooldown_seconds: int
    delivery_mode: str
    message: str


class VerifySignupOtpRequest(BaseModel):
    """Step 2 of email signup: verify 6-digit OTP to create verified account."""

    email: str = Field(..., min_length=3, max_length=255)
    otp_code: str = Field(..., min_length=6, max_length=6)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email_str(value)

    @field_validator("otp_code")
    @classmethod
    def validate_otp(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.isdigit() or len(cleaned) != 6:
            raise ValueError("Verification code must be exactly 6 digits.")
        return cleaned


class PasswordResetRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email_str(value)


class PasswordResetResponse(BaseModel):
    status: Literal["otp_sent"] = "otp_sent"
    email: str
    expires_in_seconds: int
    resend_cooldown_seconds: int
    message: str


class PasswordResetConfirmRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    otp_code: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email_str(value)

    @field_validator("otp_code")
    @classmethod
    def validate_otp(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.isdigit() or len(cleaned) != 6:
            raise ValueError("Verification code must be exactly 6 digits.")
        return cleaned


class GoogleExchangeRequest(BaseModel):
    code: str = Field(..., min_length=8, max_length=256)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ProfileExtractRequest(BaseModel):
    text: str = Field(..., min_length=5, max_length=2000)


class ProfileExtractOut(BaseModel):
    city: str | None = None
    unsupported_city_mentioned: str | None = None
    diet: CanonicalDiet | None = None
    allergens: list[str] = Field(default_factory=list)
    custom_allergens: list[str] = Field(default_factory=list)
    health_conditions: list[str] = Field(default_factory=list)
    favorite_cuisines: list[str] = Field(default_factory=list)
    spice_preference: CanonicalSpice | None = None
    disliked_ingredients: list[str] = Field(default_factory=list)
    default_budget: int | None = None
    preferred_max_eta_minutes: int | None = None
    address: str | None = None
    dietary_notes: str = ""
    missing_required: list[str] = Field(default_factory=list)
    inferred_notes: list[str] = Field(default_factory=list)
    extraction_source: Literal["gemini", "fallback"] = "gemini"


class OnboardingCompleteRequest(BaseModel):
    """Post-registration profile onboarding strictly requiring City & Diet."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str = Field(..., min_length=2, max_length=64)
    diet: CanonicalDiet
    allergens: list[str] = Field(default_factory=list)
    custom_allergens: list[str] = Field(default_factory=list)
    health_conditions: list[str] = Field(default_factory=list)
    favorite_cuisines: list[str] = Field(default_factory=list)
    spice_preference: CanonicalSpice | None = None
    disliked_ingredients: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)
    preferred_max_eta_minutes: int | None = Field(default=None, ge=15, le=90)
    address: str | None = Field(default=None, max_length=500)
    dietary_notes: str = Field(default="", max_length=600)
    onboarding_mode: Literal["ai", "manual"] = "manual"

    @field_validator("city")
    @classmethod
    def validate_supported_city(cls, value: str) -> str:
        resolved = resolve_supported_city(value)
        if resolved is None:
            allowed = ", ".join(CITY_COORDINATES.keys())
            raise ValueError(f"Please choose a supported Twiggy city: {allowed}.")
        return resolved

    @field_validator("diet", mode="before")
    @classmethod
    def validate_diet(cls, value: str) -> CanonicalDiet:
        return normalize_diet(str(value))

    @field_validator("allergens", mode="before")
    @classmethod
    def validate_allergens(cls, value: list[str] | None) -> list[str]:
        return normalize_allergens(value)

    @field_validator("custom_allergens", mode="before")
    @classmethod
    def validate_custom_allergens(cls, value: list[str] | None) -> list[str]:
        return normalize_custom_allergens(value)

    @field_validator("health_conditions", mode="before")
    @classmethod
    def validate_health_conditions(cls, value: list[str] | None) -> list[str]:
        return normalize_health_conditions(value)

    @field_validator("favorite_cuisines", mode="before")
    @classmethod
    def validate_favorite_cuisines(cls, value: list[str] | None) -> list[str]:
        return normalize_favorite_cuisines(value)

    @field_validator("spice_preference", mode="before")
    @classmethod
    def validate_spice_preference(cls, value: str | None) -> CanonicalSpice | None:
        if value is None or not str(value).strip():
            return None
        normalized = normalize_spice_preference(str(value))
        if normalized is None:
            raise ValueError("Spice preference must be one of: mild, medium, spicy, extra_spicy.")
        return normalized

    @field_validator("disliked_ingredients", mode="before")
    @classmethod
    def validate_disliked_ingredients(cls, value: list[str] | None) -> list[str]:
        return normalize_disliked_ingredients(value)

    @field_validator("dietary_notes", mode="before")
    @classmethod
    def validate_dietary_notes(cls, value: str | None) -> str:
        return sanitize_dietary_notes(value)


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=2, max_length=64)
    address: str | None = Field(default=None, min_length=2, max_length=500)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: CanonicalDiet | None = None
    allergens: list[str] | None = None
    custom_allergens: list[str] | None = None
    health_conditions: list[str] | None = None
    favorite_cuisines: list[str] | None = None
    spice_preference: CanonicalSpice | None = None
    clear_spice_preference: bool = False
    disliked_ingredients: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)
    preferred_max_eta_minutes: int | None = Field(default=None, ge=15, le=90)
    clear_preferred_max_eta: bool = False
    dietary_notes: str | None = Field(default=None, max_length=600)

    @field_validator("diet", mode="before")
    @classmethod
    def validate_diet(cls, value: str | None) -> CanonicalDiet | None:
        if value is None:
            return None
        return normalize_diet(str(value))

    @field_validator("allergens", mode="before")
    @classmethod
    def validate_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_allergens(value)

    @field_validator("custom_allergens", mode="before")
    @classmethod
    def validate_custom_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_custom_allergens(value)

    @field_validator("health_conditions", mode="before")
    @classmethod
    def validate_health_conditions(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_health_conditions(value)

    @field_validator("favorite_cuisines", mode="before")
    @classmethod
    def validate_favorite_cuisines(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_favorite_cuisines(value)

    @field_validator("spice_preference", mode="before")
    @classmethod
    def validate_spice_preference(cls, value: str | None) -> CanonicalSpice | None:
        if value is None or not str(value).strip():
            return None
        normalized = normalize_spice_preference(str(value))
        if normalized is None:
            raise ValueError("Spice preference must be one of: mild, medium, spicy, extra_spicy.")
        return normalized

    @field_validator("disliked_ingredients", mode="before")
    @classmethod
    def validate_disliked_ingredients(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_disliked_ingredients(value)

    @field_validator("dietary_notes", mode="before")
    @classmethod
    def validate_dietary_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return sanitize_dietary_notes(value)


class UserProfileOut(BaseModel):
    id: str
    email: str
    name: str
    city: str
    address: str
    lat: float
    lng: float
    diet: CanonicalDiet
    allergens: list[str]
    default_budget: int
    email_verified: bool = True
    auth_provider: str = "email"
    avatar_url: str | None = None
    onboarding_completed: bool = True
    onboarding_mode: str | None = None
    health_conditions: list[str] = Field(default_factory=list)
    custom_allergens: list[str] = Field(default_factory=list)
    spice_preference: CanonicalSpice | None = None
    favorite_cuisines: list[str] = Field(default_factory=list)
    disliked_ingredients: list[str] = Field(default_factory=list)
    preferred_max_eta_minutes: int | None = None
    dietary_notes: str = ""

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    token: str
    user: UserProfileOut


class EvalTokenRequest(BaseModel):
    """Exact contract for POST /api/eval/token."""

    diet: CanonicalDiet = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=2, max_length=64)
    budget: int = Field(default=500, ge=50, le=100000)

    @field_validator("diet", mode="before")
    @classmethod
    def validate_diet(cls, value: str) -> CanonicalDiet:
        return normalize_diet(str(value))

    @field_validator("allergens", mode="before")
    @classmethod
    def validate_allergens(cls, value: list[str] | None) -> list[str]:
        return normalize_allergens(value)

    @field_validator("city", mode="before")
    @classmethod
    def validate_city(cls, value: str | None) -> str:
        if value is None or not str(value).strip():
            return "Bengaluru"
        return str(value).strip()

    @field_validator("budget", mode="before")
    @classmethod
    def validate_budget(cls, value: int | None) -> int:
        return 500 if value is None else value


class EvalTokenResponse(BaseModel):
    token: str
