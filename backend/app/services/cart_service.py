"""Per-user isolated cart domain service with code-level guardrails (M1, M2, M5)."""

from __future__ import annotations

import hashlib

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import CartItem, Dish, User
from app.schemas.commerce import CartItemOut, CartOut
from app.services.catalog_service import resolve_origin_for_city
from app.services.errors import GuardrailViolationError, NotFoundError
from app.services.eta_service import compute_distance_and_travel, compute_eta_from_travel
from app.services.guardrails import (
    ensure_dish_allowed_for_user,
    requires_high_value_confirmation,
)

MAX_ITEM_QUANTITY = 50


async def fetch_user_cart_rows(db: AsyncSession, user_id: str) -> list[CartItem]:
    stmt = (
        select(CartItem)
        .execution_options(populate_existing=True)
        .options(selectinload(CartItem.dish), selectinload(CartItem.restaurant))
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.dish_id.asc())
    )
    return list((await db.scalars(stmt)).all())


def compute_cart_hash(cart_rows: list[CartItem]) -> str:
    """Deterministic SHA-256 hash of a user's cart contents for confirmation_id binding."""
    canonical = "|".join(
        f"{row.restaurant_id}:{row.dish_id}:{row.quantity}"
        for row in sorted(cart_rows, key=lambda r: r.dish_id)
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def serialize_cart(user: User, cart_rows: list[CartItem]) -> CartOut:
    if not cart_rows:
        return CartOut(default_budget=user.default_budget)

    restaurant = cart_rows[0].restaurant
    items_out: list[CartItemOut] = []
    subtotal = 0
    total_qty = 0
    max_prep = 0

    for row in cart_rows:
        dish = row.dish
        line_total = dish.price * row.quantity
        subtotal += line_total
        total_qty += row.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        items_out.append(
            CartItemOut(
                dish_id=dish.id,
                dish_name=dish.name,
                restaurant_id=dish.restaurant_id,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                unit_price=dish.price,
                quantity=row.quantity,
                line_total=line_total,
                prep_minutes=dish.prep_minutes,
                image_url=dish.image_url or "",
            )
        )

    origin_lat, origin_lng = resolve_origin_for_city(user, restaurant.city)
    _, travel_minutes = compute_distance_and_travel(
        origin_lat, origin_lng, restaurant.lat, restaurant.lng
    )
    eta = compute_eta_from_travel(max_prep, travel_minutes)

    return CartOut(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        restaurant_is_open=restaurant.is_open,
        items=items_out,
        item_count=total_qty,
        subtotal=subtotal,
        estimated_eta_minutes=eta,
        default_budget=user.default_budget,
        exceeds_budget=subtotal > user.default_budget,
        requires_high_value_confirm=requires_high_value_confirmation(subtotal),
    )


async def view_cart(db: AsyncSession, user: User) -> CartOut:
    rows = await fetch_user_cart_rows(db, user.id)
    return serialize_cart(user, rows)


async def add_to_cart(
    db: AsyncSession,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    set_quantity: bool = False,
) -> CartOut:
    """Add or update a dish in the user's cart after enforcing all M5 code-level guardrails."""
    if set_quantity and quantity == 0:
        return await update_cart_item(db, user, dish_id=dish_id, quantity=0)

    if quantity < 1 or quantity > MAX_ITEM_QUANTITY:
        raise GuardrailViolationError(
            f"Quantity must be between 1 and {MAX_ITEM_QUANTITY}.",
            code="INVALID_QUANTITY",
            details={"quantity": quantity, "max_quantity": MAX_ITEM_QUANTITY},
        )

    normalized_dish_id = dish_id.strip().upper()
    dish = await db.scalar(
        select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == normalized_dish_id)
    )
    if dish is None or dish.restaurant is None:
        raise NotFoundError(
            f"Dish '{dish_id}' was not found.",
            code="DISH_NOT_FOUND",
            details={"dish_id": dish_id},
        )

    # Hard code-level guardrails: closed restaurant, allergens, diet
    ensure_dish_allowed_for_user(user, dish, dish.restaurant)

    existing_rows = await fetch_user_cart_rows(db, user.id)
    if replace_cart and existing_rows:
        await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
        await db.flush()
        existing_rows = []
    elif existing_rows and existing_rows[0].restaurant_id != dish.restaurant_id:
        current_rest = existing_rows[0].restaurant
        raise GuardrailViolationError(
            f"Your cart already contains items from '{current_rest.name}' "
            f"({current_rest.id}). Clear the cart or pass replace_cart=true to order from "
            f"'{dish.restaurant.name}' ({dish.restaurant_id}).",
            code="CART_RESTAURANT_MISMATCH",
            details={
                "current_restaurant_id": current_rest.id,
                "requested_restaurant_id": dish.restaurant_id,
            },
        )

    matching_row = next((row for row in existing_rows if row.dish_id == dish.id), None)
    if matching_row is not None:
        if set_quantity:
            matching_row.quantity = quantity
        else:
            new_quantity = matching_row.quantity + quantity
            if new_quantity > MAX_ITEM_QUANTITY:
                raise GuardrailViolationError(
                    f"Maximum quantity per dish is {MAX_ITEM_QUANTITY}.",
                    code="INVALID_QUANTITY",
                    details={
                        "dish_id": dish.id,
                        "current_quantity": matching_row.quantity,
                        "requested_add": quantity,
                        "max_quantity": MAX_ITEM_QUANTITY,
                    },
                )
            matching_row.quantity = new_quantity
    else:
        db.add(
            CartItem(
                user_id=user.id,
                restaurant_id=dish.restaurant_id,
                dish_id=dish.id,
                quantity=quantity,
            )
        )

    await db.commit()
    updated_rows = await fetch_user_cart_rows(db, user.id)
    return serialize_cart(user, updated_rows)


async def update_cart_item(
    db: AsyncSession, user: User, *, dish_id: str, quantity: int
) -> CartOut:
    """Set exact quantity for an item in the user's cart (0 removes it)."""
    normalized_dish_id = dish_id.strip().upper()
    row = await db.scalar(
        select(CartItem)
        .options(selectinload(CartItem.dish), selectinload(CartItem.restaurant))
        .where(CartItem.user_id == user.id, CartItem.dish_id == normalized_dish_id)
    )
    if row is None:
        raise NotFoundError(
            f"Dish '{dish_id}' is not in your cart.",
            code="CART_ITEM_NOT_FOUND",
            details={"dish_id": dish_id},
        )

    if quantity <= 0:
        await db.delete(row)
    elif quantity > MAX_ITEM_QUANTITY:
        raise GuardrailViolationError(
            f"Maximum quantity per dish is {MAX_ITEM_QUANTITY}.",
            code="INVALID_QUANTITY",
            details={"dish_id": dish_id, "quantity": quantity, "max_quantity": MAX_ITEM_QUANTITY},
        )
    else:
        ensure_dish_allowed_for_user(user, row.dish, row.restaurant)
        row.quantity = quantity

    await db.commit()
    return await view_cart(db, user)


async def clear_cart(db: AsyncSession, user: User) -> CartOut:
    await db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    await db.commit()
    return CartOut(default_budget=user.default_budget)
