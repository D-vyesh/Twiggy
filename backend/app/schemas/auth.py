"""Pydantic v2 schemas for authentication, user profiles, and POST /api/eval/token."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.services.guardrails import CanonicalDiet, normalize_allergens, normalize_diet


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
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("diet", mode="before")
    @classmethod
    def validate_diet(cls, value: str) -> CanonicalDiet:
        return normalize_diet(str(value))

    @field_validator("allergens", mode="before")
    @classmethod
    def validate_allergens(cls, value: list[str] | None) -> list[str]:
        return normalize_allergens(value)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=2, max_length=64)
    address: str | None = Field(default=None, min_length=2, max_length=500)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: CanonicalDiet | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)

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
