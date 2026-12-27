"""Pydantic v2 schemas for Genie chat turns, tool traces, sessions, and preference memory."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.commerce import CartOut, OrderOut, OrderPreviewOut


class ToolCallTraceOut(BaseModel):
    """Structured record of a single MCP tool execution within a Genie turn (G1)."""

    call_id: str
    step: int
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    is_error: bool = False
    error_code: str | None = None
    duration_ms: int = 0
    summary: str = ""
    result: dict[str, Any] | None = None


class TokenUsageOut(BaseModel):
    """Accumulated LLM token usage across all tool-calling steps in a turn."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatTurnRequest(BaseModel):
    """Incoming user message payload for POST /api/chat and POST /api/chat/stream."""

    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("message")
    @classmethod
    def strip_and_require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned


class ChatMessageOut(BaseModel):
    """Persisted user or assistant message in a chat session."""

    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    tool_calls: list[ToolCallTraceOut] = Field(default_factory=list)
    created_at: datetime


class ChatSessionSummaryOut(BaseModel):
    """Summary metadata for a user's conversational session."""

    session_id: str
    title: str
    message_count: int
    updated_at: datetime


class ChatTurnOut(BaseModel):
    """Final completed turn payload returned by POST /api/chat and SSE `done` event."""

    session_id: str
    user_message_id: str
    assistant_message_id: str
    reply: str
    tool_calls: list[ToolCallTraceOut] = Field(default_factory=list)
    cart: CartOut
    active_preview: OrderPreviewOut | None = None
    latest_order: OrderOut | None = None
    usage: TokenUsageOut = Field(default_factory=TokenUsageOut)
    latency_ms: int = 0


class FavoriteRestaurantOut(BaseModel):
    """Aggregated favorite restaurant from past user orders (G2)."""

    restaurant_id: str
    restaurant_name: str
    cuisine: str
    city: str
    is_open: bool
    order_count: int


class UsualDishOut(BaseModel):
    """Aggregated usual dish from past orders, re-checked against active guardrails (G2)."""

    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    restaurant_is_open: bool
    unit_price: int
    order_count: int
    total_quantity: int
    safe_for_user: bool
    safety_note: str | None = None
    image_url: str = ""


class UserPreferencesOut(BaseModel):
    """User preference memory derived from order history (G2)."""

    total_past_orders: int = 0
    favorite_restaurants: list[FavoriteRestaurantOut] = Field(default_factory=list)
    usual_dishes: list[UsualDishOut] = Field(default_factory=list)
    last_order_summary: str | None = None
