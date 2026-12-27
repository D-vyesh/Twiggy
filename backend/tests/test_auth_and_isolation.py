"""Exhaustive M1 user-auth, session security, profile, eval-token, and isolation test suite."""

from __future__ import annotations

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.models import Dish, Restaurant, SessionToken, User, utcnow
from app.db.session import get_session_factory
from app.services.auth_service import hash_token


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. Signup validation, normalization & secret storage security
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_signup_normalization_and_secret_storage_security(
    client: AsyncClient, seeded_db: str
) -> None:
    raw_password = "StrongPassword123!"
    resp = await client.post(
        "/api/auth/signup",
        json={
            "email": "  Priya.Sharma@Example.COM  ",
            "password": raw_password,
            "name": "  Priya Sharma  ",
            "city": "pune",
            "address": "  FC Road, Shivajinagar, Pune  ",
            "diet": "non-veg",
            "allergens": ["Peanuts", "peanuts", "Tree Nuts", "Shell-Fish"],
            "default_budget": 650,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    token = body["token"]
    user_payload = body["user"]

    assert token and len(token) >= 32
    assert "password" not in user_payload
    assert "password_hash" not in user_payload
    assert user_payload["email"] == "priya.sharma@example.com"
    assert user_payload["name"] == "Priya Sharma"
    assert user_payload["city"] == "Pune"
    assert user_payload["address"] == "FC Road, Shivajinagar, Pune"
    assert user_payload["diet"] == "nonveg"
    assert user_payload["allergens"] == ["peanut", "shellfish", "tree_nut"]
    assert user_payload["default_budget"] == 650
    assert user_payload["lat"] == pytest.approx(18.5204)
    assert user_payload["lng"] == pytest.approx(73.8567)

    # Verify password and bearer token are stored ONLY as hashes in DB
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        user_row = await session.scalar(
            select(User).where(User.email == "priya.sharma@example.com")
        )
        assert user_row is not None
        assert user_row.password_hash != raw_password
        assert user_row.password_hash.startswith("$2b$")
        assert user_row.is_eval_user is False

        token_row = await session.scalar(
            select(SessionToken).where(SessionToken.user_id == user_row.id)
        )
        assert token_row is not None
        assert token_row.token_hash != token
        assert token_row.token_hash == hash_token(token)

    # Duplicate email (case-insensitive) rejected with 409
    dup_resp = await client.post(
        "/api/auth/signup",
        json={
            "email": "PRIYA.SHARMA@example.com",
            "password": "AnotherStrongPassword1!",
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "EMAIL_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_signup_unknown_city_falls_back_to_default_city(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/auth/signup",
        json={
            "email": "traveler@example.com",
            "password": "StrongPassword123!",
            "city": "Atlantis",
            "address": "Ocean Road 1",
        },
    )
    assert resp.status_code == 201
    user_payload = resp.json()["user"]
    assert user_payload["city"] == "Bengaluru"
    assert user_payload["lat"] == pytest.approx(12.9716)
    assert user_payload["lng"] == pytest.approx(77.5946)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_payload",
    [
        {"email": "not-an-email", "password": "StrongPassword123!"},
        {"email": "user@nodot", "password": "StrongPassword123!"},
        {"email": "short@example.com", "password": "short"},
        {"email": "bad-diet@example.com", "password": "StrongPassword123!", "diet": "keto"},
        {"email": "low-budget@example.com", "password": "StrongPassword123!", "default_budget": 10},
        {
            "email": "huge-budget@example.com",
            "password": "StrongPassword123!",
            "default_budget": 999999,
        },
    ],
)
async def test_signup_validation_rejects_invalid_inputs(
    client: AsyncClient, bad_payload: dict
) -> None:
    resp = await client.post("/api/auth/signup", json=bad_payload)
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 2. Login, demo accounts & multi-session lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_demo_logins_case_insensitive_and_error_uniformity(client: AsyncClient) -> None:
    # Seeded Veg demo user (mixed-case + whitespace email)
    veg_resp = await client.post(
        "/api/auth/login",
        json={"email": "  VEG.DEMO@TWIGGY.APP  ", "password": "TwiggyDemo123!"},
    )
    assert veg_resp.status_code == 200
    veg_user = veg_resp.json()["user"]
    assert veg_user["email"] == "veg.demo@twiggy.app"
    assert veg_user["diet"] == "veg"
    assert veg_user["allergens"] == ["peanut"]
    assert veg_user["city"] == "Bengaluru"

    # Seeded Non-Veg demo user
    nonveg_resp = await client.post(
        "/api/auth/login",
        json={"email": "nonveg.demo@twiggy.app", "password": "TwiggyDemo123!"},
    )
    assert nonveg_resp.status_code == 200
    assert nonveg_resp.json()["user"]["diet"] == "nonveg"
    assert nonveg_resp.json()["user"]["city"] == "Mumbai"

    # Wrong password and non-existent user return identical 401 code/message (no enumeration)
    wrong_pw = await client.post(
        "/api/auth/login",
        json={"email": "veg.demo@twiggy.app", "password": "WrongPassword999!"},
    )
    missing_email = await client.post(
        "/api/auth/login",
        json={"email": "nobody@twiggy.app", "password": "WrongPassword999!"},
    )
    assert wrong_pw.status_code == 401
    assert missing_email.status_code == 401
    assert wrong_pw.json()["code"] == "INVALID_CREDENTIALS"
    assert missing_email.json()["code"] == "INVALID_CREDENTIALS"
    assert wrong_pw.json()["detail"] == missing_email.json()["detail"]


@pytest.mark.asyncio
async def test_multi_session_logout_revokes_only_current_token(client: AsyncClient) -> None:
    login1 = await client.post(
        "/api/auth/login",
        json={"email": "veg.demo@twiggy.app", "password": "TwiggyDemo123!"},
    )
    login2 = await client.post(
        "/api/auth/login",
        json={"email": "veg.demo@twiggy.app", "password": "TwiggyDemo123!"},
    )
    tok1 = login1.json()["token"]
    tok2 = login2.json()["token"]
    assert tok1 != tok2

    # Logout session 1 -> 204
    out1 = await client.post("/api/auth/logout", headers=_auth_headers(tok1))
    assert out1.status_code == 204

    # Session 1 is now invalid for both /me and double logout
    assert (await client.get("/api/auth/me", headers=_auth_headers(tok1))).status_code == 401
    double_out = await client.post("/api/auth/logout", headers=_auth_headers(tok1))
    assert double_out.status_code == 401
    assert double_out.json()["code"] == "INVALID_TOKEN"

    # Session 2 remains active
    me2 = await client.get("/api/auth/me", headers=_auth_headers(tok2))
    assert me2.status_code == 200
    assert me2.json()["email"] == "veg.demo@twiggy.app"


# ---------------------------------------------------------------------------
# 3. Bearer token & Authorization header hardening
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/auth/me", None),
        ("PATCH", "/api/profile", {"default_budget": 600}),
        ("POST", "/api/auth/logout", None),
        ("GET", "/api/restaurants", None),
        ("GET", "/api/restaurants/R001/menu", None),
        ("GET", "/api/cart", None),
        ("POST", "/api/cart/items", {"dish_id": "D0001", "quantity": 1}),
        ("PATCH", "/api/cart/items/D0001", {"quantity": 2}),
        ("DELETE", "/api/cart/items/D0001", None),
        ("DELETE", "/api/cart", None),
        ("POST", "/api/orders/preview", None),
        ("POST", "/api/orders", {"confirmation_id": "abc"}),
        ("GET", "/api/orders", None),
        ("GET", "/api/orders/ORD-12345678", None),
        ("POST", "/api/orders/ORD-12345678/cancel", None),
    ],
)
async def test_all_protected_endpoints_reject_missing_token(
    client: AsyncClient, method: str, path: str, body: dict | None
) -> None:
    resp = await client.request(method, path, json=body)
    assert resp.status_code == 401
    assert resp.json()["code"] == "MISSING_TOKEN"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_header",
    [
        "Token some-random-value",
        "Basic dXNlcjpwYXNz",
        "Bearer",
        "Bearer    ",
    ],
)
async def test_malformed_authorization_headers_rejected(
    client: AsyncClient, bad_header: str
) -> None:
    resp = await client.get("/api/auth/me", headers={"Authorization": bad_header})
    assert resp.status_code == 401
    assert resp.json()["code"] == "INVALID_AUTH_HEADER"


@pytest.mark.asyncio
async def test_bearer_scheme_case_insensitive_and_tampered_token_rejected(
    client: AsyncClient,
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
        )
    ).json()["token"]

    # RFC 6750 scheme comparison is case-insensitive
    lower_resp = await client.get("/api/auth/me", headers={"Authorization": f"bearer {token}"})
    upper_resp = await client.get("/api/auth/me", headers={"Authorization": f"BEARER {token}"})
    assert lower_resp.status_code == 200
    assert upper_resp.status_code == 200

    # Tampered / fabricated token rejected
    bad_resp = await client.get("/api/auth/me", headers=_auth_headers(f"{token}tampered"))
    assert bad_resp.status_code == 401
    assert bad_resp.json()["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_expired_session_token_rejected_and_cleaned_up(
    client: AsyncClient, seeded_db: str
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Delhi", "budget": 500},
        )
    ).json()["token"]

    token_digest = hash_token(token)
    factory = get_session_factory(seeded_db)
    async with factory() as session:
        row = await session.scalar(
            select(SessionToken).where(SessionToken.token_hash == token_digest)
        )
        assert row is not None
        row.expires_at = utcnow() - timedelta(minutes=5)
        await session.commit()

    resp = await client.get("/api/auth/me", headers=_auth_headers(token))
    assert resp.status_code == 401
    assert resp.json()["code"] == "TOKEN_EXPIRED"

    # Expired token row is purged from DB
    async with factory() as session:
        purged = await session.scalar(
            select(SessionToken).where(SessionToken.token_hash == token_digest)
        )
        assert purged is None


# ---------------------------------------------------------------------------
# 4. Profile reads, partial updates & live guardrail re-evaluation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_profile_partial_updates_city_coords_and_validation(client: AsyncClient) -> None:
    signup = await client.post(
        "/api/auth/signup",
        json={
            "email": "profile.tester@example.com",
            "password": "StrongPassword123!",
            "name": "Initial Name",
            "city": "Bengaluru",
            "address": "MG Road, Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 500,
        },
    )
    token = signup.json()["token"]

    # Partial update: only default_budget changes; everything else remains untouched
    p1 = await client.patch(
        "/api/profile",
        headers=_auth_headers(token),
        json={"default_budget": 900},
    )
    assert p1.status_code == 200
    u1 = p1.json()
    assert u1["default_budget"] == 900
    assert u1["name"] == "Initial Name"
    assert u1["city"] == "Bengaluru"
    assert u1["address"] == "MG Road, Bengaluru"
    assert u1["diet"] == "veg"
    assert u1["allergens"] == ["peanut"]

    # City update auto-updates coordinates to city centroid when lat/lng not supplied
    p2 = await client.patch(
        "/api/profile",
        headers=_auth_headers(token),
        json={"city": "Chennai", "allergens": ["Milk", "Eggs", "Prawns"]},
    )
    assert p2.status_code == 200
    u2 = p2.json()
    assert u2["city"] == "Chennai"
    assert u2["lat"] == pytest.approx(13.0827)
    assert u2["lng"] == pytest.approx(80.2707)
    assert u2["allergens"] == ["dairy", "egg", "shellfish"]

    # Explicit lat/lng preserved alongside city change; empty list clears allergens
    p3 = await client.patch(
        "/api/profile",
        headers=_auth_headers(token),
        json={"city": "Mumbai", "lat": 19.1136, "lng": 72.8697, "allergens": []},
    )
    assert p3.status_code == 200
    u3 = p3.json()
    assert u3["city"] == "Mumbai"
    assert u3["lat"] == pytest.approx(19.1136)
    assert u3["lng"] == pytest.approx(72.8697)
    assert u3["allergens"] == []

    # Invalid profile updates return 422
    for bad in (
        {"lat": 95.0},
        {"lng": 200.0},
        {"diet": "paleo"},
        {"default_budget": 10},
    ):
        bad_resp = await client.patch("/api/profile", headers=_auth_headers(token), json=bad)
        assert bad_resp.status_code == 422


@pytest.mark.asyncio
async def test_profile_changes_enforce_guardrails_on_existing_cart_during_preview(
    client: AsyncClient, seeded_db: str
) -> None:
    token = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        open_dishes = list(
            (
                await session.scalars(
                    select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True))
                )
            ).all()
        )
        nonveg_dish = next(d for d in open_dishes if d.veg_type == "nonveg")
        peanut_dish = next(d for d in open_dishes if "peanut" in (d.allergens or []))

    # 1. Add non-veg dish while nonveg, then switch profile to veg -> preview must block!
    assert (
        await client.post(
            "/api/cart/items",
            headers=_auth_headers(token),
            json={"dish_id": nonveg_dish.id, "quantity": 1},
        )
    ).status_code == 200
    assert (
        await client.patch("/api/profile", headers=_auth_headers(token), json={"diet": "veg"})
    ).status_code == 200
    preview_diet = await client.post("/api/orders/preview", headers=_auth_headers(token))
    assert preview_diet.status_code == 400
    assert preview_diet.json()["code"] == "DIET_VIOLATION"

    # 2. Switch back to nonveg, add peanut dish, then add peanut allergy -> preview must block!
    await client.patch("/api/profile", headers=_auth_headers(token), json={"diet": "nonveg"})
    assert (
        await client.post(
            "/api/cart/items",
            headers=_auth_headers(token),
            json={"dish_id": peanut_dish.id, "quantity": 1, "replace_cart": True},
        )
    ).status_code == 200
    await client.patch(
        "/api/profile", headers=_auth_headers(token), json={"allergens": ["peanuts"]}
    )
    preview_allergen = await client.post("/api/orders/preview", headers=_auth_headers(token))
    assert preview_allergen.status_code == 400
    assert preview_allergen.json()["code"] == "ALLERGEN_CONFLICT"


# ---------------------------------------------------------------------------
# 5. Exact POST /api/eval/token contract & fresh-user guarantee
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
async def test_eval_token_exact_contract_all_diets(client: AsyncClient, diet: str) -> None:
    resp = await client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": ["peanuts"],
            "city": "Hyderabad",
            "budget": 700,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"token"}
    token = body["token"]
    assert isinstance(token, str) and len(token) >= 20

    me = await client.get("/api/auth/me", headers=_auth_headers(token))
    assert me.status_code == 200
    profile = me.json()
    assert profile["diet"] == diet
    assert profile["allergens"] == ["peanut"]
    assert profile["city"] == "Hyderabad"
    assert profile["default_budget"] == 700


@pytest.mark.asyncio
async def test_eval_token_always_creates_fresh_isolated_users_and_validates(
    client: AsyncClient, seeded_db: str
) -> None:
    # Minimal payload defaults work cleanly
    min_resp = await client.post("/api/eval/token", json={"diet": "veg"})
    assert min_resp.status_code == 200

    # Explicit budget=null and city=null/blank fall back to defaults instead of 422
    null_budget_resp = await client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": None, "budget": None},
    )
    assert null_budget_resp.status_code == 200
    null_budget_tok = null_budget_resp.json()["token"]
    null_budget_me = await client.get("/api/auth/me", headers=_auth_headers(null_budget_tok))
    assert null_budget_me.status_code == 200
    assert null_budget_me.json()["city"] == "Bengaluru"
    assert null_budget_me.json()["default_budget"] == 500

    blank_city_resp = await client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "   ", "budget": 600},
    )
    assert blank_city_resp.status_code == 200
    blank_me = await client.get(
        "/api/auth/me", headers=_auth_headers(blank_city_resp.json()["token"])
    )
    assert blank_me.json()["city"] == "Bengaluru"

    # Two identical calls create two completely distinct users
    payload = {"diet": "jain", "allergens": ["gluten"], "city": "Delhi", "budget": 500}
    tok_1 = (await client.post("/api/eval/token", json=payload)).json()["token"]
    tok_2 = (await client.post("/api/eval/token", json=payload)).json()["token"]
    assert tok_1 != tok_2

    u1 = (await client.get("/api/auth/me", headers=_auth_headers(tok_1))).json()
    u2 = (await client.get("/api/auth/me", headers=_auth_headers(tok_2))).json()
    assert u1["id"] != u2["id"]
    assert u1["email"] != u2["email"]

    factory = get_session_factory(seeded_db)
    async with factory() as session:
        db_u1 = await session.get(User, u1["id"])
        assert db_u1 is not None and db_u1.is_eval_user is True

    # Invalid eval token inputs return 422
    assert (await client.post("/api/eval/token", json={"diet": "carnivore"})).status_code == 422
    assert (
        await client.post("/api/eval/token", json={"diet": "veg", "budget": 5})
    ).status_code == 422


# ---------------------------------------------------------------------------
# 6. Complete per-user isolation matrix
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_strict_per_user_isolation_matrix(client: AsyncClient) -> None:
    tok_a = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]
    tok_b = (
        await client.post(
            "/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        )
    ).json()["token"]

    # User A adds D0001 and previews order
    assert (
        await client.post(
            "/api/cart/items",
            headers=_auth_headers(tok_a),
            json={"dish_id": "D0001", "quantity": 2},
        )
    ).status_code == 200

    # User B cannot view, mutate, or clear User A's cart
    cart_b = await client.get("/api/cart", headers=_auth_headers(tok_b))
    assert cart_b.status_code == 200
    assert cart_b.json()["item_count"] == 0

    patch_b = await client.patch(
        "/api/cart/items/D0001",
        headers=_auth_headers(tok_b),
        json={"quantity": 5},
    )
    assert patch_b.status_code == 404

    # Clearing User B's cart leaves User A's cart intact
    assert (await client.delete("/api/cart", headers=_auth_headers(tok_b))).status_code == 200
    cart_a_check = (await client.get("/api/cart", headers=_auth_headers(tok_a))).json()
    assert cart_a_check["item_count"] == 2

    preview_a = await client.post("/api/orders/preview", headers=_auth_headers(tok_a))
    assert preview_a.status_code == 200
    conf_a = preview_a.json()["confirmation_id"]

    # User B cannot use User A's confirmation_id (even after adding the exact same dish & qty)
    await client.post(
        "/api/cart/items",
        headers=_auth_headers(tok_b),
        json={"dish_id": "D0001", "quantity": 2},
    )
    hijack_place = await client.post(
        "/api/orders",
        headers=_auth_headers(tok_b),
        json={"confirmation_id": conf_a},
    )
    assert hijack_place.status_code == 400
    assert hijack_place.json()["code"] == "INVALID_CONFIRMATION_ID"

    # User A places order legitimately
    order_a = await client.post(
        "/api/orders",
        headers=_auth_headers(tok_a),
        json={"confirmation_id": conf_a},
    )
    assert order_a.status_code == 201
    order_id = order_a.json()["id"]

    # User B cannot list, track, or cancel User A's order
    track_b = await client.get(f"/api/orders/{order_id}", headers=_auth_headers(tok_b))
    assert track_b.status_code == 404
    cancel_b = await client.post(f"/api/orders/{order_id}/cancel", headers=_auth_headers(tok_b))
    assert cancel_b.status_code == 404
    assert (await client.get("/api/orders", headers=_auth_headers(tok_b))).json() == []
