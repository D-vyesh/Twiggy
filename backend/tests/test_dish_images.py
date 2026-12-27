"""Asset integrity, DB migration/backfill, REST, and MCP coverage tests for dish photographs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text

from app.agent.mcp_bridge import _compact_dish_for_llm
from app.config import REPO_ROOT
from app.db.models import Dish, Restaurant
from app.db.seed import seed_database
from app.db.session import dispose_db, get_engine, get_session_factory, init_db
from app.services.dish_images import normalize_base_dish_name, resolve_dish_image_url


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_manifest_and_all_46_webp_files_exist_and_are_valid() -> None:
    manifest_path = REPO_ROOT / "data" / "dish_images.json"
    dishes_path = REPO_ROOT / "data" / "dishes.json"
    rests_path = REPO_ROOT / "data" / "restaurants.json"
    images_dir = REPO_ROOT / "frontend" / "public" / "images" / "dishes"

    assert manifest_path.is_file(), "data/dish_images.json manifest missing"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dishes_raw = json.loads(dishes_path.read_text(encoding="utf-8"))
    rests_raw = json.loads(rests_path.read_text(encoding="utf-8"))

    assert manifest["total_base_dishes"] == 46
    assert manifest["total_dishes_covered"] == 3000
    assert manifest["total_restaurants_covered"] == 120

    base_dishes = manifest["base_dishes"]
    assert len(base_dishes) == 46

    # Every single base dish has a valid WebP file on disk within sensible byte bounds
    for name, entry in base_dishes.items():
        url = entry["image_url"]
        assert url.startswith("/images/dishes/") and url.endswith(".webp"), f"Bad URL for {name}"
        file_path = images_dir / Path(url).name
        assert file_path.is_file(), f"Missing WebP asset on disk for {name}: {file_path}"
        raw = file_path.read_bytes()
        assert raw[:4] == b"RIFF" and raw[8:12] == b"WEBP", f"Invalid WebP header for {name}"
        assert 5_000 <= len(raw) <= 200_000, f"Unexpected asset size for {name}: {len(raw)} bytes"
        assert entry.get("license"), f"Missing license metadata for {name}"

    # Every single one of the 3,000 dataset dishes resolves to a curated image
    for dish in dishes_raw:
        base = normalize_base_dish_name(dish["name"])
        assert base in base_dishes, f"Dish {dish['id']} ({dish['name']}) missing base mapping"
        assert resolve_dish_image_url(dish["name"]) == base_dishes[base]["image_url"]

    # Every single one of the 120 restaurants has a valid cover mapping
    covers = manifest["restaurant_covers"]
    for rest in rests_raw:
        assert rest["id"] in covers, f"Restaurant {rest['id']} missing cover mapping"
        cover_url = covers[rest["id"]]["image_url"]
        assert (images_dir / Path(cover_url).name).is_file()


@pytest.mark.asyncio
async def test_all_3000_dishes_and_120_restaurants_seeded_with_images(seeded_db: str) -> None:
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        dishes_with_img = await session.scalar(
            select(func.count()).select_from(Dish).where(Dish.image_url.like("/images/dishes/%.webp"))
        )
        rests_with_img = await session.scalar(
            select(func.count())
            .select_from(Restaurant)
            .where(Restaurant.image_url.like("/images/dishes/%.webp"))
        )
    assert dishes_with_img == 3000
    assert rests_with_img == 120


@pytest.mark.asyncio
async def test_idempotent_legacy_db_migration_and_backfill(tmp_path: Path) -> None:
    """Verify init_db() + seed_database() safely migrate a legacy DB lacking image_url columns."""
    await dispose_db()
    legacy_db_path = tmp_path / "legacy_twiggy.db"
    db_url = f"sqlite+aiosqlite:///{legacy_db_path.as_posix()}"

    # Create legacy restaurants & dishes tables WITHOUT image_url
    engine = get_engine(db_url)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                """
                CREATE TABLE restaurants (
                    id VARCHAR(16) PRIMARY KEY,
                    name VARCHAR(200) NOT NULL,
                    city VARCHAR(64) NOT NULL,
                    cuisine VARCHAR(64) NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    lat FLOAT NOT NULL,
                    lng FLOAT NOT NULL,
                    rating FLOAT NOT NULL,
                    open_hours VARCHAR(32) NOT NULL DEFAULT '10:00-23:00',
                    is_open BOOLEAN NOT NULL DEFAULT 1,
                    price_band INTEGER NOT NULL DEFAULT 2
                )
                """
            )
        )
        await conn.execute(
            text(
                """
                CREATE TABLE dishes (
                    id VARCHAR(16) PRIMARY KEY,
                    restaurant_id VARCHAR(16) NOT NULL,
                    name VARCHAR(200) NOT NULL,
                    veg_type VARCHAR(16) NOT NULL,
                    jain_friendly BOOLEAN NOT NULL DEFAULT 0,
                    spice_level INTEGER NOT NULL DEFAULT 1,
                    allergens JSON NOT NULL DEFAULT '[]',
                    price INTEGER NOT NULL,
                    prep_minutes INTEGER NOT NULL,
                    rating FLOAT NOT NULL
                )
                """
            )
        )
        await conn.execute(
            text(
                """
                INSERT INTO restaurants (id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band)
                VALUES ('R001', 'Legacy Kitchen', 'Bengaluru', 'South Indian', '', 12.97, 77.59, 4.4, '10:00-23:00', 1, 2)
                """
            )
        )
        await conn.execute(
            text(
                """
                INSERT INTO dishes (id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens, price, prep_minutes, rating)
                VALUES ('D0001', 'R001', 'Mysore Masala Dosa', 'veg', 0, 4, '[]', 250, 12, 4.5)
                """
            )
        )

    try:
        # init_db adds image_url columns; seed_database backfills existing rows & seeds the rest
        await init_db(db_url)
        factory = get_session_factory(db_url)
        async with factory() as session:
            counts = await seed_database(session)
            r001 = await session.get(Restaurant, "R001")
            d0001 = await session.get(Dish, "D0001")

        assert counts == {"restaurants": 120, "dishes": 3000, "users": 2}
        assert r001 is not None and r001.image_url.startswith("/images/dishes/")
        assert d0001 is not None and d0001.image_url == "/images/dishes/mysore-masala-dosa.webp"
    finally:
        await dispose_db()


@pytest.mark.asyncio
async def test_image_urls_exposed_across_rest_endpoints_and_static_serving(
    client: AsyncClient,
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    # 1. Explore search returns restaurant + matching dish image_urls
    rests = (
        await client.get("/api/restaurants", headers=_headers(token), params={"city": "Bengaluru"})
    ).json()
    assert len(rests) > 0
    assert rests[0]["image_url"].startswith("/images/dishes/")
    assert rests[0]["matching_dishes"][0]["image_url"].startswith("/images/dishes/")

    # 2. Menu endpoint returns cover + all 25 dish image_urls
    menu = (await client.get("/api/restaurants/R001/menu", headers=_headers(token))).json()
    assert menu["restaurant"]["image_url"].startswith("/images/dishes/")
    assert len(menu["dishes"]) == 25
    assert all(d["image_url"].startswith("/images/dishes/") for d in menu["dishes"])

    # 3. Static /images mount serves actual WebP bytes with proper image/webp MIME type
    sample_url = menu["dishes"][0]["image_url"]
    img_resp = await client.get(sample_url)
    assert img_resp.status_code == 200
    assert "image/webp" in img_resp.headers.get("content-type", "")
    assert img_resp.content[:4] == b"RIFF" and img_resp.content[8:12] == b"WEBP"

    # 4. Cart -> Preview -> Order -> Preferences all carry dish image_url
    cart = (
        await client.post(
            "/api/cart/items",
            headers=_headers(token),
            json={"dish_id": "D0001", "quantity": 1},
        )
    ).json()
    assert cart["items"][0]["image_url"] == "/images/dishes/mysore-masala-dosa.webp"

    preview = (await client.post("/api/orders/preview", headers=_headers(token))).json()
    assert preview["items"][0]["image_url"] == "/images/dishes/mysore-masala-dosa.webp"

    order = (
        await client.post(
            "/api/orders",
            headers=_headers(token),
            json={"confirmation_id": preview["confirmation_id"]},
        )
    ).json()
    assert order["items"][0]["image_url"] == "/images/dishes/mysore-masala-dosa.webp"

    prefs = (await client.get("/api/preferences", headers=_headers(token))).json()
    assert prefs["usual_dishes"][0]["image_url"] == "/images/dishes/mysore-masala-dosa.webp"

    # 5. B4 contextual suggestions carry dish image_url
    ctx = (
        await client.get(
            "/api/suggestions/context", headers=_headers(token), params={"city": "Bengaluru"}
        )
    ).json()
    assert len(ctx["suggested_dishes"]) > 0
    assert all(d["image_url"].startswith("/images/dishes/") for d in ctx["suggested_dishes"])

    # 6. B3 group orders carry restaurant_image_url & item image_url
    grp = (
        await client.post(
            "/api/group-orders",
            headers=_headers(token),
            json={"restaurant_id": "R001", "title": "Photo Check", "safety_mode": "shared_strict"},
        )
    ).json()
    assert grp["restaurant_image_url"].startswith("/images/dishes/")
    grp_after = (
        await client.post(
            f"/api/group-orders/{grp['share_code']}/items",
            headers=_headers(token),
            json={"dish_id": "D0001", "quantity": 1},
        )
    ).json()
    assert grp_after["items"][0]["image_url"] == "/images/dishes/mysore-masala-dosa.webp"


def test_compact_dish_for_llm_omits_image_url() -> None:
    """Keep Genie LLM prompt token usage strictly zero-overhead."""
    compacted = _compact_dish_for_llm(
        {
            "id": "D0001",
            "name": "Mysore Masala Dosa",
            "price": 343,
            "eta_minutes": 20,
            "spice_level": 4,
            "veg_type": "veg",
            "jain_friendly": False,
            "allergens": [],
            "rating": 4.1,
            "safe_for_user": True,
            "image_url": "/images/dishes/mysore-masala-dosa.webp",
        }
    )
    assert "image_url" not in compacted
