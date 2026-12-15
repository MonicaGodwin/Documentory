"""In-app notifications + paired email on key events (FR-24)."""

from __future__ import annotations

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification, NotificationPreference, User
from app.services.email import Email, send_email

logger = structlog.get_logger("notifications")


async def notify(
    session: AsyncSession,
    *,
    user: User,
    type: str,
    title: str,
    body: str,
    data: dict | None = None,
    email_subject: str | None = None,
    email_text: str | None = None,
) -> None:
    """Persist an in-app notification and optionally email it (prefs respected).

    Caller commits. Mandatory transactional emails (receipts, failures) should
    pass email_text regardless of marketing-style prefs — handled here by only
    consulting prefs for optional types.
    """
    mandatory = {
        "kyc_result", "transfer_failed", "split_failed",
        "salary_received", "security_alert",
    }
    session.add(
        Notification(user_id=user.id, type=type, title=title, body=body, data=data)
    )
    prefs = (
        await session.get(NotificationPreference, user.id)
        if type not in mandatory
        else None
    )
    if email_text and (prefs is None or prefs.email_enabled):
        send_email(
            Email(
                to=user.email,
                subject=email_subject or title,
                text=email_text,
            )
        )
    logger.info("notification.created", user_id=user.id, type=type)
