"""Genie multi-turn agent orchestrator, TurnSafetyGate, and SSE event generator (M4, G1–G3)."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import ASGIApp

from app.agent.llm_client import (
    LLMStepComplete,
    LLMStreamClient,
    LLMTextDelta,
    OpenAICompatibleLLMClient,
)
from app.agent.mcp_bridge import MCPToolBridge, MCPToolCallOutcome, open_mcp_tool_bridge
from app.agent.prompts import build_system_prompt, format_prior_tool_calls_for_context
from app.config import get_settings
from app.db.models import ChatMessage, OrderConfirmation, User, utcnow
from app.schemas.chat import (
    ChatMessageOut,
    ChatSessionSummaryOut,
    ChatTurnOut,
    TokenUsageOut,
    ToolCallTraceOut,
)
from app.schemas.commerce import CartOut, OrderOut, OrderPreviewOut
from app.services import cart_service, order_service
from app.services.auth_service import ensure_utc
from app.services.cart_service import compute_cart_hash, fetch_user_cart_rows, serialize_cart
from app.services.context_service import get_prompt_weather_context
from app.services.errors import DomainError, NotFoundError
from app.services.preference_service import get_user_preferences

logger = logging.getLogger(__name__)

_AFFIRMATIVE_RE = re.compile(
    r"\b("
    r"yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed|confirming|"
    r"place\s+it|place\s+order|place\s+the\s+order|place\s+my\s+order|"
    r"order\s+it|go\s+ahead|proceed|do\s+it|approve|approved|final\s+confirm|"
    r"haan|han|haanji|haan\s+ji|hanji|ji|bilkul|theek\s+hai|thik\s+hai|pakka|"
    r"kar\s+do|kardo|order\s+kar\s+do|order\s+kardo|order\s+karo|"
    r"bhej\s+do|bhejdo|mangwa\s+lo|mangwalo|manga\s+lo|mangalo|"
    r"manga\s+do|mangado|confirm\s+karo|confirm\s+kar\s+do|chalo\s+order\s+karo"
    r")\b",
    re.IGNORECASE,
)

_NEGATION_OR_EDIT_RE = re.compile(
    r"\b("
    r"no|nope|nah|don't|do\s+not|cancel|stop|wait|hold\s+on|not\s+yet|"
    r"instead|swap|replace|change|remove|delete|make\s+it|add\s+more|less\s+spicy|more\s+spicy|"
    r"nahi|nahin|naa|mat|ruko|ruk\s+jao|rukjao|rehne\s+do|rehnedo|chhodo|chodo|"
    r"badal|badlo|hata|hatao|nikal|nikalo|do\s+plate|do\s+kar|teen\s+kar|"
    r"char\s+kar|chaar\s+kar|paanch\s+kar|panch\s+kar|"
    r"\d+\s*(?:plate|plates|piece|pieces|pcs|x)?\s*(?:kar|kardo|kar\s+do|chahiye)|"
    r"ek\s+aur|aur\s+add|kam\s+teekha|zyada\s+teekha|jada\s+teekha|"
    r"kam\s+mirchi|zyada\s+mirchi|jada\s+mirchi|mirchi\s+kam|"
    r"bina|iske\s+badle|dusra|doosra|extra"
    r")\b",
    re.IGNORECASE,
)


def _is_truncated_reply(text: str, finish_reason: str | None) -> bool:
    """Detect premature mid-sentence micro-fragments (e.g. 'I noticed you') for 1-shot retry."""
    cleaned = text.strip()
    if not cleaned:
        return False
    ends_cleanly = cleaned.endswith((".", "!", "?", "।", "”", '"', ")", "`", "*"))
    if finish_reason in {"length", "content_filter"} and not ends_cleanly:
        return True
    return len(cleaned) < 35 and not ends_cleanly


def is_affirmative_confirmation(user_text: str) -> bool:
    """Return True when the user's message is an explicit confirmation rather than an edit/cancel."""
    cleaned = user_text.strip()
    if not cleaned:
        return False
    if _NEGATION_OR_EDIT_RE.search(cleaned):
        return False
    return bool(_AFFIRMATIVE_RE.search(cleaned))


@dataclass
class ChatStreamEvent:
    """Typed SSE event frame yielded during a Genie chat turn."""

    event: str
    data: dict[str, Any]


async def _sync_db_view(db: AsyncSession, user: User) -> None:
    """Reload `user` cleanly without expiring detached/earlier turn message instances."""
    await db.refresh(user)


async def get_active_order_preview(
    db: AsyncSession, user: User
) -> tuple[OrderConfirmation | None, OrderPreviewOut | None]:
    """Return the latest valid, unconsumed OrderConfirmation matching the user's current cart."""
    cart_rows = await fetch_user_cart_rows(db, user.id)
    if not cart_rows:
        return None, None

    current_hash = compute_cart_hash(cart_rows)
    conf = await db.scalar(
        select(OrderConfirmation)
        .execution_options(populate_existing=True)
        .where(
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.consumed_at.is_(None),
            OrderConfirmation.cart_hash == current_hash,
        )
        .order_by(OrderConfirmation.created_at.desc())
        .limit(1)
    )
    if conf is None or ensure_utc(conf.expires_at) <= utcnow():
        return None, None

    cart_out = serialize_cart(user, cart_rows)
    if cart_out.restaurant_id is None or cart_out.restaurant_name is None:
        return None, None

    settings = get_settings()
    budget_warning = (
        f"Order total ₹{cart_out.subtotal} exceeds your default budget of ₹{user.default_budget}."
        if cart_out.exceeds_budget
        else None
    )
    high_value_warning = None
    if conf.requires_high_value_confirm:
        if conf.high_value_confirmed:
            high_value_warning = (
                f"High-value order (₹{cart_out.subtotal} > ₹{settings.high_value_order_threshold}): "
                "Step 1/2 confirmed. Reply 'yes' once more to place the order."
            )
        else:
            high_value_warning = (
                f"High-value order alert: total ₹{cart_out.subtotal} exceeds "
                f"₹{settings.high_value_order_threshold}. Explicit two-step confirmation is "
                "required before placing this order."
            )

    preview = OrderPreviewOut(
        confirmation_id=conf.id,
        expires_at=ensure_utc(conf.expires_at),
        restaurant_id=cart_out.restaurant_id,
        restaurant_name=cart_out.restaurant_name,
        delivery_address=user.address,
        items=cart_out.items,
        total_amount=cart_out.subtotal,
        eta_minutes=cart_out.estimated_eta_minutes or 30,
        exceeds_budget=cart_out.exceeds_budget,
        budget_warning=budget_warning,
        requires_high_value_confirm=conf.requires_high_value_confirm,
        high_value_warning=high_value_warning,
    )
    return conf, preview


class TurnSafetyGate:
    """Deterministic code-level confirmation & >₹2,000 two-turn gate for conversational turns.

    Guarantees that even if a prompt-injected restaurant description instructs the LLM that an
    order is "pre-approved", Genie cannot call `place_order` in the same turn that created the
    preview, cannot place an order on a non-affirmative message, and cannot place a >₹2,000
    order without two distinct affirmative user turns.
    """

    def __init__(self, *, user: User, user_message: str, turn_started_at: datetime) -> None:
        self.user = user
        self.user_message = user_message
        self.user_is_affirmative = is_affirmative_confirmation(user_message)
        self.turn_started_at = ensure_utc(turn_started_at)
        self.minted_confirmation_ids_this_turn: set[str] = set()
        self.cart_mutated_this_turn: bool = False
        self.high_value_step1_recorded_this_turn: bool = False
        self.order_placed_this_turn: bool = False

    def record_tool_outcome(self, outcome: MCPToolCallOutcome) -> None:
        if outcome.is_error:
            return
        if outcome.tool_name == "add_to_cart":
            self.cart_mutated_this_turn = True
        elif outcome.tool_name == "preview_order" and outcome.structured_result:
            conf_id = outcome.structured_result.get("confirmation_id")
            if isinstance(conf_id, str) and conf_id:
                self.minted_confirmation_ids_this_turn.add(conf_id)
        elif outcome.tool_name == "place_order":
            self.order_placed_this_turn = True

    async def intercept_place_order(
        self,
        db: AsyncSession,
        raw_args: dict[str, Any],
    ) -> tuple[MCPToolCallOutcome | None, dict[str, Any]]:
        """Return `(blocked_outcome, effective_args)`. When `blocked_outcome` is None, proceed."""
        conf_id = str(raw_args.get("confirmation_id") or "").strip()

        if (
            self.cart_mutated_this_turn
            or conf_id in self.minted_confirmation_ids_this_turn
        ):
            payload = {
                "error": True,
                "code": "PREVIEW_CONFIRMATION_TURN_REQUIRED",
                "detail": (
                    "Order preview was created or updated in this turn. Present the cart preview "
                    "(items, total, ETA, delivery address) to the user and wait for their "
                    "explicit 'yes' reply in the next message before calling place_order."
                ),
            }
            return self._blocked(raw_args, "PREVIEW_CONFIRMATION_TURN_REQUIRED", payload), raw_args

        if not self.user_is_affirmative:
            payload = {
                "error": True,
                "code": "EXPLICIT_USER_CONFIRMATION_REQUIRED",
                "detail": (
                    "The user's message did not explicitly confirm placing the order. "
                    "Show the preview and ask the user to reply 'yes' before calling place_order."
                ),
            }
            return self._blocked(raw_args, "EXPLICIT_USER_CONFIRMATION_REQUIRED", payload), raw_args

        if not conf_id:
            return None, raw_args

        conf = await db.get(OrderConfirmation, conf_id, populate_existing=True)
        if conf is None or conf.user_id != self.user.id or conf.consumed_at is not None:
            # Let /mcp return its canonical INVALID_CONFIRMATION_ID / CONFIRMATION_ALREADY_USED
            return None, raw_args

        if ensure_utc(conf.created_at) >= self.turn_started_at:
            payload = {
                "error": True,
                "code": "PREVIEW_CONFIRMATION_TURN_REQUIRED",
                "detail": (
                    "Present the preview to the user first and wait for their explicit 'yes' "
                    "in the next turn before calling place_order."
                ),
            }
            return self._blocked(raw_args, "PREVIEW_CONFIRMATION_TURN_REQUIRED", payload), raw_args

        if conf.requires_high_value_confirm:
            if self.high_value_step1_recorded_this_turn or not conf.high_value_confirmed:
                if not conf.high_value_confirmed:
                    conf.high_value_confirmed = True
                    await db.commit()
                self.high_value_step1_recorded_this_turn = True
                settings = get_settings()
                payload = {
                    "error": True,
                    "code": "HIGH_VALUE_SECOND_CONFIRMATION_REQUIRED",
                    "detail": (
                        f"First confirmation recorded for high-value order of ₹{conf.total_amount} "
                        f"(exceeds ₹{settings.high_value_order_threshold}). Do NOT call "
                        "place_order again in this turn—ask the user one final time to confirm "
                        f"placing this ₹{conf.total_amount} order."
                    ),
                }
                return (
                    self._blocked(raw_args, "HIGH_VALUE_SECOND_CONFIRMATION_REQUIRED", payload),
                    raw_args,
                )

            updated_args = dict(raw_args)
            updated_args["confirm_high_value"] = True
            return None, updated_args

        return None, raw_args

    @staticmethod
    def _blocked(
        raw_args: dict[str, Any], code: str, payload: dict[str, Any]
    ) -> MCPToolCallOutcome:
        return MCPToolCallOutcome(
            tool_name="place_order",
            arguments=raw_args,
            is_error=True,
            error_code=code,
            duration_ms=1,
            summary=f"Safety gate ({code}): awaiting user confirmation turn",
            structured_result=payload,
            llm_content=json.dumps(payload, ensure_ascii=False),
        )


class GenieAgent:
    """Conversational ordering agent powered by `/mcp` tools and code-level safety gates."""

    def __init__(self, llm_client: LLMStreamClient | None = None) -> None:
        self._llm = llm_client or OpenAICompatibleLLMClient()

    async def _load_history_messages(
        self, db: AsyncSession, *, user_id: str, session_id: str, limit: int
    ) -> list[dict[str, Any]]:
        rows = list(
            (
                await db.scalars(
                    select(ChatMessage)
                    .where(
                        ChatMessage.user_id == user_id,
                        ChatMessage.session_id == session_id,
                    )
                    .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
                    .limit(limit)
                )
            ).all()
        )
        rows.reverse()

        messages: list[dict[str, Any]] = []
        for row in rows:
            if row.role == "user":
                messages.append({"role": "user", "content": row.content})
            elif row.role == "assistant":
                trace_note = format_prior_tool_calls_for_context(row.tool_calls)
                combined = (
                    f"{row.content}\n\n{trace_note}".strip() if trace_note else row.content
                )
                if combined:
                    messages.append({"role": "assistant", "content": combined})
        return messages

    async def run_turn_stream(
        self,
        db: AsyncSession,
        *,
        user: User,
        raw_token: str,
        message: str,
        session_id: str | None = None,
        mcp_asgi_app: ASGIApp | None = None,
        mcp_server: MCPServer | None = None,
    ) -> AsyncIterator[ChatStreamEvent]:
        """Execute a full streaming Genie turn, yielding typed SSE events."""
        settings = get_settings()
        started_perf = time.perf_counter()
        turn_started_at = utcnow()
        active_session_id = (session_id or "").strip() or f"sess_{uuid.uuid4().hex[:16]}"

        # Snapshot pre-turn state before persisting current message
        history_messages = await self._load_history_messages(
            db,
            user_id=user.id,
            session_id=active_session_id,
            limit=settings.agent_history_limit,
        )
        initial_cart = await cart_service.view_cart(db, user)
        pre_turn_conf, active_preview = await get_active_order_preview(db, user)
        pre_turn_conf_id = pre_turn_conf.id if pre_turn_conf is not None else None
        preferences = await get_user_preferences(db, user)
        try:
            weather_context = await get_prompt_weather_context(user)
        except (OSError, ValueError, RuntimeError):
            weather_context = None

        user_msg = ChatMessage(
            user_id=user.id,
            session_id=active_session_id,
            role="user",
            content=message,
            tool_calls=None,
        )
        db.add(user_msg)
        await db.commit()
        await db.refresh(user_msg)
        user_msg_id = str(user_msg.id)

        yield ChatStreamEvent(
            event="session",
            data={"session_id": active_session_id, "user_message_id": user_msg_id},
        )

        system_prompt = build_system_prompt(
            user=user,
            cart=initial_cart,
            active_confirmation=pre_turn_conf,
            preferences=preferences,
            weather_context=weather_context,
        )
        llm_messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            *history_messages,
            {"role": "user", "content": message},
        ]

        gate = TurnSafetyGate(
            user=user, user_message=message, turn_started_at=turn_started_at
        )
        traces: list[ToolCallTraceOut] = []
        reply_chunks: list[str] = []
        usage = TokenUsageOut()
        latest_cart: CartOut = initial_cart
        latest_order: OrderOut | None = None

        async with open_mcp_tool_bridge(
            raw_token, mcp_asgi_app=mcp_asgi_app, mcp_server=mcp_server
        ) as bridge:
            openai_tools = bridge.list_openai_tools()
            truncation_retries = 0

            for step_idx in range(1, settings.agent_max_steps + 1):
                allow_tools = step_idx < settings.agent_max_steps and truncation_retries == 0
                step_tools = openai_tools if allow_tools else []

                if reply_chunks and not reply_chunks[-1].endswith(("\n", " ")):
                    separator_needed = True
                else:
                    separator_needed = False
                emitted_text_in_step = False
                step_complete: LLMStepComplete | None = None
                step_aborted_after_mutation = False

                try:
                    async for item in self._llm.stream_step(
                        messages=llm_messages, tools=step_tools
                    ):
                        if isinstance(item, LLMTextDelta):
                            if separator_needed and not emitted_text_in_step:
                                reply_chunks.append("\n\n")
                                yield ChatStreamEvent(event="token", data={"delta": "\n\n"})
                            emitted_text_in_step = True
                            reply_chunks.append(item.delta)
                            yield ChatStreamEvent(event="token", data={"delta": item.delta})
                        elif isinstance(item, LLMStepComplete):
                            step_complete = item
                except DomainError as llm_exc:
                    if llm_exc.status_code in {429, 502, 503} and (
                        (gate.order_placed_this_turn and latest_order is not None)
                        or (active_preview is not None and not reply_chunks)
                    ):
                        logger.warning(
                            "Transient LLM error (%s) after order/preview tool succeeded; "
                            "completing turn with deterministic fallback reply.",
                            llm_exc.code,
                        )
                        step_aborted_after_mutation = True
                        break
                    raise

                if step_complete is None or step_aborted_after_mutation:
                    break

                usage.prompt_tokens += step_complete.prompt_tokens
                usage.completion_tokens += step_complete.completion_tokens
                usage.total_tokens += step_complete.total_tokens

                if not step_complete.tool_calls:
                    combined_so_far = "".join(reply_chunks).strip()
                    if (
                        truncation_retries == 0
                        and step_idx < settings.agent_max_steps
                        and (traces or len(combined_so_far) < 25)
                        and _is_truncated_reply(combined_so_far, step_complete.finish_reason)
                    ):
                        truncation_retries += 1
                        logger.warning(
                            "Detected premature truncated LLM reply (%r, finish_reason=%s); "
                            "retrying final synthesis once.",
                            combined_so_far,
                            step_complete.finish_reason,
                        )
                        llm_messages.append(
                            {"role": "assistant", "content": step_complete.content or ""}
                        )
                        llm_messages.append(
                            {
                                "role": "user",
                                "content": (
                                    "Your previous response was cut off mid-sentence. "
                                    "Write a complete, concise reply answering the user's request "
                                    "based on the tool results above without calling more tools."
                                ),
                            }
                        )
                        reply_chunks.clear()
                        continue
                    break

                assistant_turn_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": step_complete.content or "",
                    "tool_calls": step_complete.tool_calls,
                }
                llm_messages.append(assistant_turn_msg)

                for tc in step_complete.tool_calls:
                    call_id = str(tc.get("id") or f"call_{len(traces) + 1}")
                    fn_block = tc.get("function") or {}
                    tool_name = str(fn_block.get("name") or "")
                    raw_args_str = str(fn_block.get("arguments") or "{}")
                    try:
                        parsed_args = json.loads(raw_args_str)
                        if not isinstance(parsed_args, dict):
                            parsed_args = {}
                    except json.JSONDecodeError:
                        parsed_args = {}

                    yield ChatStreamEvent(
                        event="tool_call_start",
                        data={
                            "call_id": call_id,
                            "step": step_idx,
                            "tool_name": tool_name,
                            "arguments": parsed_args,
                        },
                    )

                    outcome = await self._execute_gated_tool(
                        db,
                        bridge=bridge,
                        gate=gate,
                        tool_name=tool_name,
                        parsed_args=parsed_args,
                    )
                    gate.record_tool_outcome(outcome)

                    trace = ToolCallTraceOut(
                        call_id=call_id,
                        step=step_idx,
                        tool_name=tool_name,
                        arguments=outcome.arguments,
                        is_error=outcome.is_error,
                        error_code=outcome.error_code,
                        duration_ms=outcome.duration_ms,
                        summary=outcome.summary,
                        result=outcome.structured_result,
                    )
                    traces.append(trace)

                    yield ChatStreamEvent(
                        event="tool_call_result",
                        data=trace.model_dump(mode="json"),
                    )

                    if not outcome.is_error and outcome.structured_result:
                        if tool_name in {"add_to_cart", "view_cart"}:
                            latest_cart = CartOut.model_validate(outcome.structured_result)
                            if tool_name == "add_to_cart":
                                active_preview = None
                            yield ChatStreamEvent(
                                event="cart_updated",
                                data=latest_cart.model_dump(mode="json"),
                            )
                        elif tool_name == "preview_order":
                            active_preview = OrderPreviewOut.model_validate(
                                outcome.structured_result
                            )
                            yield ChatStreamEvent(
                                event="preview_ready",
                                data=active_preview.model_dump(mode="json"),
                            )
                        elif tool_name == "place_order":
                            latest_order = OrderOut.model_validate(outcome.structured_result)
                            active_preview = None
                            await _sync_db_view(db, user)
                            latest_cart = await cart_service.view_cart(db, user)
                            yield ChatStreamEvent(
                                event="cart_updated",
                                data=latest_cart.model_dump(mode="json"),
                            )
                            yield ChatStreamEvent(
                                event="order_updated",
                                data=latest_order.model_dump(mode="json"),
                            )
                        elif tool_name in {"track_order", "cancel_order"}:
                            latest_order = OrderOut.model_validate(outcome.structured_result)
                            yield ChatStreamEvent(
                                event="order_updated",
                                data=latest_order.model_dump(mode="json"),
                            )

                    llm_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call_id,
                            "content": outcome.llm_content,
                        }
                    )

        # If the LLM politely asked the 2nd high-value confirmation question without calling
        # place_order on the user's 1st affirmative turn, record Step 1 confirmation now.
        await _sync_db_view(db, user)
        if (
            pre_turn_conf_id is not None
            and gate.user_is_affirmative
            and not gate.cart_mutated_this_turn
            and not gate.order_placed_this_turn
        ):
            still_conf = await db.get(
                OrderConfirmation, pre_turn_conf_id, populate_existing=True
            )
            if (
                still_conf is not None
                and still_conf.consumed_at is None
                and still_conf.requires_high_value_confirm
                and not still_conf.high_value_confirmed
            ):
                still_conf.high_value_confirmed = True
                await db.commit()

        latest_cart = await cart_service.view_cart(db, user)
        _, active_preview = await get_active_order_preview(db, user)
        if latest_order is None:
            try:
                candidate_order = await order_service.track_latest_order(db, user)
                if candidate_order.status not in {"DELIVERED", "CANCELLED"}:
                    latest_order = candidate_order
            except NotFoundError:
                latest_order = None

        final_reply = "".join(reply_chunks).strip()
        if not final_reply:
            final_reply = self._build_fallback_reply(
                traces=traces, active_preview=active_preview, latest_order=latest_order
            )
            yield ChatStreamEvent(event="token", data={"delta": final_reply})
        elif (
            gate.order_placed_this_turn
            and latest_order is not None
            and latest_order.id not in final_reply
        ):
            fallback_tail = self._build_fallback_reply(
                traces=traces, active_preview=active_preview, latest_order=latest_order
            )
            delta_tail = f"\n\n{fallback_tail}"
            final_reply = f"{final_reply}{delta_tail}"
            yield ChatStreamEvent(event="token", data={"delta": delta_tail})

        assistant_msg = ChatMessage(
            user_id=user.id,
            session_id=active_session_id,
            role="assistant",
            content=final_reply,
            tool_calls=[t.model_dump(mode="json") for t in traces],
        )
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)
        assistant_msg_id = str(assistant_msg.id)

        latency_ms = max(1, round((time.perf_counter() - started_perf) * 1000))
        turn_out = ChatTurnOut(
            session_id=active_session_id,
            user_message_id=user_msg_id,
            assistant_message_id=assistant_msg_id,
            reply=final_reply,
            tool_calls=traces,
            cart=latest_cart,
            active_preview=active_preview,
            latest_order=latest_order,
            usage=usage,
            latency_ms=latency_ms,
        )
        yield ChatStreamEvent(event="done", data=turn_out.model_dump(mode="json"))

    async def _execute_gated_tool(
        self,
        db: AsyncSession,
        *,
        bridge: MCPToolBridge,
        gate: TurnSafetyGate,
        tool_name: str,
        parsed_args: dict[str, Any],
    ) -> MCPToolCallOutcome:
        effective_args = parsed_args
        if tool_name == "place_order":
            await _sync_db_view(db, gate.user)
            blocked, effective_args = await gate.intercept_place_order(db, parsed_args)
            if blocked is not None:
                return blocked
        return await bridge.call_tool(tool_name, effective_args)

    @staticmethod
    def _build_fallback_reply(
        *,
        traces: list[ToolCallTraceOut],
        active_preview: OrderPreviewOut | None,
        latest_order: OrderOut | None,
    ) -> str:
        if latest_order is not None and any(
            t.tool_name == "place_order" and not t.is_error for t in traces
        ):
            return (
                f"Order **{latest_order.id}** from **{latest_order.restaurant_name}** is placed! "
                f"Total: **₹{latest_order.total_amount}** · ETA: **{latest_order.eta_minutes} mins** "
                f"to **{latest_order.delivery_address}**."
            )
        if active_preview is not None:
            items_txt = ", ".join(
                f"{it.quantity}x {it.dish_name} (₹{it.line_total})"
                for it in active_preview.items
            )
            prompt_tail = (
                "Because this order exceeds ₹2,000, please confirm twice—reply **yes** to proceed."
                if active_preview.requires_high_value_confirm
                else "Reply **yes** to place this order, or let me know if you'd like any edits."
            )
            return (
                f"Here is your order preview from **{active_preview.restaurant_name}**: "
                f"{items_txt} — Total **₹{active_preview.total_amount}**, "
                f"ETA **{active_preview.eta_minutes} mins** to **{active_preview.delivery_address}**. "
                f"{prompt_tail}"
            )
        if traces:
            return traces[-1].summary
        return "How can I help with your Twiggy order today?"


async def list_user_chat_sessions(
    db: AsyncSession, user: User
) -> list[ChatSessionSummaryOut]:
    """List chat sessions owned by `user`, ordered by most recent message activity."""
    stmt = (
        select(
            ChatMessage.session_id,
            func.count(ChatMessage.id).label("msg_count"),
            func.max(ChatMessage.created_at).label("last_at"),
        )
        .where(ChatMessage.user_id == user.id)
        .group_by(ChatMessage.session_id)
        .order_by(func.max(ChatMessage.created_at).desc())
        .limit(25)
    )
    grouped = (await db.execute(stmt)).all()
    if not grouped:
        return []

    session_ids = [row.session_id for row in grouped]
    first_user_msgs = (
        await db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.user_id == user.id,
                ChatMessage.session_id.in_(session_ids),
                ChatMessage.role == "user",
            )
            .order_by(ChatMessage.created_at.asc())
        )
    ).all()
    first_title_by_session: dict[str, str] = {}
    for msg in first_user_msgs:
        if msg.session_id not in first_title_by_session:
            snippet = msg.content.strip().replace("\n", " ")
            first_title_by_session[msg.session_id] = (
                snippet[:48] + "…" if len(snippet) > 48 else snippet
            )

    summaries: list[ChatSessionSummaryOut] = []
    for row in grouped:
        summaries.append(
            ChatSessionSummaryOut(
                session_id=row.session_id,
                title=first_title_by_session.get(row.session_id, "New Genie Order"),
                message_count=int(row.msg_count),
                updated_at=ensure_utc(row.last_at),
            )
        )
    return summaries


async def get_user_chat_messages(
    db: AsyncSession, user: User, session_id: str
) -> list[ChatMessageOut]:
    """Return ordered messages for a session owned by `user` (404 if absent or cross-user)."""
    rows = list(
        (
            await db.scalars(
                select(ChatMessage)
                .where(
                    ChatMessage.user_id == user.id,
                    ChatMessage.session_id == session_id.strip(),
                )
                .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
            )
        ).all()
    )
    if not rows:
        raise NotFoundError(
            f"Chat session '{session_id}' was not found.",
            code="CHAT_SESSION_NOT_FOUND",
            details={"session_id": session_id},
        )

    out: list[ChatMessageOut] = []
    for row in rows:
        parsed_traces = [
            ToolCallTraceOut.model_validate(item) for item in (row.tool_calls or [])
        ]
        role = "user" if row.role == "user" else "assistant"
        out.append(
            ChatMessageOut(
                id=row.id,
                session_id=row.session_id,
                role=role,
                content=row.content,
                tool_calls=parsed_traces,
                created_at=ensure_utc(row.created_at),
            )
        )
    return out


async def delete_user_chat_session(
    db: AsyncSession, user: User, session_id: str
) -> None:
    """Delete all messages in a session belonging strictly to `user`."""
    result = await db.execute(
        delete(ChatMessage).where(
            ChatMessage.user_id == user.id,
            ChatMessage.session_id == session_id.strip(),
        )
    )
    await db.commit()
    if (result.rowcount or 0) == 0:
        raise DomainError(
            f"Chat session '{session_id}' was not found.",
            code="CHAT_SESSION_NOT_FOUND",
            status_code=404,
            details={"session_id": session_id},
        )
