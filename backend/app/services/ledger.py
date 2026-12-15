"""Double-entry ledger postings and derived balances.

Rules:
- Every movement = one FinancialTransaction + balanced LedgerEntry pair(s).
- Debits must equal credits for each transaction — enforced before flush.
- Balances are always derived from entries, never stored.
"""

from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    EntryDirection,
    FinancialTransaction,
    LedgerAccount,
    LedgerAccountKind,
    LedgerEntry,
    TxnStatus,
    TxnType,
)


class LedgerError(Exception):
    pass


def assert_balanced(entries: list[tuple[EntryDirection, int]]) -> None:
    debits = sum(a for d, a in entries if d == EntryDirection.debit)
    credits = sum(a for d, a in entries if d == EntryDirection.credit)
    if any(a <= 0 for _, a in entries):
        raise LedgerError("ledger amounts must be positive (kobo)")
    if debits != credits:
        raise LedgerError(f"unbalanced journal: debits={debits} credits={credits}")


async def get_or_create_account(
    session: AsyncSession,
    *,
    kind: LedgerAccountKind,
    name: str,
    user_id: str | None = None,
    wallet_id: str | None = None,
) -> LedgerAccount:
    q = select(LedgerAccount).where(LedgerAccount.kind == kind)
    if wallet_id is not None:
        q = q.where(LedgerAccount.wallet_id == wallet_id)
    elif user_id is not None:
        q = q.where(LedgerAccount.user_id == user_id, LedgerAccount.wallet_id.is_(None))
    else:
        q = q.where(LedgerAccount.user_id.is_(None), LedgerAccount.wallet_id.is_(None))
    acct = (await session.execute(q)).scalar_one_or_none()
    if acct is None:
        acct = LedgerAccount(kind=kind, name=name, user_id=user_id, wallet_id=wallet_id)
        session.add(acct)
        await session.flush()
    return acct


async def balance_of(session: AsyncSession, account_id: str) -> int:
    """Derived balance: debits − credits (asset-style)."""
    debits = func.coalesce(
        func.sum(
            case(
                (LedgerEntry.direction == EntryDirection.debit, LedgerEntry.amount_minor),
                else_=0,
            )
        ),
        0,
    )
    credits = func.coalesce(
        func.sum(
            case(
                (LedgerEntry.direction == EntryDirection.credit, LedgerEntry.amount_minor),
                else_=0,
            )
        ),
        0,
    )
    value = (
        await session.execute(
            select(debits - credits).where(LedgerEntry.account_id == account_id)
        )
    ).scalar()
    return int(value)


async def salary_balance(session: AsyncSession, user_id: str) -> int:
    acct = (
        await session.execute(
            select(LedgerAccount).where(
                LedgerAccount.user_id == user_id,
                LedgerAccount.kind == LedgerAccountKind.salary,
                LedgerAccount.wallet_id.is_(None),
            )
        )
    ).scalar_one_or_none()
    if acct is None:
        return 0
    return await balance_of(session, acct.id)


async def post_transaction(
    session: AsyncSession,
    *,
    reference: str,
    user_id: str,
    txn_type: TxnType,
    amount_minor: int,
    entries: list[tuple[str, EntryDirection, int]],  # (account_id, direction, amount)
    status: TxnStatus = TxnStatus.success,
    **txn_fields,
) -> FinancialTransaction:
    """Create a FinancialTransaction with balanced journal entries. Caller commits."""
    pairs = [(d, a) for _, d, a in entries]
    assert_balanced(pairs)
    if amount_minor <= 0:
        raise LedgerError("transaction amount must be positive")
    txn = FinancialTransaction(
        reference=reference,
        user_id=user_id,
        type=txn_type,
        status=status,
        amount_minor=amount_minor,
        **txn_fields,
    )
    session.add(txn)
    await session.flush()
    for account_id, direction, amount in entries:
        session.add(
            LedgerEntry(
                transaction_id=txn.id,
                account_id=account_id,
                direction=direction,
                amount_minor=amount,
            )
        )
    await session.flush()
    return txn


async def append_entries(
    session: AsyncSession,
    txn: FinancialTransaction,
    entries: list[tuple[str, EntryDirection, int]],
) -> None:
    """Add another balanced pair to an existing txn (e.g. transfer settlement).

    Aggregate debits==credits invariant across the txn's entries is preserved
    because we only ever append complete balanced pairs.
    """
    assert_balanced([(d, a) for _, d, a in entries])
    for account_id, direction, amount in entries:
        session.add(
            LedgerEntry(
                transaction_id=txn.id,
                account_id=account_id,
                direction=direction,
                amount_minor=amount,
            )
        )
    await session.flush()
