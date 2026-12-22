"""Exact automated-test contract endpoint: POST /api/eval/token."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.services.auth_service import create_eval_user_and_token

router = APIRouter(tags=["eval"])


@router.post("/api/eval/token", response_model=EvalTokenResponse)
async def create_eval_token(
    payload: EvalTokenRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EvalTokenResponse:
    """Create a fresh isolated user with the requested profile and return an MCP bearer token."""
    token = await create_eval_user_and_token(db, payload)
    return EvalTokenResponse(token=token)
