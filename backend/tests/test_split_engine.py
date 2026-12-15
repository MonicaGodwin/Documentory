"""Split engine correctness — the graded core (FR-14..FR-20, §9.2)."""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.adapters.base import ProviderError, TransferResult
from app.db import Base, SessionLocal, engine
from app.models import (
    Beneficiary,
    DestinationType,
    EntryDirection,
    ExecutionStatus,
    ExecutionTrigger,
    FinancialTransaction,
    LedgerAccountKind,
    LedgerEntry,
    RuleExecution,
    RuleMethod,
    RuleStatus,
    SplitExecution,
    SplitRule,
    TxnType,
    User,
    Wallet,
)
from app.services import ledger
from app.services.split_engine import execute_split


class FakeProvider:
    """PaymentProvider test double: scripted per-call behaviour."""

    def __init__(self, behaviour: str = "succeed"):
        self.behaviour = behaviour
        self.calls: list[dict] = []

    async def create_transfer(self, **kwargs) -> TransferResult:
        self.calls.append(kwargs)
        if self.behaviour == "succeed":
            return TransferResult(provider_reference=f"tr_{len(self.calls)}",
                                  status="Succeeded", amount_minor=kwargs["amount_minor"])
        if self.behaviour == "timeout":
            raise ProviderError("timeout", retryable=True)
        return TransferResult(provider_reference=f"tr_{len(self.calls)}",
                              status="Failed", amount_minor=kwargs["amount_minor"],
                              failure_reason="invalid account")

    async def resolve_account(self, **kwargs):  # pragma: no cover
        raise NotImplementedError

    async def create_virtual_account(self, **kwargs):  # pragma: no cover
        raise NotImplementedError

    async def get_transfer(self, provider_reference: str):  # pragma: no cover
        raise NotImplementedError

    def verify_webhook_signature(self, raw_body: bytes, header: str) -> bool:
        return True


@pytest_asyncio.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


async def setup_user_with_salary(session, amount_minor: int) -> User:
    user = User(first_name="Paul", last_name="Clarke", email="p@example.com",
                password_hash="x", email_verified=True)
    session.add(user)
    await session.flush()
    salary_acct = await ledger.get_or_create_account(
        session, kind=LedgerAccountKind.salary, name="Salary", user_id=user.id
    )
    src = await ledger.get_or_create_account(
        session, kind=LedgerAccountKind.external_in, name="External"
    )
    await ledger.post_transaction(
        session,
        reference="PAY-TEST-SALARY",
        user_id=user.id,
        txn_type=TxnType.salary_received,
        amount_minor=amount_minor,
        entries=[
            (salary_acct.id, EntryDirection.debit, amount_minor),
            (src.id, EntryDirection.credit, amount_minor),
        ],
    )
    await session.commit()
    return user


async def add_wallet_rule(session, user, *, name, amount_minor=None, percent_bps=None,
                          priority=1) -> Wallet:
    wallet = Wallet(user_id=user.id, name=name, category="savings")  # type: ignore[arg-type]
    session.add(wallet)
    await session.flush()
    session.add(SplitRule(
        user_id=user.id, name=f"rule-{name}", destination_type=DestinationType.wallet,
        destination_id=wallet.id,
        method=RuleMethod.fixed if amount_minor else RuleMethod.percentage,
        amount_minor=amount_minor, percent_bps=percent_bps, priority=priority,
        status=RuleStatus.active,
    ))
    await session.flush()
    return wallet


async def add_beneficiary_rule(session, user, *, name="Mum", amount_minor,
                               priority=1) -> Beneficiary:
    b = Beneficiary(user_id=user.id, name=name, category="family",  # type: ignore[arg-type]
                    bank_code="058", bank_name="GTBank",
                    account_number="0123456789", account_name="MUM NAME")
    session.add(b)
    await session.flush()
    session.add(SplitRule(
        user_id=user.id, name=f"rule-{name}", destination_type=DestinationType.beneficiary,
        destination_id=b.id, method=RuleMethod.fixed, amount_minor=amount_minor,
        percent_bps=None, priority=priority, status=RuleStatus.active,
    ))
    await session.flush()
    return b


async def journal_sums(session) -> tuple[int, int]:
    debits = func.coalesce(func.sum(case_debits()), 0)
    credits = func.coalesce(func.sum(case_credits()), 0)
    return tuple(int(x) for x in (await session.execute(
        select(debits, credits))).one())


def case_debits():
    from sqlalchemy import case
    return case((LedgerEntry.direction == EntryDirection.debit,
                 LedgerEntry.amount_minor), else_=0)


def case_credits():
    from sqlalchemy import case
    return case((LedgerEntry.direction == EntryDirection.credit,
                 LedgerEntry.amount_minor), else_=0)


@pytest.mark.asyncio
async def test_full_success_split():
    """850k salary: 20% wallet, 50k beneficiary, 10% wallet — all succeed."""
    async with SessionLocal() as session:
        user = await setup_user_with_salary(session, 85_000_000)
        await add_wallet_rule(session, user, name="Emergency", percent_bps=2000, priority=1)
        await add_beneficiary_rule(session, user, amount_minor=5_000_000, priority=2)
        await add_wallet_rule(session, user, name="Rent", percent_bps=1000, priority=3)
        await session.commit()

        provider = FakeProvider("succeed")
        ex = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.automatic,
            base_amount_minor=85_000_000, provider=provider,
        )
        await session.commit()

        assert ex.status == ExecutionStatus.successful
        assert ex.allocated_wallets_minor == 17_000_000 + 8_500_000
        assert ex.transferred_beneficiaries_minor == 5_000_000
        assert ex.remaining_minor == 85_000_000 - 17_000_000 - 5_000_000 - 8_500_000

        bal = await ledger.salary_balance(session, user.id)
        assert bal == ex.remaining_minor
        d, c = await journal_sums(session)
        assert d == c  # ledger balanced
        assert len(provider.calls) == 1
        assert provider.calls[0]["idempotency_key"].startswith("transfer:")


@pytest.mark.asyncio
async def test_percentage_base_is_original_salary():
    """50% + 50% each compute off the ORIGINAL amount, not the remainder (FR-15)."""
    async with SessionLocal() as session:
        user = await setup_user_with_salary(session, 10_000_000)  # ₦100,000
        await add_wallet_rule(session, user, name="A", percent_bps=5000, priority=1)
        await add_wallet_rule(session, user, name="B", percent_bps=5000, priority=2)
        await session.commit()

        ex = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.manual,
            base_amount_minor=10_000_000,
        )
        await session.commit()
        assert ex.allocated_wallets_minor == 5_000_000 + 5_000_000
        assert ex.status == ExecutionStatus.successful


@pytest.mark.asyncio
async def test_insufficient_funds_skips_and_continues():
    """Fixed rule skipped in full when short; later smaller rule still runs (FR-19)."""
    async with SessionLocal() as session:
        user = await setup_user_with_salary(session, 6_000_000)  # ₦60,000
        await add_wallet_rule(session, user, name="Big", amount_minor=10_000_000, priority=1)
        await add_wallet_rule(session, user, name="Small", amount_minor=4_000_000, priority=2)
        await session.commit()

        ex = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.manual,
            base_amount_minor=6_000_000,
        )
        await session.commit()
        assert ex.status == ExecutionStatus.partially_completed
        assert ex.allocated_wallets_minor == 4_000_000
        assert ex.remaining_minor == 2_000_000

        rexecs = (await session.execute(select(RuleExecution))).scalars().all()
        big = next(r for r in rexecs if r.rule_snapshot["name"] == "rule-Big")
        assert big.status.value == "skipped_insufficient_funds"
        assert "Insufficient Funds" in big.reason
        assert big.requested_minor == 10_000_000
        assert big.available_minor == 6_000_000


@pytest.mark.asyncio
async def test_over_allocation_impossible():
    """Total allocations never exceed salary — sum(requested) > salary case."""
    async with SessionLocal() as session:
        user = await setup_user_with_salary(session, 5_000_000)
        for i in range(4):
            await add_wallet_rule(session, user, name=f"W{i}",
                                  amount_minor=3_000_000, priority=i + 1)
        await session.commit()

        ex = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.manual,
            base_amount_minor=5_000_000,
        )
        await session.commit()
        # Fixed rules never partially fill: first ₦30k rule succeeds, the rest skip —
        # total allocated can never exceed the ₦50k salary (FR-15/FR-19).
        assert ex.allocated_wallets_minor == 3_000_000
        assert ex.remaining_minor == 2_000_000
        assert ex.allocated_wallets_minor <= 5_000_000
        assert await ledger.salary_balance(session, user.id) == 2_000_000
        d, c = await journal_sums(session)
        assert d == c


@pytest.mark.asyncio
async def test_automatic_run_never_duplicates():
    """Same pay cycle cannot run twice (FR-18) — DB-unique, engine returns existing."""
    async with SessionLocal() as session:
        user = await setup_user_with_salary(session, 85_000_000)
        await add_wallet_rule(session, user, name="E", percent_bps=1000, priority=1)
        await session.commit()

        ex1 = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.automatic,
            base_amount_minor=85_000_000, pay_cycle="2026-12",
        )
        await session.commit()
        # second attempt: funds already moved, must NOT allocate again
        ex2 = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.automatic,
            base_amount_minor=85_000_000, pay_cycle="2026-12",
        )
        assert ex2.id == ex1.id
        count = (await session.execute(
            select(func.count()).select_from(SplitExecution)
        )).scalar()
        assert count == 1
        # wallet received money exactly once
        bal = await ledger.salary_balance(session, user.id)
        assert bal == 85_000_000 - 8_500_000


@pytest.mark.asyncio
async def test_failed_transfer_refunds_and_marks_failed():
    async with SessionLocal() as session:
        user = await setup_user_with_salary(session, 10_000_000)
        await add_beneficiary_rule(session, user, amount_minor=4_000_000, priority=1)
        await session.commit()

        ex = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.manual,
            base_amount_minor=10_000_000, provider=FakeProvider("reject"),
        )
        await session.commit()
        assert ex.status == ExecutionStatus.failed
        # failed transfer must NOT leave a permanent deduction (FR-28)
        assert await ledger.salary_balance(session, user.id) == 10_000_000
        assert ex.remaining_minor == 10_000_000


@pytest.mark.asyncio
async def test_provider_timeout_keeps_pending_and_reserves_funds():
    async with SessionLocal() as session:
        user = await setup_user_with_salary(session, 10_000_000)
        await add_beneficiary_rule(session, user, amount_minor=4_000_000, priority=1)
        await session.commit()

        ex = await execute_split(
            session, user_id=user.id, trigger=ExecutionTrigger.manual,
            base_amount_minor=10_000_000, provider=FakeProvider("timeout"),
        )
        await session.commit()
        # unknown outcome → pending, funds reserved (not re-allocatable)
        assert ex.status == ExecutionStatus.pending
        assert await ledger.salary_balance(session, user.id) == 6_000_000
        txn = (await session.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.split_execution_id == ex.id)
        )).scalars().first()
        assert txn.status.value == "pending"
        assert txn.idempotency_key  # safe retry key exists (FR-28)
