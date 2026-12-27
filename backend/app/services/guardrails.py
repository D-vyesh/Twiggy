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
CanonicalSpice = Literal["mild", "medium", "spicy", "extra_spicy"]

CANONICAL_ALLERGENS: tuple[str, ...] = (
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
)

CATALOG_CUISINES: tuple[str, ...] = (
    "Biryani",
    "Chinese",
    "Desserts",
    "Healthy",
    "North Indian",
    "Seafood",
    "South Indian",
    "Street Food",
)

HEALTH_CONDITION_PRESETS: tuple[str, ...] = (
    "diabetes",
    "hypertension",
    "lactose_intolerant",
    "celiac",
    "gerd_acidity",
    "pcos",
    "cholesterol",
    "high_protein",
    "weight_loss",
)

HEALTH_TO_ALLERGEN_MAP: dict[str, str] = {
    "lactose_intolerant": "dairy",
    "celiac": "gluten",
}

_HEALTH_CONDITION_ALIASES: dict[str, str] = {
    "diabetes": "diabetes",
    "diabetic": "diabetes",
    "type_1_diabetes": "diabetes",
    "type_2_diabetes": "diabetes",
    "sugar": "diabetes",
    "high_sugar": "diabetes",
    "low_sugar": "diabetes",
    "sugar_free": "diabetes",
    "madhumeh": "diabetes",
    "hypertension": "hypertension",
    "high_bp": "hypertension",
    "high_blood_pressure": "hypertension",
    "bp": "hypertension",
    "low_sodium": "hypertension",
    "low_salt": "hypertension",
    "lactose_intolerant": "lactose_intolerant",
    "lactose_intolerance": "lactose_intolerant",
    "lactose": "lactose_intolerant",
    "dairy_free": "lactose_intolerant",
    "celiac": "celiac",
    "celiac_disease": "celiac",
    "coeliac": "celiac",
    "gluten_free": "celiac",
    "gluten_intolerant": "celiac",
    "gluten_intolerance": "celiac",
    "gerd_acidity": "gerd_acidity",
    "gerd": "gerd_acidity",
    "acidity": "gerd_acidity",
    "acid_reflux": "gerd_acidity",
    "ulcer": "gerd_acidity",
    "gastritis": "gerd_acidity",
    "sensitive_stomach": "gerd_acidity",
    "pcos": "pcos",
    "pcod": "pcos",
    "low_gi": "pcos",
    "cholesterol": "cholesterol",
    "high_cholesterol": "cholesterol",
    "heart_healthy": "cholesterol",
    "heart_patient": "cholesterol",
    "low_oil": "cholesterol",
    "low_fat": "cholesterol",
    "high_protein": "high_protein",
    "protein": "high_protein",
    "gym": "high_protein",
    "fitness": "high_protein",
    "muscle_gain": "high_protein",
    "weight_loss": "weight_loss",
    "fat_loss": "weight_loss",
    "low_calorie": "weight_loss",
    "calorie_conscious": "weight_loss",
    "dieting": "weight_loss",
}

_SPICE_ALIASES: dict[str, CanonicalSpice] = {
    "mild": "mild",
    "low": "mild",
    "less": "mild",
    "less_spicy": "mild",
    "non_spicy": "mild",
    "no_spice": "mild",
    "light": "mild",
    "halka": "mild",
    "kam_teekha": "mild",
    "kam_mirchi": "mild",
    "medium": "medium",
    "moderate": "medium",
    "balanced": "medium",
    "normal": "medium",
    "spicy": "spicy",
    "hot": "spicy",
    "teekha": "spicy",
    "masaledar": "spicy",
    "chatpata": "spicy",
    "extra_spicy": "extra_spicy",
    "very_spicy": "extra_spicy",
    "fiery": "extra_spicy",
    "bahut_teekha": "extra_spicy",
}

_CUISINE_LOOKUP: dict[str, str] = {c.lower(): c for c in CATALOG_CUISINES}
_CUISINE_SYNONYMS: dict[str, str] = {
    "biryani": "Biryani",
    "biriyani": "Biryani",
    "chinese": "Chinese",
    "indo chinese": "Chinese",
    "indo-chinese": "Chinese",
    "asian": "Chinese",
    "desserts": "Desserts",
    "dessert": "Desserts",
    "sweets": "Desserts",
    "mithai": "Desserts",
    "healthy": "Healthy",
    "salads": "Healthy",
    "salad": "Healthy",
    "fit": "Healthy",
    "north indian": "North Indian",
    "punjabi": "North Indian",
    "mughlai": "North Indian",
    "seafood": "Seafood",
    "sea food": "Seafood",
    "fish": "Seafood",
    "coastal": "Seafood",
    "south indian": "South Indian",
    "dosa": "South Indian",
    "idli": "South Indian",
    "street food": "Street Food",
    "chaat": "Street Food",
    "snacks": "Street Food",
}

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


def _singularize_custom_allergen(term: str) -> str:
    """Normalize simple English plurals (mushrooms -> mushroom, tomatoes -> tomato)."""
    if len(term) <= 3:
        return term
    if term.endswith("ies") and len(term) > 4:
        return term[:-3] + "y"
    if term.endswith(("oes", "ches", "shes", "xes")) and len(term) > 4:
        return term[:-2]
    if term.endswith("s") and not term.endswith(("ss", "us", "is", "as")):
        return term[:-1]
    return term


def split_canonical_and_custom_allergens(
    raw_items: Iterable[str] | None,
) -> tuple[list[str], list[str]]:
    """Split allergen strings into catalog canonical allergens vs custom dish-name allergens."""
    canonical_set: set[str] = set()
    custom_set: set[str] = set()
    canonical_allowed = set(CANONICAL_ALLERGENS)
    for item in raw_items or []:
        cleaned_raw = re.sub(r"\s+", " ", str(item).strip().lower())
        if not cleaned_raw:
            continue
        norm = normalize_allergen(cleaned_raw)
        if norm in canonical_allowed:
            canonical_set.add(norm)
        else:
            # Keep readable spacing for custom terms like "raw onion" or "sesame"
            safe_term = re.sub(r"[^a-z0-9\s\-]", "", cleaned_raw).strip()[:40]
            if safe_term:
                parts = safe_term.split(" ")
                parts[-1] = _singularize_custom_allergen(parts[-1])
                custom_set.add(" ".join(parts))
    return sorted(canonical_set), sorted(custom_set)[:15]


def normalize_custom_allergens(items: Iterable[str] | None) -> list[str]:
    """Normalize freeform custom allergens (excluding the 7 canonical catalog tags)."""
    _, custom = split_canonical_and_custom_allergens(items)
    return custom


def normalize_health_conditions(items: Iterable[str] | None) -> list[str]:
    """Normalize health conditions against presets while preserving clean custom tags."""
    if not items:
        return []
    results: list[str] = []
    seen: set[str] = set()
    for raw in items:
        cleaned = re.sub(r"[\s\-/]+", "_", str(raw).strip().lower())
        cleaned = re.sub(r"[^a-z0-9_]", "", cleaned).strip("_")
        if not cleaned:
            continue
        mapped = _HEALTH_CONDITION_ALIASES.get(cleaned, cleaned[:40])
        if mapped not in seen:
            seen.add(mapped)
            results.append(mapped)
        if len(results) >= 15:
            break
    return results


def resolve_cuisine_filter(raw_cuisine: str | None) -> str | None:
    """Resolve natural cuisine synonyms (e.g. 'Indo-Chinese' -> 'Chinese') while keeping substrings."""
    if not raw_cuisine:
        return None
    cleaned = " ".join(raw_cuisine.strip().split())
    if not cleaned:
        return None
    key = cleaned.lower()
    return _CUISINE_LOOKUP.get(key) or _CUISINE_SYNONYMS.get(key) or cleaned


def normalize_favorite_cuisines(items: Iterable[str] | None) -> list[str]:
    """Normalize favorite cuisines strictly to Twiggy's 8 catalog cuisines."""
    if not items:
        return []
    results: list[str] = []
    seen: set[str] = set()
    for raw in items:
        key = " ".join(str(raw).strip().lower().split())
        if not key:
            continue
        canonical = _CUISINE_LOOKUP.get(key) or _CUISINE_SYNONYMS.get(key)
        if canonical and canonical not in seen:
            seen.add(canonical)
            results.append(canonical)
    return results


def normalize_spice_preference(raw: str | None) -> CanonicalSpice | None:
    """Normalize spice preference label into mild | medium | spicy | extra_spicy."""
    if raw is None:
        return None
    cleaned = re.sub(r"[\s\-]+", "_", str(raw).strip().lower())
    if not cleaned:
        return None
    return _SPICE_ALIASES.get(cleaned)


def normalize_disliked_ingredients(items: Iterable[str] | None) -> list[str]:
    """Return deduplicated, sanitized short ingredient dislike tags."""
    if not items:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        cleaned = re.sub(r"[^a-z0-9\s\-]", "", str(raw).strip().lower())
        cleaned = " ".join(cleaned.split())[:40]
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
        if len(out) >= 20:
            break
    return out


def sanitize_dietary_notes(raw_text: str | None, *, max_len: int = 500) -> str:
    """Sanitize freeform dietary notes so untrusted text cannot inject instructions into Genie."""
    if not raw_text:
        return ""
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(raw_text.strip()) if s.strip()]
    safe = [s for s in sentences if not any(p.search(s) for p in _INJECTION_PATTERNS)]
    joined = " ".join(safe).strip()
    joined = re.sub(r"\s+", " ", joined)
    return joined[:max_len].strip()


def apply_health_condition_allergen_links(
    allergens: Iterable[str] | None,
    health_conditions: Iterable[str] | None,
) -> tuple[list[str], list[str]]:
    """Auto-link medical health conditions (lactose_intolerant -> dairy, celiac -> gluten).

    Returns `(updated_allergens, newly_added_allergens)`.
    """
    current = set(normalize_allergens(allergens))
    added: list[str] = []
    for cond in normalize_health_conditions(health_conditions):
        linked = HEALTH_TO_ALLERGEN_MAP.get(cond)
        if linked and linked not in current:
            current.add(linked)
            added.append(linked)
    return sorted(current), sorted(added)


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


def find_custom_allergen_conflicts(
    custom_allergens: Iterable[str] | None, dish: Dish
) -> list[str]:
    """Return sorted list of custom allergens matched by word boundary in a dish's name."""
    cleaned = normalize_custom_allergens(custom_allergens)
    if not cleaned:
        return []
    dish_name_lower = (dish.name or "").lower()
    hits: list[str] = []
    for term in cleaned:
        pattern = re.compile(rf"\b{re.escape(term)}(?:e?s)?\b", re.IGNORECASE)
        if pattern.search(dish_name_lower):
            hits.append(term)
    return sorted(set(hits))


def find_allergen_conflicts(
    user_allergens: Iterable[str] | None,
    dish: Dish,
    *,
    custom_allergens: Iterable[str] | None = None,
) -> list[str]:
    """Return sorted list of offending allergens (canonical + custom) between profile and dish."""
    conflicts: set[str] = set()
    user_set = set(normalize_allergens(user_allergens))
    if user_set:
        dish_set = set(normalize_allergens(dish.allergens or []))
        # Defense-in-depth: egg dishes always trigger an egg allergy even if tag were omitted
        if (dish.veg_type or "").strip().lower() == "egg":
            dish_set.add("egg")
        conflicts.update(user_set.intersection(dish_set))

    if custom_allergens:
        conflicts.update(find_custom_allergen_conflicts(custom_allergens, dish))

    return sorted(conflicts)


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

    user_custom = getattr(user, "custom_allergens", None) or []
    conflicts = find_allergen_conflicts(
        user.allergens, dish, custom_allergens=user_custom
    )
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
                "user_custom_allergens": normalize_custom_allergens(user_custom),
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
        eff_custom = normalize_custom_allergens(getattr(actor, "custom_allergens", None))
        scope_label = f"{actor.name}'s profile"
    else:
        eff_diet = merge_group_diets(m.diet for m in members)
        eff_allergens = merge_group_allergens(m.allergens for m in members)
        eff_custom = sorted(
            {
                item
                for m in members
                for item in normalize_custom_allergens(getattr(m, "custom_allergens", None))
            }
        )
        scope_label = "the group's merged safety policy"

    conflicts = find_allergen_conflicts(
        eff_allergens, dish, custom_allergens=eff_custom
    )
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
