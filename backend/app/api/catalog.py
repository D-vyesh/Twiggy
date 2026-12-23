"""Restaurant search and menu discovery REST endpoints (M2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.commerce import MenuOut, RestaurantOut
from app.services.catalog_service import get_restaurant_menu, search_restaurants

router = APIRouter(tags=["catalog"])


@router.get("/api/restaurants", response_model=list[RestaurantOut])
async def list_restaurants(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    city: Annotated[str | None, Query()] = None,
    query: Annotated[str | None, Query()] = None,
    cuisine: Annotated[str | None, Query()] = None,
    veg_only: Annotated[bool | None, Query()] = None,
    jain_only: Annotated[bool | None, Query()] = None,
    max_price: Annotated[int | None, Query(ge=1)] = None,
    price_band: Annotated[int | None, Query(ge=1, le=4)] = None,
    max_price_band: Annotated[int | None, Query(ge=1, le=4)] = None,
    min_rating: Annotated[float | None, Query(ge=0.0, le=5.0)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=1)] = None,
    min_spice_level: Annotated[int | None, Query(ge=0, le=5)] = None,
    max_spice_level: Annotated[int | None, Query(ge=0, le=5)] = None,
    include_closed: Annotated[bool, Query()] = False,
    safe_only: Annotated[bool, Query()] = True,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[RestaurantOut]:
    return await search_restaurants(
        db,
        current_user,
        city=city,
        query=query,
        cuisine=cuisine,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        price_band=price_band,
        max_price_band=max_price_band,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        include_closed=include_closed,
        safe_only=safe_only,
        limit=limit,
    )


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuOut)
async def fetch_menu(
    restaurant_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    safe_only: Annotated[bool, Query()] = False,
    veg_only: Annotated[bool | None, Query()] = None,
    jain_only: Annotated[bool | None, Query()] = None,
    max_price: Annotated[int | None, Query(ge=1)] = None,
    min_spice_level: Annotated[int | None, Query(ge=0, le=5)] = None,
    max_spice_level: Annotated[int | None, Query(ge=0, le=5)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=1)] = None,
    query: Annotated[str | None, Query()] = None,
) -> MenuOut:
    return await get_restaurant_menu(
        db,
        current_user,
        restaurant_id,
        safe_only=safe_only,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        max_eta_minutes=max_eta_minutes,
        query=query,
    )
