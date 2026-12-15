"""HePaid webhook receiver — signature-verified, replay-safe, async-status driven.

Flow (FR-27/FR-28):
  1. Verify HePaid-Signature over raw bytes (HMAC-SHA256, 5-min tolerance).
  2. Dedupe on event id (unique column — retries share the id).
  3. Dispatch: salary credits trigger the split; transfer outcomes settle ledger.
  4. Answer 2xx fast; slow work happens inline here but after dedupe commit.
"""

from __future__ import annotations

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.hepaid import HePaidAdapter
from app.db import SessionLocal, get_db
from app.models import (
    EntryDirection,
    ExecutionTrigger,
    FinancialTransaction,
    LedgerAccountKind,
    TxnStatus,
    TxnType,
    User,
    VirtualAccount,
    WebhookEvent,
)
from app.services import ledger
from app.services.email import Email, send_email
from app.services.notifications import notify
from app.services.split_engine import execute_split
from app.services.transfers import settle_transfer

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = structlog.get_logger("webhooks")

hepaid = HePaidAdapter()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@router.post("/hepaid")
async def hepaid_webhook(request: Request) -> Response:
    raw = await request.body()
    signature = request.headers.get("HePaid-Signature", "")
    if not hepaid.verify_webhook_signature(raw, signature):
        logger.warning("webhook.bad_signature")
        raise HTTPException(status_code=400, detail="Invalid signature")

    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON") from exc

    event_id = payload.get("id") or request.headers.get("HePaid-Event-Id")
    event_type = payload.get("type") or request.headers.get("HePaid-Event-Type", "")
    if not event_id:
        raise HTTPException(status_code=400, detail="Missing event id")

    async with SessionLocal() as db:
        # --- dedupe: same event id never processed twice ---
        record = WebhookEvent(
            event_id=event_id,
            event_type=event_type,
            payload=payload,
            status="received",
        )
        db.add(record)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            logger.info("webhook.duplicate", event_id=event_id)
            return Response(content='{"duplicate": true}', media_type="application/json")

        try:
            await _dispatch(db, event_type, payload.get("data") or {})
            record.status = "processed"
            record.processed_at = _utcnow()
            await db.commit()
        except Exception as exc:  # noqa: BLE001 — record failure, let HePaid retry
            record.status = "error"
            record.error = str(exc)[:500]
            await db.commit()
            logger.error("webhook.dispatch_failed", event_type=event_type,
                         error=str(exc)[:300])
            raise HTTPException(status_code=500, detail="Dispatch failed") from exc

    return Response(content='{"received": true}', media_type="application/json")


async def _dispatch(db: AsyncSession, event_type: str, data: dict) -> None:
    if event_type == "virtual_account.credited":
        await _handle_salary_credit(db, data)
    elif event_type in ("transfer.succeeded", "transfer.failed", "transfer.reversed"):
        await _handle_transfer(db, event_type, data)
    elif event_type == "ping":
        logger.info("webhook.ping")
    else:
        logger.info("webhook.ignored", event_type=event_type)


async def _handle_salary_credit(db: AsyncSession, data: dict) -> None:
    """Incoming salary → post ledger credit → run the split for this cycle (FR-18)."""
    account_number = str(
        (data.get("account") or {}).get("accountNumber")
        or data.get("accountNumber") or ""
    )
    amount = int(data.get("amount") or data.get("amountPaid") or 0)
    provider_ref = str(data.get("id") or data.get("reference") or "")
    if not account_number or amount <= 0:
        logger.warning("webhook.credit_malformed", data_keys=list(data.keys()))
        return

    va = (
        await db.execute(
            select(VirtualAccount).where(VirtualAccount.account_number == account_number)
        )
    ).scalar_one_or_none()
    if va is None:
        logger.warning("webhook.credit_unknown_account", account_number=account_number)
        return
    user = (await db.execute(select(User).where(User.id == va.user_id))).scalar_one()

    # replay-safe: one salary txn per provider event reference
    existing = (
        await db.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.provider_reference == provider_ref,
                FinancialTransaction.type.in_(
                    [TxnType.salary_received, TxnType.admin_payin]
                ),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        logger.info("webhook.credit_already_posted", provider_ref=provider_ref)
        return

    salary_acct = await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.salary, name="Salary account", user_id=user.id
    )
    source = await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.external_in, name="External source"
    )
    from app.services.split_engine import make_reference

    txn = await ledger.post_transaction(
        db,
        reference=await make_reference(db),
        user_id=user.id,
        txn_type=TxnType.salary_received,
        amount_minor=amount,
        entries=[
            (salary_acct.id, EntryDirection.debit, amount),
            (source.id, EntryDirection.credit, amount),
        ],
        status=TxnStatus.success,
        description="Salary received",
        category="Salary",
        provider="hepaid",
        provider_reference=provider_ref,
    )

    await notify(
        db,
        user=user,
        type="salary_received",
        title="Salary received",
        body=f"₦{amount // 100:,} landed in your salary account. Splitting now…",
        data={"reference": txn.reference},
    )

    # Confirm any initiated admin pay-ins for this user (FR-32 run history)
    from app.models import AdminPayin, PayinStatus
    from datetime import datetime, timezone as _tz

    pending_payins = (
        await db.execute(
            select(AdminPayin).where(
                AdminPayin.user_id == user.id,
                AdminPayin.status == PayinStatus.initiated,
            )
        )
    ).scalars().all()
    for p in pending_payins:
        p.status = PayinStatus.confirmed
        p.provider_reference = provider_ref
        p.confirmed_at = datetime.now(_tz.utc)

    # Trigger the automatic split for this pay cycle (DB-unique: never double-runs)
    from app.adapters.hepaid import HePaidAdapter as _HP

    provider = _HP()
    try:
        execution = await execute_split(
            db,
            user_id=user.id,
            trigger=ExecutionTrigger.automatic,
            base_amount_minor=amount,
            provider=provider,
            salary_txn_id=txn.id,
        )
        for p in pending_payins:
            p.execution_id = execution.id
    finally:
        await provider.aclose()
    await db.commit()
    logger.info("webhook.salary_split_done", user_id=user.id, amount=amount)


async def _handle_transfer(db: AsyncSession, event_type: str, data: dict) -> None:
    """Settle an in-flight beneficiary transfer from the provider's verdict.

    Delegates to `services.transfers.settle_transfer` — the same code path the
    scheduler's reconcile job uses, so webhook and poll verdicts behave alike.
    """
    status = str(data.get("status") or event_type.split(".")[-1])
    await settle_transfer(
        db,
        provider_ref=str(data.get("id") or data.get("reference") or ""),
        status=status,
        amount_minor=int(data["amount"]) if data.get("amount") else None,
        failure_reason=str(data.get("failureReason") or "") or None,
        source="webhook",
    )
