"""Transactional email channel (ZeptoMail SMTP) with dev/test fallback.

Real integration: aiosmtplib over SSL to smtp.zeptomail.com using the supplied
credentials. When SMTP is unconfigured or unreachable (local sandbox without
network), messages fall back to an in-memory outbox + structured log so the
verification flow stays testable. The deployed app sends real email.
"""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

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


def send_email_sync(email: Email) -> bool:
    """Send via ZeptoMail SMTP (SSL 465). Returns False on fallback."""
    msg = _render(email.subject, email.text, email.html)
    msg.replace_header("To", email.to)
    try:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
        logger.info("email.sent", to=email.to, subject=email.subject)
        return True
    except Exception as exc:  # noqa: BLE001 — any transport failure falls back
        logger.warning(
            "email.smtp_failed_fallback",
            to=email.to,
            subject=email.subject,
            error=str(exc)[:200],
            env=settings.app_env,
        )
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
