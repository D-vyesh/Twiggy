"""Per-user isolated cart REST endpoints (M1, M2, M5)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.commerce import CartItemIn, CartItemUpdateIn, CartOut
from app.services.cart_service import add_to_cart, clear_cart, update_cart_item, view_cart

router = APIRouter(tags=["cart"])


@router.get("/api/cart", response_model=CartOut)
async def get_cart(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CartOut:
    return await view_cart(db, current_user)


@router.post("/api/cart/items", response_model=CartOut)
async def post_cart_item(
    payload: CartItemIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CartOut:
    return await add_to_cart(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=payload.replace_cart,
    )


@router.patch("/api/cart/items/{dish_id}", response_model=CartOut)
async def patch_cart_item(
    dish_id: str,
    payload: CartItemUpdateIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CartOut:
    return await update_cart_item(
        db,
        current_user,
        dish_id=dish_id,
        quantity=payload.quantity,
    )


@router.delete("/api/cart/items/{dish_id}", response_model=CartOut)
async def delete_cart_item(
    dish_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CartOut:
    return await update_cart_item(
        db,
        current_user,
        dish_id=dish_id,
        quantity=0,
    )


@router.delete("/api/cart", response_model=CartOut)
async def delete_cart(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CartOut:
    return await clear_cart(db, current_user)
