"""Transactional email channel (Brevo HTTPS API or SMTP) with dev/test fallback.

Production path: Brevo's REST API over HTTPS (port 443) when BREVO_API_KEY is
configured — required on Render's free tier, which blocks outbound SMTP ports
25/465/587 (connections silently time out). Local/dev path: smtplib over
SSL (465) or STARTTLS (587) with dialect auto-fallback. When neither is
configured or reachable (sandbox without network), messages fall back to an
in-memory outbox + structured log so the verification flow stays testable.
"""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

import httpx
import structlog

from app.config import settings

logger = structlog.get_logger("email")

# Captured when SMTP is unavailable (dev/test only) — tests read codes here.
outbox: list[EmailMessage] = []  # dev/test capture when SMTP unavailable
outbox_enabled: bool = True


@dataclass
class Email:
    to: str
    subject: str
    text: str
    html: str | None = None


def _render(subject: str, text: str, html: str | None) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_from_address}>"
    msg["To"] = ""
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def _connect():
    """Connect to the SMTP relay, trying the configured dialect first.

    Brevo supports implicit SSL (465) and STARTTLS (587) and operators
    commonly configure either one. On failure we automatically retry the
    other port/dialect instead of hanging until the send times out.
    """
    host = settings.smtp_host
    configured_port = settings.smtp_port
    configured_mode = "ssl" if configured_port == 465 else "starttls"
    attempts = [(configured_port, configured_mode)]
    for port, mode in ((587, "starttls"), (465, "ssl")):
        if (port, mode) != (configured_port, configured_mode):
            attempts.append((port, mode))

    last_error: Exception = RuntimeError("no SMTP attempt made")
    for port, mode in attempts:
        try:
            if mode == "ssl":
                smtp = smtplib.SMTP_SSL(host, port, timeout=10)
            else:
                smtp = smtplib.SMTP(host, port, timeout=10)
                smtp.ehlo()
                smtp.starttls()
                smtp.ehlo()
            return smtp
        except Exception as exc:  # noqa: BLE001 — try the next dialect
            last_error = exc
            logger.warning(
                "email.connect_retry",
                port=port,
                mode=mode,
                error=str(exc)[:150],
                env=settings.app_env,
            )
    raise last_error


def _send_brevo_api(email: Email) -> bool:
    """Send over Brevo's HTTPS API (port 443 — allowed on Render free tier)."""
    payload: dict = {
        "sender": {"name": settings.smtp_from_name, "email": settings.smtp_from_address},
        "to": [{"email": email.to}],
        "subject": email.subject,
        "textContent": email.text,
    }
    if email.html:
        payload["htmlContent"] = email.html
    try:
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            json=payload,
            headers={"api-key": settings.brevo_api_key, "accept": "application/json"},
            timeout=15,
        )
        if resp.status_code in (200, 201):
            logger.info(
                "email.sent",
                to=email.to,
                subject=email.subject,
                channel="brevo_api",
                env=settings.app_env,
            )
            return True
        logger.warning(
            "email.api_failed",
            to=email.to,
            subject=email.subject,
            status=resp.status_code,
            error=resp.text[:200],
            env=settings.app_env,
        )
        return False
    except Exception as exc:  # noqa: BLE001 — any transport failure falls back
        logger.warning(
            "email.api_failed",
            to=email.to,
            subject=email.subject,
            error=str(exc)[:200],
            env=settings.app_env,
        )
        return False


def _send_smtp(msg: EmailMessage, email: Email) -> bool:
    """Send via SMTP relay (SSL or STARTTLS with auto-fallback)."""
    try:
        with _connect() as smtp:
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
        logger.info("email.sent", to=email.to, subject=email.subject, channel="smtp")
        return True
    except Exception as exc:  # noqa: BLE001 — any transport failure falls back
        logger.warning(
            "email.smtp_failed_fallback",
            to=email.to,
            subject=email.subject,
            error=str(exc)[:200],
            env=settings.app_env,
        )
        return False


def send_email_sync(email: Email) -> bool:
    """Send via Brevo HTTPS API (if configured) or SMTP; outbox fallback."""
    msg = _render(email.subject, email.text, email.html)
    msg.replace_header("To", email.to)

    if settings.brevo_api_key:
        sent = _send_brevo_api(email)
    else:
        sent = _send_smtp(msg, email)
    if sent:
        return True
    if outbox_enabled:
        outbox.append(msg)
    return False


def send_email(email: Email) -> bool:
    return send_email_sync(email)


def password_reset_email(code: str, first_name: str) -> Email:
    return Email(
        to="",  # filled by caller
        subject=f"{code} is your PaySplit password reset code",
        text=(
            f"Hi {first_name},\n\nYour PaySplit password reset code is: {code}\n\n"
            "It expires in 10 minutes. Choose a new password on the app using this code.\n"
            "If you did not request this, ignore this email — your password stays unchanged.\n\n"
            "— PaySplit"
        ),
        html=(
            f"<p>Hi {first_name},</p>"
            f"<p>Your PaySplit password reset code is:</p>"
            f'<p style="font-size:28px;font-weight:bold;letter-spacing:6px">{code}</p>'
            "<p>It expires in 10 minutes. If you did not request this, ignore this email.</p>"
            "<p>— PaySplit</p>"
        ),
    )


def verification_code_email(code: str, first_name: str) -> Email:
    return Email(
        to="",  # filled by caller
        subject=f"{code} is your PaySplit verification code",
        text=(
            f"Hi {first_name},\n\nYour PaySplit verification code is: {code}\n\n"
            "It expires in 10 minutes. If you did not request this, ignore this email.\n\n"
            "— PaySplit"
        ),
        html=(
            f"<p>Hi {first_name},</p>"
            f"<p>Your PaySplit verification code is:</p>"
            f'<p style="font-size:28px;font-weight:bold;letter-spacing:6px">{code}</p>'
            "<p>It expires in 10 minutes. If you did not request this, ignore this email.</p>"
            "<p>— PaySplit</p>"
        ),
    )
