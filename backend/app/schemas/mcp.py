"""Typed Pydantic v2 output schemas for the Twiggy MCP Server tools (M3).

Every MCP tool returns an object-rooted Pydantic model so MCP `tools/list` advertises
strict JSON `outputSchema` contracts and `tools/call` emits typed `structuredContent`.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.commerce import CartOut, DishOut, RestaurantOut


class SearchRestaurantsOut(BaseModel):
    """Structured output for `search_restaurants`."""

    city: str = Field(..., description="City searched for restaurants.")
    user_diet: str = Field(..., description="Authenticated user's active diet constraint.")
    user_allergens: list[str] = Field(
        default_factory=list,
        description="Authenticated user's blocked allergens (canonical names).",
    )
    user_default_budget: int = Field(
        ..., description="Authenticated user's default order budget in INR."
    )
    total_results: int = Field(..., description="Number of matching restaurants returned.")
    restaurants: list[RestaurantOut] = Field(
        default_factory=list,
        description="Matching restaurants with distance-based ETA and top matching dishes.",
    )


class GetMenuOut(BaseModel):
    """Structured output for `get_menu`."""

    restaurant: RestaurantOut = Field(
        ..., description="Sanitized restaurant profile, distance, and open status."
    )
    dishes: list[DishOut] = Field(
        default_factory=list,
        description="Restaurant dishes annotated with ETA, diet compatibility, and allergen safety.",
    )
    total_dishes: int = Field(..., description="Number of dishes returned after optional filters.")
    safe_dishes_count: int = Field(
        ..., description="Count of returned dishes safe for the user's diet and allergens."
    )
    closed_warning: str | None = Field(
        default=None,
        description="Explicit warning when the restaurant is currently closed and cannot take orders.",
    )


class MCPCartOut(CartOut):
    """Structured output for `add_to_cart` and `view_cart` with user profile context."""

    delivery_address: str = Field(
        ..., description="Authenticated user's profile delivery address (read-only)."
    )
    user_diet: str = Field(..., description="Authenticated user's active diet constraint.")
    user_allergens: list[str] = Field(
        default_factory=list,
        description="Authenticated user's blocked allergens (canonical names).",
    )
