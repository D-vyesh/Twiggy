"""Order preview, confirmation-gated placement, deterministic lifecycle simulator & cancellation."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db.models import CartItem, Order, OrderConfirmation, OrderItem, User, utcnow
from app.schemas.commerce import OrderItemOut, OrderOut, OrderPreviewOut
from app.services.auth_service import ensure_utc
from app.services.cart_service import compute_cart_hash, fetch_user_cart_rows, serialize_cart
from app.services.errors import GuardrailViolationError, NotFoundError
from app.services.guardrails import (
    ensure_dish_allowed_for_user,
    requires_high_value_confirmation,
)

STAGE_PROGRESS: dict[str, int] = {
    "PLACED": 15,
    "ACCEPTED": 35,
    "PREPARING": 60,
    "OUT_FOR_DELIVERY": 85,
    "DELIVERED": 100,
    "CANCELLED": 0,
}

CANCELLABLE_STAGES: frozenset[str] = frozenset({"PLACED", "ACCEPTED", "PREPARING"})


def compute_simulated_status(order: Order, now: datetime | None = None) -> str:
    """Deterministically advance order status from placed_at elapsed seconds (M2)."""
    if order.status == "CANCELLED" or order.cancelled_at is not None:
        return "CANCELLED"

    settings = get_settings()
    current_time = ensure_utc(now or utcnow())
    placed_at = ensure_utc(order.placed_at)
    elapsed = max(0.0, (current_time - placed_at).total_seconds())

    if elapsed >= settings.order_stage_delivered_sec:
        return "DELIVERED"
    if elapsed >= settings.order_stage_out_for_delivery_sec:
        return "OUT_FOR_DELIVERY"
    if elapsed >= settings.order_stage_preparing_sec:
        return "PREPARING"
    if elapsed >= settings.order_stage_accepted_sec:
        return "ACCEPTED"
    return "PLACED"


def _serialize_order(order: Order, computed_status: str) -> OrderOut:
    items_out = [
        OrderItemOut(
            dish_id=item.dish_id,
            dish_name=item.dish_name,
            unit_price=item.unit_price,
            quantity=item.quantity,
            line_total=item.unit_price * item.quantity,
            image_url=(item.dish.image_url or "") if item.dish is not None else "",
        )
        for item in order.items
    ]
    return OrderOut(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else order.restaurant_id,
        delivery_address=order.delivery_address,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        status=computed_status,
        progress_percent=STAGE_PROGRESS.get(computed_status, 0),
        placed_at=ensure_utc(order.placed_at),
        cancelled_at=ensure_utc(order.cancelled_at) if order.cancelled_at else None,
        items=items_out,
    )


async def preview_order(db: AsyncSession, user: User) -> OrderPreviewOut:
    """Validate cart, re-run M5 guardrails, and mint an expiring server-bound confirmation_id."""
    cart_rows = await fetch_user_cart_rows(db, user.id)
    if not cart_rows:
        raise GuardrailViolationError(
            "Your cart is empty. Add at least one dish before previewing an order.",
            code="EMPTY_CART",
        )

    # Re-run all code guardrails in case profile or restaurant status changed
    for row in cart_rows:
        ensure_dish_allowed_for_user(user, row.dish, row.restaurant)

    cart_out = serialize_cart(user, cart_rows)
    assert cart_out.restaurant_id is not None and cart_out.restaurant_name is not None
    assert cart_out.estimated_eta_minutes is not None

    settings = get_settings()
    expires_at = utcnow() + timedelta(minutes=settings.confirmation_ttl_minutes)
    high_value = requires_high_value_confirmation(cart_out.subtotal)

    confirmation = OrderConfirmation(
        user_id=user.id,
        restaurant_id=cart_out.restaurant_id,
        cart_hash=compute_cart_hash(cart_rows),
        total_amount=cart_out.subtotal,
        requires_high_value_confirm=high_value,
        high_value_confirmed=False,
        expires_at=expires_at,
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(confirmation)

    budget_warning = (
        f"Order total ₹{cart_out.subtotal} exceeds your default budget of ₹{user.default_budget}."
        if cart_out.exceeds_budget
        else None
    )
    high_value_warning = (
        f"High-value order alert: total ₹{cart_out.subtotal} exceeds "
        f"₹{settings.high_value_order_threshold}. Explicit second confirmation is required "
        "before placing this order."
        if high_value
        else None
    )

    return OrderPreviewOut(
        confirmation_id=confirmation.id,
        expires_at=ensure_utc(confirmation.expires_at),
        restaurant_id=cart_out.restaurant_id,
        restaurant_name=cart_out.restaurant_name,
        delivery_address=user.address,
        items=cart_out.items,
        total_amount=cart_out.subtotal,
        eta_minutes=cart_out.estimated_eta_minutes,
        exceeds_budget=cart_out.exceeds_budget,
        budget_warning=budget_warning,
        requires_high_value_confirm=high_value,
        high_value_warning=high_value_warning,
    )


async def place_order(
    db: AsyncSession,
    user: User,
    *,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> OrderOut:
    """Place an order strictly requiring a valid, unexpired, cart-bound confirmation_id."""
    conf_id = confirmation_id.strip()
    if not conf_id:
        raise GuardrailViolationError(
            "A valid confirmation_id from preview_order is required to place an order.",
            code="INVALID_CONFIRMATION_ID",
        )

    confirmation = await db.get(OrderConfirmation, conf_id)
    if confirmation is None or confirmation.user_id != user.id:
        raise GuardrailViolationError(
            "Invalid confirmation_id. Call preview_order first to obtain a valid confirmation_id.",
            code="INVALID_CONFIRMATION_ID",
            details={"confirmation_id": conf_id},
        )

    if confirmation.consumed_at is not None:
        raise GuardrailViolationError(
            "This confirmation_id has already been used. Call preview_order for a new one.",
            code="CONFIRMATION_ALREADY_USED",
            details={"confirmation_id": conf_id},
        )

    if ensure_utc(confirmation.expires_at) <= utcnow():
        raise GuardrailViolationError(
            "This confirmation_id has expired. Please call preview_order again.",
            code="CONFIRMATION_EXPIRED",
            details={"confirmation_id": conf_id},
        )

    cart_rows = await fetch_user_cart_rows(db, user.id)
    if not cart_rows:
        raise GuardrailViolationError(
            "Your cart is empty. Add items and call preview_order before placing an order.",
            code="EMPTY_CART",
        )

    current_hash = compute_cart_hash(cart_rows)
    if current_hash != confirmation.cart_hash:
        raise GuardrailViolationError(
            "Your cart changed after preview_order was called. Please call preview_order again.",
            code="CART_CHANGED_SINCE_PREVIEW",
            details={"confirmation_id": conf_id},
        )

    # Re-verify all M5 guardrails at order-placement time
    for row in cart_rows:
        ensure_dish_allowed_for_user(user, row.dish, row.restaurant)

    cart_out = serialize_cart(user, cart_rows)
    assert cart_out.restaurant_id is not None and cart_out.estimated_eta_minutes is not None

    if confirmation.requires_high_value_confirm and not confirm_high_value:
        settings = get_settings()
        raise GuardrailViolationError(
            f"Order total ₹{cart_out.subtotal} exceeds ₹{settings.high_value_order_threshold}. "
            "Ask the user to explicitly confirm this high-value order again, then call "
            "place_order with confirm_high_value=true.",
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
            details={
                "total_amount": cart_out.subtotal,
                "threshold": settings.high_value_order_threshold,
                "confirmation_id": conf_id,
            },
        )

    now = utcnow()
    confirmation.consumed_at = now
    confirmation.high_value_confirmed = bool(confirm_high_value)

    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=cart_out.restaurant_id,
        # Strictly snapshotted from authenticated user profile (immune to prompt injection)
        delivery_address=user.address,
        total_amount=cart_out.subtotal,
        eta_minutes=cart_out.estimated_eta_minutes,
        status="PLACED",
        placed_at=now,
    )
    db.add(order)
    await db.flush()

    for item in cart_out.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                unit_price=item.unit_price,
                quantity=item.quantity,
            )
        )

    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()

    created = await db.scalar(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.dish),
            selectinload(Order.restaurant),
        )
        .where(Order.id == order_id)
    )
    assert created is not None
    return _serialize_order(created, "PLACED")


async def list_orders(db: AsyncSession, user: User) -> list[OrderOut]:
    orders = list(
        (
            await db.scalars(
                select(Order)
                .options(
                    selectinload(Order.items).selectinload(OrderItem.dish),
                    selectinload(Order.restaurant),
                )
                .where(Order.user_id == user.id)
                .order_by(Order.placed_at.desc())
            )
        ).all()
    )
    now = utcnow()
    dirty = False
    results: list[OrderOut] = []
    for order in orders:
        computed = compute_simulated_status(order, now)
        if order.status != computed:
            order.status = computed
            dirty = True
        results.append(_serialize_order(order, computed))
    if dirty:
        await db.commit()
    return results


async def track_order(
    db: AsyncSession, user: User, order_id: str, *, now: datetime | None = None
) -> OrderOut:
    order = await db.scalar(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.dish),
            selectinload(Order.restaurant),
        )
        .where(Order.id == order_id.strip().upper(), Order.user_id == user.id)
    )
    if order is None:
        raise NotFoundError(
            f"Order '{order_id}' was not found.",
            code="ORDER_NOT_FOUND",
            details={"order_id": order_id},
        )

    computed = compute_simulated_status(order, now)
    if order.status != computed:
        order.status = computed
        await db.commit()
    return _serialize_order(order, computed)


async def track_latest_order(
    db: AsyncSession, user: User, *, now: datetime | None = None
) -> OrderOut:
    order = await db.scalar(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.dish),
            selectinload(Order.restaurant),
        )
        .where(Order.user_id == user.id)
        .order_by(Order.placed_at.desc())
        .limit(1)
    )
    if order is None:
        raise NotFoundError(
            "You do not have any orders yet.",
            code="ORDER_NOT_FOUND",
            details={"order_id": None},
        )

    computed = compute_simulated_status(order, now)
    if order.status != computed:
        order.status = computed
        await db.commit()
    return _serialize_order(order, computed)


async def cancel_order(
    db: AsyncSession, user: User, order_id: str, *, now: datetime | None = None
) -> OrderOut:
    order = await db.scalar(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.dish),
            selectinload(Order.restaurant),
        )
        .where(Order.id == order_id.strip().upper(), Order.user_id == user.id)
    )
    if order is None:
        raise NotFoundError(
            f"Order '{order_id}' was not found.",
            code="ORDER_NOT_FOUND",
            details={"order_id": order_id},
        )

    current_time = now or utcnow()
    computed = compute_simulated_status(order, current_time)
    if computed == "CANCELLED":
        raise GuardrailViolationError(
            f"Order '{order.id}' is already cancelled.",
            code="ORDER_ALREADY_CANCELLED",
            details={"order_id": order.id, "status": computed},
        )
    if computed not in CANCELLABLE_STAGES:
        if order.status != computed:
            order.status = computed
            await db.commit()
        raise GuardrailViolationError(
            f"Order '{order.id}' cannot be cancelled because it is already {computed}.",
            code="ORDER_NOT_CANCELLABLE",
            details={"order_id": order.id, "status": computed},
        )

    order.status = "CANCELLED"
    order.cancelled_at = ensure_utc(current_time)
    await db.commit()
    return _serialize_order(order, "CANCELLED")
