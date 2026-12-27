"""Dish and restaurant photograph resolution backed by `data/dish_images.json`."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import get_settings

VARIANT_SUFFIX_RE = re.compile(r"\s*\((Special|Combo|Regular|Large)\)$")


def normalize_base_dish_name(dish_name: str) -> str:
    """Strip standard portion/variant suffixes to obtain the canonical base dish name."""
    return VARIANT_SUFFIX_RE.sub("", dish_name.strip())


@lru_cache(maxsize=8)
def _load_manifest_cached(manifest_path_str: str) -> dict[str, Any]:
    path = Path(manifest_path_str)
    if not path.is_file():
        return {"base_dishes": {}, "restaurant_covers": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"base_dishes": {}, "restaurant_covers": {}}
    return data


def load_dish_image_manifest(data_dir: Path | None = None) -> dict[str, Any]:
    """Load and cache `data/dish_images.json`."""
    resolved_dir = data_dir or get_settings().data_dir
    manifest_path = (resolved_dir / "dish_images.json").resolve()
    return _load_manifest_cached(str(manifest_path))


def resolve_dish_image_url(dish_name: str, data_dir: Path | None = None) -> str:
    """Resolve a dish name (including variant suffixes) to its self-hosted WebP path."""
    manifest = load_dish_image_manifest(data_dir)
    base_dishes: dict[str, Any] = manifest.get("base_dishes") or {}
    base_name = normalize_base_dish_name(dish_name)
    entry = base_dishes.get(base_name)
    if isinstance(entry, dict):
        url = entry.get("image_url")
        if isinstance(url, str) and url:
            return url
    return ""


def resolve_restaurant_image_url(
    restaurant_id: str,
    fallback_dish_names: list[str] | None = None,
    data_dir: Path | None = None,
) -> str:
    """Resolve a restaurant's curated cover photograph from `data/dish_images.json`."""
    manifest = load_dish_image_manifest(data_dir)
    covers: dict[str, Any] = manifest.get("restaurant_covers") or {}
    entry = covers.get(restaurant_id.strip().upper())
    if isinstance(entry, dict):
        url = entry.get("image_url")
        if isinstance(url, str) and url:
            return url

    if fallback_dish_names:
        for name in fallback_dish_names:
            resolved = resolve_dish_image_url(name, data_dir)
            if resolved:
                return resolved
    return ""
