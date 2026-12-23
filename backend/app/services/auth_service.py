"""Authentication, session token, user profile, and eval-token domain service (M1)."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings, normalize_city_coords
from app.db.models import SessionToken, User, utcnow
from app.schemas.auth import (
    AuthResponse,
    EvalTokenRequest,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileOut,
)
from app.services.errors import AuthError, ConflictError


def ensure_utc(dt: datetime) -> datetime:
    """Ensure datetimes read back from SQLite or Postgres are timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


async def issue_session_token(db: AsyncSession, user: User) -> str:
    """Mint a high-entropy bearer token and persist only its SHA-256 hash."""
    settings = get_settings()
    raw_token = secrets.token_urlsafe(32)
    expires_at = utcnow() + timedelta(days=settings.session_ttl_days)

    db.add(
        SessionToken(
            token_hash=hash_token(raw_token),
            user_id=user.id,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return raw_token


async def signup_user(db: AsyncSession, payload: SignupRequest) -> AuthResponse:
    existing = await db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise ConflictError(
            "An account with this email already exists.",
            code="EMAIL_ALREADY_EXISTS",
            details={"email": payload.email},
        )

    canonical_city, lat, lng = normalize_city_coords(payload.city)
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        city=canonical_city,
        address=payload.address.strip(),
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=list(payload.allergens),
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    await db.flush()

    raw_token = await issue_session_token(db, user)
    await db.commit()
    await db.refresh(user)
    return AuthResponse(token=raw_token, user=UserProfileOut.model_validate(user))


async def login_user(db: AsyncSession, payload: LoginRequest) -> AuthResponse:
    user = await db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AuthError("Invalid email or password.", code="INVALID_CREDENTIALS")

    raw_token = await issue_session_token(db, user)
    await db.commit()
    return AuthResponse(token=raw_token, user=UserProfileOut.model_validate(user))


async def revoke_session_token(db: AsyncSession, raw_token: str) -> None:
    await db.execute(delete(SessionToken).where(SessionToken.token_hash == hash_token(raw_token)))
    await db.commit()


async def resolve_user_by_token(db: AsyncSession, raw_token: str) -> User:
    token_row = await db.scalar(
        select(SessionToken)
        .options(selectinload(SessionToken.user))
        .where(SessionToken.token_hash == hash_token(raw_token))
    )
    if token_row is None or token_row.user is None:
        raise AuthError("Invalid or revoked bearer token.", code="INVALID_TOKEN")

    if token_row.expires_at is not None and ensure_utc(token_row.expires_at) <= utcnow():
        await db.delete(token_row)
        await db.commit()
        raise AuthError("Bearer token has expired.", code="TOKEN_EXPIRED")

    return token_row.user


async def update_user_profile(
    db: AsyncSession, user: User, payload: ProfileUpdateRequest
) -> UserProfileOut:
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.address is not None:
        user.address = payload.address.strip()
    if payload.city is not None:
        canonical_city, lat, lng = normalize_city_coords(payload.city)
        user.city = canonical_city
        if payload.lat is None and payload.lng is None:
            user.lat = lat
            user.lng = lng
    if payload.lat is not None:
        user.lat = payload.lat
    if payload.lng is not None:
        user.lng = payload.lng
    if payload.diet is not None:
        user.diet = payload.diet
    if payload.allergens is not None:
        user.allergens = list(payload.allergens)
    if payload.default_budget is not None:
        user.default_budget = payload.default_budget

    await db.commit()
    await db.refresh(user)
    return UserProfileOut.model_validate(user)


async def create_eval_user_and_token(db: AsyncSession, payload: EvalTokenRequest) -> str:
    """Create a brand-new isolated user for POST /api/eval/token and return its bearer token."""
    canonical_city, lat, lng = normalize_city_coords(payload.city)
    unique_suffix = uuid.uuid4().hex[:12]

    user = User(
        email=f"eval-{unique_suffix}@eval.twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(16)),
        name=f"Eval User {unique_suffix[:6]}",
        city=canonical_city,
        address=f"Central {canonical_city}, {canonical_city}",
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=list(payload.allergens),
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    await db.flush()

    raw_token = await issue_session_token(db, user)
    await db.commit()
    return raw_token
