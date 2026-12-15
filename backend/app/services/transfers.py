"""Settlement of in-flight beneficiary transfers from provider verdicts.

Shared by the webhook receiver (`routes/webhooks.py`) and the scheduler's
reconcile job (`services/scheduler.py`) so both paths apply identical ledger
and notification rules (FR-18 reconcile, FR-28 no wrong permanent deductions).
"""

from __future__ import annotations

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    EntryDirection,
    FinancialTransaction,
    LedgerAccountKind,
    TxnStatus,
    User,
)
from app.services import ledger
from app.services.email import Email, send_email
from app.services.notifications import notify

logger = structlog.get_logger("transfers")

_FINAL = (TxnStatus.success, TxnStatus.failed, TxnStatus.reversed)


async def settle_transfer(
    db: AsyncSession,
    *,
    provider_ref: str,
    status: str,
    amount_minor: int | None = None,
    failure_reason: str | None = None,
    source: str = "webhook",
) -> FinancialTransaction | None:
    """Apply a provider verdict (Succeeded/Failed/Reversed) to a pending transfer.

    Idempotent: already-final transactions are left untouched (duplicate or
    out-of-order events never double-post the ledger). Caller commits.
    Returns the settled transaction, or None if it could not be found.
    """
    status_str = (status or "").lower()
    if not provider_ref or status_str not in ("succeeded", "failed", "reversed"):
        return None

    txn = (
        await db.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.provider_reference == provider_ref
            )
        )
    ).scalar_one_or_none()
    if txn is None:
        # webhook payloads may carry our own reference instead of the provider id
        txn = (
            await db.execute(
                select(FinancialTransaction).where(
                    FinancialTransaction.reference == provider_ref
                )
            )
        ).scalar_one_or_none()
    if txn is None:
        logger.warning("transfer.unknown", provider_ref=provider_ref, source=source)
        return None
    if txn.status in _FINAL:
        logger.info("transfer.already_final", reference=txn.reference, source=source)
        return txn

    amount = int(amount_minor or txn.amount_minor)
    salary_acct = await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.salary, name="Salary account", user_id=txn.user_id
    )
    clearing = await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.clearing, name="Clearing"
    )
    external_out = await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.external_out, name="External payouts"
    )
    user = (await db.execute(select(User).where(User.id == txn.user_id))).scalar_one()

    if status_str == "succeeded":
        txn.status = TxnStatus.success
        await ledger.append_entries(
            db,
            txn,
            [
                (external_out.id, EntryDirection.debit, amount),
                (clearing.id, EntryDirection.credit, amount),
            ],
        )
        await notify(
            db, user=user, type="transfer_success",
            title="Transfer delivered",
            body=f"₦{amount // 100:,} to {txn.description or 'beneficiary'} succeeded.",
            data={"reference": txn.reference},
        )
    elif status_str == "failed":
        txn.status = TxnStatus.failed
        txn.failure_reason = failure_reason or "Transfer failed"
        # refund: clearing → salary (never leave a wrong permanent deduction)
        await ledger.append_entries(
            db,
            txn,
            [
                (salary_acct.id, EntryDirection.debit, amount),
                (clearing.id, EntryDirection.credit, amount),
            ],
        )
        await notify(
            db, user=user, type="transfer_failed",
            title="Transfer failed",
            body=(
                f"₦{amount // 100:,} to {txn.description or 'beneficiary'} failed — "
                "the funds are back in your salary account."
            ),
            data={"reference": txn.reference},
        )
        send_email(
            Email(
                to=user.email,
                subject="PaySplit — transfer failed",
                text=(
                    f"Hi {user.first_name},\n\nYour transfer {txn.reference} "
                    f"failed: {txn.failure_reason}\n\nFunds have been returned to "
                    "your salary account.\n\n— PaySplit"
                ),
            )
        )
    elif status_str == "reversed":
        txn.status = TxnStatus.reversed
        # money came back from the beneficiary: external_out → salary
        await ledger.append_entries(
            db,
            txn,
            [
                (salary_acct.id, EntryDirection.debit, amount),
                (external_out.id, EntryDirection.credit, amount),
            ],
        )
        await notify(
            db, user=user, type="transfer_reversed",
            title="Transfer reversed",
            body=f"₦{amount // 100:,} ({txn.reference}) was reversed by the receiving bank.",
            data={"reference": txn.reference},
        )

    logger.info(
        "transfer.settled", reference=txn.reference, status=txn.status.value,
        source=source,
    )
    return txn
