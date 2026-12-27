"""Standalone cross-platform MCP verification script for Anthropic Claude & Cursor.

Usage:
    backend/.venv/Scripts/python.exe scripts/verify_mcp_clients.py --base-url http://127.0.0.1:8000
    backend/.venv/Scripts/python.exe scripts/verify_mcp_clients.py --base-url https://twiggy.divyesh.site
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import secrets
import sys
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

EXPECTED_TOOLS = [
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
]


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge


def _mcp_rpc(
    client: httpx.Client,
    base_url: str,
    token: str,
    method: str,
    params: dict[str, Any] | None = None,
    req_id: int = 1,
) -> dict[str, Any]:
    resp = client.post(
        f"{base_url}/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}},
    )
    if resp.status_code != 200:
        raise AssertionError(f"MCP {method} HTTP {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def _call_tool(
    client: httpx.Client,
    base_url: str,
    token: str,
    name: str,
    arguments: dict[str, Any],
) -> tuple[bool, dict[str, Any]]:
    body = _mcp_rpc(
        client, base_url, token, "tools/call", {"name": name, "arguments": arguments}, req_id=10
    )
    result = body.get("result", {})
    is_err = bool(result.get("isError", False))
    if is_err:
        text = (result.get("content") or [{}])[0].get("text", "")
        idx = text.find("{")
        parsed = json.loads(text[idx:]) if idx != -1 else {"raw": text}
        return True, parsed
    return False, result.get("structuredContent") or {}


def _run_oauth_flow(
    base_url: str,
    *,
    client_name: str,
    redirect_uris: list[str],
    chosen_redirect: str,
    demo_email: str,
) -> str:
    with httpx.Client(timeout=20.0, follow_redirects=False) as client:
        # 1. Probe /mcp unauthenticated -> 401 with resource_metadata
        r_401 = client.post(
            f"{base_url}/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert r_401.status_code == 401, f"Expected 401, got {r_401.status_code}"
        www = r_401.headers.get("www-authenticate", "")
        assert "resource_metadata=" in www, f"Missing resource_metadata in WWW-Authenticate: {www}"

        # 2. Fetch RFC 9728 + RFC 8414 metadata
        pr = client.get(f"{base_url}/.well-known/oauth-protected-resource/mcp")
        assert pr.status_code == 200, f"PR metadata failed: {pr.status_code}"
        pr_json = pr.json()
        assert pr_json["resource"].rstrip("/") == f"{base_url}/mcp"

        as_meta = client.get(f"{base_url}/.well-known/oauth-authorization-server")
        assert as_meta.status_code == 200, f"AS metadata failed: {as_meta.status_code}"
        meta = as_meta.json()
        assert meta["issuer"].rstrip("/") == base_url

        # 3. Dynamic Client Registration (RFC 7591)
        reg = client.post(
            meta["registration_endpoint"],
            json={
                "client_name": client_name,
                "redirect_uris": redirect_uris,
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201, f"DCR failed: {reg.status_code} {reg.text}"
        client_id = reg.json()["client_id"]

        # 4. GET /authorize + submit demo consent
        verifier, challenge = _pkce_pair()
        state = secrets.token_urlsafe(12)
        auth_get = client.get(
            meta["authorization_endpoint"],
            params={
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": chosen_redirect,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": state,
                "scope": "mcp:tools",
                "resource": f"{base_url}/mcp",
            },
        )
        assert auth_get.status_code == 200, f"Authorize GET failed: {auth_get.status_code}"
        m = re.search(r'name="csrf_token"\s+value="([^"]+)"', auth_get.text)
        assert m, "Missing csrf_token in consent page"

        auth_post = client.post(
            meta["authorization_endpoint"],
            data={
                "client_id": client_id,
                "redirect_uri": chosen_redirect,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": state,
                "scope": "mcp:tools",
                "resource": f"{base_url}/mcp",
                "csrf_token": m.group(1),
                "demo_email": demo_email,
            },
        )
        assert auth_post.status_code == 302, f"Authorize POST failed: {auth_post.status_code}"
        qs = parse_qs(urlsplit(auth_post.headers["location"]).query)
        assert qs.get("state") == [state], "State mismatch on callback"
        code = qs["code"][0]

        # 5. Token exchange
        tok = client.post(
            meta["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": chosen_redirect,
                "client_id": client_id,
                "code_verifier": verifier,
                "resource": f"{base_url}/mcp",
            },
        )
        assert tok.status_code == 200, f"Token exchange failed: {tok.status_code} {tok.text}"
        return tok.json()["access_token"]


def verify(base_url: str) -> None:
    base = base_url.rstrip("/")
    print(f"=== Verifying Twiggy MCP for Anthropic Claude & Cursor @ {base} ===")

    # 1. Anthropic Claude Custom Connector OAuth 2.1 flow
    claude_token = _run_oauth_flow(
        base,
        client_name="Anthropic Claude",
        redirect_uris=[
            "https://claude.ai/api/mcp/auth_callback",
            "https://claude.com/api/mcp/auth_callback",
        ],
        chosen_redirect="https://claude.ai/api/mcp/auth_callback",
        demo_email="veg.demo@twiggy.app",
    )
    print("[PASS] Anthropic Claude OAuth 2.1 (RFC 9728 + RFC 8414 + DCR + PKCE S256)")

    # 2. Cursor IDE multi-URI OAuth 2.1 flow
    cursor_token = _run_oauth_flow(
        base,
        client_name="Cursor",
        redirect_uris=[
            "http://localhost:8787/callback",
            "https://www.cursor.com/agents/mcp/oauth/callback",
            "cursor://anysphere.cursor-mcp/oauth/callback",
        ],
        chosen_redirect="http://localhost:8787/callback",
        demo_email="nonveg.demo@twiggy.app",
    )
    print("[PASS] Cursor IDE OAuth 2.1 (multi-URI DCR + localhost:8787 + PKCE S256)")

    # 3. Verify all 8 MCP tools + guardrails + city/cuisine aliases
    with httpx.Client(timeout=20.0) as client:
        for label, tok in (("Claude OAuth", claude_token), ("Cursor OAuth", cursor_token)):
            init = _mcp_rpc(
                client,
                base,
                tok,
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": label, "version": "1.0.0"},
                },
            )
            assert init["result"]["serverInfo"]["name"] == "twiggy-genie"
            listed = _mcp_rpc(client, base, tok, "tools/list")
            names = [t["name"] for t in listed["result"]["tools"]]
            assert names == EXPECTED_TOOLS, f"Tool mismatch: {names}"
        print("[PASS] initialize + tools/list (exact 8 tools) verified for Claude & Cursor")

        # Claude full 8-tool ordering lifecycle (veg + peanut-free)
        err, sr = _call_tool(
            client,
            base,
            claude_token,
            "search_restaurants",
            {
                "city": "Bangalore",
                "veg_only": True,
                "max_price": 300,
                "min_spice_level": 3,
                "max_eta_minutes": 30,
            },
        )
        assert not err and sr["city"] == "Bengaluru" and sr["total_results"] > 0
        rid = sr["restaurants"][0]["id"]

        err, menu = _call_tool(client, base, claude_token, "get_menu", {"restaurant_id": rid})
        assert not err and menu["total_dishes"] > 0
        safe_dish = next(d for d in menu["dishes"] if d["safe_for_user"])

        err, cart = _call_tool(
            client,
            base,
            claude_token,
            "add_to_cart",
            {"dish_id": safe_dish["id"], "quantity": 1, "replace_cart": True},
        )
        assert not err and cart["item_count"] == 1
        err, vc = _call_tool(client, base, claude_token, "view_cart", {})
        assert not err and vc["item_count"] == 1
        err, prev = _call_tool(client, base, claude_token, "preview_order", {})
        assert not err and prev["confirmation_id"]
        err, placed = _call_tool(
            client, base, claude_token, "place_order", {"confirmation_id": prev["confirmation_id"]}
        )
        assert not err and placed["status"] == "PLACED"
        err, tracked = _call_tool(
            client, base, claude_token, "track_order", {"order_id": placed["id"]}
        )
        assert not err and tracked["id"] == placed["id"]
        err, cancelled = _call_tool(
            client, base, claude_token, "cancel_order", {"order_id": placed["id"]}
        )
        assert not err and cancelled["status"] == "CANCELLED"
        print("[PASS] Full 8-tool ordering lifecycle over OAuth token (city alias 'Bangalore' -> 'Bengaluru')")

        # Cursor cuisine synonym + guardrail verification
        err, syn = _call_tool(
            client,
            base,
            cursor_token,
            "search_restaurants",
            {"city": "New Delhi", "cuisine": "Indo-Chinese", "limit": 5},
        )
        assert not err and syn["city"] == "Delhi" and syn["total_results"] > 0

        err_closed, closed_menu = _call_tool(
            client, base, cursor_token, "get_menu", {"restaurant_id": "R013"}
        )
        assert not err_closed and closed_menu["restaurant"]["is_open"] is False
        blocked, err_body = _call_tool(
            client,
            base,
            cursor_token,
            "add_to_cart",
            {"dish_id": closed_menu["dishes"][0]["id"], "quantity": 1},
        )
        assert blocked and err_body.get("code") == "RESTAURANT_CLOSED"
        print("[PASS] City/cuisine aliases ('New Delhi', 'Indo-Chinese') & code guardrails verified")

        # Static Bearer eval token still works untouched
        eval_tok = client.post(
            f"{base}/api/eval/token",
            json={"diet": "jain", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        ).json()["token"]
        err, jain_sr = _call_tool(client, base, eval_tok, "search_restaurants", {"limit": 3})
        assert not err and jain_sr["user_diet"] == "jain"
        print("[PASS] Static Bearer auth (POST /api/eval/token) remains 100% compatible")

    print("=== ALL ANTHROPIC CLAUDE & CURSOR MCP CHECKS PASSED ===")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Twiggy MCP for Anthropic Claude & Cursor.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    verify(args.base_url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
