"""OAuth 2.1 Authorization Server for Twiggy Remote MCP (/mcp).

Implements the full MCP Authorization specification so Anthropic Claude (Claude.ai Web,
Claude Desktop Settings -> Connectors, Claude Code CLI, mcp-remote) and Cursor IDE
can authenticate seamlessly via browser OAuth 2.1 + PKCE while preserving 100% static
Bearer token compatibility (`POST /api/eval/token` and `Authorization: Bearer <token>`).

Standards covered:
- RFC 9728: OAuth 2.0 Protected Resource Metadata (`/.well-known/oauth-protected-resource[/mcp]`)
- RFC 8414: OAuth 2.0 Authorization Server Metadata (`/.well-known/oauth-authorization-server`)
- RFC 7591: Dynamic Client Registration (`POST /api/mcp/oauth/register`)
- RFC 7636: PKCE S256 (mandatory for all authorization_code grants)
- RFC 8252: Native loopback dynamic-port matching (`localhost` / `127.0.0.1` / `[::1]`)
- RFC 8707: Resource Indicators validation (`resource=<origin>/mcp`)
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import html
import json
import secrets
from collections.abc import Mapping
from datetime import timedelta
from typing import Annotated
from urllib.parse import parse_qsl, unquote_plus, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Cookie, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import McpOAuthClient, McpOAuthCode, McpOAuthRefreshToken, User, utcnow
from app.db.session import get_db
from app.services.auth_service import (
    ensure_utc,
    hash_token,
    issue_session_token,
    verify_password,
)

MCP_OAUTH_SCOPE = "mcp:tools"
MCP_OAUTH_CODE_TTL_SECONDS = 300
MCP_OAUTH_CSRF_COOKIE = "twiggy_mcp_oauth_csrf"

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})

# Official Anthropic Claude & Cursor OAuth callback URLs (exact match)
_TRUSTED_HTTPS_REDIRECT_URIS: frozenset[str] = frozenset(
    {
        "https://claude.ai/api/mcp/auth_callback",
        "https://claude.com/api/mcp/auth_callback",
        "https://www.cursor.com/agents/mcp/oauth/callback",
        "https://cursor.com/agents/mcp/oauth/callback",
    }
)

# Trusted desktop editor deep-link schemes (Cursor, Claude Desktop, VS Code, Windsurf)
_TRUSTED_CUSTOM_SCHEMES: frozenset[str] = frozenset(
    {"cursor", "claude", "vscode", "vscode-insiders", "windsurf"}
)

# Explicit allowlist for 1-click demo login on the OAuth consent page
_DEMO_CONSENT_ACCOUNTS: tuple[dict[str, str], ...] = (
    {
        "email": "veg.demo@twiggy.app",
        "name": "Aarav (Demo)",
        "badge": "Veg · Bengaluru · Peanut-free · ₹500",
    },
    {
        "email": "nonveg.demo@twiggy.app",
        "name": "Meera (Demo)",
        "badge": "Non-veg · Mumbai · ₹800",
    },
)
_DEMO_EMAIL_SET: frozenset[str] = frozenset(a["email"] for a in _DEMO_CONSENT_ACCOUNTS)

_SUPPORTED_AUTH_METHODS: frozenset[str] = frozenset(
    {"none", "client_secret_post", "client_secret_basic"}
)

router = APIRouter(tags=["mcp-oauth"])


def _normalize_host(raw: str | None) -> str:
    if not raw:
        return ""
    first = raw.split(",", 1)[0].strip()
    if any(ch in first for ch in ("/", "\\", " ", "\r", "\n", "@")):
        return ""
    return first


def _host_without_port(host: str) -> str:
    cleaned = host.strip().lower()
    if cleaned.startswith("["):
        end = cleaned.find("]")
        return cleaned[1:end] if end != -1 else cleaned
    return cleaned.split(":", 1)[0]


def _is_trusted_forwarded_host(candidate: str) -> bool:
    """Validate X-Forwarded-Host against configured origins, loopback, and Cloud Run hosts."""
    if not candidate:
        return False
    lower = candidate.lower()
    hostname = _host_without_port(lower)
    if hostname in _LOOPBACK_HOSTS or hostname == "testserver":
        return True
    if hostname.endswith(".a.run.app"):
        return True
    settings = get_settings()
    for origin in settings.allowed_oauth_origin_list:
        parsed = urlsplit(origin)
        if parsed.netloc.lower() == lower or (parsed.hostname or "").lower() == hostname:
            return True
    return False


def resolve_mcp_public_origin_from_headers(
    headers: Mapping[str, str],
    *,
    default_scheme: str = "http",
) -> str:
    """Resolve the public origin (`scheme://host`) for RFC 8414 / RFC 9728 metadata.

    Handles Vercel external rewrites to Cloud Run (`X-Forwarded-Host: twiggy.divyesh.site`,
    `X-Forwarded-Proto: https`) while rejecting spoofed untrusted forwarded host headers.
    """
    fwd_host = _normalize_host(headers.get("x-forwarded-host"))
    direct_host = _normalize_host(headers.get("host"))
    fwd_proto = (headers.get("x-forwarded-proto") or "").split(",", 1)[0].strip().lower()

    if fwd_host and _is_trusted_forwarded_host(fwd_host):
        chosen_host = fwd_host
        trust_fwd_proto = True
    elif direct_host:
        chosen_host = direct_host
        # Only trust X-Forwarded-Proto if X-Forwarded-Host was not a rejected spoofed value
        trust_fwd_proto = not fwd_host
    else:
        pub = get_settings().public_app_url.strip().rstrip("/")
        return pub or "http://localhost:8000"

    hostname = _host_without_port(chosen_host)
    if hostname in _LOOPBACK_HOSTS or hostname == "testserver":
        scheme = (
            fwd_proto
            if trust_fwd_proto and fwd_proto in {"http", "https"}
            else (default_scheme if default_scheme in {"http", "https"} else "http")
        )
    else:
        scheme = fwd_proto if trust_fwd_proto and fwd_proto in {"http", "https"} else "https"

    return f"{scheme}://{chosen_host}"


def resolve_mcp_public_origin(request: Request) -> str:
    return resolve_mcp_public_origin_from_headers(
        request.headers, default_scheme=request.url.scheme
    )


def _is_loopback_http_uri(uri: str) -> bool:
    parsed = urlsplit(uri)
    return (
        parsed.scheme in {"http", "https"}
        and (parsed.hostname or "").lower() in _LOOPBACK_HOSTS
        and not parsed.fragment
    )


def is_allowed_mcp_redirect_uri(uri: str) -> bool:
    """Validate redirect_uri against trusted Claude, Cursor, loopback, and editor schemes."""
    cleaned = (uri or "").strip()
    if not cleaned or len(cleaned) > 1024:
        return False
    parsed = urlsplit(cleaned)
    if parsed.fragment:
        return False
    scheme = parsed.scheme.lower()
    if scheme in _TRUSTED_CUSTOM_SCHEMES:
        return bool(parsed.netloc or parsed.path)
    if _is_loopback_http_uri(cleaned):
        return True
    if cleaned in _TRUSTED_HTTPS_REDIRECT_URIS:
        return True
    if scheme == "https":
        origin = f"https://{parsed.netloc}".lower()
        for allowed in get_settings().allowed_oauth_origin_list:
            if allowed.lower().rstrip("/") == origin:
                return True
    return False


def redirect_uri_matches_registered(requested: str, registered_uris: list[str]) -> bool:
    """Exact match plus RFC 8252 §7.3 dynamic loopback port tolerance."""
    if requested in registered_uris:
        return True
    if not _is_loopback_http_uri(requested):
        return False
    req = urlsplit(requested)
    for candidate in registered_uris:
        if not _is_loopback_http_uri(candidate):
            continue
        reg = urlsplit(candidate)
        if (
            req.scheme.lower() == reg.scheme.lower()
            and (req.hostname or "").lower() == (reg.hostname or "").lower()
            and (req.path or "/") == (reg.path or "/")
            and req.query == reg.query
        ):
            return True
    return False


def is_valid_resource_indicator(resource: str | None, public_origin: str) -> bool:
    """Validate optional RFC 8707 `resource` indicator targets this MCP server."""
    if not resource or not resource.strip():
        return True
    target = resource.strip().rstrip("/")
    origin = public_origin.rstrip("/")
    if target in {origin, f"{origin}/mcp"}:
        return True
    parsed_target = urlsplit(target)
    parsed_origin = urlsplit(origin)
    return (
        parsed_target.scheme.lower() == parsed_origin.scheme.lower()
        and parsed_target.netloc.lower() == parsed_origin.netloc.lower()
        and parsed_target.path.rstrip("/") in {"", "/mcp"}
    )


def verify_pkce_s256(code_verifier: str, expected_challenge: str) -> bool:
    """Verify RFC 7636 PKCE S256 challenge using constant-time digest comparison."""
    verifier = (code_verifier or "").strip()
    if len(verifier) < 43 or len(verifier) > 128:
        return False
    try:
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
    except UnicodeEncodeError:
        return False
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(computed, expected_challenge.strip())


def _is_cimd_client_id(client_id: str) -> bool:
    """Check if client_id is an HTTPS URL Client ID Metadata Document (MCP 2025-11-25)."""
    parsed = urlsplit(client_id.strip())
    return parsed.scheme == "https" and bool(parsed.netloc) and bool(parsed.path)


def _oauth_error_json(
    error: str,
    description: str,
    *,
    status_code: int = 400,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": error, "error_description": description},
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


def _append_query_params(base_uri: str, extra: dict[str, str]) -> str:
    parts = urlsplit(base_uri)
    existing = parse_qsl(parts.query, keep_blank_values=True)
    for k, v in extra.items():
        if v is not None:
            existing.append((k, v))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(existing), ""))


def _extract_basic_credentials(auth_header: str | None) -> tuple[str | None, str | None]:
    if not auth_header or not auth_header.lower().startswith("basic "):
        return None, None
    encoded = auth_header.split(" ", 1)[1].strip()
    try:
        decoded = base64.b64decode(encoded).decode("utf-8")
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None, None
    if ":" not in decoded:
        return None, None
    cid, csec = decoded.split(":", 1)
    return unquote_plus(cid), unquote_plus(csec)


async def _parse_token_request_params(request: Request) -> dict[str, str]:
    """Accept both standard application/x-www-form-urlencoded and JSON bodies."""
    content_type = (request.headers.get("content-type") or "").lower()
    raw_body = await request.body()
    if "application/json" in content_type:
        try:
            parsed = json.loads(raw_body.decode("utf-8") or "{}")
            if isinstance(parsed, dict):
                return {str(k): str(v) for k, v in parsed.items() if v is not None}
        except (ValueError, UnicodeDecodeError):
            return {}
    try:
        pairs = parse_qsl(raw_body.decode("utf-8"), keep_blank_values=True)
        return dict(pairs)
    except (ValueError, UnicodeDecodeError):
        return {}


async def _resolve_client_for_authorize(
    db: AsyncSession, client_id: str, redirect_uri: str
) -> tuple[str, str] | None:
    """Return `(resolved_client_id, client_name)` if client & redirect_uri are authorized."""
    cid = client_id.strip()
    if not cid or not is_allowed_mcp_redirect_uri(redirect_uri):
        return None

    client = await db.get(McpOAuthClient, cid)
    if client is not None:
        if not redirect_uri_matches_registered(redirect_uri, list(client.redirect_uris or [])):
            return None
        return client.client_id, client.client_name

    # Support MCP 2025-11-25 URL-based Client ID Metadata Documents (e.g. Claude Connectors)
    if _is_cimd_client_id(cid):
        host = urlsplit(cid).netloc
        label = "Anthropic Claude" if "claude" in host.lower() else (
            "Cursor" if "cursor" in host.lower() else host
        )
        return cid, label

    return None


def _render_consent_html(
    *,
    client_name: str,
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    code_challenge_method: str,
    state: str,
    scope: str,
    resource: str,
    csrf_token: str,
    error_message: str | None = None,
    email_value: str = "",
) -> str:
    esc = html.escape
    hidden_fields = "\n".join(
        f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">'
        for k, v in (
            ("client_id", client_id),
            ("redirect_uri", redirect_uri),
            ("code_challenge", code_challenge),
            ("code_challenge_method", code_challenge_method),
            ("state", state),
            ("scope", scope),
            ("resource", resource),
            ("csrf_token", csrf_token),
        )
    )
    error_block = (
        f'<div class="err" role="alert">{esc(error_message)}</div>' if error_message else ""
    )
    demo_buttons = "\n".join(
        f"""
        <button type="submit" name="demo_email" value="{esc(acc["email"])}" class="demo-btn">
          <span class="demo-name">{esc(acc["name"])}</span>
          <span class="demo-badge">{esc(acc["badge"])}</span>
        </button>
        """
        for acc in _DEMO_CONSENT_ACCOUNTS
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Authorize {esc(client_name)} · Twiggy Genie MCP</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 20px;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: radial-gradient(circle at 18% 12%, rgba(249,115,22,.18), transparent 46%),
                  radial-gradient(circle at 86% 88%, rgba(225,29,72,.16), transparent 50%),
                  #0f0d0c;
      color: #f5f5f4;
    }}
    .card {{
      width: 100%; max-width: 440px; border-radius: 24px;
      background: #1a1715; border: 1px solid rgba(255,255,255,.09);
      box-shadow: 0 24px 64px -20px rgba(0,0,0,.75);
      overflow: hidden;
    }}
    .hero {{
      padding: 24px 24px 18px; display: flex; align-items: center; gap: 14px;
      border-bottom: 1px solid rgba(255,255,255,.07);
      background: linear-gradient(135deg, rgba(251,146,60,.12), rgba(225,29,72,.08));
    }}
    .badge-svg {{ width: 46px; height: 46px; flex-shrink: 0; border-radius: 14px; }}
    h1 {{ margin: 0; font-size: 18px; font-weight: 800; letter-spacing: -0.02em; }}
    .sub {{ margin: 3px 0 0; font-size: 12.5px; color: #a8a29e; }}
    .body {{ padding: 20px 24px 24px; }}
    .client-pill {{
      display: inline-flex; align-items: center; gap: 6px; padding: 5px 11px;
      border-radius: 999px; font-size: 12px; font-weight: 700;
      background: rgba(249,115,22,.14); color: #fdba74; border: 1px solid rgba(249,115,22,.28);
    }}
    .scopes {{
      margin: 14px 0 18px; padding: 12px 14px; border-radius: 14px;
      background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.07);
      font-size: 12.5px; line-height: 1.5; color: #d6d3d1;
    }}
    .scopes ul {{ margin: 6px 0 0; padding-left: 18px; }}
    .scopes li {{ margin: 3px 0; }}
    .sec-label {{
      margin: 0 0 8px; font-size: 11px; font-weight: 700;
      text-transform: uppercase; letter-spacing: .09em; color: #a8a29e;
    }}
    .demo-grid {{ display: grid; gap: 8px; margin-bottom: 16px; }}
    .demo-btn {{
      width: 100%; text-align: left; cursor: pointer; padding: 11px 14px;
      border-radius: 14px; border: 1px solid rgba(255,255,255,.11);
      background: rgba(255,255,255,.04); color: #fafaf9;
      display: flex; flex-direction: column; gap: 2px; transition: .15s ease;
    }}
    .demo-btn:hover {{
      border-color: rgba(249,115,22,.6); background: rgba(249,115,22,.12);
    }}
    .demo-name {{ font-size: 13.5px; font-weight: 700; }}
    .demo-badge {{ font-size: 11.5px; color: #a8a29e; }}
    .divider {{
      display: flex; align-items: center; gap: 10px; margin: 16px 0;
      font-size: 11px; font-weight: 700; text-transform: uppercase; color: #78716c;
    }}
    .divider::before, .divider::after {{
      content: ""; flex: 1; height: 1px; background: rgba(255,255,255,.08);
    }}
    label {{ display: block; font-size: 12px; font-weight: 600; color: #d6d3d1; margin: 10px 0 5px; }}
    input[type=email], input[type=password] {{
      width: 100%; padding: 10px 12px; border-radius: 12px;
      border: 1px solid rgba(255,255,255,.12); background: #12100e;
      color: #fafaf9; font-size: 13.5px; outline: none;
    }}
    input:focus {{ border-color: #f97316; }}
    .actions {{ display: flex; gap: 10px; margin-top: 16px; }}
    .primary {{
      flex: 1; padding: 11px 16px; border: 0; border-radius: 12px; cursor: pointer;
      font-size: 13.5px; font-weight: 700; color: #fff;
      background: linear-gradient(135deg, #fb923c 0%, #f97316 45%, #e11d48 100%);
    }}
    .primary:hover {{ filter: brightness(1.06); }}
    .deny {{
      padding: 11px 14px; border-radius: 12px; cursor: pointer; font-size: 13px; font-weight: 600;
      border: 1px solid rgba(255,255,255,.12); background: transparent; color: #a8a29e;
    }}
    .deny:hover {{ color: #fafaf9; border-color: rgba(255,255,255,.25); }}
    .err {{
      margin-bottom: 14px; padding: 10px 12px; border-radius: 12px; font-size: 12.5px; font-weight: 600;
      background: rgba(239,68,68,.14); border: 1px solid rgba(239,68,68,.35); color: #fca5a5;
    }}
  </style>
</head>
<body>
  <main class="card">
    <div class="hero">
      <svg class="badge-svg" viewBox="0 0 64 64" aria-hidden="true">
        <defs>
          <linearGradient id="gbg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#ffb357"/><stop offset="44%" stop-color="#f97316"/><stop offset="100%" stop-color="#e11d48"/>
          </linearGradient>
          <linearGradient id="gfg" x1="0.2" y1="0" x2="0.8" y2="1">
            <stop offset="0%" stop-color="#ffffff"/><stop offset="100%" stop-color="#ffedd5"/>
          </linearGradient>
          <linearGradient id="ggd" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#fef9c3"/><stop offset="55%" stop-color="#fde047"/><stop offset="100%" stop-color="#fbbf24"/>
          </linearGradient>
        </defs>
        <rect width="64" height="64" rx="18" fill="url(#gbg)"/>
        <path d="M51.5 10.5C52.1 14 53.4 15.3 56.9 15.9C53.4 16.5 52.1 17.8 51.5 21.3C50.9 17.8 49.6 16.5 46.1 15.9C49.6 15.3 50.9 14 51.5 10.5Z" fill="url(#ggd)"/>
        <path d="M48.2 42.6C51.8 40.4 51.8 36.2 47.4 35.1C43.4 34.1 40.4 35.4 39.8 32.8C39.3 30.8 37.8 29.4 35.4 28.9L23.8 28.9C20.6 29.5 18.8 32 19.6 34.8C20.6 38 25 39.4 31.2 38.9C36 38.5 40.8 38.2 44.2 39.7C46.2 40.6 46.6 42 47.2 43.1Z" fill="url(#gfg)" fill-opacity=".92"/>
        <path d="M21 21.4C21 16.8 24.8 14.4 29.6 14.4C34.4 14.4 38.2 16.8 38.2 21.4C38.2 26.2 34.7 30.2 29.6 30.4C24.5 30.2 21 26.2 21 21.4Z" fill="url(#gfg)"/>
        <path d="M27.6 29.6C28 32 29.4 33.4 31.4 33.1C32.5 32.9 33 32 32.4 31.4C31.7 30.8 30.8 31.6 30.2 31.1C30.6 30.5 31.1 29.9 31.5 29.5Z" fill="#c2410c"/>
        <path d="M24.4 22Q26.2 20.1 28 22M31.2 22Q33 20.1 34.8 22M26.1 25.4Q29.6 28.1 33.1 25.4" fill="none" stroke="#c2410c" stroke-width="1.85" stroke-linecap="round"/>
        <path d="M29.6 6.2C32.4 6.4 34 8.5 32.8 11.2L29.6 11.6C28.1 9.4 28 7.2 29.6 6.2Z" fill="url(#ggd)"/>
        <path d="M18.6 18.8C17.6 13.8 22.2 9.4 29.6 9.4C37 9.4 41.6 13.8 40.6 18.8C39.8 19.8 38.2 20 36.6 19.3C34.4 18.4 32.1 18 29.6 18C27.1 18 24.8 18.4 22.6 19.3C21 20 19.4 19.8 18.6 18.8Z" fill="url(#gfg)"/>
        <ellipse cx="29.6" cy="14.9" rx="2.9" ry="3.3" fill="url(#ggd)"/>
        <path d="M29.6 12.6L31.3 14.9L29.6 17.2L27.9 14.9Z" fill="#e11d48"/>
        <path d="M18.2 48.2C12.2 48.2 11.4 42.2 16.6 42.2C18.8 42.2 20.2 43.8 20.8 45.2" fill="none" stroke="url(#ggd)" stroke-width="2.5" stroke-linecap="round"/>
        <path d="M23.6 45.6Q29.2 41.8 34.8 45.6Z" fill="url(#ggd)"/>
        <circle cx="29.2" cy="41.8" r="1.45" fill="#fef9c3"/>
        <path d="M20.2 45.6C23.8 44.8 33.8 44.8 37.2 45.6C41.6 45.8 45.6 44.2 49.4 41.6C50.4 41 51.4 42.2 50.4 43.4C46.8 47.6 42.6 51.6 36.2 52.6L23.2 52.6C18.8 51.8 17.6 47.2 20.2 45.6Z" fill="url(#ggd)"/>
        <path d="M25 52.4L33.8 52.4L36 55.2L22.8 55.2Z" fill="url(#ggd)"/>
      </svg>
      <div>
        <h1>Connect to Twiggy Genie</h1>
        <p class="sub">Remote MCP Server · OAuth 2.1 + PKCE</p>
      </div>
    </div>
    <div class="body">
      <span class="client-pill">Requesting app: {esc(client_name)}</span>
      <div class="scopes">
        <strong>{esc(client_name)}</strong> will be able to use Twiggy's 8 MCP tools on your behalf:
        <ul>
          <li>Search open restaurants &amp; menus in your city</li>
          <li>Manage your cart, preview orders, track &amp; cancel orders</li>
          <li>All diet, allergen, confirmation-id &amp; &gt;₹2,000 guardrails stay enforced in code</li>
        </ul>
      </div>
      {error_block}
      <form method="post" action="/api/mcp/oauth/authorize">
        {hidden_fields}
        <p class="sec-label">One-click demo account</p>
        <div class="demo-grid">
          {demo_buttons}
        </div>
      </form>
      <div class="divider">or sign in with your Twiggy account</div>
      <form method="post" action="/api/mcp/oauth/authorize">
        {hidden_fields}
        <label for="email">Email</label>
        <input id="email" name="email" type="email" value="{esc(email_value)}" placeholder="you@example.com" required autocomplete="email">
        <label for="password">Password</label>
        <input id="password" name="password" type="password" placeholder="••••••••" required autocomplete="current-password">
        <div class="actions">
          <button type="submit" name="decision" value="approve" class="primary">Sign in &amp; Authorize</button>
          <button type="submit" name="decision" value="deny" formnovalidate class="deny">Deny</button>
        </div>
      </form>
    </div>
  </main>
</body>
</html>"""


# ---------------------------------------------------------------------------
# 1. Discovery Metadata Endpoints (RFC 9728 + RFC 8414 + OIDC fallback)
# ---------------------------------------------------------------------------


def _protected_resource_metadata(origin: str) -> JSONResponse:
    return JSONResponse(
        content={
            "resource": f"{origin}/mcp",
            "authorization_servers": [origin],
            "bearer_methods_supported": ["header"],
            "scopes_supported": [MCP_OAUTH_SCOPE],
            "resource_name": "Twiggy Genie MCP Server",
        },
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@router.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
@router.get("/.well-known/oauth-protected-resource/mcp/", include_in_schema=False)
async def well_known_protected_resource(request: Request) -> JSONResponse:
    """RFC 9728 Protected Resource Metadata pointing Claude & Cursor to our OAuth server."""
    return _protected_resource_metadata(resolve_mcp_public_origin(request))


def _authorization_server_metadata(origin: str) -> JSONResponse:
    return JSONResponse(
        content={
            "issuer": origin,
            "authorization_endpoint": f"{origin}/api/mcp/oauth/authorize",
            "token_endpoint": f"{origin}/api/mcp/oauth/token",
            "registration_endpoint": f"{origin}/api/mcp/oauth/register",
            "response_types_supported": ["code"],
            "response_modes_supported": ["query"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "token_endpoint_auth_methods_supported": [
                "none",
                "client_secret_post",
                "client_secret_basic",
            ],
            "code_challenge_methods_supported": ["S256"],
            "scopes_supported": [MCP_OAUTH_SCOPE],
            "client_id_metadata_document_supported": True,
        },
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
@router.get("/.well-known/oauth-authorization-server/mcp", include_in_schema=False)
@router.get("/.well-known/openid-configuration", include_in_schema=False)
async def well_known_authorization_server(request: Request) -> JSONResponse:
    """RFC 8414 Authorization Server Metadata (+ OIDC discovery fallback)."""
    return _authorization_server_metadata(resolve_mcp_public_origin(request))


# ---------------------------------------------------------------------------
# 2. Dynamic Client Registration (RFC 7591)
# ---------------------------------------------------------------------------


@router.post("/api/mcp/oauth/register", status_code=201)
async def register_mcp_oauth_client(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JSONResponse:
    """Dynamically register an MCP client (Claude Connectors, Cursor, Claude Code, mcp-remote)."""
    try:
        body = await request.json()
    except (ValueError, UnicodeDecodeError):
        return _oauth_error_json("invalid_client_metadata", "Request body must be valid JSON.")

    if not isinstance(body, dict):
        return _oauth_error_json("invalid_client_metadata", "Request body must be a JSON object.")

    raw_uris = body.get("redirect_uris")
    if not isinstance(raw_uris, list) or not raw_uris:
        return _oauth_error_json(
            "invalid_redirect_uri",
            "redirect_uris must be a non-empty list of valid redirect URIs.",
        )

    cleaned_uris: list[str] = []
    for uri in raw_uris:
        if not isinstance(uri, str) or not is_allowed_mcp_redirect_uri(uri):
            return _oauth_error_json(
                "invalid_redirect_uri",
                f"Redirect URI '{uri}' is not allowed for Twiggy MCP OAuth.",
            )
        trimmed = uri.strip()
        if trimmed not in cleaned_uris:
            cleaned_uris.append(trimmed)

    client_name = str(body.get("client_name") or "MCP Client").strip()[:200] or "MCP Client"
    auth_method = str(body.get("token_endpoint_auth_method") or "none").strip()
    if auth_method not in _SUPPORTED_AUTH_METHODS:
        auth_method = "none"

    grant_types = body.get("grant_types")
    if not isinstance(grant_types, list) or not grant_types:
        grant_types = ["authorization_code", "refresh_token"]
    else:
        grant_types = [
            str(g) for g in grant_types if str(g) in {"authorization_code", "refresh_token"}
        ] or ["authorization_code"]

    response_types = body.get("response_types")
    if not isinstance(response_types, list) or not response_types:
        response_types = ["code"]
    else:
        response_types = [str(r) for r in response_types if str(r) == "code"] or ["code"]

    scope = str(body.get("scope") or MCP_OAUTH_SCOPE).strip()[:255] or MCP_OAUTH_SCOPE

    client_id = f"twiggy-mcp-{secrets.token_urlsafe(18)}"
    raw_secret: str | None = None
    secret_hash: str | None = None
    if auth_method in {"client_secret_post", "client_secret_basic"}:
        raw_secret = secrets.token_urlsafe(32)
        secret_hash = hash_token(raw_secret)

    client = McpOAuthClient(
        client_id=client_id,
        client_secret_hash=secret_hash,
        client_name=client_name,
        redirect_uris=cleaned_uris,
        grant_types=grant_types,
        response_types=response_types,
        token_endpoint_auth_method=auth_method,
        scope=scope,
    )
    db.add(client)
    await db.commit()

    payload: dict[str, object] = {
        "client_id": client_id,
        "client_id_issued_at": int(utcnow().timestamp()),
        "client_name": client_name,
        "redirect_uris": cleaned_uris,
        "grant_types": grant_types,
        "response_types": response_types,
        "token_endpoint_auth_method": auth_method,
        "scope": scope,
    }
    if raw_secret is not None:
        payload["client_secret"] = raw_secret
        payload["client_secret_expires_at"] = 0

    return JSONResponse(
        status_code=201,
        content=payload,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


# ---------------------------------------------------------------------------
# 3. Authorization & User Consent Endpoint (PKCE S256 Mandatory)
# ---------------------------------------------------------------------------


@router.get("/api/mcp/oauth/authorize", response_class=HTMLResponse)
async def authorize_mcp_oauth_get(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    params = request.query_params
    response_type = (params.get("response_type") or "").strip()
    client_id = (params.get("client_id") or "").strip()
    redirect_uri = (params.get("redirect_uri") or "").strip()
    code_challenge = (params.get("code_challenge") or "").strip()
    code_challenge_method = (params.get("code_challenge_method") or "").strip()
    state = params.get("state") or ""
    scope = (params.get("scope") or MCP_OAUTH_SCOPE).strip() or MCP_OAUTH_SCOPE
    resource = (params.get("resource") or "").strip()

    resolved = await _resolve_client_for_authorize(db, client_id, redirect_uri)
    if resolved is None:
        return _oauth_error_json(
            "invalid_request",
            "Unknown client_id or unregistered/disallowed redirect_uri.",
            status_code=400,
        )
    resolved_client_id, client_name = resolved

    def _redirect_error(err: str, desc: str) -> RedirectResponse:
        target = _append_query_params(
            redirect_uri,
            {"error": err, "error_description": desc, **({"state": state} if state else {})},
        )
        return RedirectResponse(url=target, status_code=302)

    if response_type != "code":
        return _redirect_error("unsupported_response_type", "Only response_type=code is supported.")

    if not code_challenge or code_challenge_method != "S256":
        return _redirect_error(
            "invalid_request",
            "OAuth 2.1 requires PKCE with code_challenge_method=S256.",
        )

    public_origin = resolve_mcp_public_origin(request)
    if not is_valid_resource_indicator(resource, public_origin):
        return _redirect_error(
            "invalid_target",
            f"Requested resource must target {public_origin}/mcp.",
        )

    csrf_token = secrets.token_urlsafe(24)
    page_html = _render_consent_html(
        client_name=client_name,
        client_id=resolved_client_id,
        redirect_uri=redirect_uri,
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method,
        state=state,
        scope=scope,
        resource=resource or f"{public_origin}/mcp",
        csrf_token=csrf_token,
    )
    resp = HTMLResponse(
        content=page_html,
        status_code=200,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )
    is_https = public_origin.startswith("https://")
    resp.set_cookie(
        key=MCP_OAUTH_CSRF_COOKIE,
        value=csrf_token,
        max_age=600,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/api/mcp/oauth/authorize",
    )
    return resp


@router.post("/api/mcp/oauth/authorize", response_class=HTMLResponse)
async def authorize_mcp_oauth_post(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    csrf_cookie: Annotated[str | None, Cookie(alias=MCP_OAUTH_CSRF_COOKIE)] = None,
) -> Response:
    form = await _parse_token_request_params(request)
    client_id = (form.get("client_id") or "").strip()
    redirect_uri = (form.get("redirect_uri") or "").strip()
    code_challenge = (form.get("code_challenge") or "").strip()
    code_challenge_method = (form.get("code_challenge_method") or "S256").strip()
    state = form.get("state") or ""
    scope = (form.get("scope") or MCP_OAUTH_SCOPE).strip() or MCP_OAUTH_SCOPE
    resource = (form.get("resource") or "").strip()
    csrf_form = (form.get("csrf_token") or "").strip()
    decision = (form.get("decision") or "approve").strip().lower()
    demo_email = (form.get("demo_email") or "").strip().lower()
    email = (form.get("email") or "").strip().lower()
    password = form.get("password") or ""

    resolved = await _resolve_client_for_authorize(db, client_id, redirect_uri)
    if resolved is None:
        return _oauth_error_json(
            "invalid_request",
            "Unknown client_id or unregistered/disallowed redirect_uri.",
            status_code=400,
        )
    resolved_client_id, client_name = resolved

    if not csrf_cookie or not csrf_form or not hmac.compare_digest(csrf_cookie, csrf_form):
        return _oauth_error_json(
            "invalid_request",
            "Authorization form session expired or invalid CSRF token. Please retry.",
            status_code=400,
        )

    if decision == "deny":
        denied_url = _append_query_params(
            redirect_uri,
            {
                "error": "access_denied",
                "error_description": "User denied authorization.",
                **({"state": state} if state else {}),
            },
        )
        resp = RedirectResponse(url=denied_url, status_code=302)
        resp.delete_cookie(key=MCP_OAUTH_CSRF_COOKIE, path="/api/mcp/oauth/authorize")
        return resp

    if not code_challenge or code_challenge_method != "S256":
        return _oauth_error_json(
            "invalid_request", "PKCE S256 code_challenge is required.", status_code=400
        )

    public_origin = resolve_mcp_public_origin(request)
    if not is_valid_resource_indicator(resource, public_origin):
        return _oauth_error_json("invalid_target", "Invalid resource indicator.", status_code=400)

    user: User | None = None
    auth_error: str | None = None

    if demo_email:
        if demo_email not in _DEMO_EMAIL_SET:
            auth_error = "Selected demo account is not available."
        else:
            user = await db.scalar(select(User).where(User.email == demo_email))
            if user is None:
                auth_error = "Demo account is not seeded on this server."
    else:
        if not email or not password:
            auth_error = "Please enter your email and password."
        else:
            candidate = await db.scalar(select(User).where(User.email == email))
            if candidate is None or not verify_password(password, candidate.password_hash):
                auth_error = "Invalid email or password. Please try again."
            else:
                user = candidate

    if user is None:
        retry_html = _render_consent_html(
            client_name=client_name,
            client_id=resolved_client_id,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge,
            code_challenge_method=code_challenge_method,
            state=state,
            scope=scope,
            resource=resource or f"{public_origin}/mcp",
            csrf_token=csrf_cookie,
            error_message=auth_error or "Authentication failed.",
            email_value=email,
        )
        return HTMLResponse(
            content=retry_html,
            status_code=400,
            headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
        )

    raw_code = secrets.token_urlsafe(32)
    db.add(
        McpOAuthCode(
            code_hash=hash_token(raw_code),
            client_id=resolved_client_id,
            user_id=user.id,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge,
            code_challenge_method="S256",
            scope=scope,
            resource=resource or f"{public_origin}/mcp",
            expires_at=utcnow() + timedelta(seconds=MCP_OAUTH_CODE_TTL_SECONDS),
        )
    )
    await db.commit()

    callback_url = _append_query_params(
        redirect_uri,
        {"code": raw_code, **({"state": state} if state else {})},
    )
    redirect = RedirectResponse(url=callback_url, status_code=302)
    redirect.delete_cookie(key=MCP_OAUTH_CSRF_COOKIE, path="/api/mcp/oauth/authorize")
    return redirect


# ---------------------------------------------------------------------------
# 4. Token Endpoint (authorization_code + refresh_token)
# ---------------------------------------------------------------------------


async def _authenticate_oauth_client(
    db: AsyncSession,
    *,
    client_id: str,
    client_secret: str | None,
) -> tuple[bool, str | None]:
    """Validate client credentials if registered as confidential; allow public PKCE/CIMD."""
    client = await db.get(McpOAuthClient, client_id)
    if client is None:
        if _is_cimd_client_id(client_id):
            return True, None
        return False, "Unknown OAuth client_id."

    if client.token_endpoint_auth_method == "none" or not client.client_secret_hash:
        return True, None

    if not client_secret or not hmac.compare_digest(
        hash_token(client_secret), client.client_secret_hash
    ):
        return False, "Invalid client_secret."
    return True, None


async def _mint_oauth_token_pair(
    db: AsyncSession,
    *,
    user: User,
    client_id: str,
    scope: str,
    resource: str | None,
) -> dict[str, object]:
    """Mint a Twiggy SessionToken (usable directly on /mcp) + rotating refresh_token."""
    settings = get_settings()
    access_token = await issue_session_token(db, user)
    raw_refresh = secrets.token_urlsafe(36)
    db.add(
        McpOAuthRefreshToken(
            token_hash=hash_token(raw_refresh),
            client_id=client_id,
            user_id=user.id,
            scope=scope,
            resource=resource,
            expires_at=utcnow() + timedelta(days=settings.session_ttl_days),
        )
    )
    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": settings.session_ttl_days * 86400,
        "refresh_token": raw_refresh,
        "scope": scope,
    }


@router.post("/api/mcp/oauth/token")
async def exchange_mcp_oauth_token(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JSONResponse:
    """Exchange PKCE authorization_code or refresh_token for a Twiggy MCP Bearer token."""
    params = await _parse_token_request_params(request)
    grant_type = (params.get("grant_type") or "").strip()

    basic_cid, basic_secret = _extract_basic_credentials(request.headers.get("authorization"))
    client_id = (params.get("client_id") or basic_cid or "").strip()
    client_secret = params.get("client_secret") or basic_secret

    if not grant_type:
        return _oauth_error_json("invalid_request", "Missing grant_type.")

    if grant_type == "authorization_code":
        raw_code = (params.get("code") or "").strip()
        code_verifier = (params.get("code_verifier") or "").strip()
        redirect_uri = (params.get("redirect_uri") or "").strip()
        resource = (params.get("resource") or "").strip()

        if not raw_code or not code_verifier or not redirect_uri:
            return _oauth_error_json(
                "invalid_request",
                "code, code_verifier, and redirect_uri are required.",
            )

        code_row = await db.get(McpOAuthCode, hash_token(raw_code))
        if code_row is None:
            return _oauth_error_json("invalid_grant", "Authorization code is invalid.")

        now = utcnow()
        if code_row.consumed_at is not None:
            return _oauth_error_json("invalid_grant", "Authorization code has already been used.")
        if ensure_utc(code_row.expires_at) <= now:
            code_row.consumed_at = now
            await db.commit()
            return _oauth_error_json("invalid_grant", "Authorization code has expired.")

        effective_client_id = client_id or code_row.client_id
        if effective_client_id != code_row.client_id:
            return _oauth_error_json(
                "invalid_grant", "Authorization code was issued to a different client."
            )

        ok_client, client_err = await _authenticate_oauth_client(
            db, client_id=effective_client_id, client_secret=client_secret
        )
        if not ok_client:
            return _oauth_error_json(
                "invalid_client", client_err or "Client authentication failed.", status_code=401
            )

        if redirect_uri != code_row.redirect_uri:
            return _oauth_error_json(
                "invalid_grant", "redirect_uri does not match the authorization request."
            )

        if resource and code_row.resource and resource.rstrip("/") != code_row.resource.rstrip("/"):
            return _oauth_error_json(
                "invalid_target", "resource does not match the authorization request."
            )

        if not verify_pkce_s256(code_verifier, code_row.code_challenge):
            return _oauth_error_json("invalid_grant", "PKCE code_verifier verification failed.")

        user = await db.get(User, code_row.user_id)
        if user is None:
            return _oauth_error_json("invalid_grant", "Authorized user no longer exists.")

        code_row.consumed_at = now
        token_payload = await _mint_oauth_token_pair(
            db,
            user=user,
            client_id=effective_client_id,
            scope=code_row.scope or MCP_OAUTH_SCOPE,
            resource=code_row.resource,
        )
        await db.commit()
        return JSONResponse(
            status_code=200,
            content=token_payload,
            headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
        )

    if grant_type == "refresh_token":
        raw_refresh = (params.get("refresh_token") or "").strip()
        if not raw_refresh:
            return _oauth_error_json("invalid_request", "Missing refresh_token.")

        refresh_row = await db.get(McpOAuthRefreshToken, hash_token(raw_refresh))
        if refresh_row is None or refresh_row.revoked_at is not None:
            return _oauth_error_json("invalid_grant", "Refresh token is invalid or revoked.")

        now = utcnow()
        if ensure_utc(refresh_row.expires_at) <= now:
            refresh_row.revoked_at = now
            await db.commit()
            return _oauth_error_json("invalid_grant", "Refresh token has expired.")

        effective_client_id = client_id or refresh_row.client_id
        if effective_client_id != refresh_row.client_id:
            return _oauth_error_json(
                "invalid_grant", "Refresh token was issued to a different client."
            )

        ok_client, client_err = await _authenticate_oauth_client(
            db, client_id=effective_client_id, client_secret=client_secret
        )
        if not ok_client:
            return _oauth_error_json(
                "invalid_client", client_err or "Client authentication failed.", status_code=401
            )

        user = await db.get(User, refresh_row.user_id)
        if user is None:
            return _oauth_error_json("invalid_grant", "Authorized user no longer exists.")

        # Rotate refresh token (OAuth 2.1 best practice)
        refresh_row.revoked_at = now
        token_payload = await _mint_oauth_token_pair(
            db,
            user=user,
            client_id=effective_client_id,
            scope=refresh_row.scope or MCP_OAUTH_SCOPE,
            resource=refresh_row.resource,
        )
        await db.commit()
        return JSONResponse(
            status_code=200,
            content=token_payload,
            headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
        )

    return _oauth_error_json(
        "unsupported_grant_type",
        f"Unsupported grant_type '{grant_type}'. Supported: authorization_code, refresh_token.",
    )
