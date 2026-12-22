"""Authentication and user profile routes (M1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_bearer_token, get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileOut,
)
from app.services.auth_service import (
    login_user,
    revoke_session_token,
    signup_user,
    update_user_profile,
)

router = APIRouter(tags=["auth"])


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


@router.patch("/api/profile", response_model=UserProfileOut)
async def patch_profile(
    payload: ProfileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserProfileOut:
    return await update_user_profile(db, current_user, payload)
