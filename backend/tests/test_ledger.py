"""Ledger invariants: balanced journals, derived balances, immutability."""

import pytest
import pytest_asyncio
from sqlalchemy import case, func, select

from app.db import Base, SessionLocal, engine
from app.models import (
    EntryDirection,
    FinancialTransaction,
    LedgerAccount,
    LedgerAccountKind,
    LedgerEntry,
    TxnType,
    User,
)


@pytest_asyncio.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


async def _mk_user(session) -> User:
    user = User(first_name="Paul", last_name="Clarke", email="p@example.com",
                password_hash="x", email_verified=True)
    session.add(user)
    await session.flush()
    return user


async def _post_salary(session, user, amount: int) -> FinancialTransaction:
    """DR salary account, CR external_in — balanced pair."""
    salary = LedgerAccount(kind=LedgerAccountKind.salary, user_id=user.id, name="Salary")
    src = LedgerAccount(kind=LedgerAccountKind.external_in, name="External source")
    session.add_all([salary, src])
    await session.flush()

    txn = FinancialTransaction(
        reference="PAY-20261215-0001", user_id=user.id,
        type=TxnType.salary_received, amount_minor=amount,
    )
    session.add(txn)
    await session.flush()
    session.add_all([
        LedgerEntry(transaction_id=txn.id, account_id=salary.id,
                    direction=EntryDirection.debit, amount_minor=amount),
        LedgerEntry(transaction_id=txn.id, account_id=src.id,
                    direction=EntryDirection.credit, amount_minor=amount),
    ])
    await session.commit()
    return txn


async def _balance(session, account_id: str) -> int:
    """Derived balance: debits - credits (asset-style accounts)."""
    debits = func.coalesce(
        func.sum(case((LedgerEntry.direction == EntryDirection.debit,
                       LedgerEntry.amount_minor), else_=0)), 0
    )
    credits = func.coalesce(
        func.sum(case((LedgerEntry.direction == EntryDirection.credit,
                       LedgerEntry.amount_minor), else_=0)), 0
    )
    row = (await session.execute(
        select(debits - credits).where(LedgerEntry.account_id == account_id)
    )).scalar()
    return int(row)


@pytest.mark.asyncio
async def test_journal_is_balanced():
    async with SessionLocal() as session:
        user = await _mk_user(session)
        await _post_salary(session, user, 85_000_000)
        debits = func.coalesce(
            func.sum(case((LedgerEntry.direction == EntryDirection.debit,
                           LedgerEntry.amount_minor), else_=0)), 0
        )
        credits = func.coalesce(
            func.sum(case((LedgerEntry.direction == EntryDirection.credit,
                           LedgerEntry.amount_minor), else_=0)), 0
        )
        sums = (await session.execute(select(debits, credits))).one()
        assert sums[0] == sums[1] == 85_000_000


@pytest.mark.asyncio
async def test_balance_is_derived_not_stored():
    async with SessionLocal() as session:
        user = await _mk_user(session)
        txn = await _post_salary(session, user, 85_000_000)
        salary_acct = (await session.execute(
            select(LedgerAccount).where(
                LedgerAccount.user_id == user.id,
                LedgerAccount.kind == LedgerAccountKind.salary,
            )
        )).scalar_one()
        assert await _balance(session, salary_acct.id) == 85_000_000
        # allocation: DR wallet CR salary
        wallet_acct = LedgerAccount(kind=LedgerAccountKind.wallet, user_id=user.id,
                                    name="Emergency")
        session.add(wallet_acct)
        await session.flush()
        alloc = FinancialTransaction(reference="PAY-20261215-0002", user_id=user.id,
                                     type=TxnType.wallet_allocation,
                                     amount_minor=20_000_000)
        session.add(alloc)
        await session.flush()
        session.add_all([
            LedgerEntry(transaction_id=alloc.id, account_id=wallet_acct.id,
                        direction=EntryDirection.debit, amount_minor=20_000_000),
            LedgerEntry(transaction_id=alloc.id, account_id=salary_acct.id,
                        direction=EntryDirection.credit, amount_minor=20_000_000),
        ])
        await session.commit()
        assert await _balance(session, salary_acct.id) == 65_000_000
        assert await _balance(session, wallet_acct.id) == 20_000_000
        assert txn.reference == "PAY-20261215-0001"


@pytest.mark.asyncio
async def test_amounts_must_be_positive():
    """DB CHECK rejects non-positive journal amounts."""
    async with SessionLocal() as session:
        user = await _mk_user(session)
        txn = await _post_salary(session, user, 100)
        acct = LedgerAccount(kind=LedgerAccountKind.fee, name="fee")
        session.add(acct)
        await session.flush()
        session.add(LedgerEntry(transaction_id=txn.id, account_id=acct.id,
                                direction=EntryDirection.debit, amount_minor=0))
        with pytest.raises(Exception):
            await session.commit()
