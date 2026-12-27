"""Per-user Bearer authentication and CORS handling for the Remote MCP Server (/mcp)."""

from __future__ import annotations

import contextvars
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server.mcpserver import Context
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.deps import extract_bearer_token
from app.db.models import User
from app.db.session import get_session_factory
from app.mcp_server.oauth import resolve_mcp_public_origin_from_headers
from app.services.auth_service import resolve_user_by_token
from app.services.errors import AuthError

MCP_PATHS: frozenset[str] = frozenset({"/mcp", "/mcp/"})
MCP_CORS_PREFIXES: tuple[str, ...] = ("/.well-known/", "/api/mcp/oauth/")

MCP_ALLOWED_METHODS = "GET, POST, DELETE, OPTIONS"
MCP_ALLOWED_HEADERS = (
    "Authorization, Content-Type, Accept, Mcp-Session-Id, Mcp-Protocol-Version, Last-Event-ID"
)
MCP_EXPOSED_HEADERS = "Mcp-Session-Id, Mcp-Protocol-Version, WWW-Authenticate"

# Request-scoped authenticated user ID bound by MCPBearerAuthMiddleware
current_mcp_user_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "twiggy_mcp_user_id",
    default=None,
)


class MCPPathCORSMiddleware:
    """Dedicated CORS wrapper for /mcp & /mcp/ so browser MCP Inspector works out of the box.

    `/mcp` authenticates exclusively via cryptographic Bearer tokens (never cookies), so
    allowing browser-based MCP clients (e.g. MCP Inspector on localhost:6274) to call `/mcp`
    cross-origin is safe and avoids preflight rejections from REST-only CORS origin lists.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path") or ""
        is_mcp_cors_path = path in MCP_PATHS or path.startswith(MCP_CORS_PREFIXES)
        if scope["type"] != "http" or not is_mcp_cors_path:
            await self.app(scope, receive, send)
            return

        req_headers = Headers(scope=scope)
        origin = req_headers.get("origin")
        allow_origin = origin if origin else "*"

        if scope.get("method") == "OPTIONS" and req_headers.get("access-control-request-method"):
            preflight_headers = {
                "Access-Control-Allow-Origin": allow_origin,
                "Access-Control-Allow-Methods": MCP_ALLOWED_METHODS,
                "Access-Control-Allow-Headers": MCP_ALLOWED_HEADERS,
                "Access-Control-Expose-Headers": MCP_EXPOSED_HEADERS,
                "Access-Control-Max-Age": "600",
            }
            if origin:
                preflight_headers["Vary"] = "Origin"
            response = Response(status_code=204, headers=preflight_headers)
            await response(scope, receive, send)
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "access-control-allow-origin" not in headers:
                    headers["Access-Control-Allow-Origin"] = allow_origin
                    if origin:
                        headers.append("Vary", "Origin")
                if "access-control-expose-headers" not in headers:
                    headers["Access-Control-Expose-Headers"] = MCP_EXPOSED_HEADERS
            await send(message)

        await self.app(scope, receive, send_with_cors)


class MCPBearerAuthMiddleware:
    """ASGI Bearer authentication gate for /mcp using the same session tokens as REST API."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        authorization = headers.get("authorization")

        try:
            raw_token = extract_bearer_token(authorization)
            factory = get_session_factory()
            async with factory() as db:
                user = await resolve_user_by_token(db, raw_token)
        except AuthError as exc:
            public_origin = resolve_mcp_public_origin_from_headers(
                headers,
                default_scheme=str(scope.get("scheme") or "http"),
            )
            resource_meta_url = f"{public_origin}/.well-known/oauth-protected-resource/mcp"
            www_auth = (
                f'Bearer realm="twiggy-mcp", resource_metadata="{resource_meta_url}"'
            )
            if exc.code in {"INVALID_TOKEN", "TOKEN_EXPIRED"}:
                www_auth += ', error="invalid_token"'
            response = JSONResponse(
                status_code=exc.status_code,
                content=exc.to_payload(),
                headers={"WWW-Authenticate": www_auth},
            )
            await response(scope, receive, send)
            return

        ctx_token = current_mcp_user_id.set(user.id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_mcp_user_id.reset(ctx_token)


@asynccontextmanager
async def open_mcp_user_session(
    ctx: Context | None = None,
) -> AsyncIterator[tuple[AsyncSession, User]]:
    """Open a fresh AsyncSession and load the authenticated User for an MCP tool call."""
    factory = get_session_factory()
    async with factory() as db:
        user_id = current_mcp_user_id.get()
        user: User | None = None

        if user_id is not None:
            user = await db.get(User, user_id)
        elif ctx is not None and ctx.headers:
            auth_header = ctx.headers.get("authorization") or ctx.headers.get("Authorization")
            if auth_header:
                raw_token = extract_bearer_token(auth_header)
                user = await resolve_user_by_token(db, raw_token)

        if user is None:
            raise AuthError(
                "Authentication required to invoke Twiggy MCP tools.",
                code="UNAUTHORIZED",
            )

        yield db, user
