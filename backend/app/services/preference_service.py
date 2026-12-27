"""Past-order preference memory service with live guardrail re-validation (G2)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Dish, Order, User
from app.schemas.chat import (
    FavoriteRestaurantOut,
    UserPreferencesOut,
    UsualDishOut,
)
from app.services.guardrails import check_diet_compatibility, find_allergen_conflicts


@dataclass
class _RestaurantStats:
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    city: str
    is_open: bool
    order_count: int = 0
    first_seen_rank: int = 0


@dataclass
class _DishStats:
    dish_id: str
    dish_name: str
    restaurant_id: str
    unit_price: int
    order_count: int = 0
    total_quantity: int = 0
    first_seen_rank: int = 0


async def get_user_preferences(db: AsyncSession, user: User) -> UserPreferencesOut:
    """Derive favorite restaurants and usual dishes from a user's non-cancelled orders."""
    orders = list(
        (
            await db.scalars(
                select(Order)
                .options(selectinload(Order.items), selectinload(Order.restaurant))
                .where(
                    Order.user_id == user.id,
                    Order.status != "CANCELLED",
                    Order.cancelled_at.is_(None),
                )
                .order_by(Order.placed_at.desc())
            )
        ).all()
    )

    if not orders:
        return UserPreferencesOut(total_past_orders=0)

    rest_stats: dict[str, _RestaurantStats] = {}
    dish_stats: dict[str, _DishStats] = {}

    for rank, order in enumerate(orders):
        rest = order.restaurant
        if rest is not None:
            r_entry = rest_stats.get(rest.id)
            if r_entry is None:
                r_entry = _RestaurantStats(
                    restaurant_id=rest.id,
                    restaurant_name=rest.name,
                    cuisine=rest.cuisine,
                    city=rest.city,
                    is_open=rest.is_open,
                    order_count=0,
                    first_seen_rank=rank,
                )
                rest_stats[rest.id] = r_entry
            r_entry.order_count += 1

        seen_dishes_in_order: set[str] = set()
        for item in order.items:
            d_entry = dish_stats.get(item.dish_id)
            if d_entry is None:
                d_entry = _DishStats(
                    dish_id=item.dish_id,
                    dish_name=item.dish_name,
                    restaurant_id=order.restaurant_id,
                    unit_price=item.unit_price,
                    order_count=0,
                    total_quantity=0,
                    first_seen_rank=rank,
                )
                dish_stats[item.dish_id] = d_entry
            if item.dish_id not in seen_dishes_in_order:
                d_entry.order_count += 1
                seen_dishes_in_order.add(item.dish_id)
            d_entry.total_quantity += item.quantity

    dish_rows: dict[str, Dish] = {}
    if dish_stats:
        loaded_dishes = (
            await db.scalars(
                select(Dish)
                .options(selectinload(Dish.restaurant))
                .where(Dish.id.in_(list(dish_stats.keys())))
            )
        ).all()
        dish_rows = {d.id: d for d in loaded_dishes}

    user_city_lower = user.city.strip().lower()

    sorted_rests = sorted(
        rest_stats.values(),
        key=lambda r: (
            r.city.strip().lower() != user_city_lower,
            not r.is_open,
            -r.order_count,
            r.first_seen_rank,
        ),
    )
    favorite_restaurants = [
        FavoriteRestaurantOut(
            restaurant_id=r.restaurant_id,
            restaurant_name=r.restaurant_name,
            cuisine=r.cuisine,
            city=r.city,
            is_open=r.is_open,
            order_count=r.order_count,
        )
        for r in sorted_rests[:3]
    ]

    usual_candidates: list[tuple[tuple[bool, bool, bool, int, int, int], UsualDishOut]] = []
    for ds in dish_stats.values():
        dish_obj = dish_rows.get(ds.dish_id)
        if dish_obj is None or dish_obj.restaurant is None:
            continue
        rest_obj = dish_obj.restaurant
        diet_ok, diet_reason = check_diet_compatibility(user.diet, dish_obj)
        conflicts = find_allergen_conflicts(
            user.allergens,
            dish_obj,
            custom_allergens=getattr(user, "custom_allergens", None),
        )
        safe_for_user = diet_ok and len(conflicts) == 0

        notes: list[str] = []
        if not rest_obj.is_open:
            notes.append("Restaurant is currently closed")
        if conflicts:
            notes.append(f"Conflicts with active allergen profile ({', '.join(conflicts)})")
        if not diet_ok and diet_reason:
            notes.append(diet_reason)

        out = UsualDishOut(
            dish_id=dish_obj.id,
            dish_name=dish_obj.name,
            restaurant_id=rest_obj.id,
            restaurant_name=rest_obj.name,
            restaurant_city=rest_obj.city,
            restaurant_is_open=rest_obj.is_open,
            unit_price=dish_obj.price,
            order_count=ds.order_count,
            total_quantity=ds.total_quantity,
            safe_for_user=safe_for_user,
            safety_note="; ".join(notes) if notes else None,
            image_url=dish_obj.image_url or "",
        )
        sort_key = (
            rest_obj.city.strip().lower() != user_city_lower,
            not safe_for_user,
            not rest_obj.is_open,
            -ds.order_count,
            -ds.total_quantity,
            ds.first_seen_rank,
        )
        usual_candidates.append((sort_key, out))

    usual_candidates.sort(key=lambda pair: pair[0])
    usual_dishes = [pair[1] for pair in usual_candidates[:5]]

    latest = orders[0]
    latest_rest_name = (
        latest.restaurant.name if latest.restaurant is not None else latest.restaurant_id
    )
    items_summary = ", ".join(f"{it.quantity}x {it.dish_name} ({it.dish_id})" for it in latest.items)
    last_order_summary = (
        f"Order {latest.id} from {latest_rest_name} ({latest.restaurant_id}): "
        f"{items_summary} — ₹{latest.total_amount}"
    )

    return UserPreferencesOut(
        total_past_orders=len(orders),
        favorite_restaurants=favorite_restaurants,
        usual_dishes=usual_dishes,
        last_order_summary=last_order_summary,
    )


def format_preference_context(prefs: UserPreferencesOut) -> str:
    """Format past-order preferences into compact context for Genie's system prompt."""
    if prefs.total_past_orders == 0:
        return "No past orders yet for this user."

    lines = [f"Total completed/placed orders: {prefs.total_past_orders}"]
    if prefs.last_order_summary:
        lines.append(f"Most recent order: {prefs.last_order_summary}")
    if prefs.favorite_restaurants:
        favs = ", ".join(
            f"{r.restaurant_name} ({r.restaurant_id}, {r.cuisine}, {r.city}, "
            f"{'open' if r.is_open else 'CLOSED'}, {r.order_count} orders)"
            for r in prefs.favorite_restaurants
        )
        lines.append(f"Favorite restaurants: {favs}")
    if prefs.usual_dishes:
        dishes_txt = []
        for d in prefs.usual_dishes:
            status_tag = (
                "SAFE & OPEN"
                if (d.safe_for_user and d.restaurant_is_open)
                else f"UNAVAILABLE/BLOCKED: {d.safety_note}"
            )
            dishes_txt.append(
                f"{d.dish_name} ({d.dish_id}) at {d.restaurant_name} ({d.restaurant_id}, "
                f"{d.restaurant_city}) ₹{d.unit_price} [ordered {d.order_count}x | {status_tag}]"
            )
        lines.append("Usual dishes: " + "; ".join(dishes_txt))
    return "\n".join(lines)
