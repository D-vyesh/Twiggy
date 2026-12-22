"""Shared FastAPI dependencies for per-user bearer token authentication."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.db.session import get_db
from app.services.auth_service import resolve_user_by_token
from app.services.errors import AuthError


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise AuthError("Missing Authorization header.", code="MISSING_TOKEN")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthError(
            "Invalid Authorization header format. Expected 'Bearer <token>'.",
            code="INVALID_AUTH_HEADER",
        )
    return parts[1].strip()


async def get_bearer_token(
    authorization: Annotated[str | None, Header()] = None,
) -> str:
    return extract_bearer_token(authorization)


async def get_current_user(
    token: Annotated[str, Depends(get_bearer_token)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    return await resolve_user_by_token(db, token)
