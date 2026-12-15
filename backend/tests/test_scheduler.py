"""Scheduler jobs (FR-18): backstop scan runs once per cycle, reconcile is
idempotent, reminders de-duplicate."""

from __future__ import annotations

from datetime import timedelta

import pytest_asyncio
from sqlalchemy import func, select

from app.adapters.base import TransferResult
from app.db import Base, SessionLocal, engine
from app.models import (
    DestinationType,
    EntryDirection,
    ExecutionTrigger,
    FinancialTransaction,
    KycStatus,
    LedgerAccountKind,
    LedgerEntry,
    Notification,
    RuleMethod,
    RuleStatus,
    SplitExecution,
    SplitRule,
    TxnStatus,
    TxnType,
    User,
    VirtualAccount,
    VirtualAccountStatus,
    Wallet,
)
from app.services import ledger
from app.services.scheduler import (
    reconcile_transfers,
    salary_cycle_scan,
    upcoming_split_reminder,
)
from app.services.split_engine import current_pay_cycle, utcnow


@pytest_asyncio.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


class _ReconcileProvider:
    """Provider double for the reconcile job."""

    def __init__(self, status: str = "Succeeded"):
        self.status = status
        self.lookups: list[str] = []

    async def get_transfer(self, provider_reference: str) -> TransferResult:
        self.lookups.append(provider_reference)
        return TransferResult(
            provider_reference=provider_reference,
            status=self.status,
            amount_minor=50_000_00,
        )


class _WalletOnlyProvider:
    """Wallet-only rules never pay out — provider is never called."""

    async def create_transfer(self, **kwargs):  # pragma: no cover
        raise AssertionError("wallet-only split must not create transfers")


async def _setup_user(session, *, expected_day: int = 1) -> User:
    user = User(
        first_name="Paul", last_name="Clarke", email="p@example.com",
        password_hash="x", email_verified=True,
        kyc_status=KycStatus.approved, expected_salary_day=expected_day,
    )
    session.add(user)
    await session.flush()
    session.add(VirtualAccount(
        user_id=user.id, provider="hepaid", reference="va_sched_test",
        bank_name="Providus Bank", account_number="9912345678",
        account_name="Paul Clarke", status=VirtualAccountStatus.active,
    ))
    await session.flush()
    return user


async def _credit_salary(session, user: User, amount_minor: int) -> None:
    salary_acct = await ledger.get_or_create_account(
        session, kind=LedgerAccountKind.salary, name="Salary", user_id=user.id
    )
    src = await ledger.get_or_create_account(
        session, kind=LedgerAccountKind.external_in, name="External"
    )
    await ledger.post_transaction(
        session,
        reference="PAY-SCHED-SALARY",
        user_id=user.id,
        txn_type=TxnType.salary_received,
        amount_minor=amount_minor,
        entries=[
            (salary_acct.id, EntryDirection.debit, amount_minor),
            (src.id, EntryDirection.credit, amount_minor),
        ],
    )


async def _add_wallet_rule(session, user: User, amount_minor: int) -> Wallet:
    wallet = Wallet(user_id=user.id, name="Savings", category="savings")  # type: ignore[arg-type]
    session.add(wallet)
    await session.flush()
    session.add(SplitRule(
        user_id=user.id, name="save-20", destination_type=DestinationType.wallet,
        destination_id=wallet.id, method=RuleMethod.fixed,
        amount_minor=amount_minor, percent_bps=None, priority=1,
        status=RuleStatus.active,
    ))
    await session.flush()
    return wallet


async def _journal_totals(session) -> tuple[int, int]:
    from sqlalchemy import case

    def total(direction: EntryDirection):
        return func.coalesce(func.sum(
            case((LedgerEntry.direction == direction, LedgerEntry.amount_minor), else_=0)
        ), 0)

    row = (await session.execute(
        select(total(EntryDirection.debit), total(EntryDirection.credit))
    )).one()
    return int(row[0]), int(row[1])


async def test_salary_cycle_scan_runs_once_and_never_twice():
    async with SessionLocal() as db:
        user = await _setup_user(db)
        await _credit_salary(db, user, 850_000_00)
        wallet = await _add_wallet_rule(db, user, 170_000_00)
        await db.commit()
        user_id, wallet_id = user.id, wallet.id

    first = await salary_cycle_scan(provider=_WalletOnlyProvider())
    second = await salary_cycle_scan(provider=_WalletOnlyProvider())

    assert len(first["ran"]) == 1, "backstop should run the split exactly once"
    assert second["ran"] == [], "a second scan must not re-run the cycle"

    async with SessionLocal() as db:
        runs = (await db.execute(
            select(SplitExecution).where(
                SplitExecution.user_id == user_id,
                SplitExecution.trigger == ExecutionTrigger.automatic,
            )
        )).scalars().all()
        assert len(runs) == 1
        assert runs[0].pay_cycle == current_pay_cycle()
        balance = await ledger.balance_of(db, (await ledger.get_or_create_account(
            db, kind=LedgerAccountKind.wallet, name="Savings", wallet_id=wallet_id,
        )).id)
        assert balance == 170_000_00, "exactly one allocation happened"
        debits, credits = await _journal_totals(db)
        assert debits == credits, "ledger stays balanced"


async def test_reconcile_settles_pending_transfer_idempotently():
    async with SessionLocal() as db:
        user = await _setup_user(db)
        txn = FinancialTransaction(
            reference="PAY-RECON-1", user_id=user.id,
            type=TxnType.beneficiary_transfer, status=TxnStatus.pending,
            amount_minor=50_000_00, provider_reference="tr_recon_1",
            description="Mum", created_at=utcnow() - timedelta(hours=1),
        )
        db.add(txn)
        await db.commit()
        txn_id = txn.id

    provider = _ReconcileProvider(status="Succeeded")
    result = await reconcile_transfers(provider=provider)
    assert result == {"checked": 1, "settled": 1}
    assert provider.lookups == ["tr_recon_1"]

    # second run: the txn is final now — never touched again
    result2 = await reconcile_transfers(provider=provider)
    assert result2 == {"checked": 0, "settled": 0}
    assert provider.lookups == ["tr_recon_1"]

    async with SessionLocal() as db:
        txn = (await db.get(FinancialTransaction, txn_id))
        assert txn.status == TxnStatus.success
        debits, credits = await _journal_totals(db)
        assert debits == credits


async def test_reconcile_leaves_inflight_transfer_alone():
    async with SessionLocal() as db:
        user = await _setup_user(db)
        db.add(FinancialTransaction(
            reference="PAY-RECON-2", user_id=user.id,
            type=TxnType.beneficiary_transfer, status=TxnStatus.pending,
            amount_minor=50_000_00, provider_reference="tr_recon_2",
            created_at=utcnow() - timedelta(hours=1),
        ))
        await db.commit()

    result = await reconcile_transfers(provider=_ReconcileProvider(status="Processing"))
    assert result == {"checked": 1, "settled": 0}

    async with SessionLocal() as db:
        txn = (await db.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.reference == "PAY-RECON-2"
            )
        )).scalar_one()
        assert txn.status == TxnStatus.pending


async def test_upcoming_split_reminder_notifies_once():
    tomorrow_day = (utcnow() + timedelta(days=1)).day
    async with SessionLocal() as db:
        user = await _setup_user(db, expected_day=tomorrow_day)
        await db.commit()
        user_id = user.id

    first = await upcoming_split_reminder()
    second = await upcoming_split_reminder()

    assert first["notified"] == ["p@example.com"]
    assert second["notified"] == [], "same-day re-run must not double-notify"

    async with SessionLocal() as db:
        notes = (await db.execute(
            select(Notification).where(
                Notification.user_id == user_id,
                Notification.type == "split_upcoming",
            )
        )).scalars().all()
        assert len(notes) == 1
