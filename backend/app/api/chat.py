"""Genie conversational chat (JSON + SSE), session history, and G2 preferences endpoints."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import (
    GenieAgent,
    delete_user_chat_session,
    get_user_chat_messages,
    list_user_chat_sessions,
)
from app.api.deps import get_bearer_token, get_current_user
from app.db.models import User
from app.db.session import get_db, get_session_factory
from app.schemas.chat import (
    ChatMessageOut,
    ChatSessionSummaryOut,
    ChatTurnOut,
    ChatTurnRequest,
    UserPreferencesOut,
)
from app.services.errors import DomainError, unwrap_domain_error
from app.services.preference_service import get_user_preferences

router = APIRouter(tags=["chat"])
logger = logging.getLogger(__name__)

SSE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def format_sse_frame(event: str, data: dict[str, Any]) -> str:
    """Serialize a typed Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def get_genie_agent(request: Request) -> GenieAgent:
    """Resolve the app's GenieAgent instance (overridable on `app.state.genie_agent` in tests)."""
    agent = getattr(request.app.state, "genie_agent", None)
    if isinstance(agent, GenieAgent):
        return agent
    return GenieAgent()


@router.post("/api/chat", response_model=ChatTurnOut)
async def post_chat_turn(
    payload: ChatTurnRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    raw_token: Annotated[str, Depends(get_bearer_token)],
    db: Annotated[AsyncSession, Depends(get_db)],
    agent: Annotated[GenieAgent, Depends(get_genie_agent)],
) -> ChatTurnOut:
    """Execute a complete Genie ordering turn and return the structured response (M4, M6)."""
    mcp_asgi_app = getattr(request.app.state, "mcp_asgi_app", None)
    mcp_server = getattr(request.app.state, "mcp_server", None)

    done_payload: dict[str, Any] | None = None
    async for item in agent.run_turn_stream(
        db,
        user=current_user,
        raw_token=raw_token,
        message=payload.message,
        session_id=payload.session_id,
        mcp_asgi_app=mcp_asgi_app,
        mcp_server=mcp_server,
    ):
        if item.event == "done":
            done_payload = item.data

    if done_payload is None:
        raise DomainError(
            "Genie chat turn ended without a final response.",
            code="AGENT_INCOMPLETE_TURN",
            status_code=500,
        )
    return ChatTurnOut.model_validate(done_payload)


@router.post("/api/chat/stream")
async def post_chat_turn_stream(
    payload: ChatTurnRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    raw_token: Annotated[str, Depends(get_bearer_token)],
    agent: Annotated[GenieAgent, Depends(get_genie_agent)],
) -> StreamingResponse:
    """Stream live tokens, MCP tool-call traces, cart updates, and order previews over SSE (G1)."""
    mcp_asgi_app = getattr(request.app.state, "mcp_asgi_app", None)
    mcp_server = getattr(request.app.state, "mcp_server", None)
    user_id = current_user.id

    async def _event_generator() -> AsyncIterator[str]:
        factory = get_session_factory()
        async with factory() as stream_db:
            stream_user = await stream_db.get(User, user_id)
            if stream_user is None:
                yield format_sse_frame(
                    "error",
                    {"error": True, "code": "UNAUTHORIZED", "detail": "User not found."},
                )
                return

            try:
                async for item in agent.run_turn_stream(
                    stream_db,
                    user=stream_user,
                    raw_token=raw_token,
                    message=payload.message,
                    session_id=payload.session_id,
                    mcp_asgi_app=mcp_asgi_app,
                    mcp_server=mcp_server,
                ):
                    yield format_sse_frame(item.event, item.data)
            except DomainError as exc:
                yield format_sse_frame("error", exc.to_payload())
            except BaseExceptionGroup as exc:
                domain_exc = unwrap_domain_error(exc)
                if domain_exc is not None:
                    yield format_sse_frame("error", domain_exc.to_payload())
                else:
                    logger.exception("Unhandled TaskGroup error in Genie SSE stream")
                    yield format_sse_frame(
                        "error",
                        {
                            "error": True,
                            "code": "AGENT_STREAM_ERROR",
                            "detail": "Genie encountered an unexpected streaming error.",
                        },
                    )
            except Exception as exc:
                logger.exception("Unhandled error in Genie SSE stream")
                yield format_sse_frame(
                    "error",
                    {
                        "error": True,
                        "code": "AGENT_STREAM_ERROR",
                        "detail": f"Genie encountered an unexpected error: {exc}",
                    },
                )

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/api/chat/sessions", response_model=list[ChatSessionSummaryOut])
async def get_chat_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ChatSessionSummaryOut]:
    return await list_user_chat_sessions(db, current_user)


@router.get("/api/chat/sessions/{session_id}", response_model=list[ChatMessageOut])
async def get_chat_session_messages(
    session_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ChatMessageOut]:
    return await get_user_chat_messages(db, current_user, session_id)


@router.delete(
    "/api/chat/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_chat_session(
    session_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await delete_user_chat_session(db, current_user, session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/preferences", response_model=UserPreferencesOut)
async def get_preferences(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserPreferencesOut:
    """Return past-order preference memory re-checked against active guardrails (G2)."""
    return await get_user_preferences(db, current_user)
