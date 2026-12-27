"""Twiggy Remote MCP Server (/mcp, Streamable HTTP) using the official Python MCP SDK."""

from app.mcp_server.auth import MCPBearerAuthMiddleware, MCPPathCORSMiddleware
from app.mcp_server.oauth import router as mcp_oauth_router
from app.mcp_server.server import (
    MCP_SERVER_INSTRUCTIONS,
    build_mcp_http_app,
    create_mcp_server,
)

REQUIRED_MCP_TOOLS: tuple[str, ...] = (
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
)

__all__ = [
    "MCP_SERVER_INSTRUCTIONS",
    "REQUIRED_MCP_TOOLS",
    "MCPBearerAuthMiddleware",
    "MCPPathCORSMiddleware",
    "build_mcp_http_app",
    "create_mcp_server",
    "mcp_oauth_router",
]
