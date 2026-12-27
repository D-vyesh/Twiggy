"""Authentication, Email OTP, Google OAuth 2.0, and Dual-Pipeline Onboarding routes (M1)."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_bearer_token, get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import (
    AuthProvidersOut,
    AuthResponse,
    GoogleExchangeRequest,
    LoginRequest,
    OnboardingCompleteRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    ProfileExtractOut,
    ProfileExtractRequest,
    ProfileUpdateRequest,
    SignupOtpRequest,
    SignupOtpResponse,
    SignupRequest,
    UserProfileOut,
    VerifySignupOtpRequest,
)
from app.services.auth_service import (
    complete_user_onboarding,
    confirm_password_reset_otp,
    get_auth_providers_status,
    login_user,
    request_password_reset_otp,
    request_signup_otp,
    revoke_session_token,
    signup_user,
    update_user_profile,
    verify_signup_otp,
)
from app.services.google_oauth_service import (
    OAUTH_NONCE_COOKIE_NAME,
    OAUTH_STATE_TTL_MINUTES,
    exchange_google_code,
    handle_google_callback,
    infer_request_origin,
    is_https_request,
    start_google_oauth,
)
from app.services.profile_extractor_service import extract_profile_from_text

router = APIRouter(tags=["auth"])


@router.get("/api/auth/providers", response_model=AuthProvidersOut)
async def get_auth_providers() -> AuthProvidersOut:
    """Return available auth methods and OTP configuration for the SPA."""
    return get_auth_providers_status()


@router.post(
    "/api/auth/signup/request-otp",
    response_model=SignupOtpResponse,
    status_code=status.HTTP_200_OK,
)
async def signup_request_otp(
    payload: SignupOtpRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SignupOtpResponse:
    """Step 1 of zero-form email signup: send 6-digit OTP via Resend."""
    return await request_signup_otp(db, payload)


@router.post(
    "/api/auth/signup/verify-otp",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
async def signup_verify_otp(
    payload: VerifySignupOtpRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    """Step 2 of email signup: verify OTP and mint session token."""
    return await verify_signup_otp(db, payload)


@router.post("/api/auth/password-reset/request", response_model=PasswordResetResponse)
async def password_reset_request(
    payload: PasswordResetRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PasswordResetResponse:
    """Send 6-digit password reset OTP via Resend (uniform anti-enumeration response)."""
    return await request_password_reset_otp(db, payload)


@router.post("/api/auth/password-reset/confirm", response_model=AuthResponse)
async def password_reset_confirm(
    payload: PasswordResetConfirmRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    """Verify reset OTP, update password, revoke old sessions, and issue a fresh session."""
    return await confirm_password_reset_otp(db, payload)


@router.get("/api/auth/google/start")
async def google_oauth_start(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    origin: Annotated[str | None, Query()] = None,
) -> RedirectResponse:
    """Initiate Google OAuth 2.0 Authorization Code + PKCE flow."""
    inferred_origin = origin or infer_request_origin(
        request.headers,
        default_scheme=request.url.scheme,
    )
    auth_url, browser_nonce = await start_google_oauth(
        db,
        requested_origin=inferred_origin,
    )
    redirect = RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)
    is_https = is_https_request(request.headers, request_scheme=request.url.scheme)
    redirect.set_cookie(
        key=OAUTH_NONCE_COOKIE_NAME,
        value=browser_nonce,
        max_age=OAUTH_STATE_TTL_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/api/auth/google",
    )
    return redirect


@router.get("/api/auth/google/callback")
async def google_oauth_callback(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    code: Annotated[str | None, Query()] = None,
    state: Annotated[str | None, Query()] = None,
    error: Annotated[str | None, Query()] = None,
    twiggy_oauth_nonce: Annotated[str | None, Cookie(alias=OAUTH_NONCE_COOKIE_NAME)] = None,
) -> RedirectResponse:
    """Handle Google OAuth callback and redirect back to SPA with a 60s one-time code."""
    redirect_origin, exchange_code, err_code = await handle_google_callback(
        db,
        code=code,
        state=state,
        browser_nonce=twiggy_oauth_nonce,
        oauth_error=error,
    )
    if err_code or not exchange_code:
        qs = urlencode({"auth_error": err_code or "google_auth_failed"})
    else:
        qs = urlencode({"oauth_code": exchange_code})

    redirect = RedirectResponse(
        url=f"{redirect_origin.rstrip('/')}/?{qs}",
        status_code=status.HTTP_302_FOUND,
    )
    is_https = is_https_request(request.headers, request_scheme=request.url.scheme)
    redirect.delete_cookie(
        key=OAUTH_NONCE_COOKIE_NAME,
        path="/api/auth/google",
        httponly=True,
        samesite="lax",
        secure=is_https,
    )
    return redirect


@router.post("/api/auth/google/exchange", response_model=AuthResponse)
async def google_oauth_exchange(
    payload: GoogleExchangeRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    """Exchange a 60-second single-use OAuth code for a Twiggy Bearer session token."""
    return await exchange_google_code(db, payload.code)


@router.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    return await signup_user(db, payload)


@router.post("/api/auth/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    return await login_user(db, payload)


@router.post("/api/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    _current_user: Annotated[User, Depends(get_current_user)],
    token: Annotated[str, Depends(get_bearer_token)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await revoke_session_token(db, token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/auth/me", response_model=UserProfileOut)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserProfileOut:
    return UserProfileOut.model_validate(current_user)


@router.post("/api/profile/extract-from-text", response_model=ProfileExtractOut)
async def extract_profile_text(
    payload: ProfileExtractRequest,
    _current_user: Annotated[User, Depends(get_current_user)],
) -> ProfileExtractOut:
    """Extract structured food, health, allergy, and budget fields from a freeform paragraph."""
    return await extract_profile_from_text(payload.text)


@router.post("/api/profile/onboarding", response_model=UserProfileOut)
async def post_onboarding(
    payload: OnboardingCompleteRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserProfileOut:
    """Complete post-registration onboarding (City + Diet required) via AI or Manual pipeline."""
    return await complete_user_onboarding(db, current_user, payload)


@router.patch("/api/profile", response_model=UserProfileOut)
async def patch_profile(
    payload: ProfileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserProfileOut:
    return await update_user_profile(db, current_user, payload)
