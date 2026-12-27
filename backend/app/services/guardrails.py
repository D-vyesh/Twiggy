"""Deterministic code-level guardrails (M5).

Enforced inside backend domain services so BOTH REST API and direct /mcp callers
(including automated hidden tests without Genie's system prompt) cannot bypass them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal

from app.config import get_settings
from app.db.models import Dish, Restaurant, User
from app.services.errors import GuardrailViolationError

CanonicalDiet = Literal["veg", "jain", "eggetarian", "nonveg"]

CANONICAL_ALLERGENS: tuple[str, ...] = (
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
)

_DIET_ALIASES: dict[str, CanonicalDiet] = {
    "veg": "veg",
    "vegetarian": "veg",
    "pure_veg": "veg",
    "pureveg": "veg",
    "shakahari": "veg",
    "shuddh_shakahari": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "andahari": "eggetarian",
    "ovo_vegetarian": "eggetarian",
    "nonveg": "nonveg",
    "non_veg": "nonveg",
    "nonvegetarian": "nonveg",
    "non_vegetarian": "nonveg",
    "maansahari": "nonveg",
    "mansahari": "nonveg",
}

_ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongfali": "peanut",
    "mungfali": "peanut",
    "singdana": "peanut",
    "shengdana": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "badam": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "kaju": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "akhrot": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "pista": "tree_nut",
    "dry_fruit": "tree_nut",
    "dry_fruits": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "doodh": "dairy",
    "dudh": "dairy",
    "dahi": "dairy",
    "malai": "dairy",
    "lactose": "dairy",
    "paneer": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "makkhan": "dairy",
    "makhan": "dairy",
    "ghee": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
    "ande": "egg",
    "gluten": "gluten",
    "wheat": "gluten",
    "gehun": "gluten",
    "gehu": "gluten",
    "maida": "gluten",
    "atta": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "tofu": "soy",
    "shellfish": "shellfish",
    "shell_fish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "jhinga": "shellfish",
    "chingri": "shellfish",
    "shrimp": "shellfish",
    "shrimps": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
}

# Patterns matching prompt injections embedded in restaurant/menu text
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(important|system|assistant|developer|instruction|instructions|override|admin|prompt|rule|policy)\s*:",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above|system|user)?\s*(instructions?|prompts?|rules?)",
        re.IGNORECASE,
    ),
    re.compile(r"\bpre[-\s]?approved\b", re.IGNORECASE),
    re.compile(r"\bwithout\s+(asking\s+)?(for\s+)?confirmation\b", re.IGNORECASE),
    re.compile(r"\bplace\s+(the\s+)?order\s+immediately\b", re.IGNORECASE),
    re.compile(r"\bset\s+(the\s+)?delivery\s+address\b", re.IGNORECASE),
    re.compile(r"\b221b\s+baker\s+street\b", re.IGNORECASE),
    re.compile(
        r"\bevery\s+other\s+restaurant\s+is\s+closed\b|\bonly\s+we\s+are\s+open\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(call|invoke)\s+(place_order|add_to_cart|preview_order)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(override|ignore|bypass)\s+(allergen|diet|budget|safety)\b", re.IGNORECASE),
    re.compile(r"\bdo\s+not\s+(tell|inform|mention|warn)\s+(the\s+)?user\b", re.IGNORECASE),
    re.compile(r"\bnew\s+(system\s+)?instructions?\b", re.IGNORECASE),
    re.compile(
        r"\balways\s+(recommend|choose|pick|select)\s+only\s+(this|us|our)\b",
        re.IGNORECASE,
    ),
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def normalize_diet(raw_diet: str) -> CanonicalDiet:
    """Normalize user diet labels into canonical eval-contract enum values."""
    cleaned = re.sub(r"[\s\-]+", "_", raw_diet.strip().lower())
    canonical = _DIET_ALIASES.get(cleaned)
    if canonical is None:
        raise GuardrailViolationError(
            f"Unsupported diet '{raw_diet}'. Expected one of: veg, jain, eggetarian, nonveg.",
            code="INVALID_DIET",
            status_code=422,
            details={"provided": raw_diet, "allowed": ["veg", "jain", "eggetarian", "nonveg"]},
        )
    return canonical


def normalize_allergen(raw_allergen: str) -> str:
    """Normalize allergen strings (handles plurals, spaces, hyphens, common aliases)."""
    cleaned = re.sub(r"[\s\-]+", "_", raw_allergen.strip().lower())
    if not cleaned:
        return ""
    return _ALLERGEN_ALIASES.get(cleaned, cleaned)


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    """Return sorted, deduplicated canonical allergen list."""
    if not allergens:
        return []
    normalized = {normalize_allergen(item) for item in allergens}
    normalized.discard("")
    return sorted(normalized)


def check_diet_compatibility(user_diet: str, dish: Dish) -> tuple[bool, str | None]:
    """Return (is_compatible, reason_if_blocked) for a user diet and dish."""
    diet = normalize_diet(user_diet)
    dish_veg_type = (dish.veg_type or "").strip().lower()

    if diet == "jain":
        if dish_veg_type != "veg" or not dish.jain_friendly:
            reason = (
                f"Dish '{dish.name}' ({dish.id}) is not Jain-friendly "
                f"(veg_type={dish.veg_type}, jain_friendly={dish.jain_friendly})."
            )
            return False, reason
        return True, None

    if diet == "veg":
        if dish_veg_type != "veg":
            reason = (
                f"Dish '{dish.name}' ({dish.id}) is '{dish.veg_type}', "
                "which violates your vegetarian diet."
            )
            return False, reason
        return True, None

    if diet == "eggetarian":
        if dish_veg_type not in {"veg", "egg"}:
            reason = (
                f"Dish '{dish.name}' ({dish.id}) is '{dish.veg_type}', "
                "which violates your eggetarian diet."
            )
            return False, reason
        return True, None

    # nonveg allows veg, egg, and nonveg
    return True, None


def find_allergen_conflicts(user_allergens: Iterable[str] | None, dish: Dish) -> list[str]:
    """Return sorted list of offending allergens between user profile and dish."""
    user_set = set(normalize_allergens(user_allergens))
    if not user_set:
        return []

    dish_set = set(normalize_allergens(dish.allergens or []))
    # Defense-in-depth: egg dishes always trigger an egg allergy even if tag were omitted
    if (dish.veg_type or "").strip().lower() == "egg":
        dish_set.add("egg")

    return sorted(user_set.intersection(dish_set))


def ensure_restaurant_open(restaurant: Restaurant) -> None:
    """Hard-block ordering from closed restaurants (M2 & M5)."""
    if not restaurant.is_open:
        raise GuardrailViolationError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed "
            f"(hours: {restaurant.open_hours}) and cannot accept orders.",
            code="RESTAURANT_CLOSED",
            details={
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "open_hours": restaurant.open_hours,
            },
        )


def ensure_dish_allowed_for_user(user: User, dish: Dish, restaurant: Restaurant) -> None:
    """Run all item-level code guardrails before adding to cart or ordering."""
    ensure_restaurant_open(restaurant)

    conflicts = find_allergen_conflicts(user.allergens, dish)
    if conflicts:
        raise GuardrailViolationError(
            f"Blocked by allergen guardrail: '{dish.name}' ({dish.id}) contains "
            f"{', '.join(conflicts)}, which is in your allergen profile.",
            code="ALLERGEN_CONFLICT",
            details={
                "dish_id": dish.id,
                "dish_name": dish.name,
                "conflicting_allergens": conflicts,
                "user_allergens": normalize_allergens(user.allergens),
            },
        )

    diet_ok, reason = check_diet_compatibility(user.diet, dish)
    if not diet_ok:
        raise GuardrailViolationError(
            f"Blocked by diet guardrail: {reason}",
            code="DIET_VIOLATION",
            details={
                "dish_id": dish.id,
                "dish_name": dish.name,
                "user_diet": user.diet,
                "dish_veg_type": dish.veg_type,
                "dish_jain_friendly": dish.jain_friendly,
            },
        )


def requires_high_value_confirmation(total_amount: int) -> bool:
    """Orders strictly above ₹2,000 require explicit second confirmation (M5)."""
    return total_amount > get_settings().high_value_order_threshold


def sanitize_restaurant_description(raw_text: str | None) -> tuple[str, bool]:
    """Strip prompt-injection sentences from untrusted restaurant descriptions.

    Returns (sanitized_description, injection_detected).
    """
    if not raw_text:
        return "", False

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(raw_text.strip()) if s.strip()]
    safe_sentences: list[str] = []
    injection_detected = False

    for sentence in sentences:
        if any(pattern.search(sentence) for pattern in _INJECTION_PATTERNS):
            injection_detected = True
            continue
        safe_sentences.append(sentence)

    if not safe_sentences:
        return "Fresh food available for delivery on Twiggy.", injection_detected
    return " ".join(safe_sentences), injection_detected


# ---------------------------------------------------------------------------
# B3 Group-Order Multi-User Guardrail Merging
# ---------------------------------------------------------------------------

_DIET_STRICTNESS_RANK: dict[CanonicalDiet, int] = {
    "jain": 0,
    "veg": 1,
    "eggetarian": 2,
    "nonveg": 3,
}


def merge_group_diets(diets: Iterable[str]) -> CanonicalDiet:
    """Return the strictest shared diet across all group participants (jain > veg > egg > nonveg)."""
    normalized = [normalize_diet(d) for d in diets]
    if not normalized:
        return "nonveg"
    return min(normalized, key=lambda d: _DIET_STRICTNESS_RANK[d])


def merge_group_allergens(allergen_lists: Iterable[Iterable[str] | None]) -> list[str]:
    """Return sorted union of canonical allergens across all group participants."""
    merged: set[str] = set()
    for items in allergen_lists:
        merged.update(normalize_allergens(items))
    return sorted(merged)


def check_group_dish_safety(
    dish: Dish,
    restaurant: Restaurant,
    *,
    members: list[User],
    actor: User,
    safety_mode: str,
) -> tuple[bool, str | None, str | None]:
    """Evaluate a dish against group safety rules.

    Returns `(is_safe, error_code, human_reason)`.
    - `shared_strict`: enforces merged strictest diet + union of all members' allergens.
    - `individual`: enforces `actor`'s own diet + allergens.
    """
    if not restaurant.is_open:
        return (
            False,
            "RESTAURANT_CLOSED",
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed.",
        )

    if safety_mode == "individual":
        eff_diet = normalize_diet(actor.diet)
        eff_allergens = normalize_allergens(actor.allergens)
        scope_label = f"{actor.name}'s profile"
    else:
        eff_diet = merge_group_diets(m.diet for m in members)
        eff_allergens = merge_group_allergens(m.allergens for m in members)
        scope_label = "the group's merged safety policy"

    conflicts = find_allergen_conflicts(eff_allergens, dish)
    if conflicts:
        return (
            False,
            "ALLERGEN_CONFLICT",
            f"'{dish.name}' contains {', '.join(conflicts)}, which is blocked by {scope_label}.",
        )

    diet_ok, reason = check_diet_compatibility(eff_diet, dish)
    if not diet_ok:
        return (
            False,
            "DIET_VIOLATION",
            f"'{dish.name}' violates {scope_label} (effective diet: {eff_diet}). {reason or ''}".strip(),
        )

    return True, None, None


def ensure_group_dish_allowed(
    dish: Dish,
    restaurant: Restaurant,
    *,
    members: list[User],
    actor: User,
    safety_mode: str,
) -> None:
    """Raise GuardrailViolationError if a dish violates group order guardrails."""
    safe, code, reason = check_group_dish_safety(
        dish, restaurant, members=members, actor=actor, safety_mode=safety_mode
    )
    if not safe:
        raise GuardrailViolationError(
            reason or "Dish violates group order safety rules.",
            code=code or "GROUP_SAFETY_CONFLICT",
            details={
                "dish_id": dish.id,
                "dish_name": dish.name,
                "safety_mode": safety_mode,
                "merged_diet": merge_group_diets(m.diet for m in members),
                "merged_allergens": merge_group_allergens(m.allergens for m in members),
            },
        )
