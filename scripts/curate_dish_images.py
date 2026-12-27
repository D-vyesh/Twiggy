"""Build curated, self-hosted WebP dish photographs and the auditable data/dish_images.json manifest.

Reads verified open-license photo sources from `data/dish_image_sources.json`, downloads each
photograph, center-crops to crisp 4:3 (640x480), strips EXIF metadata, encodes to WebP inside
`frontend/public/images/dishes/<slug>.webp`, and emits `data/dish_images.json` covering all
46 base dishes (= all 3,000 rows in data/dishes.json) and all 120 restaurants (R001-R120).

Run via uv (zero runtime dependencies added to backend/pyproject.toml):
    uv run --with pillow --with httpx scripts/curate_dish_images.py
"""

from __future__ import annotations

import asyncio
import io
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw, ImageOps

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
SOURCES_PATH = DATA_DIR / "dish_image_sources.json"
MANIFEST_PATH = DATA_DIR / "dish_images.json"
DISHES_PATH = DATA_DIR / "dishes.json"
RESTAURANTS_PATH = DATA_DIR / "restaurants.json"
OUTPUT_DIR = REPO_ROOT / "frontend" / "public" / "images" / "dishes"

SUFFIX_RE = re.compile(r"\s*\((Special|Combo|Regular|Large)\)$")
TARGET_SIZE = (640, 480)
WEBP_QUALITY = 82
HEADERS = {
    "User-Agent": "TwiggyGenieFoodCurator/1.0 (https://twiggy.divyesh.site; open-source food ordering demo)"
}


def normalize_base_dish_name(dish_name: str) -> str:
    return SUFFIX_RE.sub("", dish_name.strip())


async def download_and_convert(
    client: httpx.AsyncClient,
    base_name: str,
    entry: dict[str, Any],
    *,
    force: bool = False,
) -> dict[str, Any]:
    slug = entry["slug"]
    out_file = OUTPUT_DIR / f"{slug}.webp"
    rel_url = f"/images/dishes/{slug}.webp"

    if out_file.is_file() and not force and out_file.stat().st_size >= 4000:
        with Image.open(out_file) as existing:
            w, h = existing.size
        return {
            "base_name": base_name,
            "slug": slug,
            "image_url": rel_url,
            "alt": entry["alt"],
            "source": entry["source"],
            "source_title": entry.get("source_title", ""),
            "source_page_url": entry["page_url"],
            "source_image_url": entry["url"],
            "author": entry.get("author", ""),
            "license": entry["license"],
            "width": w,
            "height": h,
            "bytes": out_file.stat().st_size,
        }

    # Try Wikimedia thumb_url first when >= 640px (fast & reliable), else full URL
    urls_to_try = [u for u in (entry.get("thumb_url"), entry.get("url")) if u]
    last_err: Exception | None = None
    raw_bytes: bytes | None = None

    for url in urls_to_try:
        for attempt in range(3):
            try:
                resp = await client.get(url, timeout=15.0)
                if resp.status_code == 429:
                    await asyncio.sleep(2.5 * (attempt + 1))
                    continue
                resp.raise_for_status()
                raw_bytes = resp.content
                break
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(1.0 * (attempt + 1))
        if raw_bytes:
            break

    if not raw_bytes:
        raise RuntimeError(f"Failed to download image for '{base_name}': {last_err}")

    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        cropped = ImageOps.fit(img, TARGET_SIZE, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        cropped.save(out_file, format="WEBP", quality=WEBP_QUALITY, method=6)

    size_bytes = out_file.stat().st_size
    print(f"  [OK] {base_name:28s} -> {out_file.name:34s} ({size_bytes / 1024:5.1f} KB)", flush=True)
    return {
        "base_name": base_name,
        "slug": slug,
        "image_url": rel_url,
        "alt": entry["alt"],
        "source": entry["source"],
        "source_title": entry.get("source_title", ""),
        "source_page_url": entry["page_url"],
        "source_image_url": entry["url"],
        "author": entry.get("author", ""),
        "license": entry["license"],
        "width": TARGET_SIZE[0],
        "height": TARGET_SIZE[1],
        "bytes": size_bytes,
    }


def compute_restaurant_covers(
    base_dishes_meta: dict[str, dict[str, Any]],
) -> dict[str, dict[str, str]]:
    """Assign each of the 120 restaurants a varied, authentic cover dish from its own menu."""
    restaurants = json.loads(RESTAURANTS_PATH.read_text(encoding="utf-8"))
    dishes = json.loads(DISHES_PATH.read_text(encoding="utf-8"))

    dishes_by_rest: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in dishes:
        dishes_by_rest[d["restaurant_id"]].append(d)

    cuisine_counter: dict[str, int] = defaultdict(int)
    covers: dict[str, dict[str, str]] = {}

    for rest in sorted(restaurants, key=lambda r: r["id"]):
        rid = rest["id"]
        cuisine = rest["cuisine"]
        rest_dishes = dishes_by_rest.get(rid, [])

        # Unique base dishes actually served at this restaurant (sorted deterministically)
        unique_bases = sorted({normalize_base_dish_name(d["name"]) for d in rest_dishes})
        if not unique_bases:
            continue

        idx = cuisine_counter[cuisine] % len(unique_bases)
        cuisine_counter[cuisine] += 1
        chosen_base = unique_bases[idx]
        covers[rid] = {
            "cover_dish": chosen_base,
            "image_url": base_dishes_meta[chosen_base]["image_url"],
        }

    return covers


def build_verification_grid(base_dishes_meta: dict[str, dict[str, Any]], out_path: Path) -> None:
    """Render a clean contact sheet directly from the final encoded .webp files for visual audit."""
    items = sorted(base_dishes_meta.items(), key=lambda kv: kv[0])
    cols = 6
    rows = (len(items) + cols - 1) // cols
    cell_w, cell_h, label_h, pad = 216, 162, 26, 8

    canvas_w = pad + cols * (cell_w + pad)
    canvas_h = pad + rows * (cell_h + label_h + pad)
    canvas = Image.new("RGB", (canvas_w, canvas_h), (248, 245, 240))
    draw = ImageDraw.Draw(canvas)

    for idx, (name, meta) in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (cell_w + pad)
        y = pad + r * (cell_h + label_h + pad)
        webp_path = OUTPUT_DIR / f"{meta['slug']}.webp"
        with Image.open(webp_path) as im:
            thumb = im.resize((cell_w, cell_h), Image.Resampling.LANCZOS)
            canvas.paste(thumb, (x, y))
        draw.rectangle([x, y + cell_h, x + cell_w, y + cell_h + label_h], fill=(32, 28, 25))
        label = f"{idx + 1:02d}. {name[:24]}"
        draw.text((x + 6, y + cell_h + 7), label, fill=(255, 255, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "JPEG", quality=88)
    print(f"Wrote final verification grid: {out_path}", flush=True)


async def main() -> None:
    import sys

    force = "--force" in sys.argv
    grid_out = None
    for arg in sys.argv[1:]:
        if arg.startswith("--grid="):
            grid_out = Path(arg.split("=", 1)[1])

    sources: dict[str, dict[str, Any]] = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    dishes_raw = json.loads(DISHES_PATH.read_text(encoding="utf-8"))

    # Verify every single one of the 3,000 dishes maps to a source entry
    missing_bases = sorted(
        {normalize_base_dish_name(d["name"]) for d in dishes_raw} - set(sources.keys())
    )
    if missing_bases:
        raise SystemExit(f"Missing image sources for base dishes: {missing_bases}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    transport = httpx.AsyncHTTPTransport(local_address="0.0.0.0", retries=2)
    base_meta: dict[str, dict[str, Any]] = {}

    async with httpx.AsyncClient(
        transport=transport,
        headers=HEADERS,
        timeout=httpx.Timeout(30.0, connect=12.0),
        follow_redirects=True,
    ) as client:
        sem = asyncio.Semaphore(5)

        async def run_one(name: str, entry: dict[str, Any]) -> None:
            async with sem:
                base_meta[name] = await download_and_convert(client, name, entry, force=force)

        await asyncio.gather(*(run_one(k, v) for k, v in sorted(sources.items())))

    restaurant_covers = compute_restaurant_covers(base_meta)

    total_bytes = sum(v["bytes"] for v in base_meta.values())
    manifest = {
        "version": 1,
        "target_dimensions": {"width": TARGET_SIZE[0], "height": TARGET_SIZE[1]},
        "total_base_dishes": len(base_meta),
        "total_dishes_covered": len(dishes_raw),
        "total_restaurants_covered": len(restaurant_covers),
        "total_assets_bytes": total_bytes,
        "base_dishes": dict(sorted(base_meta.items())),
        "restaurant_covers": restaurant_covers,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"\nSuccess! Built {len(base_meta)} WebP dish photos ({total_bytes / (1024 * 1024):.2f} MB total) "
        f"covering all {len(dishes_raw)} dishes & {len(restaurant_covers)} restaurants.",
        flush=True,
    )

    if grid_out is not None:
        build_verification_grid(base_meta, grid_out)


if __name__ == "__main__":
    asyncio.run(main())
