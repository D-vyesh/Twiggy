"""Pydantic v2 schemas for B3 collaborative group orders."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.commerce import OrderOut

GroupSafetyMode = Literal["shared_strict", "individual"]
GroupStatus = Literal["OPEN", "PLACED", "CANCELLED"]


class CreateGroupOrderRequest(BaseModel):
    restaurant_id: str = Field(..., min_length=1, max_length=16)
    title: str = Field(default="Team Feast", min_length=1, max_length=120)
    safety_mode: GroupSafetyMode = "shared_strict"


class AddGroupItemRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateGroupItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class PlaceGroupOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=64)
    confirm_high_value: bool = False


class GroupMemberOut(BaseModel):
    user_id: str
    name: str
    diet: str
    allergens: list[str] = Field(default_factory=list)
    role: Literal["host", "member"]
    joined_at: datetime
    item_count: int = 0
    subtotal: int = 0


class GroupItemOut(BaseModel):
    id: str
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    unit_price: int
    quantity: int
    line_total: int
    added_by_user_id: str
    added_by_name: str
    is_safe: bool = True
    conflict_reason: str | None = None
    image_url: str = ""


class GroupOrderOut(BaseModel):
    id: str
    share_code: str
    title: str
    status: GroupStatus
    safety_mode: GroupSafetyMode
    host_user_id: str
    host_name: str
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    restaurant_cuisine: str
    restaurant_is_open: bool
    restaurant_image_url: str = ""
    delivery_address: str
    merged_diet: str
    merged_allergens: list[str] = Field(default_factory=list)
    members: list[GroupMemberOut] = Field(default_factory=list)
    items: list[GroupItemOut] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    estimated_eta_minutes: int = 30
    requires_high_value_confirm: bool = False
    has_conflicts: bool = False
    conflict_count: int = 0
    is_member: bool = False
    is_host: bool = False
    placed_order_id: str | None = None
    placed_order: OrderOut | None = None
    created_at: datetime
    updated_at: datetime


class GroupOrderPreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    share_code: str
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    merged_diet: str
    merged_allergens: list[str] = Field(default_factory=list)
    member_count: int
    items: list[GroupItemOut] = Field(default_factory=list)
    total_amount: int
    eta_minutes: int
    requires_high_value_confirm: bool = False
    high_value_warning: str | None = None


class GroupOrderPlacedOut(BaseModel):
    group_order: GroupOrderOut
    order: OrderOut
