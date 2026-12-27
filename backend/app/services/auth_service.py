"""Authentication, OTP verification, session tokens, onboarding & profile service (M1)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings, normalize_city_coords
from app.db.models import EmailOtpVerification, SessionToken, User, utcnow
from app.schemas.auth import (
    AuthProvidersOut,
    AuthResponse,
    EvalTokenRequest,
    LoginRequest,
    OnboardingCompleteRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    ProfileUpdateRequest,
    SignupOtpRequest,
    SignupOtpResponse,
    SignupRequest,
    UserProfileOut,
    VerifySignupOtpRequest,
)
from app.services.email_service import OtpPurpose, get_email_sender
from app.services.errors import AuthError, ConflictError, DomainError
from app.services.guardrails import (
    apply_health_condition_allergen_links,
    split_canonical_and_custom_allergens,
)


def ensure_utc(dt: datetime) -> datetime:
    """Ensure datetimes read back from SQLite or Postgres are timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash or not password_hash.startswith("$2"):
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _otp_hmac_key() -> bytes:
    settings = get_settings()
    secret_material = (
        settings.auth_otp_secret.strip()
        or settings.resend_api_key.strip()
        or settings.google_client_secret.strip()
        or "twiggy-genie-local-otp-hmac-key"
    )
    return secret_material.encode("utf-8")


def hash_otp(email: str, purpose: str, otp_code: str, salt: str) -> str:
    msg = f"{email.strip().lower()}|{purpose}|{salt}|{otp_code.strip()}".encode()
    return hmac.new(_otp_hmac_key(), msg, hashlib.sha256).hexdigest()


def _derive_display_name(email: str, explicit_name: str | None = None) -> str:
    if explicit_name and explicit_name.strip():
        return explicit_name.strip()[:120]
    prefix = email.split("@")[0].replace(".", " ").replace("_", " ").replace("-", " ")
    cleaned = " ".join(part.capitalize() for part in prefix.split() if part)
    return (cleaned or "Twiggy User")[:120]


def get_auth_providers_status() -> AuthProvidersOut:
    settings = get_settings()
    return AuthProvidersOut(
        google_enabled=settings.google_oauth_configured,
        email_otp_enabled=True,
        resend_configured=settings.resend_configured,
        direct_signup_allowed=settings.direct_signup_allowed,
        otp_ttl_minutes=settings.auth_otp_ttl_minutes,
        otp_resend_cooldown_sec=settings.auth_otp_resend_cooldown_sec,
    )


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


async def _enforce_otp_rate_limits(
    db: AsyncSession, *, email: str, purpose: OtpPurpose
) -> None:
    """Enforce per-email resend cooldown and hourly send cap."""
    settings = get_settings()
    now = utcnow()

    latest = await db.scalar(
        select(EmailOtpVerification)
        .where(
            EmailOtpVerification.email == email,
            EmailOtpVerification.purpose == purpose,
        )
        .order_by(EmailOtpVerification.created_at.desc())
        .limit(1)
    )
    if latest is not None:
        elapsed = (now - ensure_utc(latest.created_at)).total_seconds()
        cooldown = max(0, int(settings.auth_otp_resend_cooldown_sec))
        if elapsed < cooldown:
            retry_after = max(1, int(cooldown - elapsed))
            raise DomainError(
                f"Please wait {retry_after} seconds before requesting another verification code.",
                code="OTP_COOLDOWN",
                status_code=429,
                details={"retry_after_seconds": retry_after},
            )

    hour_ago = now - timedelta(hours=1)
    recent_count = (
        await db.scalar(
            select(func.count())
            .select_from(EmailOtpVerification)
            .where(
                EmailOtpVerification.email == email,
                EmailOtpVerification.purpose == purpose,
                EmailOtpVerification.created_at >= hour_ago,
            )
        )
        or 0
    )
    if int(recent_count) >= max(1, int(settings.auth_otp_hourly_limit)):
        raise DomainError(
            "Too many verification emails requested recently. Please wait and try again later.",
            code="OTP_RATE_LIMITED",
            status_code=429,
        )


async def _create_and_send_otp(
    db: AsyncSession,
    *,
    email: str,
    purpose: OtpPurpose,
    pending_payload: dict | None = None,
) -> tuple[EmailOtpVerification, str]:
    """Invalidate older active challenges, store a salted HMAC-hashed OTP, and send via Resend."""
    settings = get_settings()
    now = utcnow()
    ttl_minutes = max(1, int(settings.auth_otp_ttl_minutes))

    # Invalidate prior unconsumed OTPs for the same (email, purpose)
    active_rows = (
        await db.scalars(
            select(EmailOtpVerification).where(
                EmailOtpVerification.email == email,
                EmailOtpVerification.purpose == purpose,
                EmailOtpVerification.consumed_at.is_(None),
            )
        )
    ).all()
    for old_row in active_rows:
        old_row.consumed_at = now

    otp_code = f"{secrets.randbelow(1_000_000):06d}"
    salt = secrets.token_hex(16)
    challenge = EmailOtpVerification(
        email=email,
        purpose=purpose,
        otp_hash=hash_otp(email, purpose, otp_code, salt),
        otp_salt=salt,
        pending_payload=pending_payload,
        attempt_count=0,
        max_attempts=max(1, int(settings.auth_otp_max_attempts)),
        expires_at=now + timedelta(minutes=ttl_minutes),
    )
    db.add(challenge)
    await db.flush()

    sender = get_email_sender()
    try:
        await sender.send_otp_email(
            to_email=email,
            otp_code=otp_code,
            purpose=purpose,
            ttl_minutes=ttl_minutes,
            idempotency_key=f"twiggy-otp-{challenge.id}",
        )
    except Exception:
        await db.rollback()
        raise

    await db.commit()
    return challenge, sender.delivery_mode


async def _verify_active_otp(
    db: AsyncSession,
    *,
    email: str,
    purpose: OtpPurpose,
    otp_code: str,
) -> EmailOtpVerification:
    """Validate an active OTP challenge with attempt limits and constant-time digest checks."""
    challenge = await db.scalar(
        select(EmailOtpVerification)
        .where(
            EmailOtpVerification.email == email,
            EmailOtpVerification.purpose == purpose,
            EmailOtpVerification.consumed_at.is_(None),
        )
        .order_by(EmailOtpVerification.created_at.desc())
        .limit(1)
    )
    if challenge is None:
        raise DomainError(
            "No active verification code found. Please request a new code.",
            code="OTP_NOT_FOUND",
            status_code=400,
        )

    now = utcnow()
    if ensure_utc(challenge.expires_at) <= now:
        challenge.consumed_at = now
        await db.commit()
        raise DomainError(
            "This verification code has expired. Please request a new one.",
            code="OTP_EXPIRED",
            status_code=400,
        )

    if challenge.attempt_count >= challenge.max_attempts:
        challenge.consumed_at = now
        await db.commit()
        raise DomainError(
            "Too many incorrect attempts. Please request a new verification code.",
            code="OTP_TOO_MANY_ATTEMPTS",
            status_code=429,
        )

    expected_hash = hash_otp(email, purpose, otp_code, challenge.otp_salt)
    if not hmac.compare_digest(expected_hash, challenge.otp_hash):
        challenge.attempt_count += 1
        remaining = max(0, challenge.max_attempts - challenge.attempt_count)
        if remaining == 0:
            challenge.consumed_at = now
        await db.commit()
        if remaining == 0:
            raise DomainError(
                "Too many incorrect attempts. Please request a new verification code.",
                code="OTP_TOO_MANY_ATTEMPTS",
                status_code=429,
                details={"remaining_attempts": 0},
            )
        raise DomainError(
            f"Incorrect verification code. {remaining} attempt{'s' if remaining != 1 else ''} remaining.",
            code="INVALID_OTP",
            status_code=400,
            details={"remaining_attempts": remaining},
        )

    challenge.consumed_at = now
    await db.flush()
    return challenge


async def request_signup_otp(db: AsyncSession, payload: SignupOtpRequest) -> SignupOtpResponse:
    """Step 1 of zero-form email signup: validate credentials and email 6-digit OTP."""
    existing = await db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise ConflictError(
            "An account with this email already exists. Please sign in or continue with Google.",
            code="EMAIL_ALREADY_EXISTS",
            details={"email": payload.email},
        )

    await _enforce_otp_rate_limits(db, email=payload.email, purpose="signup")

    pending = {
        "password_hash": hash_password(payload.password),
        "name": _derive_display_name(payload.email, payload.name),
    }
    _, delivery_mode = await _create_and_send_otp(
        db,
        email=payload.email,
        purpose="signup",
        pending_payload=pending,
    )

    settings = get_settings()
    msg = (
        f"We sent a 6-digit verification code to {payload.email}."
        if delivery_mode == "resend"
        else f"Dev mode: 6-digit verification code for {payload.email} was logged to the backend console."
    )
    return SignupOtpResponse(
        email=payload.email,
        expires_in_seconds=settings.auth_otp_ttl_minutes * 60,
        resend_cooldown_seconds=settings.auth_otp_resend_cooldown_sec,
        delivery_mode=delivery_mode,
        message=msg,
    )


async def verify_signup_otp(db: AsyncSession, payload: VerifySignupOtpRequest) -> AuthResponse:
    """Step 2 of email signup: verify OTP, create verified User (onboarding_completed=False)."""
    challenge = await _verify_active_otp(
        db,
        email=payload.email,
        purpose="signup",
        otp_code=payload.otp_code,
    )
    pending = challenge.pending_payload or {}
    pw_hash = pending.get("password_hash")
    if not isinstance(pw_hash, str) or not pw_hash.startswith("$2"):
        raise DomainError(
            "Verification session is invalid. Please restart sign up.",
            code="OTP_SESSION_INVALID",
            status_code=400,
        )

    display_name = str(pending.get("name") or _derive_display_name(payload.email)).strip()[:120]
    canonical_city, lat, lng = normalize_city_coords(None)

    user = User(
        email=payload.email,
        password_hash=pw_hash,
        name=display_name,
        city=canonical_city,
        address=f"Central {canonical_city}",
        lat=lat,
        lng=lng,
        diet="veg",
        allergens=[],
        default_budget=500,
        is_eval_user=False,
        email_verified=True,
        auth_provider="email",
        onboarding_completed=False,
        onboarding_mode=None,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            "An account with this email already exists.",
            code="EMAIL_ALREADY_EXISTS",
            details={"email": payload.email},
        ) from exc

    raw_token = await issue_session_token(db, user)
    await db.commit()
    await db.refresh(user)
    return AuthResponse(token=raw_token, user=UserProfileOut.model_validate(user))


async def request_password_reset_otp(
    db: AsyncSession, payload: PasswordResetRequest
) -> PasswordResetResponse:
    """Send a 6-digit password-reset OTP without leaking whether the email exists."""
    settings = get_settings()
    user = await db.scalar(select(User).where(User.email == payload.email))
    if user is not None and not user.is_eval_user:
        await _enforce_otp_rate_limits(db, email=payload.email, purpose="password_reset")
        await _create_and_send_otp(
            db,
            email=payload.email,
            purpose="password_reset",
            pending_payload={"user_id": user.id},
        )

    return PasswordResetResponse(
        email=payload.email,
        expires_in_seconds=settings.auth_otp_ttl_minutes * 60,
        resend_cooldown_seconds=settings.auth_otp_resend_cooldown_sec,
        message=f"If an account exists for {payload.email}, a 6-digit reset code has been sent.",
    )


async def confirm_password_reset_otp(
    db: AsyncSession, payload: PasswordResetConfirmRequest
) -> AuthResponse:
    """Verify password-reset OTP, set new password, revoke old sessions, and sign user in."""
    await _verify_active_otp(
        db,
        email=payload.email,
        purpose="password_reset",
        otp_code=payload.otp_code,
    )

    user = await db.scalar(select(User).where(User.email == payload.email))
    if user is None:
        raise AuthError("Account not found.", code="INVALID_CREDENTIALS")

    user.password_hash = hash_password(payload.new_password)
    user.email_verified = True
    if user.google_sub:
        user.auth_provider = "both"
    elif not user.auth_provider:
        user.auth_provider = "email"

    # Revoke prior sessions on password reset for security
    await db.execute(delete(SessionToken).where(SessionToken.user_id == user.id))
    raw_token = await issue_session_token(db, user)
    await db.commit()
    await db.refresh(user)
    return AuthResponse(token=raw_token, user=UserProfileOut.model_validate(user))


async def signup_user(db: AsyncSession, payload: SignupRequest) -> AuthResponse:
    """Direct signup endpoint (auto-gated when email OTP verification is enforced)."""
    settings = get_settings()
    if not settings.direct_signup_allowed:
        raise DomainError(
            "Email verification via OTP is required. Use /api/auth/signup/request-otp first.",
            code="EMAIL_VERIFICATION_REQUIRED",
            status_code=403,
        )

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
        email_verified=True,
        auth_provider="email",
        onboarding_completed=True,
        onboarding_mode="manual",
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


async def complete_user_onboarding(
    db: AsyncSession, user: User, payload: OnboardingCompleteRequest
) -> UserProfileOut:
    """Persist required City + Diet and optional health/taste profile, completing onboarding."""
    if payload.name and payload.name.strip():
        user.name = payload.name.strip()

    canonical_city, lat, lng = normalize_city_coords(payload.city)
    user.city = canonical_city
    user.lat = lat
    user.lng = lng

    if payload.address and payload.address.strip():
        user.address = payload.address.strip()
    elif not user.address or user.address.startswith("Central "):
        user.address = f"Central {canonical_city}"

    user.diet = payload.diet

    # Merge any canonical allergens accidentally entered in custom_allergens and link medical conditions
    canonical_from_both, clean_custom = split_canonical_and_custom_allergens(
        list(payload.allergens) + list(payload.custom_allergens)
    )
    linked_allergens, _ = apply_health_condition_allergen_links(
        canonical_from_both, payload.health_conditions
    )
    user.allergens = linked_allergens
    user.custom_allergens = clean_custom
    user.health_conditions = list(payload.health_conditions)
    user.favorite_cuisines = list(payload.favorite_cuisines)
    user.spice_preference = payload.spice_preference
    user.disliked_ingredients = list(payload.disliked_ingredients)
    user.default_budget = payload.default_budget
    user.preferred_max_eta_minutes = payload.preferred_max_eta_minutes
    user.dietary_notes = payload.dietary_notes
    user.onboarding_completed = True
    user.onboarding_mode = payload.onboarding_mode

    await db.commit()
    await db.refresh(user)
    return UserProfileOut.model_validate(user)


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
    if payload.custom_allergens is not None:
        extra_canonical, clean_custom = split_canonical_and_custom_allergens(
            payload.custom_allergens
        )
        user.custom_allergens = clean_custom
        if extra_canonical:
            user.allergens = sorted(set(user.allergens or []).union(extra_canonical))
    if payload.health_conditions is not None:
        user.health_conditions = list(payload.health_conditions)
        linked_allergens, _ = apply_health_condition_allergen_links(
            user.allergens, user.health_conditions
        )
        user.allergens = linked_allergens
    if payload.favorite_cuisines is not None:
        user.favorite_cuisines = list(payload.favorite_cuisines)
    if payload.clear_spice_preference:
        user.spice_preference = None
    elif payload.spice_preference is not None:
        user.spice_preference = payload.spice_preference
    if payload.disliked_ingredients is not None:
        user.disliked_ingredients = list(payload.disliked_ingredients)
    if payload.default_budget is not None:
        user.default_budget = payload.default_budget
    if payload.clear_preferred_max_eta:
        user.preferred_max_eta_minutes = None
    elif payload.preferred_max_eta_minutes is not None:
        user.preferred_max_eta_minutes = payload.preferred_max_eta_minutes
    if payload.dietary_notes is not None:
        user.dietary_notes = payload.dietary_notes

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
        email_verified=True,
        auth_provider="email",
        onboarding_completed=True,
    )
    db.add(user)
    await db.flush()

    raw_token = await issue_session_token(db, user)
    await db.commit()
    return raw_token
