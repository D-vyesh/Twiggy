"""Collaborative group ordering domain service with merged multi-user guardrails (B3)."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db.models import (
    Dish,
    GroupOrder,
    GroupOrderItem,
    GroupOrderMember,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
    utcnow,
)
from app.schemas.group_orders import (
    GroupItemOut,
    GroupMemberOut,
    GroupOrderOut,
    GroupOrderPlacedOut,
    GroupOrderPreviewOut,
    GroupSafetyMode,
)
from app.services.auth_service import ensure_utc
from app.services.cart_service import MAX_ITEM_QUANTITY
from app.services.errors import DomainError, GuardrailViolationError, NotFoundError
from app.services.eta_service import compute_distance_and_travel, compute_eta_from_travel
from app.services.guardrails import (
    check_group_dish_safety,
    ensure_group_dish_allowed,
    ensure_restaurant_open,
    merge_group_allergens,
    merge_group_diets,
    normalize_allergens,
    requires_high_value_confirmation,
)
from app.services.order_service import _serialize_order, compute_simulated_status

_SHARE_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _generate_share_code() -> str:
    suffix = "".join(secrets.choice(_SHARE_CODE_ALPHABET) for _ in range(6))
    return f"GRP-{suffix}"


def _normalize_share_code(raw: str) -> str:
    cleaned = raw.strip().upper()
    if cleaned and not cleaned.startswith("GRP-") and len(cleaned) == 6:
        cleaned = f"GRP-{cleaned}"
    return cleaned


async def _load_group_by_code(db: AsyncSession, share_code: str) -> GroupOrder:
    code = _normalize_share_code(share_code)
    stmt = (
        select(GroupOrder)
        .execution_options(populate_existing=True)
        .options(
            selectinload(GroupOrder.host),
            selectinload(GroupOrder.restaurant),
            selectinload(GroupOrder.members).selectinload(GroupOrderMember.user),
            selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish),
            selectinload(GroupOrder.items).selectinload(GroupOrderItem.added_by),
            selectinload(GroupOrder.placed_order)
            .selectinload(Order.items)
            .selectinload(OrderItem.dish),
            selectinload(GroupOrder.placed_order).selectinload(Order.restaurant),
        )
        .where(GroupOrder.share_code == code)
    )
    group = await db.scalar(stmt)
    if group is None:
        raise NotFoundError(
            f"Group order '{share_code}' was not found.",
            code="GROUP_ORDER_NOT_FOUND",
            details={"share_code": share_code},
        )
    return group


def _compute_group_cart_hash(group: GroupOrder) -> str:
    """Deterministic SHA-256 hash prefixed with GROUP: so personal & group confirmations never collide."""
    member_sig = ",".join(
        f"{m.user_id}:{m.user.diet}:{','.join(normalize_allergens(m.user.allergens))}"
        for m in sorted(group.members, key=lambda x: x.user_id)
    )
    item_sig = "|".join(
        f"{it.added_by_user_id}:{it.dish_id}:{it.quantity}"
        for it in sorted(group.items, key=lambda x: (x.added_by_user_id, x.dish_id))
    )
    raw = f"GROUP:{group.id}:{group.restaurant_id}:{group.safety_mode}:{member_sig}||{item_sig}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def compute_group_state_signature(group_out: GroupOrderOut) -> str:
    """Lightweight state digest used by SSE streams to detect live group updates."""
    members = ",".join(f"{m.user_id}:{m.diet}:{','.join(m.allergens)}" for m in group_out.members)
    items = ",".join(f"{i.id}:{i.quantity}:{i.is_safe}" for i in group_out.items)
    placed_status = group_out.placed_order.status if group_out.placed_order else ""
    return f"{group_out.status}|{group_out.safety_mode}|{members}|{items}|{placed_status}"


def serialize_group_order(group: GroupOrder, viewer: User) -> GroupOrderOut:
    member_rows = sorted(group.members, key=lambda m: (0 if m.role == "host" else 1, m.joined_at))
    member_users = [m.user for m in member_rows]
    merged_diet = merge_group_diets(u.diet for u in member_users)
    merged_allergens = merge_group_allergens(u.allergens for u in member_users)

    per_member_qty: dict[str, int] = {}
    per_member_total: dict[str, int] = {}
    items_out: list[GroupItemOut] = []
    subtotal = 0
    total_qty = 0
    max_prep = 15
    conflict_count = 0

    for item in sorted(group.items, key=lambda i: (i.created_at, i.dish_id)):
        dish = item.dish
        line_total = dish.price * item.quantity
        subtotal += line_total
        total_qty += item.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        per_member_qty[item.added_by_user_id] = (
            per_member_qty.get(item.added_by_user_id, 0) + item.quantity
        )
        per_member_total[item.added_by_user_id] = (
            per_member_total.get(item.added_by_user_id, 0) + line_total
        )

        is_safe, _, reason = check_group_dish_safety(
            dish,
            group.restaurant,
            members=member_users,
            actor=item.added_by,
            safety_mode=group.safety_mode,
        )
        if not is_safe:
            conflict_count += 1

        items_out.append(
            GroupItemOut(
                id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=line_total,
                added_by_user_id=item.added_by_user_id,
                added_by_name=item.added_by.name,
                is_safe=is_safe,
                conflict_reason=reason,
                image_url=dish.image_url or "",
            )
        )

    members_out = [
        GroupMemberOut(
            user_id=m.user_id,
            name=m.user.name,
            diet=m.user.diet,
            allergens=normalize_allergens(m.user.allergens),
            role="host" if m.role == "host" else "member",
            joined_at=ensure_utc(m.joined_at),
            item_count=per_member_qty.get(m.user_id, 0),
            subtotal=per_member_total.get(m.user_id, 0),
        )
        for m in member_rows
    ]

    _, travel_mins = compute_distance_and_travel(
        group.host.lat, group.host.lng, group.restaurant.lat, group.restaurant.lng
    )
    eta = compute_eta_from_travel(max_prep, travel_mins)

    placed_order_out = None
    if group.placed_order is not None:
        sim_status = compute_simulated_status(group.placed_order)
        placed_order_out = _serialize_order(group.placed_order, sim_status)

    member_ids = {m.user_id for m in member_rows}
    safety_mode: GroupSafetyMode = (
        "individual" if group.safety_mode == "individual" else "shared_strict"
    )
    status_val = group.status if group.status in {"OPEN", "PLACED", "CANCELLED"} else "OPEN"

    return GroupOrderOut(
        id=group.id,
        share_code=group.share_code,
        title=group.title,
        status=status_val,  # type: ignore[arg-type]
        safety_mode=safety_mode,
        host_user_id=group.host_user_id,
        host_name=group.host.name,
        restaurant_id=group.restaurant_id,
        restaurant_name=group.restaurant.name,
        restaurant_city=group.restaurant.city,
        restaurant_cuisine=group.restaurant.cuisine,
        restaurant_is_open=group.restaurant.is_open,
        restaurant_image_url=group.restaurant.image_url or "",
        delivery_address=group.host.address,
        merged_diet=merged_diet,
        merged_allergens=merged_allergens,
        members=members_out,
        items=items_out,
        item_count=total_qty,
        subtotal=subtotal,
        estimated_eta_minutes=eta,
        requires_high_value_confirm=requires_high_value_confirmation(subtotal),
        has_conflicts=conflict_count > 0,
        conflict_count=conflict_count,
        is_member=viewer.id in member_ids,
        is_host=viewer.id == group.host_user_id,
        placed_order_id=group.placed_order_id,
        placed_order=placed_order_out,
        created_at=ensure_utc(group.created_at),
        updated_at=ensure_utc(group.updated_at),
    )


async def create_group_order(
    db: AsyncSession,
    host: User,
    *,
    restaurant_id: str,
    title: str = "Team Feast",
    safety_mode: GroupSafetyMode = "shared_strict",
) -> GroupOrderOut:
    rest_id = restaurant_id.strip().upper()
    restaurant = await db.get(Restaurant, rest_id)
    if restaurant is None:
        raise NotFoundError(
            f"Restaurant '{restaurant_id}' was not found.",
            code="RESTAURANT_NOT_FOUND",
            details={"restaurant_id": restaurant_id},
        )
    ensure_restaurant_open(restaurant)

    share_code = _generate_share_code()
    for _ in range(5):
        exists = await db.scalar(select(GroupOrder.id).where(GroupOrder.share_code == share_code))
        if exists is None:
            break
        share_code = _generate_share_code()

    group = GroupOrder(
        share_code=share_code,
        title=title.strip() or "Group Order",
        host_user_id=host.id,
        restaurant_id=restaurant.id,
        safety_mode=safety_mode,
        status="OPEN",
    )
    db.add(group)
    await db.flush()
    db.add(GroupOrderMember(group_order_id=group.id, user_id=host.id, role="host"))
    await db.commit()

    loaded = await _load_group_by_code(db, share_code)
    return serialize_group_order(loaded, host)


async def list_user_group_orders(db: AsyncSession, user: User) -> list[GroupOrderOut]:
    group_ids = list(
        (
            await db.scalars(
                select(GroupOrderMember.group_order_id).where(GroupOrderMember.user_id == user.id)
            )
        ).all()
    )
    if not group_ids:
        return []

    stmt = (
        select(GroupOrder)
        .options(
            selectinload(GroupOrder.host),
            selectinload(GroupOrder.restaurant),
            selectinload(GroupOrder.members).selectinload(GroupOrderMember.user),
            selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish),
            selectinload(GroupOrder.items).selectinload(GroupOrderItem.added_by),
            selectinload(GroupOrder.placed_order)
            .selectinload(Order.items)
            .selectinload(OrderItem.dish),
            selectinload(GroupOrder.placed_order).selectinload(Order.restaurant),
        )
        .where(GroupOrder.id.in_(group_ids))
        .order_by(GroupOrder.created_at.desc())
        .limit(20)
    )
    groups = list((await db.scalars(stmt)).all())
    return [serialize_group_order(g, user) for g in groups]


async def get_group_order(db: AsyncSession, user: User, share_code: str) -> GroupOrderOut:
    group = await _load_group_by_code(db, share_code)
    return serialize_group_order(group, user)


async def join_group_order(db: AsyncSession, user: User, share_code: str) -> GroupOrderOut:
    group = await _load_group_by_code(db, share_code)
    already_member = any(m.user_id == user.id for m in group.members)
    if already_member:
        return serialize_group_order(group, user)

    if group.status != "OPEN":
        raise GuardrailViolationError(
            f"Group order '{group.share_code}' is already {group.status} and cannot accept new members.",
            code="GROUP_ORDER_CLOSED",
            details={"share_code": group.share_code, "status": group.status},
        )

    db.add(GroupOrderMember(group_order_id=group.id, user_id=user.id, role="member"))
    group.updated_at = utcnow()
    await db.commit()
    reloaded = await _load_group_by_code(db, group.share_code)
    return serialize_group_order(reloaded, user)


async def add_group_item(
    db: AsyncSession,
    user: User,
    *,
    share_code: str,
    dish_id: str,
    quantity: int = 1,
) -> GroupOrderOut:
    group = await _load_group_by_code(db, share_code)
    if not any(m.user_id == user.id for m in group.members):
        raise DomainError(
            "Join this group order before adding items.",
            code="GROUP_NOT_A_MEMBER",
            status_code=403,
            details={"share_code": group.share_code},
        )
    if group.status != "OPEN":
        raise GuardrailViolationError(
            f"Group order '{group.share_code}' is {group.status} and can no longer be edited.",
            code="GROUP_ORDER_CLOSED",
            details={"share_code": group.share_code, "status": group.status},
        )
    if quantity < 1 or quantity > MAX_ITEM_QUANTITY:
        raise GuardrailViolationError(
            f"Quantity must be between 1 and {MAX_ITEM_QUANTITY}.",
            code="INVALID_QUANTITY",
        )

    norm_dish_id = dish_id.strip().upper()
    dish = await db.scalar(
        select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == norm_dish_id)
    )
    if dish is None or dish.restaurant is None:
        raise NotFoundError(
            f"Dish '{dish_id}' was not found.",
            code="DISH_NOT_FOUND",
            details={"dish_id": dish_id},
        )
    if dish.restaurant_id != group.restaurant_id:
        raise GuardrailViolationError(
            f"This group order is for '{group.restaurant.name}' ({group.restaurant_id}). "
            f"Dish '{dish.name}' belongs to '{dish.restaurant.name}'.",
            code="GROUP_RESTAURANT_MISMATCH",
            details={
                "group_restaurant_id": group.restaurant_id,
                "dish_restaurant_id": dish.restaurant_id,
            },
        )

    member_users = [m.user for m in group.members]
    ensure_group_dish_allowed(
        dish,
        group.restaurant,
        members=member_users,
        actor=user,
        safety_mode=group.safety_mode,
    )

    existing = next(
        (it for it in group.items if it.added_by_user_id == user.id and it.dish_id == dish.id),
        None,
    )
    if existing is not None:
        new_qty = existing.quantity + quantity
        if new_qty > MAX_ITEM_QUANTITY:
            raise GuardrailViolationError(
                f"Maximum quantity per dish per member is {MAX_ITEM_QUANTITY}.",
                code="INVALID_QUANTITY",
            )
        existing.quantity = new_qty
    else:
        db.add(
            GroupOrderItem(
                group_order_id=group.id,
                added_by_user_id=user.id,
                dish_id=dish.id,
                quantity=quantity,
            )
        )

    group.updated_at = utcnow()
    await db.commit()
    reloaded = await _load_group_by_code(db, group.share_code)
    return serialize_group_order(reloaded, user)


async def update_group_item(
    db: AsyncSession,
    user: User,
    *,
    share_code: str,
    item_id: str,
    quantity: int,
) -> GroupOrderOut:
    group = await _load_group_by_code(db, share_code)
    if group.status != "OPEN":
        raise GuardrailViolationError(
            f"Group order '{group.share_code}' is {group.status} and can no longer be edited.",
            code="GROUP_ORDER_CLOSED",
        )

    item = next((it for it in group.items if it.id == item_id), None)
    if item is None:
        raise NotFoundError(
            f"Group item '{item_id}' was not found.",
            code="GROUP_ITEM_NOT_FOUND",
        )

    if item.added_by_user_id != user.id and group.host_user_id != user.id:
        raise DomainError(
            "Only the host or the member who added this item can edit or remove it.",
            code="GROUP_FORBIDDEN",
            status_code=403,
        )

    if quantity <= 0:
        await db.delete(item)
    elif quantity > MAX_ITEM_QUANTITY:
        raise GuardrailViolationError(
            f"Maximum quantity per dish is {MAX_ITEM_QUANTITY}.",
            code="INVALID_QUANTITY",
        )
    else:
        member_users = [m.user for m in group.members]
        ensure_group_dish_allowed(
            item.dish,
            group.restaurant,
            members=member_users,
            actor=item.added_by,
            safety_mode=group.safety_mode,
        )
        item.quantity = quantity

    group.updated_at = utcnow()
    await db.commit()
    reloaded = await _load_group_by_code(db, group.share_code)
    return serialize_group_order(reloaded, user)


def _assert_host_and_ready(group: GroupOrder, user: User) -> GroupOrderOut:
    if group.host_user_id != user.id:
        raise DomainError(
            "Only the group order host can preview, place, or cancel the order.",
            code="GROUP_HOST_ONLY",
            status_code=403,
        )
    if group.status != "OPEN":
        raise GuardrailViolationError(
            f"Group order '{group.share_code}' is already {group.status}.",
            code="GROUP_ORDER_CLOSED",
        )
    ensure_restaurant_open(group.restaurant)
    if not group.items:
        raise GuardrailViolationError(
            "Add at least one dish to the group cart before checking out.",
            code="EMPTY_CART",
        )
    out = serialize_group_order(group, user)
    if out.has_conflicts:
        conflicted_names = [i.dish_name for i in out.items if not i.is_safe]
        raise GuardrailViolationError(
            "Cannot checkout while items conflict with the group's merged safety policy: "
            + ", ".join(conflicted_names)
            + ". Remove conflicted items first.",
            code="GROUP_SAFETY_CONFLICT",
            details={"conflicted_dishes": conflicted_names},
        )
    return out


async def preview_group_order(
    db: AsyncSession, host: User, share_code: str
) -> GroupOrderPreviewOut:
    group = await _load_group_by_code(db, share_code)
    out = _assert_host_and_ready(group, host)

    settings = get_settings()
    expires_at = utcnow() + timedelta(minutes=settings.confirmation_ttl_minutes)
    high_value = requires_high_value_confirmation(out.subtotal)

    confirmation = OrderConfirmation(
        user_id=host.id,
        restaurant_id=group.restaurant_id,
        cart_hash=_compute_group_cart_hash(group),
        total_amount=out.subtotal,
        requires_high_value_confirm=high_value,
        high_value_confirmed=False,
        expires_at=expires_at,
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(confirmation)

    high_value_warning = (
        f"High-value group order alert: total ₹{out.subtotal} exceeds "
        f"₹{settings.high_value_order_threshold}. Explicit second confirmation is required."
        if high_value
        else None
    )

    return GroupOrderPreviewOut(
        confirmation_id=confirmation.id,
        expires_at=ensure_utc(confirmation.expires_at),
        share_code=group.share_code,
        restaurant_id=group.restaurant_id,
        restaurant_name=group.restaurant.name,
        delivery_address=host.address,
        merged_diet=out.merged_diet,
        merged_allergens=out.merged_allergens,
        member_count=len(out.members),
        items=out.items,
        total_amount=out.subtotal,
        eta_minutes=out.estimated_eta_minutes,
        requires_high_value_confirm=high_value,
        high_value_warning=high_value_warning,
    )


async def place_group_order(
    db: AsyncSession,
    host: User,
    *,
    share_code: str,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> GroupOrderPlacedOut:
    group = await _load_group_by_code(db, share_code)
    out = _assert_host_and_ready(group, host)

    conf_id = confirmation_id.strip()
    confirmation = await db.get(OrderConfirmation, conf_id)
    if confirmation is None or confirmation.user_id != host.id:
        raise GuardrailViolationError(
            "Invalid confirmation_id. Preview the group order first.",
            code="INVALID_CONFIRMATION_ID",
        )
    if confirmation.consumed_at is not None:
        raise GuardrailViolationError(
            "This confirmation_id has already been used.",
            code="CONFIRMATION_ALREADY_USED",
        )
    if ensure_utc(confirmation.expires_at) <= utcnow():
        raise GuardrailViolationError(
            "This confirmation_id has expired. Please preview the group order again.",
            code="CONFIRMATION_EXPIRED",
        )

    current_hash = _compute_group_cart_hash(group)
    if current_hash != confirmation.cart_hash:
        raise GuardrailViolationError(
            "The group cart or members changed after preview. Please preview again before placing.",
            code="CART_CHANGED_SINCE_PREVIEW",
        )

    if confirmation.requires_high_value_confirm and not confirm_high_value:
        settings = get_settings()
        raise GuardrailViolationError(
            f"Group order total ₹{out.subtotal} exceeds ₹{settings.high_value_order_threshold}. "
            "Explicit second confirmation is required before placing.",
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
            details={"total_amount": out.subtotal, "threshold": settings.high_value_order_threshold},
        )

    now = utcnow()
    confirmation.consumed_at = now
    confirmation.high_value_confirmed = bool(confirm_high_value)

    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    order = Order(
        id=order_id,
        user_id=host.id,
        restaurant_id=group.restaurant_id,
        delivery_address=host.address,
        total_amount=out.subtotal,
        eta_minutes=out.estimated_eta_minutes,
        status="PLACED",
        placed_at=now,
    )
    db.add(order)
    await db.flush()

    # Aggregate quantities per dish across all participants into canonical OrderItems
    agg: dict[str, tuple[str, int, int]] = {}
    for item in group.items:
        prev = agg.get(item.dish_id)
        if prev is None:
            agg[item.dish_id] = (item.dish.name, item.dish.price, item.quantity)
        else:
            agg[item.dish_id] = (prev[0], prev[1], prev[2] + item.quantity)

    for d_id, (d_name, unit_price, qty) in agg.items():
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=d_id,
                dish_name=d_name,
                unit_price=unit_price,
                quantity=qty,
            )
        )

    group.status = "PLACED"
    group.placed_order_id = order.id
    group.updated_at = now
    await db.commit()

    reloaded = await _load_group_by_code(db, group.share_code)
    reloaded_out = serialize_group_order(reloaded, host)
    assert reloaded_out.placed_order is not None
    return GroupOrderPlacedOut(group_order=reloaded_out, order=reloaded_out.placed_order)


async def cancel_group_order(db: AsyncSession, host: User, share_code: str) -> GroupOrderOut:
    group = await _load_group_by_code(db, share_code)
    if group.host_user_id != host.id:
        raise DomainError(
            "Only the group order host can cancel the group order.",
            code="GROUP_HOST_ONLY",
            status_code=403,
        )
    if group.status != "OPEN":
        raise GuardrailViolationError(
            f"Group order '{group.share_code}' is already {group.status}.",
            code="GROUP_ORDER_CLOSED",
        )
    group.status = "CANCELLED"
    group.updated_at = utcnow()
    await db.commit()
    reloaded = await _load_group_by_code(db, group.share_code)
    return serialize_group_order(reloaded, host)
