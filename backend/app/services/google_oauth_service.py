"""Google OAuth 2.0 (Authorization Code + PKCE + JWKS ID-Token verification) service."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
import time
from collections.abc import Mapping
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import OAuthExchangeCode, OAuthState, User, utcnow
from app.db.session import password_hash_is_nullable
from app.schemas.auth import AuthResponse, UserProfileOut
from app.services.auth_service import ensure_utc, hash_token, issue_session_token
from app.services.errors import AuthError, DomainError

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})

OAUTH_NONCE_COOKIE_NAME = "twiggy_oauth_nonce"
OAUTH_STATE_TTL_MINUTES = 10
OAUTH_EXCHANGE_TTL_SECONDS = 60
JWKS_CACHE_TTL_SECONDS = 3600

_jwks_cache: tuple[float, dict[str, Any]] | None = None
_custom_http_transport: httpx.AsyncBaseTransport | None = None


def set_google_oauth_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """Inject a mock httpx transport for offline pytest verification of Google OAuth."""
    global _custom_http_transport, _jwks_cache
    _custom_http_transport = transport
    _jwks_cache = None


def clear_google_jwks_cache() -> None:
    global _jwks_cache
    _jwks_cache = None


def _build_pkce_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _normalize_origin(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = raw.strip().rstrip("/")
    if not cleaned:
        return ""
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    return cleaned


def _normalize_host(raw: str | None) -> str:
    if not raw:
        return ""
    first = raw.split(",", 1)[0].strip()
    if not first or any(ch in first for ch in ("/", "\\", " ", "\r", "\n", "@")):
        return ""
    return first.lower()


def _mask_client_id(client_id: str) -> str:
    cleaned = client_id.strip()
    if len(cleaned) <= 18:
        return cleaned
    return f"{cleaned[:14]}...{cleaned[-10:]}"


def is_https_request(headers: Mapping[str, str], *, request_scheme: str = "http") -> bool:
    """Return True when the external client request uses HTTPS (reverse-proxy aware)."""
    fwd_proto = (headers.get("x-forwarded-proto") or "").split(",", 1)[0].strip().lower()
    if fwd_proto in {"http", "https"}:
        return fwd_proto == "https"
    return request_scheme.strip().lower() == "https"


def infer_request_origin(
    headers: Mapping[str, str],
    *,
    default_scheme: str = "http",
) -> str | None:
    """Infer the browser origin from request headers when `?origin=` is omitted.

    Top-level GET navigations do not send an `Origin` header, so we fall back cleanly
    to `Referer`, `X-Forwarded-Host` (set by Vite proxy & Vercel rewrites), or `Host`.
    The returned value is still strictly allowlisted by `resolve_oauth_origin()`.
    """
    for header_name in ("origin", "referer"):
        raw = (headers.get(header_name) or "").strip()
        if not raw:
            continue
        parsed = urlsplit(raw)
        if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
            return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"

    fwd_host = _normalize_host(headers.get("x-forwarded-host"))
    host = fwd_host or _normalize_host(headers.get("host"))
    if not host:
        return None
    scheme = "https" if is_https_request(headers, request_scheme=default_scheme) else "http"
    return f"{scheme}://{host}"


def resolve_oauth_origin(requested_origin: str | None) -> str:
    """Validate and resolve the frontend origin for OAuth callbacks & post-login redirect."""
    settings = get_settings()
    allowed = [
        _normalize_origin(origin)
        for origin in settings.allowed_oauth_origin_list
        if origin.strip()
    ]
    fallback = _normalize_origin(settings.public_app_url) or "http://localhost:5173"
    if requested_origin:
        cleaned = _normalize_origin(requested_origin)
        if cleaned in allowed:
            return cleaned
        if cleaned:
            logger.warning(
                "Google OAuth requested_origin=%r is not in ALLOWED_OAUTH_ORIGINS %s; "
                "falling back to %r",
                cleaned,
                allowed,
                fallback,
            )
    return fallback


def resolve_google_redirect_uri(origin: str) -> str:
    """Return the exact Google OAuth redirect_uri for the given validated frontend origin."""
    settings = get_settings()
    explicit = settings.google_redirect_uri.strip()
    if explicit:
        return explicit
    return f"{origin.rstrip('/')}/api/auth/google/callback"


def _make_async_client() -> httpx.AsyncClient:
    kwargs: dict[str, Any] = {"timeout": 12.0}
    if _custom_http_transport is not None:
        kwargs["transport"] = _custom_http_transport
    return httpx.AsyncClient(**kwargs)


async def _fetch_google_jwks(*, force_refresh: bool = False) -> dict[str, Any]:
    global _jwks_cache
    now = time.monotonic()
    if not force_refresh and _jwks_cache is not None and _jwks_cache[0] > now:
        return _jwks_cache[1]

    async with _make_async_client() as client:
        resp = await client.get(GOOGLE_JWKS_URL)
        resp.raise_for_status()
        jwks = resp.json()

    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise AuthError("Invalid Google JWKS payload.", code="GOOGLE_JWKS_ERROR")

    _jwks_cache = (now + JWKS_CACHE_TTL_SECONDS, jwks)
    return jwks


async def verify_google_id_token(id_token_str: str, *, expected_client_id: str) -> dict[str, Any]:
    """Cryptographically verify a Google OIDC id_token (RS256) against Google's rotating JWKS."""
    try:
        header = jwt.get_unverified_header(id_token_str)
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid Google ID token header.", code="GOOGLE_TOKEN_INVALID") from exc

    kid = header.get("kid")
    if not kid:
        raise AuthError("Google ID token missing key ID.", code="GOOGLE_TOKEN_INVALID")

    jwks = await _fetch_google_jwks(force_refresh=False)
    jwk_entry = next((k for k in jwks["keys"] if k.get("kid") == kid), None)
    if jwk_entry is None:
        jwks = await _fetch_google_jwks(force_refresh=True)
        jwk_entry = next((k for k in jwks["keys"] if k.get("kid") == kid), None)
    if jwk_entry is None:
        raise AuthError(
            "Unable to match Google ID token signing key.",
            code="GOOGLE_TOKEN_INVALID",
        )

    try:
        public_key = jwt.PyJWK.from_dict(jwk_entry).key
        claims = jwt.decode(
            id_token_str,
            key=public_key,
            algorithms=["RS256"],
            audience=expected_client_id,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise AuthError(
            f"Google ID token verification failed: {exc}",
            code="GOOGLE_TOKEN_INVALID",
        ) from exc

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise AuthError("Invalid Google ID token issuer.", code="GOOGLE_TOKEN_INVALID")
    if claims.get("email_verified") is not True:
        raise AuthError(
            "Your Google account email must be verified to sign in.",
            code="GOOGLE_EMAIL_UNVERIFIED",
        )
    if not str(claims.get("email") or "").strip():
        raise AuthError(
            "Google did not return an email address for this account.",
            code="GOOGLE_EMAIL_MISSING",
        )

    return claims


async def start_google_oauth(
    db: AsyncSession,
    *,
    requested_origin: str | None = None,
) -> tuple[str, str]:
    """Create PKCE + CSRF state and return (google_authorization_url, browser_nonce)."""
    settings = get_settings()
    if not settings.google_oauth_configured:
        raise DomainError(
            "Google Sign-In is not configured on this server yet.",
            code="GOOGLE_OAUTH_NOT_CONFIGURED",
            status_code=503,
        )

    origin = resolve_oauth_origin(requested_origin)
    redirect_uri = resolve_google_redirect_uri(origin)
    logger.info(
        "Starting Google OAuth flow: origin=%s redirect_uri=%s client_id=%s",
        origin,
        redirect_uri,
        _mask_client_id(settings.google_client_id),
    )

    raw_state = secrets.token_urlsafe(32)
    browser_nonce = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = _build_pkce_challenge(code_verifier)

    db.add(
        OAuthState(
            state_hash=hash_token(raw_state),
            code_verifier=code_verifier,
            nonce_hash=hash_token(browser_nonce),
            redirect_origin=origin,
            expires_at=utcnow() + timedelta(minutes=OAUTH_STATE_TTL_MINUTES),
        )
    )
    await db.commit()

    params = {
        "client_id": settings.google_client_id.strip(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": raw_state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", browser_nonce


async def handle_google_callback(
    db: AsyncSession,
    *,
    code: str | None,
    state: str | None,
    browser_nonce: str | None,
    oauth_error: str | None = None,
) -> tuple[str, str | None, str | None]:
    """Process Google OAuth callback.

    Returns `(redirect_origin, exchange_code, error_code)`.
    Never returns a raw bearer token in the redirect URL.
    """
    settings = get_settings()
    default_origin = resolve_oauth_origin(None)

    if oauth_error:
        # Look up origin from state if available without leaking details
        origin = default_origin
        if state:
            st_row = await db.get(OAuthState, hash_token(state))
            if st_row is not None:
                origin = st_row.redirect_origin
                st_row.consumed_at = utcnow()
                await db.commit()
        err_slug = "google_cancelled" if oauth_error == "access_denied" else "google_auth_failed"
        return origin, None, err_slug

    if not code or not state or not browser_nonce:
        return default_origin, None, "oauth_state_invalid"

    state_row = await db.get(OAuthState, hash_token(state))
    if state_row is None:
        return default_origin, None, "oauth_state_invalid"

    origin = state_row.redirect_origin
    if state_row.consumed_at is not None or ensure_utc(state_row.expires_at) <= utcnow():
        return origin, None, "oauth_state_expired"

    if not hmac.compare_digest(state_row.nonce_hash, hash_token(browser_nonce)):
        return origin, None, "oauth_state_invalid"

    # Consume state immediately so it cannot be replayed
    state_row.consumed_at = utcnow()
    await db.commit()

    if not settings.google_oauth_configured:
        return origin, None, "google_not_configured"

    redirect_uri = resolve_google_redirect_uri(origin)

    try:
        async with _make_async_client() as client:
            token_resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id.strip(),
                    "client_secret": settings.google_client_secret.strip(),
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                    "code_verifier": state_row.code_verifier,
                },
            )
    except httpx.HTTPError:
        logger.exception("Failed contacting Google token endpoint")
        return origin, None, "google_network_error"

    if token_resp.status_code >= 400:
        err_type = ""
        err_desc = ""
        try:
            err_body = token_resp.json()
            if isinstance(err_body, dict):
                err_type = str(err_body.get("error") or "").strip()
                err_desc = str(err_body.get("error_description") or "").strip()
        except ValueError:
            pass
        logger.warning(
            "Google token exchange rejected (status=%s error=%r description=%r redirect_uri=%s)",
            token_resp.status_code,
            err_type or None,
            err_desc or None,
            redirect_uri,
        )
        if err_type == "redirect_uri_mismatch":
            return origin, None, "google_redirect_uri_mismatch"
        return origin, None, "google_token_exchange_failed"

    token_payload = token_resp.json()
    id_token_str = token_payload.get("id_token")
    if not isinstance(id_token_str, str) or not id_token_str:
        return origin, None, "google_token_invalid"

    try:
        claims = await verify_google_id_token(
            id_token_str,
            expected_client_id=settings.google_client_id.strip(),
        )
    except AuthError as exc:
        logger.warning("Google ID token verification rejected: %s", exc.code)
        return origin, None, exc.code.lower()

    google_sub = str(claims["sub"]).strip()
    email = str(claims["email"]).strip().lower()
    display_name = str(claims.get("name") or email.split("@")[0]).strip()[:120] or "Twiggy User"
    avatar_url = str(claims.get("picture") or "").strip() or None

    user, is_new_user = await _upsert_google_user(
        db,
        google_sub=google_sub,
        email=email,
        name=display_name,
        avatar_url=avatar_url,
    )

    raw_exchange_code = secrets.token_urlsafe(32)
    db.add(
        OAuthExchangeCode(
            code_hash=hash_token(raw_exchange_code),
            user_id=user.id,
            is_new_user=is_new_user,
            expires_at=utcnow() + timedelta(seconds=OAUTH_EXCHANGE_TTL_SECONDS),
        )
    )
    await db.commit()
    return origin, raw_exchange_code, None


async def _upsert_google_user(
    db: AsyncSession,
    *,
    google_sub: str,
    email: str,
    name: str,
    avatar_url: str | None,
) -> tuple[User, bool]:
    """Find or safely create/link a User for a verified Google OAuth identity."""
    user = await db.scalar(select(User).where(User.google_sub == google_sub))
    if user is not None:
        if avatar_url and not user.avatar_url:
            user.avatar_url = avatar_url
        if not user.email_verified:
            user.email_verified = True
        has_pw = bool(user.password_hash and user.password_hash.startswith("$2"))
        expected_provider = "both" if has_pw else "google"
        if user.auth_provider != expected_provider:
            user.auth_provider = expected_provider
        await db.flush()
        return user, False

    existing_by_email = await db.scalar(select(User).where(User.email == email))
    if existing_by_email is not None:
        # Defense-in-depth against pre-hijacking: if an unverified password row ever existed,
        # wipe its unverified password before linking the Google-verified owner.
        if not existing_by_email.email_verified:
            existing_by_email.password_hash = None if password_hash_is_nullable() else "!OAUTH_ONLY!"
            existing_by_email.auth_provider = "google"
        else:
            has_pw = bool(
                existing_by_email.password_hash
                and existing_by_email.password_hash.startswith("$2")
            )
            existing_by_email.auth_provider = "both" if has_pw else "google"
        existing_by_email.google_sub = google_sub
        existing_by_email.email_verified = True
        if avatar_url and not existing_by_email.avatar_url:
            existing_by_email.avatar_url = avatar_url
        await db.flush()
        return existing_by_email, False

    new_user = User(
        email=email,
        password_hash=None if password_hash_is_nullable() else "!OAUTH_ONLY!",
        name=name,
        city="Bengaluru",
        address="Central Bengaluru",
        lat=12.9716,
        lng=77.5946,
        diet="veg",
        allergens=[],
        default_budget=500,
        is_eval_user=False,
        email_verified=True,
        auth_provider="google",
        google_sub=google_sub,
        avatar_url=avatar_url,
        onboarding_completed=False,
        onboarding_mode=None,
    )
    db.add(new_user)
    await db.flush()
    return new_user, True


async def exchange_google_code(db: AsyncSession, raw_code: str) -> AuthResponse:
    """Exchange a single-use 60-second OAuth exchange code for a normal Twiggy session."""
    cleaned = raw_code.strip()
    if not cleaned:
        raise AuthError("Missing OAuth exchange code.", code="INVALID_OAUTH_CODE")

    row = await db.get(OAuthExchangeCode, hash_token(cleaned))
    if row is None or row.consumed_at is not None:
        raise AuthError(
            "Invalid or already used Google sign-in code. Please try signing in again.",
            code="INVALID_OAUTH_CODE",
        )
    if ensure_utc(row.expires_at) <= utcnow():
        raise AuthError(
            "Google sign-in code expired. Please sign in with Google again.",
            code="EXPIRED_OAUTH_CODE",
        )

    user = await db.get(User, row.user_id)
    if user is None:
        raise AuthError("User account not found.", code="INVALID_OAUTH_CODE")

    row.consumed_at = utcnow()
    raw_token = await issue_session_token(db, user)
    await db.commit()
    await db.refresh(user)
    return AuthResponse(token=raw_token, user=UserProfileOut.model_validate(user))
