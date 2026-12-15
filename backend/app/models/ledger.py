"""Double-entry ledger: accounts, journal entries, financial transactions.

Invariants (enforced here + tested):
- Every FinancialTransaction has a unique `reference`.
- Its ledger_entries balance: sum(debits) == sum(credits), all amounts > 0 (kobo).
- Balances are DERIVED from entries — never stored/mutated on accounts.
"""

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
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class LedgerAccountKind(str, enum.Enum):
    salary = "salary"            # user's dedicated salary collection account
    wallet = "wallet"            # internal wallet (one per wallet)
    external_in = "external_in"  # source of money outside the system (employer/bank)
    external_out = "external_out"  # money owed/leaving to external beneficiaries
    clearing = "clearing"        # suspense while provider transfer is pending
    fee = "fee"                  # platform fee account


class EntryDirection(str, enum.Enum):
    debit = "debit"
    credit = "credit"


class TxnType(str, enum.Enum):
    salary_received = "salary_received"
    wallet_allocation = "wallet_allocation"
    beneficiary_transfer = "beneficiary_transfer"
    wallet_to_salary = "wallet_to_salary"
    admin_payin = "admin_payin"
    fee = "fee"
    reversal = "reversal"


class TxnStatus(str, enum.Enum):
    pending = "pending"
    success = "success"
    failed = "failed"
    retrying = "retrying"
    reversed = "reversed"


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    kind: Mapped[LedgerAccountKind] = mapped_column(Enum(LedgerAccountKind))
    # null owner = platform-level account (external_in/out, clearing, fee)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    wallet_id: Mapped[str | None] = mapped_column(
        ForeignKey("wallets.id", ondelete="SET NULL"), unique=True
    )
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    entries: Mapped[list[LedgerEntry]] = relationship(back_populates="account")


class FinancialTransaction(Base):
    """One financial movement, referenced by a unique code (e.g. PAY-20261025-9901)."""

    __tablename__ = "financial_transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reference: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[TxnType] = mapped_column(Enum(TxnType))
    status: Mapped[TxnStatus] = mapped_column(
        Enum(TxnStatus), default=TxnStatus.pending, index=True
    )
    amount_minor: Mapped[int] = mapped_column(BigInteger)  # kobo, always > 0
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    description: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(50))

    split_execution_id: Mapped[str | None] = mapped_column(
        ForeignKey("split_executions.id", ondelete="SET NULL"), index=True
    )
    rule_id: Mapped[str | None] = mapped_column(
        ForeignKey("split_rules.id", ondelete="SET NULL"), index=True
    )
    wallet_id: Mapped[str | None] = mapped_column(
        ForeignKey("wallets.id", ondelete="SET NULL"), index=True
    )
    beneficiary_id: Mapped[str | None] = mapped_column(
        ForeignKey("beneficiaries.id", ondelete="SET NULL"), index=True
    )

    provider: Mapped[str | None] = mapped_column(String(50))  # hepaid
    provider_reference: Mapped[str | None] = mapped_column(String(120), index=True)
    # Idempotency: one unique key per instruction — retries reuse it, never double-pay
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    entries: Mapped[list[LedgerEntry]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )
    __table_args__ = (
        CheckConstraint("amount_minor > 0"),
        Index("ix_txn_user_created", "user_id", "created_at"),
    )


class LedgerEntry(Base):
    """Immutable journal line. Never updated or deleted after posting."""

    __tablename__ = "ledger_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    transaction_id: Mapped[str] = mapped_column(
        ForeignKey("financial_transactions.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("ledger_accounts.id", ondelete="RESTRICT"), index=True
    )
    direction: Mapped[EntryDirection] = mapped_column(Enum(EntryDirection))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    transaction: Mapped[FinancialTransaction] = relationship(back_populates="entries")
    account: Mapped[LedgerAccount] = relationship(back_populates="entries")

    __table_args__ = (
        CheckConstraint("amount_minor > 0"),
        Index("ix_entry_account_created", "account_id", "created_at"),
    )
