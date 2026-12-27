"""Transactional email sender service powered by the official Resend Python SDK."""

from __future__ import annotations

import asyncio
import html
import inspect
import logging
import threading
from collections.abc import Awaitable, Callable
from typing import Any, Literal, Protocol

import resend
from resend.exceptions import ResendError

from app.config import get_settings
from app.services.errors import DomainError

logger = logging.getLogger(__name__)

OtpPurpose = Literal["signup", "password_reset"]
ResendSendCallable = Callable[
    [resend.Emails.SendParams, resend.Emails.SendOptions | None],
    dict[str, Any] | Awaitable[dict[str, Any]],
]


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
    ) -> str | None: ...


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


def _build_resend_error_hint(err_msg: str) -> str:
    """Return an actionable configuration hint for common Resend domain/permission errors."""
    lowered = err_msg.lower()
    if (
        "verify a domain" in lowered
        or "testing emails" in lowered
        or "domain is not verified" in lowered
        or "not verified" in lowered
    ):
        return (
            " (Verify your sender domain in Resend -> Domains and set RESEND_FROM_EMAIL "
            "to an address on that verified domain.)"
        )
    if (
        "restricted" in lowered
        or "not allowed to send" in lowered
        or "domain mismatch" in lowered
        or ("domain" in lowered and ("api key" in lowered or "permission" in lowered))
    ):
        return (
            " (Ensure RESEND_FROM_EMAIL uses the exact domain allowed by your Resend API key, "
            "for example: Twiggy Genie <twiggy@divyesh.site>.)"
        )
    return ""


_resend_sync_lock = threading.Lock()
_TRANSIENT_RETRY_DELAYS_SEC: tuple[float, ...] = (0.4, 1.0)


def _send_via_resend_sync(
    api_key: str,
    params: resend.Emails.SendParams,
    options: resend.Emails.SendOptions | None,
) -> dict[str, Any]:
    with _resend_sync_lock:
        resend.api_key = api_key
        return dict(resend.Emails.send(params, options=options))


class ResendEmailSender:
    """Async transactional OTP sender backed by the official Resend Python SDK."""

    delivery_mode = "resend"

    def __init__(
        self,
        *,
        api_key: str,
        from_email: str,
        send_fn: ResendSendCallable | None = None,
        retry_delays: tuple[float, ...] = _TRANSIENT_RETRY_DELAYS_SEC,
    ) -> None:
        self._api_key = api_key.strip()
        self._from_email = from_email.strip()
        self._send_fn = send_fn
        self._retry_delays = retry_delays

    async def _invoke_sdk(
        self,
        params: resend.Emails.SendParams,
        options: resend.Emails.SendOptions | None,
        *,
        attempt: int,
        total_attempts: int,
    ) -> dict[str, Any]:
        if self._send_fn is not None:
            maybe_resp = self._send_fn(params, options)
            resp = await maybe_resp if inspect.isawaitable(maybe_resp) else maybe_resp
            return dict(resp) if isinstance(resp, dict) else {}

        # Prefer native async httpx SDK; on final retry after transport failure, fall back to sync SDK
        if attempt == total_attempts and total_attempts > 1:
            return await asyncio.to_thread(_send_via_resend_sync, self._api_key, params, options)

        resend.api_key = self._api_key
        resp = await resend.Emails.send_async(params, options=options)
        return dict(resp) if isinstance(resp, dict) else {}

    async def send_otp_email(
        self,
        *,
        to_email: str,
        otp_code: str,
        purpose: OtpPurpose,
        ttl_minutes: int,
        idempotency_key: str | None = None,
    ) -> str | None:
        subject, html_body, text_body = _render_otp_email(
            otp_code=otp_code,
            purpose=purpose,
            ttl_minutes=ttl_minutes,
        )
        params: resend.Emails.SendParams = {
            "from": self._from_email,
            "to": [to_email],
            "subject": subject,
            "html": html_body,
            "text": text_body,
            "tags": [
                {"name": "app", "value": "twiggy-genie"},
                {"name": "purpose", "value": purpose},
            ],
        }
        options: resend.Emails.SendOptions | None = None
        if idempotency_key:
            # Prevent mail clients (e.g. Gmail) from collapsing consecutive OTP codes into one thread
            params["headers"] = {"X-Entity-Ref-ID": idempotency_key}
            options = {"idempotency_key": idempotency_key}

        total_attempts = 1 + len(self._retry_delays)
        resp: dict[str, Any] = {}
        for attempt in range(1, total_attempts + 1):
            try:
                resp = await self._invoke_sdk(
                    params,
                    options,
                    attempt=attempt,
                    total_attempts=total_attempts,
                )
                break
            except ResendError as exc:
                err_msg = str(exc.message or exc)
                err_type = str(exc.error_type or "")
                raw_code = exc.code
                if err_type == "HttpClientError":
                    if attempt < total_attempts:
                        delay = self._retry_delays[attempt - 1]
                        logger.warning(
                            "Transient Resend transport error on attempt %s/%s; retrying in %.1fs",
                            attempt,
                            total_attempts,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue
                    logger.exception("Network error sending OTP email via Resend SDK")
                    raise DomainError(
                        "Could not reach the email delivery service. Please try again in a moment.",
                        code="EMAIL_DELIVERY_FAILED",
                        status_code=502,
                    ) from exc

                logger.error(
                    "Resend API error (code=%s, type=%s): %s",
                    raw_code,
                    err_type or "unknown",
                    err_msg,
                )
                hint = _build_resend_error_hint(err_msg)
                details: dict[str, Any] = {"provider_status": raw_code}
                if err_type:
                    details["provider_error_type"] = err_type
                raise DomainError(
                    f"Failed to send verification email.{hint}",
                    code="EMAIL_DELIVERY_FAILED",
                    status_code=502,
                    details=details,
                ) from exc
            except Exception as exc:
                if attempt < total_attempts:
                    delay = self._retry_delays[attempt - 1]
                    logger.warning(
                        "Transient unexpected Resend error on attempt %s/%s; retrying in %.1fs",
                        attempt,
                        total_attempts,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.exception("Unexpected error sending OTP email via Resend SDK")
                raise DomainError(
                    "Could not reach the email delivery service. Please try again in a moment.",
                    code="EMAIL_DELIVERY_FAILED",
                    status_code=502,
                ) from exc

        email_id = str(resp.get("id")) if isinstance(resp, dict) and resp.get("id") else None
        logger.info(
            "Sent OTP email via Resend (purpose=%s, email_id=%s)",
            purpose,
            email_id or "unknown",
        )
        return email_id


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
    ) -> str | None:
        logger.warning(
            "[DEV OTP EMAIL] purpose=%s to=%s code=%s (expires in %sm; set RESEND_API_KEY to send live emails)",
            purpose,
            to_email,
            otp_code,
            ttl_minutes,
        )
        return None


_custom_email_sender: EmailSender | None = None


def set_email_sender(sender: EmailSender | None) -> None:
    """Override the active email sender (used in unit tests)."""
    global _custom_email_sender
    _custom_email_sender = sender


def get_email_delivery_mode() -> Literal["resend", "console_dev", "unconfigured"]:
    """Return the active non-secret email delivery mode for health/diagnostics."""
    if _custom_email_sender is not None:
        mode = getattr(_custom_email_sender, "delivery_mode", "resend")
        return "console_dev" if mode == "console_dev" else "resend"

    settings = get_settings()
    if settings.resend_configured:
        return "resend"
    if settings.app_env.strip().lower() in {"staging", "production"}:
        return "unconfigured"
    return "console_dev"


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
