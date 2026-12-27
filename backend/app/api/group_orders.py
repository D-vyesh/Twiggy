"""Collaborative group ordering REST & live SSE endpoints (B3)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import get_settings
from app.db.models import User
from app.db.session import get_db, get_session_factory
from app.schemas.group_orders import (
    AddGroupItemRequest,
    CreateGroupOrderRequest,
    GroupOrderOut,
    GroupOrderPlacedOut,
    GroupOrderPreviewOut,
    PlaceGroupOrderRequest,
    UpdateGroupItemRequest,
)
from app.services.group_order_service import (
    add_group_item,
    cancel_group_order,
    compute_group_state_signature,
    create_group_order,
    get_group_order,
    join_group_order,
    list_user_group_orders,
    place_group_order,
    preview_group_order,
    update_group_item,
)

router = APIRouter(tags=["group-orders"])

GROUP_SSE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}
TERMINAL_GROUP_STATUSES: frozenset[str] = frozenset({"PLACED", "CANCELLED"})


@router.post(
    "/api/group-orders",
    response_model=GroupOrderOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_create_group_order(
    payload: CreateGroupOrderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderOut:
    return await create_group_order(
        db,
        current_user,
        restaurant_id=payload.restaurant_id,
        title=payload.title,
        safety_mode=payload.safety_mode,
    )


@router.get("/api/group-orders", response_model=list[GroupOrderOut])
async def get_my_group_orders(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[GroupOrderOut]:
    return await list_user_group_orders(db, current_user)


@router.get("/api/group-orders/{share_code}", response_model=GroupOrderOut)
async def get_group_order_detail(
    share_code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderOut:
    return await get_group_order(db, current_user, share_code)


@router.post("/api/group-orders/{share_code}/join", response_model=GroupOrderOut)
async def post_join_group_order(
    share_code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderOut:
    return await join_group_order(db, current_user, share_code)


@router.post("/api/group-orders/{share_code}/items", response_model=GroupOrderOut)
async def post_add_group_item(
    share_code: str,
    payload: AddGroupItemRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderOut:
    return await add_group_item(
        db,
        current_user,
        share_code=share_code,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
    )


@router.patch("/api/group-orders/{share_code}/items/{item_id}", response_model=GroupOrderOut)
async def patch_update_group_item(
    share_code: str,
    item_id: str,
    payload: UpdateGroupItemRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderOut:
    return await update_group_item(
        db,
        current_user,
        share_code=share_code,
        item_id=item_id,
        quantity=payload.quantity,
    )


@router.post("/api/group-orders/{share_code}/preview", response_model=GroupOrderPreviewOut)
async def post_preview_group_order(
    share_code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderPreviewOut:
    return await preview_group_order(db, current_user, share_code)


@router.post(
    "/api/group-orders/{share_code}/place",
    response_model=GroupOrderPlacedOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_place_group_order(
    share_code: str,
    payload: PlaceGroupOrderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderPlacedOut:
    return await place_group_order(
        db,
        current_user,
        share_code=share_code,
        confirmation_id=payload.confirmation_id,
        confirm_high_value=payload.confirm_high_value,
    )


@router.post("/api/group-orders/{share_code}/cancel", response_model=GroupOrderOut)
async def post_cancel_group_order(
    share_code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupOrderOut:
    return await cancel_group_order(db, current_user, share_code)


@router.get("/api/group-orders/{share_code}/stream")
async def stream_group_order_updates(
    share_code: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    once: bool = Query(default=False),
) -> StreamingResponse:
    """Push live participant joins, shared cart edits, and placement over SSE (B3)."""
    initial = await get_group_order(db, current_user, share_code)
    user_id = current_user.id
    settings = get_settings()
    poll_sec = max(0.05, float(settings.order_sse_poll_interval_sec))

    async def _group_sse_generator() -> AsyncIterator[str]:
        last_sig = compute_group_state_signature(initial)
        initial_json = json.dumps(initial.model_dump(mode="json"), ensure_ascii=False)
        yield f"event: group_updated\ndata: {initial_json}\n\n"

        if initial.status in TERMINAL_GROUP_STATUSES:
            yield f"event: group_terminal\ndata: {initial_json}\n\n"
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
                current = await get_group_order(poll_db, poll_user, share_code)

            sig = compute_group_state_signature(current)
            if sig != last_sig:
                last_sig = sig
                payload_json = json.dumps(current.model_dump(mode="json"), ensure_ascii=False)
                yield f"event: group_updated\ndata: {payload_json}\n\n"
                ticks_since_heartbeat = 0
                if current.status in TERMINAL_GROUP_STATUSES:
                    yield f"event: group_terminal\ndata: {payload_json}\n\n"
                    return
            else:
                ticks_since_heartbeat += 1
                if ticks_since_heartbeat * poll_sec >= 15.0:
                    ticks_since_heartbeat = 0
                    yield ": keep-alive\n\n"

    return StreamingResponse(
        _group_sse_generator(),
        media_type="text/event-stream",
        headers=GROUP_SSE_HEADERS,
    )
