"""Order preview, confirmation-gated placement, live SSE tracking & cancellation (M2, M5, G3)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import get_active_order_preview
from app.api.deps import get_current_user
from app.config import get_settings
from app.db.models import User
from app.db.session import get_db, get_session_factory
from app.schemas.commerce import OrderOut, OrderPreviewOut, PlaceOrderRequest
from app.services.order_service import (
    cancel_order,
    list_orders,
    place_order,
    preview_order,
    track_order,
)

router = APIRouter(tags=["orders"])

ORDER_SSE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}
TERMINAL_ORDER_STAGES: frozenset[str] = frozenset({"DELIVERED", "CANCELLED"})


@router.get("/api/orders/preview/active", response_model=OrderPreviewOut | None)
async def get_current_active_preview(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrderPreviewOut | None:
    """Return any active unconsumed preview matching the user's unchanged cart."""
    _, active_preview = await get_active_order_preview(db, current_user)
    return active_preview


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


@router.get("/api/orders/{order_id}/stream")
async def stream_order_lifecycle(
    order_id: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    once: bool = Query(
        default=False,
        description="Emit current order status (and terminal frame if finished) then close.",
    ),
) -> StreamingResponse:
    """Push live simulated order status transitions over Server-Sent Events (G3)."""
    initial = await track_order(db, current_user, order_id)
    user_id = current_user.id
    settings = get_settings()
    poll_sec = max(0.05, float(settings.order_sse_poll_interval_sec))

    async def _order_sse_generator() -> AsyncIterator[str]:
        last_status = initial.status
        initial_json = json.dumps(initial.model_dump(mode="json"), ensure_ascii=False)
        yield f"event: order_status\ndata: {initial_json}\n\n"

        if last_status in TERMINAL_ORDER_STAGES:
            yield f"event: order_terminal\ndata: {initial_json}\n\n"
            return
        if once:
            return

        ticks_since_heartbeat = 0
        factory = get_session_factory()
        while not await request.is_disconnected():
            await asyncio.sleep(poll_sec)
            if await request.is_disconnected():
                break

            async with factory() as poll_db:
                poll_user = await poll_db.get(User, user_id)
                if poll_user is None:
                    break
                current = await track_order(poll_db, poll_user, order_id)

            if current.status != last_status:
                last_status = current.status
                payload_json = json.dumps(current.model_dump(mode="json"), ensure_ascii=False)
                yield f"event: order_status\ndata: {payload_json}\n\n"
                ticks_since_heartbeat = 0
                if last_status in TERMINAL_ORDER_STAGES:
                    yield f"event: order_terminal\ndata: {payload_json}\n\n"
                    return
            else:
                ticks_since_heartbeat += 1
                if ticks_since_heartbeat * poll_sec >= 15.0:
                    ticks_since_heartbeat = 0
                    yield ": keep-alive\n\n"

    return StreamingResponse(
        _order_sse_generator(),
        media_type="text/event-stream",
        headers=ORDER_SSE_HEADERS,
    )


@router.post("/api/orders/{order_id}/cancel", response_model=OrderOut)
async def post_cancel_order(
    order_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrderOut:
    return await cancel_order(db, current_user, order_id)
