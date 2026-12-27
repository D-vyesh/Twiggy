"""Idempotent dataset & demo-account seeder for Twiggy Genie.

Run directly with:
    python -m app.db.seed
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import bcrypt
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import CITY_COORDINATES, get_settings
from app.db.models import Dish, Restaurant, User
from app.db.session import dispose_db, get_session_factory, init_db
from app.services.dish_images import resolve_dish_image_url, resolve_restaurant_image_url

DEMO_USERS = [
    {
        "email": "veg.demo@twiggy.app",
        "password": "TwiggyDemo123!",
        "name": "Aarav (Demo Veg)",
        "city": "Bengaluru",
        "address": "100 Feet Road, Indiranagar, Bengaluru",
        "diet": "veg",
        "allergens": ["peanut"],
        "default_budget": 500,
    },
    {
        "email": "nonveg.demo@twiggy.app",
        "password": "TwiggyDemo123!",
        "name": "Meera (Demo Non-Veg)",
        "city": "Mumbai",
        "address": "Linking Road, Bandra West, Mumbai",
        "diet": "nonveg",
        "allergens": [],
        "default_budget": 800,
    },
]


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


async def seed_database(session: AsyncSession, data_dir: Path | None = None) -> dict[str, int]:
    """Idempotently seed restaurants (R001-R120), dishes (D0001-D3000), and demo users."""
    resolved_dir = data_dir or get_settings().data_dir
    restaurants_path = resolved_dir / "restaurants.json"
    dishes_path = resolved_dir / "dishes.json"

    restaurants_raw = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_raw = json.loads(dishes_path.read_text(encoding="utf-8"))

    dishes_by_rest: dict[str, list[str]] = {}
    for row in dishes_raw:
        dishes_by_rest.setdefault(row["restaurant_id"], []).append(row["name"])

    existing_rests = {
        r.id: r for r in (await session.scalars(select(Restaurant))).all()
    }
    new_restaurants = [
        Restaurant(
            id=row["id"],
            name=row["name"],
            city=row["city"],
            cuisine=row["cuisine"],
            description=row.get("description", ""),
            lat=float(row["lat"]),
            lng=float(row["lng"]),
            rating=float(row["rating"]),
            open_hours=row.get("open_hours", "10:00-23:00"),
            is_open=bool(row["is_open"]),
            price_band=int(row.get("price_band", 2)),
            image_url=resolve_restaurant_image_url(
                row["id"], dishes_by_rest.get(row["id"]), data_dir=resolved_dir
            ),
        )
        for row in restaurants_raw
        if row["id"] not in existing_rests
    ]
    if new_restaurants:
        session.add_all(new_restaurants)
        await session.flush()

    # Idempotently backfill cover photos for pre-existing restaurants
    for row in restaurants_raw:
        existing_rest = existing_rests.get(row["id"])
        if existing_rest is not None:
            resolved_url = resolve_restaurant_image_url(
                row["id"], dishes_by_rest.get(row["id"]), data_dir=resolved_dir
            )
            if resolved_url and existing_rest.image_url != resolved_url:
                existing_rest.image_url = resolved_url

    existing_dishes = {
        d.id: d for d in (await session.scalars(select(Dish))).all()
    }
    new_dishes = [
        Dish(
            id=row["id"],
            restaurant_id=row["restaurant_id"],
            name=row["name"],
            veg_type=row["veg_type"],
            jain_friendly=bool(row.get("jain_friendly", False)),
            spice_level=int(row.get("spice_level", 1)),
            allergens=list(row.get("allergens") or []),
            price=int(row["price"]),
            prep_minutes=int(row["prep_minutes"]),
            rating=float(row["rating"]),
            image_url=resolve_dish_image_url(row["name"], data_dir=resolved_dir),
        )
        for row in dishes_raw
        if row["id"] not in existing_dishes
    ]
    if new_dishes:
        session.add_all(new_dishes)
        await session.flush()

    # Idempotently backfill dish photos for all pre-existing dishes
    for row in dishes_raw:
        existing_dish = existing_dishes.get(row["id"])
        if existing_dish is not None:
            resolved_url = resolve_dish_image_url(row["name"], data_dir=resolved_dir)
            if resolved_url and existing_dish.image_url != resolved_url:
                existing_dish.image_url = resolved_url

    existing_emails = set((await session.scalars(select(User.email))).all())
    for demo in DEMO_USERS:
        if demo["email"] not in existing_emails:
            lat, lng = CITY_COORDINATES[demo["city"]]
            session.add(
                User(
                    email=demo["email"],
                    password_hash=_hash_password(demo["password"]),
                    name=demo["name"],
                    city=demo["city"],
                    address=demo["address"],
                    lat=lat,
                    lng=lng,
                    diet=demo["diet"],
                    allergens=list(demo["allergens"]),
                    default_budget=demo["default_budget"],
                    is_eval_user=False,
                    email_verified=True,
                    auth_provider="email",
                    onboarding_completed=True,
                )
            )

    await session.commit()

    rest_total = await session.scalar(select(func.count()).select_from(Restaurant)) or 0
    dish_total = await session.scalar(select(func.count()).select_from(Dish)) or 0
    user_total = await session.scalar(select(func.count()).select_from(User)) or 0
    return {
        "restaurants": int(rest_total),
        "dishes": int(dish_total),
        "users": int(user_total),
    }


async def main() -> None:
    await init_db()
    factory = get_session_factory()
    async with factory() as session:
        counts = await seed_database(session)
    print(
        f"Seeded Twiggy DB successfully: {counts['restaurants']} restaurants, "
        f"{counts['dishes']} dishes, {counts['users']} users."
    )
    await dispose_db()


if __name__ == "__main__":
    asyncio.run(main())
