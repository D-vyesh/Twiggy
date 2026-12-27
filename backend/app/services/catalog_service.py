"""Restaurant and menu catalog discovery with ETA calculation and safety annotation (M2 & M5)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import CITY_COORDINATES, resolve_supported_city
from app.db.models import Dish, Restaurant, User
from app.schemas.commerce import DishOut, MenuOut, RestaurantOut
from app.services.errors import NotFoundError
from app.services.eta_service import compute_distance_and_travel, compute_eta_from_travel
from app.services.guardrails import (
    check_diet_compatibility,
    find_allergen_conflicts,
    resolve_cuisine_filter,
    sanitize_restaurant_description,
)


def resolve_origin_for_city(user: User, target_city: str | None) -> tuple[float, float]:
    """Use user's exact coordinates for same-city requests; use city centroid for cross-city."""
    if target_city:
        resolved = resolve_supported_city(target_city) or target_city.strip()
        cleaned = resolved.lower()
        if cleaned and cleaned != user.city.strip().lower():
            for canonical, coords in CITY_COORDINATES.items():
                if canonical.lower() == cleaned:
                    return coords[0], coords[1]
    return user.lat, user.lng


_resolve_search_origin = resolve_origin_for_city


def _serialize_dish(dish: Dish, user: User, travel_minutes: int) -> DishOut:
    diet_ok, _ = check_diet_compatibility(user.diet, dish)
    conflicts = find_allergen_conflicts(
        user.allergens,
        dish,
        custom_allergens=getattr(user, "custom_allergens", None),
    )
    eta = compute_eta_from_travel(dish.prep_minutes, travel_minutes)
    return DishOut(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=list(dish.allergens or []),
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        image_url=dish.image_url or "",
        eta_minutes=eta,
        diet_compatible=diet_ok,
        allergen_conflicts=conflicts,
        safe_for_user=diet_ok and len(conflicts) == 0,
    )


async def search_restaurants(
    db: AsyncSession,
    user: User,
    *,
    city: str | None = None,
    query: str | None = None,
    cuisine: str | None = None,
    veg_only: bool | None = None,
    jain_only: bool | None = None,
    max_price: int | None = None,
    price_band: int | None = None,
    max_price_band: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    include_closed: bool = False,
    safe_only: bool = True,
    limit: int = 20,
) -> list[RestaurantOut]:
    """Search restaurants with full filtering, Haversine ETA, and sanitized descriptions."""
    raw_city = (city or user.city).strip()
    target_city = resolve_supported_city(raw_city) or raw_city
    resolved_cuisine = resolve_cuisine_filter(cuisine)
    origin_lat, origin_lng = _resolve_search_origin(user, target_city if city else None)
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))

    if target_city:
        stmt = stmt.where(Restaurant.city.ilike(target_city))
    if resolved_cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{resolved_cuisine}%"))
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if max_price_band is not None:
        stmt = stmt.where(Restaurant.price_band <= max_price_band)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if not include_closed:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = list((await db.scalars(stmt)).all())
    needle = query.strip().lower() if query else None

    results: list[RestaurantOut] = []
    for rest in restaurants:
        distance_km, travel_minutes = compute_distance_and_travel(
            origin_lat, origin_lng, rest.lat, rest.lng
        )

        rest_name_or_cuisine_match = (
            needle is None
            or needle in rest.name.lower()
            or needle in rest.cuisine.lower()
            or needle == rest.id.lower()
        )

        serialized_dishes = [_serialize_dish(d, user, travel_minutes) for d in rest.dishes]
        filtered_dishes: list[DishOut] = []
        for d in serialized_dishes:
            if safe_only and not d.safe_for_user:
                continue
            if veg_only and d.veg_type != "veg":
                continue
            if jain_only and (d.veg_type != "veg" or not d.jain_friendly):
                continue
            if max_price is not None and d.price > max_price:
                continue
            if max_eta_minutes is not None and d.eta_minutes > max_eta_minutes:
                continue
            if min_spice_level is not None and d.spice_level < min_spice_level:
                continue
            if max_spice_level is not None and d.spice_level > max_spice_level:
                continue
            if needle and not rest_name_or_cuisine_match and needle not in d.name.lower():
                continue
            filtered_dishes.append(d)

        # Require at least one matching dish when dish-level filters or a dish query were supplied
        dish_filter_active = any(
            v is not None and v is not False
            for v in (
                veg_only,
                jain_only,
                max_price,
                max_eta_minutes,
                min_spice_level,
                max_spice_level,
            )
        )
        if needle and not rest_name_or_cuisine_match and not filtered_dishes:
            continue
        if dish_filter_active and not filtered_dishes:
            continue
        if safe_only and not filtered_dishes and serialized_dishes:
            continue

        # Sort matching dishes (query-name matches first, then rating desc, price asc, ETA asc)
        if needle:
            filtered_dishes.sort(
                key=lambda d: (needle not in d.name.lower(), -d.rating, d.price, d.eta_minutes)
            )
        else:
            filtered_dishes.sort(key=lambda d: (-d.rating, d.price, d.eta_minutes))
        eta_pool = filtered_dishes if filtered_dishes else serialized_dishes
        est_eta = (
            min(d.eta_minutes for d in eta_pool)
            if eta_pool
            else compute_eta_from_travel(20, travel_minutes)
        )
        if max_eta_minutes is not None and est_eta > max_eta_minutes:
            continue

        min_price = min((d.price for d in eta_pool), default=None)
        safe_desc, _ = sanitize_restaurant_description(rest.description)

        results.append(
            RestaurantOut(
                id=rest.id,
                name=rest.name,
                city=rest.city,
                cuisine=rest.cuisine,
                description=safe_desc,
                lat=rest.lat,
                lng=rest.lng,
                rating=rest.rating,
                open_hours=rest.open_hours,
                is_open=rest.is_open,
                price_band=rest.price_band,
                image_url=rest.image_url or "",
                distance_km=distance_km,
                travel_minutes=travel_minutes,
                estimated_eta_minutes=est_eta,
                min_dish_price=min_price,
                matching_dishes=filtered_dishes[:5],
            )
        )

    results.sort(key=lambda r: (not r.is_open, -r.rating, r.estimated_eta_minutes))
    return results[: max(1, min(limit, 100))]


async def get_restaurant_menu(
    db: AsyncSession,
    user: User,
    restaurant_id: str,
    *,
    safe_only: bool = False,
    veg_only: bool | None = None,
    jain_only: bool | None = None,
    max_price: int | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    max_eta_minutes: int | None = None,
    query: str | None = None,
) -> MenuOut:
    """Return a restaurant's sanitized profile and menu enriched with ETA & safety flags."""
    rest = await db.scalar(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id.strip().upper())
    )
    if rest is None:
        raise NotFoundError(
            f"Restaurant '{restaurant_id}' was not found.",
            code="RESTAURANT_NOT_FOUND",
            details={"restaurant_id": restaurant_id},
        )

    origin_lat, origin_lng = resolve_origin_for_city(user, rest.city)
    distance_km, travel_minutes = compute_distance_and_travel(
        origin_lat, origin_lng, rest.lat, rest.lng
    )
    safe_desc, _ = sanitize_restaurant_description(rest.description)

    needle = query.strip().lower() if query else None
    all_dishes = [_serialize_dish(d, user, travel_minutes) for d in rest.dishes]
    visible_dishes: list[DishOut] = []
    for d in all_dishes:
        if safe_only and not d.safe_for_user:
            continue
        if veg_only and d.veg_type != "veg":
            continue
        if jain_only and (d.veg_type != "veg" or not d.jain_friendly):
            continue
        if max_price is not None and d.price > max_price:
            continue
        if min_spice_level is not None and d.spice_level < min_spice_level:
            continue
        if max_spice_level is not None and d.spice_level > max_spice_level:
            continue
        if max_eta_minutes is not None and d.eta_minutes > max_eta_minutes:
            continue
        if needle and needle not in d.name.lower():
            continue
        visible_dishes.append(d)

    visible_dishes.sort(key=lambda d: (not d.safe_for_user, -d.rating, d.price))
    est_eta = (
        min(d.eta_minutes for d in all_dishes)
        if all_dishes
        else compute_eta_from_travel(20, travel_minutes)
    )
    min_price = min((d.price for d in all_dishes), default=None)

    restaurant_out = RestaurantOut(
        id=rest.id,
        name=rest.name,
        city=rest.city,
        cuisine=rest.cuisine,
        description=safe_desc,
        lat=rest.lat,
        lng=rest.lng,
        rating=rest.rating,
        open_hours=rest.open_hours,
        is_open=rest.is_open,
        price_band=rest.price_band,
        image_url=rest.image_url or "",
        distance_km=distance_km,
        travel_minutes=travel_minutes,
        estimated_eta_minutes=est_eta,
        min_dish_price=min_price,
        matching_dishes=[],
    )
    return MenuOut(restaurant=restaurant_out, dishes=visible_dishes)
