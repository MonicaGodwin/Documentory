"""Dashboard summary — FR-21: everything derived from the ledger."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_verified
from app.db import get_db
from app.models import (
    DestinationType,
    ExecutionStatus,
    FinancialTransaction,
    RuleStatus,
    SplitExecution,
    SplitRule,
    TxnStatus,
    TxnType,
    User,
    VirtualAccount,
    Wallet,
    WalletCategory,
)
from app.services import ledger
from app.services.split_engine import current_pay_cycle

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def dashboard(
    user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    salary = await ledger.salary_balance(db, user.id)

    # total allocated across active rules (display figure)
    rules = (
        await db.execute(
            select(SplitRule).where(
                SplitRule.user_id == user.id, SplitRule.status == RuleStatus.active
            )
        )
    ).scalars().all()
    from app.core.money import percent_of

    baseline = salary  # display: current available as the working baseline
    allocation_total = sum(
        r.amount_minor
        if r.method.value == "fixed"
        else percent_of(max(baseline, 1), r.percent_bps)
        for r in rules
    )

    wallets = (
        await db.execute(select(Wallet).where(Wallet.user_id == user.id))
    ).scalars().all()
    wallet_total = 0
    wallet_rows = []
    for w in wallets:
        acct_bal = 0
        from app.models import LedgerAccount
        acct = (
            await db.execute(
                select(LedgerAccount).where(LedgerAccount.wallet_id == w.id)
            )
        ).scalar_one_or_none()
        if acct:
            acct_bal = await ledger.balance_of(db, acct.id)
        wallet_total += acct_bal
        wallet_rows.append(
            {
                "id": w.id,
                "name": w.name,
                "category": w.category.value,
                "balance_minor": acct_bal,
                "target_amount_minor": w.target_amount_minor,
                "accent_color": w.accent_color,
            }
        )

    # partition donut: wallets / beneficiaries (this cycle) / remaining
    cycle = current_pay_cycle()
    exec_row = (
        await db.execute(
            select(SplitExecution)
            .where(
                SplitExecution.user_id == user.id,
                SplitExecution.pay_cycle == cycle,
            )
            .order_by(SplitExecution.created_at.desc())
            .limit(1)
        )
    ).scalars().first()
    to_wallets = exec_row.allocated_wallets_minor if exec_row else 0
    to_beneficiaries = exec_row.transferred_beneficiaries_minor if exec_row else 0

    recent = (
        await db.execute(
            select(FinancialTransaction)
            .where(FinancialTransaction.user_id == user.id)
            .order_by(FinancialTransaction.created_at.desc())
            .limit(8)
        )
    ).scalars().all()

    va = (
        await db.execute(select(VirtualAccount).where(VirtualAccount.user_id == user.id))
    ).scalar_one_or_none()

    # setup progress (empty-state onboarding, matches Figma 34% ring)
    steps = {
        "signup": True,
        "kyc": user.kyc_status.value == "approved",
        "salary_source": bool(user.expected_salary_day),
        "first_rule": len(rules) > 0,
    }
    progress = round(sum(steps.values()) / len(steps) * 100)

    return {
        "salary_account": {
            "balance_minor": salary,
            "account_number": va.account_number if va else None,
            "bank_name": va.bank_name if va else None,
            "status": va.status.value if va else "not_provisioned",
        },
        "split_allocation_minor": allocation_total,
        "rule_count": len(rules),
        "wallets": {
            "total_minor": wallet_total,
            "count": len(wallets),
            "items": wallet_rows,
        },
        "next_split": None,  # filled by /splits/next on the client
        "fund_status": "funded" if salary > 0 else "unfunded",
        "partition": {
            "wallets_minor": to_wallets,
            "beneficiaries_minor": to_beneficiaries,
            "remaining_minor": salary,
        },
        "recent_activity": [
            {
                "reference": t.reference,
                "type": t.type.value,
                "status": t.status.value,
                "amount_minor": t.amount_minor,
                "description": t.description,
                "category": t.category,
                "created_at": t.created_at,
            }
            for t in recent
        ],
        "setup": {"progress_percent": progress, "steps": steps},
        "kyc_status": user.kyc_status.value,
    }
