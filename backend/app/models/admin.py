"""Admin-initiated salary pay-ins (FR-32) — provider event flow records."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class PayinStatus(str, enum.Enum):
    initiated = "initiated"
    confirmed = "confirmed"
    expired = "expired"


class AdminPayin(Base):
    """One admin test pay-in. Confirmed when the provider reports the credit."""

    __tablename__ = "admin_payins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    admin_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[PayinStatus] = mapped_column(
        Enum(PayinStatus), default=PayinStatus.initiated, index=True
    )
    provider_reference: Mapped[str | None] = mapped_column(String(120), index=True)
    execution_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
