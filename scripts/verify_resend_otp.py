#!/usr/bin/env python3
"""Send-only CLI smoke test for Twiggy Genie's Resend OTP email sender.

Compatible with domain-restricted 'Sending access' Resend API keys (only calls
resend.Emails.send_async; never calls read-only endpoints like Emails.get).

Examples:
    backend/.venv/Scripts/python.exe scripts/verify_resend_otp.py --to delivered@resend.dev
    backend/.venv/Scripts/python.exe scripts/verify_resend_otp.py --to you@example.com --purpose password_reset
"""

from __future__ import annotations

import argparse
import asyncio
import secrets
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.services.email_service import OtpPurpose, ResendEmailSender
from app.services.errors import DomainError


def _mask_api_key(key: str) -> str:
    cleaned = key.strip()
    if len(cleaned) <= 8:
        return "***"
    return f"{cleaned[:6]}...{cleaned[-4:]}"


async def _run(to_email: str, purpose: OtpPurpose, otp_code: str) -> int:
    settings = get_settings()
    if not settings.resend_configured:
        print(
            "ERROR: RESEND_API_KEY is empty in .env. Set RESEND_API_KEY and RESEND_FROM_EMAIL first.",
            file=sys.stderr,
        )
        return 1

    print(f"Resend API key : {_mask_api_key(settings.resend_api_key)}")
    print(f"From           : {settings.resend_from_email}")
    print(f"To             : {to_email}")
    print(f"Purpose        : {purpose}")
    print(f"Test OTP code  : {otp_code}")

    sender = ResendEmailSender(
        api_key=settings.resend_api_key,
        from_email=settings.resend_from_email,
    )
    idempotency_key = f"twiggy-otp-smoke-{uuid.uuid4().hex[:12]}"

    try:
        email_id = await sender.send_otp_email(
            to_email=to_email,
            otp_code=otp_code,
            purpose=purpose,
            ttl_minutes=settings.auth_otp_ttl_minutes,
            idempotency_key=idempotency_key,
        )
    except DomainError as exc:
        print(f"\nFAILED [{exc.code} / HTTP {exc.status_code}]: {exc.message}", file=sys.stderr)
        if exc.details:
            print(f"Details: {exc.details}", file=sys.stderr)
        return 2

    print("\nSUCCESS: OTP email accepted by Resend!")
    print(f"Resend Email ID : {email_id or '(none returned)'}")
    print(f"Idempotency-Key : {idempotency_key}")
    print("Tip: Inspect delivery logs at https://resend.com/emails")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send a live Twiggy Genie OTP test email using Resend."
    )
    parser.add_argument(
        "--to",
        default="delivered@resend.dev",
        help="Recipient email address (default: delivered@resend.dev test sink).",
    )
    parser.add_argument(
        "--purpose",
        choices=("signup", "password_reset"),
        default="signup",
        help="OTP email template to send (default: signup).",
    )
    parser.add_argument(
        "--code",
        default=None,
        help="Optional 6-digit test code (random 6-digit code generated if omitted).",
    )
    args = parser.parse_args()

    otp_code = args.code.strip() if args.code else f"{secrets.randbelow(1_000_000):06d}"
    if not otp_code.isdigit() or len(otp_code) != 6:
        print("ERROR: --code must be exactly 6 digits.", file=sys.stderr)
        return 1

    return asyncio.run(_run(args.to.strip(), args.purpose, otp_code))


if __name__ == "__main__":
    raise SystemExit(main())
