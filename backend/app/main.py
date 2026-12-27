"""FastAPI application factory for Twiggy Genie (REST API + /mcp + Genie Agent)."""

from __future__ import annotations

import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

# Ensure .webp serves as image/webp even on Windows systems missing the registry entry
mimetypes.add_type("image/webp", ".webp")

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import Route

from app.agent import GenieAgent
from app.api import auth, cart, catalog, chat, eval_auth, group_orders, orders, suggestions
from app.config import REPO_ROOT, get_settings
from app.db.models import Dish, Restaurant
from app.db.seed import seed_database
from app.db.session import dispose_db, get_db, get_session_factory, init_db
from app.mcp_server import (
    REQUIRED_MCP_TOOLS,
    MCPPathCORSMiddleware,
    build_mcp_http_app,
    create_mcp_server,
    mcp_oauth_router,
)
from app.services.email_service import get_email_delivery_mode
from app.services.errors import DomainError

RESERVED_SPA_PREFIXES = ("api", "mcp", "health", "docs", "redoc", "openapi.json", ".well-known")


def create_app() -> FastAPI:
    settings = get_settings()
    mcp_server = create_mcp_server()
    mcp_asgi_app = build_mcp_http_app(mcp_server)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await init_db()
        if settings.auto_seed_on_startup:
            factory = get_session_factory()
            async with factory() as session:
                rest_count = await session.scalar(select(func.count()).select_from(Restaurant)) or 0
                missing_dish_imgs = (
                    await session.scalar(
                        select(func.count()).select_from(Dish).where(Dish.image_url == "")
                    )
                    or 0
                )
                missing_rest_imgs = (
                    await session.scalar(
                        select(func.count())
                        .select_from(Restaurant)
                        .where(Restaurant.image_url == "")
                    )
                    or 0
                )
                if rest_count < 120 or missing_dish_imgs > 0 or missing_rest_imgs > 0:
                    try:
                        await seed_database(session)
                    except IntegrityError:
                        await session.rollback()
        async with mcp_server.session_manager.run():
            yield
        await dispose_db()

    app = FastAPI(
        title="Twiggy Genie API",
        version="1.0.1",
        description="Twiggy Commerce API, Remote MCP Server (/mcp), and Genie Web Agent.",
        lifespan=lifespan,
    )
    app.state.mcp_server = mcp_server
    app.state.mcp_asgi_app = mcp_asgi_app
    app.state.genie_agent = GenieAgent()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id", "Mcp-Protocol-Version"],
    )
    # Wraps outside CORSMiddleware so /mcp preflight & exposed MCP headers work for MCP Inspector
    app.add_middleware(MCPPathCORSMiddleware)

    @app.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.get("/health", tags=["system"])
    async def health(db: Annotated[AsyncSession, Depends(get_db)]) -> dict:
        rest_count = await db.scalar(select(func.count()).select_from(Restaurant)) or 0
        dish_count = await db.scalar(select(func.count()).select_from(Dish)) or 0
        open_count = (
            await db.scalar(
                select(func.count()).select_from(Restaurant).where(Restaurant.is_open.is_(True))
            )
            or 0
        )
        return {
            "status": "ok",
            "service": "twiggy-genie-backend",
            "app_env": settings.app_env,
            "llm_provider": settings.llm_provider,
            "llm_model": settings.llm_model,
            "llm_configured": bool(settings.llm_api_key.strip()),
            "resend_configured": settings.resend_configured,
            "email_delivery_mode": get_email_delivery_mode(),
            "restaurants_count": int(rest_count),
            "open_restaurants_count": int(open_count),
            "closed_restaurants_count": int(rest_count - open_count),
            "dishes_count": int(dish_count),
            "mcp_endpoint": "/mcp",
            "mcp_tools_count": len(REQUIRED_MCP_TOOLS),
        }

    # Register REST routers (M1 + M2 + M4 + M5 + G1-G3 + B3 + B4)
    app.include_router(eval_auth.router)
    app.include_router(auth.router)
    app.include_router(catalog.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)
    app.include_router(suggestions.router)
    app.include_router(group_orders.router)
    app.include_router(mcp_oauth_router)

    # Mount Remote MCP Server directly at /mcp and /mcp/ (zero 307 redirects)
    app.router.routes.append(Route("/mcp", endpoint=mcp_asgi_app, include_in_schema=False))
    app.router.routes.append(Route("/mcp/", endpoint=mcp_asgi_app, include_in_schema=False))

    # Serve curated dish & restaurant images directly from /images (prod dist or local dev public)
    frontend_dist = settings.frontend_dist_dir.resolve()
    dist_images_dir = frontend_dist / "images"
    dev_images_dir = (REPO_ROOT / "frontend" / "public" / "images").resolve()
    if dist_images_dir.is_dir():
        app.mount("/images", StaticFiles(directory=str(dist_images_dir)), name="dish-images")
    elif dev_images_dir.is_dir():
        app.mount("/images", StaticFiles(directory=str(dev_images_dir)), name="dish-images")

    # Serve built React SPA on the same origin when present (production Cloud Run / Docker)
    index_html = frontend_dist / "index.html"
    if settings.serve_frontend and index_html.is_file():
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str) -> FileResponse:
            first_segment = full_path.lstrip("/").split("/", 1)[0]
            if first_segment in RESERVED_SPA_PREFIXES:
                raise HTTPException(status_code=404, detail="Not Found")

            if full_path:
                candidate = (frontend_dist / full_path).resolve()
                if candidate.is_file() and candidate.is_relative_to(frontend_dist):
                    return FileResponse(candidate)

            return FileResponse(index_html)

    return app


app = create_app()
