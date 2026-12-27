"""Transactional email sender service powered by Resend (with safe local-dev fallback)."""

from __future__ import annotations

import html
import logging
from typing import Literal, Protocol

import httpx

from app.config import get_settings
from app.services.errors import DomainError

logger = logging.getLogger(__name__)

RESEND_EMAILS_URL = "https://api.resend.com/emails"
OtpPurpose = Literal["signup", "password_reset"]


class EmailSender(Protocol):
    """Protocol implemented by ResendEmailSender, ConsoleDevEmailSender, and test doubles."""

    delivery_mode: str

    async def send_otp_email(
        self,
        *,
        to_email: str,
        otp_code: str,
        purpose: OtpPurpose,
        ttl_minutes: int,
        idempotency_key: str | None = None,
    ) -> None: ...


def _render_otp_email(
    *, otp_code: str, purpose: OtpPurpose, ttl_minutes: int
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body) for a Twiggy Genie OTP email."""
    spaced_code = " ".join(otp_code)
    safe_code = html.escape(spaced_code)

    if purpose == "password_reset":
        subject = f"{otp_code} is your Twiggy Genie password reset code"
        heading = "Reset your password"
        lead = (
            "Use the 6-digit verification code below to reset your Twiggy Genie password. "
            f"This code expires in {ttl_minutes} minutes."
        )
        ignore_note = "If you didn't request a password reset, you can safely ignore this email."
    else:
        subject = f"{otp_code} is your Twiggy Genie verification code"
        heading = "Verify your email address"
        lead = (
            "Welcome to Twiggy Genie! Enter the 6-digit verification code below to finish "
            f"creating your account. This code expires in {ttl_minutes} minutes."
        )
        ignore_note = "If you didn't try to sign up for Twiggy Genie, you can safely ignore this email."

    text_body = (
        f"Twiggy Genie — {heading}\n\n"
        f"{lead}\n\n"
        f"Verification code: {otp_code}\n\n"
        f"For your security, never share this code with anyone.\n"
        f"{ignore_note}\n"
    )

    html_body = f"""<!doctype html>
<html lang="en">
  <body style="margin:0;padding:0;background:#faf8f5;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1c1917;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:480px;background:#ffffff;border-radius:20px;overflow:hidden;border:1px solid #e7e5e4;box-shadow:0 12px 32px rgba(28,25,23,0.08);">
            <tr>
              <td style="background:linear-gradient(135deg,#f97316,#e11d48);padding:24px 28px;color:#ffffff;">
                <div style="font-size:12px;font-weight:700;letter-spacing:0.14em;text-transform:uppercase;opacity:0.9;">Twiggy Genie</div>
                <h1 style="margin:6px 0 0;font-size:22px;font-weight:800;line-height:1.25;">{html.escape(heading)}</h1>
              </td>
            </tr>
            <tr>
              <td style="padding:28px;">
                <p style="margin:0 0 20px;font-size:15px;line-height:1.6;color:#44403c;">
                  {html.escape(lead)}
                </p>
                <div style="margin:0 0 22px;padding:18px 20px;border-radius:14px;background:#fff7ed;border:1px solid #fed7aa;text-align:center;">
                  <div style="font-size:11px;font-weight:700;letter-spacing:0.12em;text-transform:uppercase;color:#c2410c;margin-bottom:8px;">One-time code</div>
                  <div style="font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;font-size:32px;font-weight:800;letter-spacing:0.18em;color:#1c1917;">{safe_code}</div>
                </div>
                <p style="margin:0;font-size:13px;line-height:1.5;color:#78716c;">
                  Never share this code with anyone. {html.escape(ignore_note)}
                </p>
              </td>
            </tr>
            <tr>
              <td style="padding:16px 28px;background:#fafaf9;border-top:1px solid #f5f5f4;font-size:12px;color:#a8a29e;">
                Twiggy Genie · AI food ordering with code-enforced safety guardrails
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""
    return subject, html_body, text_body


class ResendEmailSender:
    """Async Resend REST API email sender using httpx (zero blocking calls)."""

    delivery_mode = "resend"

    def __init__(
        self,
        *,
        api_key: str,
        from_email: str,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._from_email = from_email.strip()
        self._http_client = http_client

    async def send_otp_email(
        self,
        *,
        to_email: str,
        otp_code: str,
        purpose: OtpPurpose,
        ttl_minutes: int,
        idempotency_key: str | None = None,
    ) -> None:
        subject, html_body, text_body = _render_otp_email(
            otp_code=otp_code,
            purpose=purpose,
            ttl_minutes=ttl_minutes,
        )
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        payload = {
            "from": self._from_email,
            "to": [to_email],
            "subject": subject,
            "html": html_body,
            "text": text_body,
        }

        try:
            if self._http_client is not None:
                resp = await self._http_client.post(
                    RESEND_EMAILS_URL,
                    headers=headers,
                    json=payload,
                    timeout=10.0,
                )
            else:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(
                        RESEND_EMAILS_URL,
                        headers=headers,
                        json=payload,
                    )
        except httpx.HTTPError as exc:
            logger.exception("Network error sending OTP email via Resend")
            raise DomainError(
                "Could not reach the email delivery service. Please try again in a moment.",
                code="EMAIL_DELIVERY_FAILED",
                status_code=502,
            ) from exc

        if resp.status_code >= 400:
            err_msg = ""
            try:
                body = resp.json()
                if isinstance(body, dict):
                    err_msg = str(body.get("message") or body.get("error") or "")
            except Exception:  # noqa: BLE001
                err_msg = resp.text[:200]
            logger.error("Resend API error (%s): %s", resp.status_code, err_msg)
            hint = ""
            if "verify a domain" in err_msg.lower() or "testing emails" in err_msg.lower():
                hint = (
                    " (Resend sandbox mode only sends to your own Resend account email; "
                    "verify your domain in Resend and set RESEND_FROM_EMAIL for public signups.)"
                )
            raise DomainError(
                f"Failed to send verification email.{hint}",
                code="EMAIL_DELIVERY_FAILED",
                status_code=502,
                details={"provider_status": resp.status_code},
            )


class ConsoleDevEmailSender:
    """Development-only OTP logger used when RESEND_API_KEY is unset locally."""

    delivery_mode = "console_dev"

    async def send_otp_email(
        self,
        *,
        to_email: str,
        otp_code: str,
        purpose: OtpPurpose,
        ttl_minutes: int,
        idempotency_key: str | None = None,
    ) -> None:
        logger.warning(
            "[DEV OTP EMAIL] purpose=%s to=%s code=%s (expires in %sm; set RESEND_API_KEY to send live emails)",
            purpose,
            to_email,
            otp_code,
            ttl_minutes,
        )


_custom_email_sender: EmailSender | None = None


def set_email_sender(sender: EmailSender | None) -> None:
    """Override the active email sender (used in unit tests)."""
    global _custom_email_sender
    _custom_email_sender = sender


def get_email_sender() -> EmailSender:
    """Resolve the configured EmailSender (Resend in prod/configured dev, console in unconfigured dev)."""
    if _custom_email_sender is not None:
        return _custom_email_sender

    settings = get_settings()
    if settings.resend_configured:
        return ResendEmailSender(
            api_key=settings.resend_api_key,
            from_email=settings.resend_from_email,
        )

    if settings.app_env.strip().lower() in {"staging", "production"}:
        raise DomainError(
            "Email verification service is not configured. Set RESEND_API_KEY on the server.",
            code="EMAIL_SERVICE_NOT_CONFIGURED",
            status_code=503,
        )

    return ConsoleDevEmailSender()
