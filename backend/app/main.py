"""FastAPI application factory for Twiggy Genie (REST API + /mcp + Genie Agent)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import auth, cart, catalog, eval_auth, orders
from app.config import get_settings
from app.db.models import Dish, Restaurant
from app.db.session import dispose_db, get_db, init_db
from app.services.errors import DomainError


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await init_db()
    yield
    await dispose_db()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Twiggy Genie API",
        version="0.2.0",
        description="Twiggy Commerce API, Remote MCP Server (/mcp), and Genie Web Agent.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
            "restaurants_count": int(rest_count),
            "open_restaurants_count": int(open_count),
            "closed_restaurants_count": int(rest_count - open_count),
            "dishes_count": int(dish_count),
        }

    # Register REST routers (M1 + M2 + M5)
    app.include_router(eval_auth.router)
    app.include_router(auth.router)
    app.include_router(catalog.router)
    app.include_router(cart.router)
    app.include_router(orders.router)

    return app


app = create_app()
