"""User accounts, KYC, virtual accounts, notifications, audit."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (

    JSON,

    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,

    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

def _uuid() -> str:
    return str(uuid.uuid4())

class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"

class KycStatus(str, enum.Enum):
    not_started = "not_started"
    in_progress = "in_progress"
    pending_review = "pending_review"
    action_required = "action_required"
    approved = "approved"
    rejected = "rejected"
    re_verification_required = "re_verification_required"

class VerificationMethod(str, enum.Enum):
    bvn = "bvn"
    nin = "nin"

class VirtualAccountStatus(str, enum.Enum):
    pending = "pending"
    active = "active"
    failed = "failed"

class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(30))
    country: Mapped[str | None] = mapped_column(String(2))  # ISO-3166 alpha-2, e.g. "NG"
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.user)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    kyc_status: Mapped[KycStatus] = mapped_column(Enum(KycStatus), default=KycStatus.not_started)
    kyc_method: Mapped[VerificationMethod | None] = mapped_column(
        Enum(VerificationMethod), nullable=True
    )
    tier: Mapped[int] = mapped_column(Integer, default=1)
    expected_salary_day: Mapped[int | None] = mapped_column(Integer)  # 1..31
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    virtual_account: Mapped[VirtualAccount | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    # target as dotted path to avoid circular imports with split.py
    wallets = relationship("app.models.split.Wallet", back_populates="user")

class AuthToken(Base):
    """Single-use hashed tokens: email verification, password reset, refresh denylist."""

    __tablename__ = "auth_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # email_verify | password_reset | refresh
    token_hash: Mapped[str] = mapped_column(String(255), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class KycVerification(Base):
    """Provider-agnostic KYC record (region router picks adapter)."""

    __tablename__ = "kyc_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(50), default="dojah")
    method: Mapped[VerificationMethod] = mapped_column(Enum(VerificationMethod))
    identifier_masked: Mapped[str] = mapped_column(String(30))  # e.g. "222****222"
    provider_reference: Mapped[str | None] = mapped_column(String(100), index=True)
    status: Mapped[KycStatus] = mapped_column(Enum(KycStatus), default=KycStatus.in_progress)
    liveness_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    payload: Mapped[dict | None] = mapped_column(JSON)  # provider response (PII masked)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("ix_kyc_user_status", "user_id", "status"),
    )

class VirtualAccount(Base):
    """Dedicated salary collection account (HePaid virtual account)."""

    __tablename__ = "virtual_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    provider: Mapped[str] = mapped_column(String(50), default="hepaid")
    provider_account_id: Mapped[str | None] = mapped_column(String(100), index=True)
    reference: Mapped[str] = mapped_column(String(100), unique=True)
    bank_code: Mapped[str | None] = mapped_column(String(20))
    bank_name: Mapped[str | None] = mapped_column(String(100))
    account_number: Mapped[str | None] = mapped_column(String(20), index=True)
    account_name: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[VirtualAccountStatus] = mapped_column(
        Enum(VirtualAccountStatus), default=VirtualAccountStatus.pending
    )
    failure_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(back_populates="virtual_account")

class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(50))  # split_completed, transfer_failed, kyc_result, ...
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    data: Mapped[dict | None] = mapped_column(JSON)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    push_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sms_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

class AuditLog(Base):
    """Who did what, when — sensitive actions only."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(80), index=True)  # rule.activated, kyc.approved, ...
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(36))
    ip_address: Mapped[str | None] = mapped_column(String(60))
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
