"""Split execution: preview, Run Now, history, breakdown (FR-18..FR-20)."""

from __future__ import annotations

from datetime import date

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.hepaid import HePaidAdapter
from app.api.deps import require_kyc, require_verified
from app.db import get_db
from app.models import (
    Beneficiary,
    DestinationType,
    ExecutionTrigger,
    FinancialTransaction,
    RuleExecution,
    RuleMethod,
    RuleStatus,
    SplitExecution,
    SplitRule,
    User,
    Wallet,
)
from app.core.money import percent_of
from app.services.split_engine import execute_split

router = APIRouter(prefix="/splits", tags=["splits"])
logger = structlog.get_logger("splits")


async def _ordered_active_rules(db: AsyncSession, user_id: str) -> list[SplitRule]:
    return (
        await db.execute(
            select(SplitRule)
            .where(SplitRule.user_id == user_id, SplitRule.status == RuleStatus.active)
            .order_by(SplitRule.priority.asc(), SplitRule.created_at.asc())
        )
    ).scalars().all()


async def _preview_rows(
    db: AsyncSession, user: User, available: int, base: int
) -> list[dict]:
    """Dry-run of the engine logic for the Run Now review screen (FR-18)."""
    from app.services.ledger import salary_balance

    rows: list[dict] = []
    remaining = available
    for rule in await _ordered_active_rules(db, user.id):
        requested = (
            rule.amount_minor
            if rule.method == RuleMethod.fixed
            else percent_of(base, rule.percent_bps)
        )
        if rule.destination_type == DestinationType.wallet:
            dest = (
                await db.execute(select(Wallet).where(Wallet.id == rule.destination_id))
            ).scalar_one_or_none()
        else:
            dest = (
                await db.execute(
                    select(Beneficiary).where(Beneficiary.id == rule.destination_id)
                )
            ).scalar_one_or_none()
        if dest is None:
            outcome, reason = "failed", "Destination no longer exists"
        elif requested > remaining:
            outcome = "skipped"
            reason = f"Insufficient funds (need ₦{requested // 100:,}, have ₦{remaining // 100:,})"
        else:
            outcome, reason = "will_run", None
            remaining -= requested
        rows.append(
            {
                "rule_id": rule.id,
                "rule_name": rule.name,
                "destination": dest.name if dest else None,
                "destination_type": rule.destination_type.value,
                "priority": rule.priority,
                "method": rule.method.value,
                "requested_minor": requested,
                "outcome": outcome,
                "reason": reason,
            }
        )
    return rows


class RunResponse(BaseModel):
    execution_id: str
    reference: str
    status: str
    allocated_wallets_minor: int
    transferred_beneficiaries_minor: int
    remaining_minor: int


@router.get("/preview", summary="Dry run for Run Now confirmation (FR-18)")
async def preview(
    user: User = Depends(require_kyc),
    db: AsyncSession = Depends(get_db),
):
    from app.services.ledger import salary_balance

    available = await salary_balance(db, user.id)
    rows = await _preview_rows(db, user, available, available)
    return {
        "available_minor": available,
        "base_amount_minor": available,
        "rules": rows,
        "total_requested_minor": sum(
            r["requested_minor"] for r in rows if r["outcome"] == "will_run"
        ),
    }


@router.post("/run", response_model=RunResponse, summary="Manual Run Now (FR-18)")
async def run_now(
    user: User = Depends(require_kyc),
    db: AsyncSession = Depends(get_db),
):
    from app.services.ledger import salary_balance

    available = await salary_balance(db, user.id)
    if available <= 0:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "NO_FUNDS",
                "message": "No unallocated salary is available to split.",
            },
        )
    provider = HePaidAdapter()
    try:
        execution = await execute_split(
            db,
            user_id=user.id,
            trigger=ExecutionTrigger.manual,
            base_amount_minor=available,
            provider=provider,
        )
        await db.commit()
    finally:
        await provider.aclose()
    return RunResponse(
        execution_id=execution.id,
        reference=execution.reference,
        status=execution.status.value,
        allocated_wallets_minor=execution.allocated_wallets_minor,
        transferred_beneficiaries_minor=execution.transferred_beneficiaries_minor,
        remaining_minor=execution.remaining_minor,
    )


@router.get("")
async def history(
    limit: int = Query(20, ge=1, le=100),
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(SplitExecution)
            .where(SplitExecution.user_id == user.id)
            .order_by(SplitExecution.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return {
        "executions": [
            {
                "id": e.id,
                "reference": e.reference,
                "trigger": e.trigger.value,
                "pay_cycle": e.pay_cycle,
                "status": e.status.value,
                "salary_amount_minor": e.salary_amount_minor,
                "allocated_wallets_minor": e.allocated_wallets_minor,
                "transferred_beneficiaries_minor": e.transferred_beneficiaries_minor,
                "remaining_minor": e.remaining_minor,
                "created_at": e.created_at,
                "completed_at": e.completed_at,
            }
            for e in rows
        ]
    }


@router.get("/next", summary="Next expected split date (FR-08)")
async def next_split(user: User = Depends(require_verified)):
    day = user.expected_salary_day
    if day is None:
        return {"next_salary_date": None, "next_split_date": None}
    today = date.today()
    month = today.month
    year = today.year
    candidate = date(year, month, min(day, 31)) if month <= 12 else None
    # next occurrence of `day` (clamped to month length)
    if candidate is None or candidate < today:
        month += 1
        year += month // 13
        month = (month - 1) % 12 + 1
        candidate = date(year, month, min(day, 31))
    return {
        "next_salary_date": candidate.isoformat(),
        "next_split_date": candidate.isoformat(),
        "expected_day": day,
    }


@router.get("/{execution_id}", summary="Execution breakdown (FR-20)")
async def execution_detail(
    execution_id: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    e = (
        await db.execute(
            select(SplitExecution).where(
                SplitExecution.id == execution_id, SplitExecution.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if e is None:
        raise HTTPException(status_code=404, detail="Execution not found")
    rexecs = (
        await db.execute(
            select(RuleExecution)
            .where(RuleExecution.execution_id == e.id)
            .order_by(RuleExecution.priority)
        )
    ).scalars().all()
    txns = (
        await db.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.split_execution_id == e.id
            )
        )
    ).scalars().all()
    txn_by_rule = {t.rule_id: t for t in txns if t.rule_id}
    return {
        "id": e.id,
        "reference": e.reference,
        "trigger": e.trigger.value,
        "pay_cycle": e.pay_cycle,
        "status": e.status.value,
        "salary_amount_minor": e.salary_amount_minor,
        "allocated_wallets_minor": e.allocated_wallets_minor,
        "transferred_beneficiaries_minor": e.transferred_beneficiaries_minor,
        "remaining_minor": e.remaining_minor,
        "created_at": e.created_at,
        "completed_at": e.completed_at,
        "rules": [
            {
                "rule_id": r.rule_id,
                "name": r.rule_snapshot.get("name"),
                "priority": r.priority,
                "requested_minor": r.requested_minor,
                "allocated_minor": r.allocated_minor,
                "available_minor": r.available_minor,
                "status": r.status.value,
                "reason": r.reason,
                "transaction": (
                    {
                        "reference": txn_by_rule[r.rule_id].reference,
                        "status": txn_by_rule[r.rule_id].status.value,
                    }
                    if r.rule_id in txn_by_rule
                    else None
                ),
            }
            for r in rexecs
        ],
    }
