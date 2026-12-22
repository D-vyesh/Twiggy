"""Order preview, confirmation-gated placement, tracking, and cancellation endpoints (M2, M5)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.commerce import OrderOut, OrderPreviewOut, PlaceOrderRequest
from app.services.order_service import (
    cancel_order,
    list_orders,
    place_order,
    preview_order,
    track_order,
)

router = APIRouter(tags=["orders"])


@router.post("/api/orders/preview", response_model=OrderPreviewOut)
async def post_preview_order(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrderPreviewOut:
    return await preview_order(db, current_user)


@router.post("/api/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def post_place_order(
    payload: PlaceOrderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrderOut:
    return await place_order(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        confirm_high_value=payload.confirm_high_value,
    )


@router.get("/api/orders", response_model=list[OrderOut])
async def get_orders(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[OrderOut]:
    return await list_orders(db, current_user)


@router.get("/api/orders/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrderOut:
    return await track_order(db, current_user, order_id)


@router.post("/api/orders/{order_id}/cancel", response_model=OrderOut)
async def post_cancel_order(
    order_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrderOut:
    return await cancel_order(db, current_user, order_id)
