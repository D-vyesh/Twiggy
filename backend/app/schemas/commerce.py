"""Pydantic v2 schemas for restaurants, menus, carts, previews, and orders (M2)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    image_url: str = ""
    eta_minutes: int
    diet_compatible: bool
    allergen_conflicts: list[str]
    safe_for_user: bool


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    image_url: str = ""
    distance_km: float
    travel_minutes: int
    estimated_eta_minutes: int
    min_dish_price: int | None = None
    matching_dishes: list[DishOut] = Field(default_factory=list)


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


class CartItemIn(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = False


class CartItemUpdateIn(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class CartItemOut(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: int
    quantity: int
    line_total: int
    prep_minutes: int
    image_url: str = ""


class CartOut(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_is_open: bool | None = None
    items: list[CartItemOut] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    estimated_eta_minutes: int | None = None
    default_budget: int = 500
    exceeds_budget: bool = False
    requires_high_value_confirm: bool = False


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    items: list[CartItemOut]
    total_amount: int
    eta_minutes: int
    exceeds_budget: bool
    budget_warning: str | None = None
    requires_high_value_confirm: bool
    high_value_warning: str | None = None


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=64)
    confirm_high_value: bool = False


class OrderItemOut(BaseModel):
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int
    image_url: str = ""


class OrderOut(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    total_amount: int
    eta_minutes: int
    status: str
    progress_percent: int
    placed_at: datetime
    cancelled_at: datetime | None = None
    items: list[OrderItemOut]
