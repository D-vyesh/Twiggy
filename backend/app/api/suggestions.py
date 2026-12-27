"""B4 Time-of-day and live city weather suggestions endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.suggestions import ContextualSuggestionsOut
from app.services.context_service import get_contextual_suggestions

router = APIRouter(tags=["suggestions"])


@router.get("/api/suggestions/context", response_model=ContextualSuggestionsOut)
async def get_context_suggestions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    city: str | None = Query(default=None, max_length=64),
) -> ContextualSuggestionsOut:
    """Return guardrail-safe dish & cuisine suggestions based on IST time of day and weather (B4)."""
    return await get_contextual_suggestions(db, current_user, city=city)
