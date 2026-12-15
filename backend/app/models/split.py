"""Wallets, beneficiaries, split rules and executions."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    JSON,
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.user import User


def _uuid() -> str:
    return str(uuid.uuid4())


class WalletCategory(str, enum.Enum):
    savings = "savings"
    emergency = "emergency"
    rent = "rent"
    bills = "bills"
    education = "education"
    travel = "travel"
    investment = "investment"
    other = "other"


class BeneficiaryCategory(str, enum.Enum):
    family = "family"
    personal = "personal"
    rent = "rent"
    utilities = "utilities"
    education = "education"
    bills = "bills"
    other = "other"


class DestinationType(str, enum.Enum):
    wallet = "wallet"
    beneficiary = "beneficiary"


class RuleMethod(str, enum.Enum):
    fixed = "fixed"
    percentage = "percentage"


class RuleStatus(str, enum.Enum):
    draft = "draft"
    active = "active"
    paused = "paused"
    deleted = "deleted"


class Wallet(Base):
    __tablename__ = "wallets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[WalletCategory] = mapped_column(Enum(WalletCategory))
    description: Mapped[str | None] = mapped_column(String(500))
    # Optional goal target (informational only — never locks funds)
    target_amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    accent_color: Mapped[str] = mapped_column(String(20), default="#22C55E")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(back_populates="wallets")

    __table_args__ = (CheckConstraint("target_amount_minor IS NULL OR target_amount_minor > 0"),)


class Beneficiary(Base):
    __tablename__ = "beneficiaries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(150))
    category: Mapped[BeneficiaryCategory] = mapped_column(Enum(BeneficiaryCategory))
    bank_code: Mapped[str] = mapped_column(String(20))
    bank_name: Mapped[str] = mapped_column(String(100))
    account_number: Mapped[str] = mapped_column(String(20))
    account_name: Mapped[str | None] = mapped_column(String(255))  # resolved name
    narration: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("user_id", "bank_code", "account_number", name="uq_beneficiary_account"),
    )


class SplitRule(Base):
    """User instruction. Execution happens in SplitExecution/RuleExecution."""

    __tablename__ = "split_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    destination_type: Mapped[DestinationType] = mapped_column(Enum(DestinationType))
    destination_id: Mapped[str] = mapped_column(String(36), index=True)  # wallet or beneficiary id
    method: Mapped[RuleMethod] = mapped_column(Enum(RuleMethod))
    # fixed  -> amount_minor set (kobo), percentage -> percent_bps set (10% = 1000)
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    percent_bps: Mapped[int | None] = mapped_column(Integer)
    priority: Mapped[int] = mapped_column(Integer)  # 1 = highest, 10 = lowest
    status: Mapped[RuleStatus] = mapped_column(
        Enum(RuleStatus), default=RuleStatus.active, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("priority >= 1 AND priority <= 10"),
        CheckConstraint(
            "(method = 'fixed' AND amount_minor IS NOT NULL AND amount_minor > 0 AND percent_bps IS NULL)"
            " OR (method = 'percentage' AND percent_bps IS NOT NULL AND percent_bps > 0"
            " AND percent_bps <= 10000 AND amount_minor IS NULL)"
        ),
        # One non-deleted rule per destination (FR-14)
        Index(
            "uq_rule_per_destination",
            "user_id",
            "destination_type",
            "destination_id",
            unique=True,
            sqlite_where=text("status != 'deleted'"),
            postgresql_where=text("status != 'deleted'"),
        ),
        Index("ix_rule_exec_order", "user_id", "priority", "created_at"),
    )


class ExecutionTrigger(str, enum.Enum):
    automatic = "automatic"
    manual = "manual"
    admin = "admin"


class ExecutionStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    successful = "successful"
    partially_completed = "partially_completed"
    failed = "failed"


class SplitExecution(Base):
    """One pay-cycle run of the split engine. Automatic runs are unique per cycle."""

    __tablename__ = "split_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    trigger: Mapped[ExecutionTrigger] = mapped_column(Enum(ExecutionTrigger))
    # e.g. "2026-12" — the salary cycle this run belongs to
    pay_cycle: Mapped[str] = mapped_column(String(7))
    reference: Mapped[str] = mapped_column(String(64), unique=True)  # PAY-YYYYMMDD-9901
    status: Mapped[ExecutionStatus] = mapped_column(
        Enum(ExecutionStatus), default=ExecutionStatus.pending, index=True
    )
    salary_amount_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    allocated_wallets_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    transferred_beneficiaries_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    remaining_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    salary_txn_id: Mapped[str | None] = mapped_column(String(36))  # no FK: avoids metadata cycle
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    rule_executions: Mapped[list[RuleExecution]] = relationship(
        back_populates="execution", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("salary_amount_minor >= 0"),
        # A pay cycle can only ever have ONE automatic run (FR-18: no duplicate runs)
        Index(
            "uq_automatic_run_per_cycle",
            "user_id",
            "pay_cycle",
            unique=True,
            sqlite_where=text("trigger = 'automatic'"),
            postgresql_where=text("trigger = 'automatic'"),
        ),
    )


class RuleExecutionStatus(str, enum.Enum):
    success = "success"
    pending = "pending"
    failed = "failed"
    skipped_insufficient_funds = "skipped_insufficient_funds"


class RuleExecution(Base):
    """Per-rule outcome inside a run (FR-19/FR-20)."""

    __tablename__ = "rule_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    execution_id: Mapped[str] = mapped_column(
        ForeignKey("split_executions.id", ondelete="CASCADE"), index=True
    )
    rule_id: Mapped[str] = mapped_column(
        ForeignKey("split_rules.id", ondelete="RESTRICT"), index=True
    )
    # Snapshot of rule config at execution time (history survives edits/deletes)
    rule_snapshot: Mapped[dict] = mapped_column(JSON)
    priority: Mapped[int] = mapped_column(Integer)
    requested_minor: Mapped[int] = mapped_column(BigInteger)
    allocated_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    available_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[RuleExecutionStatus] = mapped_column(
        Enum(RuleExecutionStatus), default=RuleExecutionStatus.pending
    )
    reason: Mapped[str | None] = mapped_column(Text)
    txn_id: Mapped[str | None] = mapped_column(
        ForeignKey("financial_transactions.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    execution: Mapped[SplitExecution] = relationship(back_populates="rule_executions")

    __table_args__ = (
        UniqueConstraint("execution_id", "rule_id", name="uq_rule_once_per_execution"),
        CheckConstraint("requested_minor >= 0 AND allocated_minor >= 0"),
    )
