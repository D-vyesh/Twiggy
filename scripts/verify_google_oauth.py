#!/usr/bin/env python3
"""Preflight diagnostic & live redirect_uri check for Twiggy Genie's Google OAuth 2.0 flow.

Prints the exact Authorized JavaScript origins and Authorized redirect URIs required in
Google Cloud Console for the configured OAuth Client ID, and optionally probes a running
Twiggy server's `/api/auth/providers` and `/api/auth/google/start` endpoints.

Examples:
    backend/.venv/Scripts/python.exe scripts/verify_google_oauth.py
    backend/.venv/Scripts/python.exe scripts/verify_google_oauth.py --base-url http://localhost:5173 --check-jwks
    backend/.venv/Scripts/python.exe scripts/verify_google_oauth.py --no-live
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlsplit

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.services.google_oauth_service import (
    GOOGLE_JWKS_URL,
    OAUTH_NONCE_COOKIE_NAME,
    resolve_google_redirect_uri,
)


def _mask_secret(value: str, *, prefix_len: int = 6, suffix_len: int = 4) -> str:
    cleaned = value.strip()
    if not cleaned:
        return "(missing)"
    if len(cleaned) <= prefix_len + suffix_len + 2:
        return "***"
    return f"{cleaned[:prefix_len]}...{cleaned[-suffix_len:]}"


def _extract_gcp_project_number(client_id: str) -> str | None:
    cleaned = client_id.strip()
    if "-" not in cleaned:
        return None
    prefix = cleaned.split("-", 1)[0]
    return prefix if prefix.isdigit() else None


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


async def _run(base_url: str | None, check_jwks: bool) -> int:
    settings = get_settings()
    client_id = settings.google_client_id.strip()
    client_secret = settings.google_client_secret.strip()
    project_num = _extract_gcp_project_number(client_id)

    print("=== Twiggy Genie Google OAuth 2.0 Configuration ===")
    print(f"GOOGLE_CLIENT_ID      : {_mask_secret(client_id, prefix_len=14, suffix_len=28)}")
    if project_num:
        print(f"OAuth GCP Project #   : {project_num}  (verify you edit Credentials in THIS project)")
    print(f"GOOGLE_CLIENT_SECRET  : {'configured (' + _mask_secret(client_secret) + ')' if client_secret else 'MISSING'}")
    print(f"PUBLIC_APP_URL        : {settings.public_app_url}")
    print(f"ALLOWED_OAUTH_ORIGINS : {', '.join(settings.allowed_oauth_origin_list)}")
    print(
        f"GOOGLE_REDIRECT_URI   : "
        f"{settings.google_redirect_uri.strip() or '(auto: {origin}/api/auth/google/callback)'}"
    )

    if not settings.google_oauth_configured:
        print(
            "\nERROR: Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env before testing Google OAuth.",
            file=sys.stderr,
        )
        return 1

    origins = _dedupe(settings.allowed_oauth_origin_list)
    redirect_uris = _dedupe([resolve_google_redirect_uri(origin) for origin in origins])

    print("\n=== Required Google Cloud Console Settings ===")
    print("Authorized JavaScript origins:")
    for origin in origins:
        print(f"  - {origin}")
    print("\nAuthorized redirect URIs (must match EXACTLY, no trailing slash):")
    for uri in redirect_uris:
        print(f"  - {uri}")

    exit_code = 0

    if check_jwks:
        print(f"\n=== Checking Google JWKS ({GOOGLE_JWKS_URL}) ===")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                jwks_resp = await client.get(GOOGLE_JWKS_URL)
                jwks_resp.raise_for_status()
                keys = jwks_resp.json().get("keys", [])
                print(f"JWKS OK: HTTP {jwks_resp.status_code}, {len(keys)} active signing keys.")
        except (httpx.HTTPError, ValueError) as exc:
            print(f"JWKS FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            exit_code = 2

    if base_url:
        cleaned_base = base_url.strip().rstrip("/")
        print(f"\n=== Live Probe Against {cleaned_base} ===")
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
                prov_resp = await client.get(f"{cleaned_base}/api/auth/providers")
                if prov_resp.status_code != 200:
                    print(
                        f"FAILED: GET /api/auth/providers returned HTTP {prov_resp.status_code}",
                        file=sys.stderr,
                    )
                    return 2
                prov = prov_resp.json()
                google_enabled = bool(prov.get("google_enabled"))
                print(f"/api/auth/providers   : google_enabled={google_enabled}")
                if not google_enabled:
                    print(
                        "FAILED: Backend reports google_enabled=false. Restart the backend after updating .env.",
                        file=sys.stderr,
                    )
                    return 2

                start_resp = await client.get(
                    f"{cleaned_base}/api/auth/google/start",
                    params={"origin": cleaned_base},
                )
                if start_resp.status_code != 302:
                    print(
                        f"FAILED: GET /api/auth/google/start returned HTTP {start_resp.status_code}",
                        file=sys.stderr,
                    )
                    return 2

                location = start_resp.headers.get("location", "")
                parsed = urlparse(location)
                qs = parse_qs(parsed.query)
                emitted_redirect = (qs.get("redirect_uri") or [""])[0]
                emitted_client = (qs.get("client_id") or [""])[0]
                pkce_method = (qs.get("code_challenge_method") or [""])[0]
                has_nonce = OAUTH_NONCE_COOKIE_NAME in start_resp.cookies

                print(f"Authorization Host    : {parsed.netloc}")
                print(f"Emitted client_id     : {_mask_secret(emitted_client, prefix_len=14, suffix_len=28)}")
                print(f"Emitted redirect_uri  : {emitted_redirect}")
                print(f"PKCE S256             : {pkce_method == 'S256'}")
                print(f"Nonce Cookie Set      : {has_nonce}")

                if parsed.netloc != "accounts.google.com" or pkce_method != "S256" or not has_nonce:
                    print("FAILED: OAuth start redirect is missing expected Google/PKCE/cookie fields.", file=sys.stderr)
                    return 2

                base_host = (urlsplit(cleaned_base).hostname or "").lower()
                cb_host = (urlsplit(emitted_redirect).hostname or "").lower()
                if base_host and cb_host and base_host != cb_host:
                    print(
                        f"WARNING: Probe host ({base_host}) differs from callback host ({cb_host}). "
                        "Browser cookies will NOT be sent across hostnames (causes oauth_state_invalid). "
                        "Add the probe origin to ALLOWED_OAUTH_ORIGINS and restart the backend.",
                        file=sys.stderr,
                    )
                    exit_code = max(exit_code, 3)

                print(
                    "\nNEXT STEP: Confirm the exact 'Emitted redirect_uri' above is saved under "
                    "Authorized redirect URIs in Google Cloud Console."
                )
        except httpx.HTTPError as exc:
            print(
                f"LIVE PROBE FAILED ({cleaned_base}): {type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            return 2

    return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect Google OAuth 2.0 redirect_uri config and probe a running Twiggy server."
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:5173",
        help="Base URL of the running Twiggy app to probe (default: http://localhost:5173).",
    )
    parser.add_argument(
        "--no-live",
        action="store_true",
        help="Only print local .env configuration and required Google Console URIs without probing HTTP.",
    )
    parser.add_argument(
        "--check-jwks",
        action="store_true",
        help="Verify live network reachability to Google's JWKS certificate endpoint.",
    )
    args = parser.parse_args()
    target_url = None if args.no_live else args.base_url
    return asyncio.run(_run(target_url, args.check_jwks))


if __name__ == "__main__":
    raise SystemExit(main())
