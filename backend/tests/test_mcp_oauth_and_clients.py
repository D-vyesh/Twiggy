"""Cross-platform MCP OAuth 2.1 & client compatibility tests (Anthropic Claude & Cursor).

Verifies:
- RFC 9728 Protected Resource Metadata + RFC 8414 Authorization Server Metadata + proxy origin resolution
- CORS preflights on /.well-known/* and /api/mcp/oauth/*
- Anthropic Claude Custom Connector OAuth 2.1 flow (DCR, CIMD, PKCE S256, consent login & demo click)
- Cursor IDE OAuth 2.1 flow (multi-URI DCR: localhost:8787, cursor.com web, cursor:// deep link, dynamic loopback port)
- Refresh token rotation & confidential client (Basic / Post) support
- OAuth 2.1 security matrix (PKCE tampering, code replay, expiry, CSRF, evil redirect_uri, Deny)
- End-to-end 8-tool MCP ordering & code-level guardrails over OAuth-issued tokens
- Natural city aliases ('Bangalore', 'New Delhi', 'Bombay') and cuisine synonyms ('Indo-Chinese', 'Chaat')
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.db.models import McpOAuthCode, utcnow
from app.db.session import get_session_factory
from app.main import create_app
from app.mcp_server import REQUIRED_MCP_TOOLS
from app.services.auth_service import hash_token


def _make_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge


def _extract_csrf_token(html_body: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_body)
    assert match is not None, f"Missing csrf_token in consent HTML: {html_body[:400]}"
    return match.group(1)


def _expect_ok(call_result: Any) -> dict[str, Any]:
    dumped = call_result.model_dump(by_alias=True, exclude_none=True)
    assert dumped.get("isError", False) is False, f"Unexpected MCP tool error: {dumped}"
    structured = dumped.get("structuredContent")
    assert isinstance(structured, dict), f"Missing structuredContent: {dumped}"
    return structured


def _expect_tool_error(call_result: Any, expected_code: str) -> dict[str, Any]:
    dumped = call_result.model_dump(by_alias=True, exclude_none=True)
    assert dumped.get("isError", False) is True, f"Expected error {expected_code}, got: {dumped}"
    text = dumped["content"][0]["text"]
    payload = json.loads(text[text.find("{") :])
    assert payload["code"] == expected_code
    return payload


@pytest_asyncio.fixture
async def mcp_oauth_app(seeded_db: str) -> AsyncIterator[FastAPI]:
    app = create_app()
    started = asyncio.Event()
    stop = asyncio.Event()

    async def _run_lifespan() -> None:
        try:
            async with app.router.lifespan_context(app):
                started.set()
                await stop.wait()
        finally:
            started.set()

    task = asyncio.create_task(_run_lifespan())
    await started.wait()
    if task.done():
        task.result()

    try:
        yield app
    finally:
        stop.set()
        await task


@asynccontextmanager
async def open_mcp_session(app: FastAPI, token: str) -> AsyncIterator[ClientSession]:
    transport = ASGITransport(app=app)
    async with (
        httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"Authorization": f"Bearer {token}"},
        ) as http_client,
        streamable_http_client(
            "http://testserver/mcp", http_client=http_client
        ) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        yield session


# ---------------------------------------------------------------------------
# 1. Discovery, Reverse-Proxy Origin Resolution & CORS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_oauth_discovery_proxy_headers_and_cors(mcp_oauth_app: FastAPI) -> None:
    transport = ASGITransport(app=mcp_oauth_app)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=False
    ) as ac:
        # Unauthenticated /mcp returns 401 with RFC 9728 resource_metadata pointing to Vercel host
        proxy_hdrs = {
            "X-Forwarded-Host": "twiggy.divyesh.site",
            "X-Forwarded-Proto": "https",
        }
        r_401 = await ac.post(
            "/mcp",
            headers=proxy_hdrs,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert r_401.status_code == 401
        assert r_401.json()["code"] == "MISSING_TOKEN"
        www_auth = r_401.headers.get("www-authenticate", "")
        assert 'resource_metadata="https://twiggy.divyesh.site/.well-known/oauth-protected-resource/mcp"' in www_auth

        # Protected resource metadata matches public proxy origin exactly
        r_pr = await ac.get("/.well-known/oauth-protected-resource/mcp", headers=proxy_hdrs)
        assert r_pr.status_code == 200
        pr = r_pr.json()
        assert pr["resource"] == "https://twiggy.divyesh.site/mcp"
        assert pr["authorization_servers"] == ["https://twiggy.divyesh.site"]
        assert pr["bearer_methods_supported"] == ["header"]

        # Authorization server metadata issuer matches RFC 8414 §3.3 exact origin rule
        r_as = await ac.get("/.well-known/oauth-authorization-server", headers=proxy_hdrs)
        assert r_as.status_code == 200
        meta = r_as.json()
        assert meta["issuer"] == "https://twiggy.divyesh.site"
        assert meta["authorization_endpoint"] == "https://twiggy.divyesh.site/api/mcp/oauth/authorize"
        assert meta["token_endpoint"] == "https://twiggy.divyesh.site/api/mcp/oauth/token"
        assert meta["registration_endpoint"] == "https://twiggy.divyesh.site/api/mcp/oauth/register"
        assert meta["code_challenge_methods_supported"] == ["S256"]
        assert meta["client_id_metadata_document_supported"] is True

        # Untrusted spoofed X-Forwarded-Host is ignored (no host-header poisoning)
        r_spoof = await ac.get(
            "/.well-known/oauth-authorization-server",
            headers={"X-Forwarded-Host": "evil.attacker.com", "X-Forwarded-Proto": "https"},
        )
        assert r_spoof.status_code == 200
        assert "evil.attacker.com" not in r_spoof.json()["issuer"]
        assert r_spoof.json()["issuer"] == "http://testserver"

        # CORS preflight works on discovery & OAuth endpoints for browser clients
        for cors_path in (
            "/.well-known/oauth-protected-resource/mcp",
            "/.well-known/oauth-authorization-server",
            "/api/mcp/oauth/register",
            "/api/mcp/oauth/token",
        ):
            r_opt = await ac.options(
                cors_path,
                headers={
                    "Origin": "https://claude.ai",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type, authorization",
                },
            )
            assert r_opt.status_code == 204
            assert r_opt.headers["access-control-allow-origin"] == "https://claude.ai"


# ---------------------------------------------------------------------------
# 2. Anthropic Claude Custom Connector End-to-End OAuth 2.1 + 8 MCP Tools
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_anthropic_claude_connector_oauth_e2e_and_all_8_tools(
    mcp_oauth_app: FastAPI,
) -> None:
    transport = ASGITransport(app=mcp_oauth_app)
    claude_redirect = "https://claude.ai/api/mcp/auth_callback"

    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=False
    ) as ac:
        # Step 1: Dynamic Client Registration by Claude
        reg_resp = await ac.post(
            "/api/mcp/oauth/register",
            json={
                "client_name": "Claude",
                "redirect_uris": [
                    "https://claude.ai/api/mcp/auth_callback",
                    "https://claude.com/api/mcp/auth_callback",
                ],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg_resp.status_code == 201
        reg = reg_resp.json()
        client_id = reg["client_id"]
        assert set(reg["redirect_uris"]) == {
            "https://claude.ai/api/mcp/auth_callback",
            "https://claude.com/api/mcp/auth_callback",
        }

        # Step 2: GET /authorize renders Twiggy Genie consent screen with CSRF cookie
        verifier, challenge = _make_pkce_pair()
        state = "claude-state-123"
        auth_get = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": claude_redirect,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": state,
                "scope": "mcp:tools",
                "resource": "http://testserver/mcp",
            },
        )
        assert auth_get.status_code == 200
        assert "Connect to Twiggy Genie" in auth_get.text
        assert "Claude" in auth_get.text
        csrf_token = _extract_csrf_token(auth_get.text)

        # Step 3: User clicks 1-click veg demo account on consent screen -> 302 to claude.ai callback
        auth_post = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": client_id,
                "redirect_uri": claude_redirect,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": state,
                "scope": "mcp:tools",
                "resource": "http://testserver/mcp",
                "csrf_token": csrf_token,
                "demo_email": "veg.demo@twiggy.app",
            },
        )
        assert auth_post.status_code == 302
        location = auth_post.headers["location"]
        assert location.startswith(claude_redirect)
        qs = parse_qs(urlsplit(location).query)
        assert qs["state"] == [state]
        auth_code = qs["code"][0]

        # Step 4: Backchannel token exchange (application/x-www-form-urlencoded)
        tok_resp = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": auth_code,
                "redirect_uri": claude_redirect,
                "client_id": client_id,
                "code_verifier": verifier,
                "resource": "http://testserver/mcp",
            },
        )
        assert tok_resp.status_code == 200
        assert "no-store" in tok_resp.headers.get("cache-control", "")
        tok_data = tok_resp.json()
        access_token = tok_data["access_token"]
        refresh_token = tok_data["refresh_token"]
        assert tok_data["token_type"] == "Bearer"
        assert access_token and refresh_token

        # Step 5: Verify refresh_token rotation works and old refresh token is revoked
        ref_resp = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
            },
        )
        assert ref_resp.status_code == 200
        rotated_access = ref_resp.json()["access_token"]
        assert rotated_access != access_token

        replay_ref = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
            },
        )
        assert replay_ref.status_code == 400
        assert replay_ref.json()["error"] == "invalid_grant"

    # Step 6: Invoke all 8 MCP tools + guardrails via official MCP ClientSession using OAuth token
    async with open_mcp_session(mcp_oauth_app, rotated_access) as session:
        init = await session.initialize()
        assert "clarifying question" in (init.instructions or "").lower()
        assert "set_quantity" in (init.instructions or "")

        tools = await session.list_tools()
        assert tuple(t.name for t in tools.tools) == REQUIRED_MCP_TOOLS

        # veg.demo@twiggy.app is Veg + Peanut allergy in Bengaluru
        sr = _expect_ok(
            await session.call_tool(
                "search_restaurants",
                {"veg_only": True, "max_price": 300, "min_spice_level": 3, "max_eta_minutes": 30},
            )
        )
        assert sr["city"] == "Bengaluru"
        assert sr["user_diet"] == "veg"
        assert "peanut" in sr["user_allergens"]
        assert sr["total_results"] > 0

        rid = sr["restaurants"][0]["id"]
        menu = _expect_ok(await session.call_tool("get_menu", {"restaurant_id": rid}))
        safe_dish = next(d for d in menu["dishes"] if d["safe_for_user"])

        # Add, view, preview, place, track, cancel
        cart = _expect_ok(
            await session.call_tool("add_to_cart", {"dish_id": safe_dish["id"], "quantity": 1})
        )
        assert cart["item_count"] == 1
        assert _expect_ok(await session.call_tool("view_cart", {}))["item_count"] == 1

        preview = _expect_ok(await session.call_tool("preview_order", {}))
        assert preview["confirmation_id"]

        order = _expect_ok(
            await session.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]})
        )
        assert order["status"] == "PLACED"

        tracked = _expect_ok(await session.call_tool("track_order", {"order_id": order["id"]}))
        assert tracked["id"] == order["id"]

        cancelled = _expect_ok(await session.call_tool("cancel_order", {"order_id": order["id"]}))
        assert cancelled["status"] == "CANCELLED"

        # Closed restaurant still hard-blocked under OAuth session
        closed_menu = _expect_ok(await session.call_tool("get_menu", {"restaurant_id": "R013"}))
        _expect_tool_error(
            await session.call_tool(
                "add_to_cart", {"dish_id": closed_menu["dishes"][0]["id"], "quantity": 1}
            ),
            "RESTAURANT_CLOSED",
        )


# ---------------------------------------------------------------------------
# 3. Cursor Multi-URI DCR, Dynamic Loopback Port, CIMD & City/Cuisine Aliases
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cursor_multi_uri_oauth_cimd_and_city_cuisine_aliases(
    mcp_oauth_app: FastAPI,
) -> None:
    transport = ASGITransport(app=mcp_oauth_app)
    cursor_uris = [
        "http://localhost:8787/callback",
        "https://www.cursor.com/agents/mcp/oauth/callback",
        "cursor://anysphere.cursor-mcp/oauth/callback",
    ]

    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=False
    ) as ac:
        # Register Cursor with all 3 surfaces + confidential client_secret_basic auth
        reg_resp = await ac.post(
            "/api/mcp/oauth/register",
            json={
                "client_name": "Cursor",
                "redirect_uris": cursor_uris,
                "token_endpoint_auth_method": "client_secret_basic",
            },
        )
        assert reg_resp.status_code == 201
        reg = reg_resp.json()
        cid = reg["client_id"]
        csec = reg["client_secret"]
        assert reg["redirect_uris"] == cursor_uris

        # Verify ALL 3 surfaces + dynamic loopback port (RFC 8252 §7.3) authorize cleanly
        for test_redirect in (
            "http://localhost:8787/callback",
            "http://localhost:49152/callback",
            "cursor://anysphere.cursor-mcp/oauth/callback",
            "https://www.cursor.com/agents/mcp/oauth/callback",
        ):
            _, chall = _make_pkce_pair()
            r_auth = await ac.get(
                "/api/mcp/oauth/authorize",
                params={
                    "response_type": "code",
                    "client_id": cid,
                    "redirect_uri": test_redirect,
                    "code_challenge": chall,
                    "code_challenge_method": "S256",
                    "state": "cur-st",
                },
            )
            assert r_auth.status_code == 200, f"Failed for Cursor URI {test_redirect}: {r_auth.text}"

        # Complete full email + password login flow on Cursor's desktop callback
        verifier, challenge = _make_pkce_pair()
        auth_get = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": cid,
                "redirect_uri": "http://localhost:8787/callback",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "cursor-desktop",
            },
        )
        csrf = _extract_csrf_token(auth_get.text)

        # Wrong password re-renders form with 400 error
        bad_pw = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": cid,
                "redirect_uri": "http://localhost:8787/callback",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "cursor-desktop",
                "csrf_token": csrf,
                "email": "nonveg.demo@twiggy.app",
                "password": "WrongPassword!",
            },
        )
        assert bad_pw.status_code == 400
        assert "Invalid email or password" in bad_pw.text

        # Correct password issues code -> Basic Auth token exchange succeeds
        ok_post = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": cid,
                "redirect_uri": "http://localhost:8787/callback",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "cursor-desktop",
                "csrf_token": csrf,
                "email": "nonveg.demo@twiggy.app",
                "password": "TwiggyDemo123!",
            },
        )
        assert ok_post.status_code == 302
        code = parse_qs(urlsplit(ok_post.headers["location"]).query)["code"][0]

        basic_hdr = base64.b64encode(f"{cid}:{csec}".encode()).decode("ascii")
        tok_resp = await ac.post(
            "/api/mcp/oauth/token",
            headers={"Authorization": f"Basic {basic_hdr}"},
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "http://localhost:8787/callback",
                "code_verifier": verifier,
            },
        )
        assert tok_resp.status_code == 200
        cursor_token = tok_resp.json()["access_token"]

        # Also verify URL-based Client ID Metadata Document (CIMD) flow without prior DCR
        cimd_verifier, cimd_challenge = _make_pkce_pair()
        cimd_cid = "https://claude.ai/oauth/client-metadata.json"
        cimd_get = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": cimd_cid,
                "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
                "code_challenge": cimd_challenge,
                "code_challenge_method": "S256",
            },
        )
        assert cimd_get.status_code == 200
        cimd_csrf = _extract_csrf_token(cimd_get.text)
        cimd_post = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": cimd_cid,
                "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
                "code_challenge": cimd_challenge,
                "code_challenge_method": "S256",
                "csrf_token": cimd_csrf,
                "demo_email": "veg.demo@twiggy.app",
            },
        )
        assert cimd_post.status_code == 302
        cimd_code = parse_qs(urlsplit(cimd_post.headers["location"]).query)["code"][0]
        cimd_tok = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": cimd_code,
                "client_id": cimd_cid,
                "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
                "code_verifier": cimd_verifier,
            },
        )
        assert cimd_tok.status_code == 200

    # Verify natural city aliases & cuisine synonyms over /mcp with Cursor's OAuth token
    async with open_mcp_session(mcp_oauth_app, cursor_token) as session:
        for alias, expected_city in (
            ("Bangalore", "Bengaluru"),
            ("New Delhi", "Delhi"),
            ("Bombay", "Mumbai"),
            ("Madras", "Chennai"),
        ):
            res = _expect_ok(
                await session.call_tool("search_restaurants", {"city": alias, "limit": 5})
            )
            assert res["city"] == expected_city
            assert res["total_results"] > 0
            assert all(r["city"] == expected_city for r in res["restaurants"])

        # Unknown non-Twiggy city returns 0 cleanly (does not silently fall back to Bengaluru)
        unknown_city = _expect_ok(
            await session.call_tool("search_restaurants", {"city": "London", "limit": 5})
        )
        assert unknown_city["total_results"] == 0

        # Natural cuisine synonyms resolve cleanly (paired with cities offering each cuisine)
        for test_city, synonym, expected_cuisine in (
            ("Bengaluru", "Indo-Chinese", "Chinese"),
            ("Bengaluru", "Chaat", "Street Food"),
            ("Hyd", "Biriyani", "Biryani"),
            ("Bengaluru", "Sweets", "Desserts"),
        ):
            res = _expect_ok(
                await session.call_tool(
                    "search_restaurants",
                    {"city": test_city, "cuisine": synonym, "limit": 5},
                )
            )
            assert res["total_results"] > 0, f"Synonym '{synonym}' in {test_city} returned 0 results"
            assert all(r["cuisine"] == expected_cuisine for r in res["restaurants"])


# ---------------------------------------------------------------------------
# 4. OAuth 2.1 Security Matrix
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_oauth_security_hardening(
    mcp_oauth_app: FastAPI, seeded_db: str
) -> None:
    transport = ASGITransport(app=mcp_oauth_app)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=False
    ) as ac:
        # 1. Disallowed third-party / XSS redirect URIs rejected at DCR
        for evil_uri in (
            "https://evil.example.com/steal",
            "javascript:alert(1)",
            "http://localhost:8787/callback#frag",
        ):
            r_bad = await ac.post(
                "/api/mcp/oauth/register",
                json={"client_name": "Evil", "redirect_uris": [evil_uri]},
            )
            assert r_bad.status_code == 400
            assert r_bad.json()["error"] == "invalid_redirect_uri"

        # Register two legitimate clients
        c1 = (
            await ac.post(
                "/api/mcp/oauth/register",
                json={
                    "client_name": "ClientOne",
                    "redirect_uris": ["http://127.0.0.1:9001/cb"],
                },
            )
        ).json()["client_id"]
        c2 = (
            await ac.post(
                "/api/mcp/oauth/register",
                json={
                    "client_name": "ClientTwo",
                    "redirect_uris": ["http://127.0.0.1:9002/cb"],
                },
            )
        ).json()["client_id"]

        # 2. Missing PKCE or plain method rejected
        r_no_pkce = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "state": "s1",
            },
        )
        assert r_no_pkce.status_code == 302
        assert "error=invalid_request" in r_no_pkce.headers["location"]

        # 3. Invalid third-party resource target rejected
        verifier, challenge = _make_pkce_pair()
        r_bad_res = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "resource": "https://other-server.example/mcp",
            },
        )
        assert r_bad_res.status_code == 302
        assert "error=invalid_target" in r_bad_res.headers["location"]

        # 4. Deny button returns error=access_denied with preserved state
        g = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "deny-me",
            },
        )
        csrf = _extract_csrf_token(g.text)
        r_deny = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "deny-me",
                "csrf_token": csrf,
                "decision": "deny",
            },
        )
        assert r_deny.status_code == 302
        deny_qs = parse_qs(urlsplit(r_deny.headers["location"]).query)
        assert deny_qs["error"] == ["access_denied"]
        assert deny_qs["state"] == ["deny-me"]

        # 5. CSRF mismatch rejected
        g2 = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        csrf2 = _extract_csrf_token(g2.text)
        r_csrf = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "csrf_token": "tampered-csrf",
                "demo_email": "veg.demo@twiggy.app",
            },
        )
        assert r_csrf.status_code == 400

        # Issue a valid code to test PKCE tampering, cross-client theft, and replay
        r_ok = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "csrf_token": csrf2,
                "demo_email": "veg.demo@twiggy.app",
            },
        )
        assert r_ok.status_code == 302
        code = parse_qs(urlsplit(r_ok.headers["location"]).query)["code"][0]

        # 6. Wrong PKCE code_verifier rejected
        r_wrong_pkce = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_verifier": secrets.token_urlsafe(48),
            },
        )
        assert r_wrong_pkce.status_code == 400
        assert r_wrong_pkce.json()["error"] == "invalid_grant"

        # 7. Cross-client code hijack rejected
        r_hijack = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": c2,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_verifier": verifier,
            },
        )
        assert r_hijack.status_code == 400
        assert r_hijack.json()["error"] == "invalid_grant"

        # 8. Legitimate exchange succeeds once, replay fails
        r_ex = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_verifier": verifier,
            },
        )
        assert r_ex.status_code == 200

        r_replay = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_verifier": verifier,
            },
        )
        assert r_replay.status_code == 400
        assert r_replay.json()["error"] == "invalid_grant"

        # 9. Expired authorization code rejected
        g3 = await ac.get(
            "/api/mcp/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        csrf3 = _extract_csrf_token(g3.text)
        r_exp_auth = await ac.post(
            "/api/mcp/oauth/authorize",
            data={
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "csrf_token": csrf3,
                "demo_email": "veg.demo@twiggy.app",
            },
        )
        exp_code = parse_qs(urlsplit(r_exp_auth.headers["location"]).query)["code"][0]
        factory = get_session_factory(seeded_db)
        async with factory() as db:
            row = await db.get(McpOAuthCode, hash_token(exp_code))
            assert row is not None
            row.expires_at = utcnow() - timedelta(minutes=1)
            await db.commit()

        r_exp_tok = await ac.post(
            "/api/mcp/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": exp_code,
                "client_id": c1,
                "redirect_uri": "http://127.0.0.1:9001/cb",
                "code_verifier": verifier,
            },
        )
        assert r_exp_tok.status_code == 400
        assert r_exp_tok.json()["error"] == "invalid_grant"
