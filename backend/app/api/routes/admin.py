"""Admin API (FR-29..FR-33): stats, users, inspection, pay-ins, run history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin, require_verified
from app.db import get_db
from app.models import (
    AdminPayin,
    AuditLog,
    Beneficiary,
    FinancialTransaction,
    KycStatus,
    PayinStatus,
    SplitExecution,
    SplitRule,
    TxnType,
    User,
    UserRole,
    VirtualAccount,
    Wallet,
)
from app.services.crypto import mask_account

router = APIRouter(prefix="/admin", tags=["admin"])


class PayinIn(BaseModel):
    user_id: str
    amount_minor: int = Field(gt=0)


@router.get("/stats", summary="Overview cards (FR-30)")
async def stats(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar()
    verified = (
        await db.execute(
            select(func.count()).select_from(User).where(User.kyc_status == KycStatus.approved)
        )
    ).scalar()
    pending = (
        await db.execute(
            select(func.count()).select_from(User).where(
                User.kyc_status.in_([KycStatus.in_progress, KycStatus.pending_review,
                                     KycStatus.action_required])
            )
        )
    ).scalar()
    total_paid = (
        await db.execute(
            select(func.coalesce(func.sum(FinancialTransaction.amount_minor), 0)).where(
                FinancialTransaction.type.in_([TxnType.salary_received, TxnType.admin_payin]),
                FinancialTransaction.status == "success",
            )
        )
    ).scalar()
    payees = (
        await db.execute(
            select(func.count(func.distinct(FinancialTransaction.user_id))).where(
                FinancialTransaction.type.in_([TxnType.salary_received, TxnType.admin_payin]),
                FinancialTransaction.status == "success",
            )
        )
    ).scalar()
    return {
        "total_users": total_users,
        "verified_users": verified,
        "unverified_users": total_users - verified,
        "pending_verification": pending,
        "total_salary_paid_minor": int(total_paid),
        "payees": payees,
    }


@router.get("/users", summary="Searchable user list (FR-30)")
async def list_users(
    q: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    page: int = 1,
    page_size: int = 20,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    base = select(User)
    if q:
        like = f"%{q}%"
        base = base.where(
            (User.email.ilike(like))
            | (User.first_name.ilike(like))
            | (User.last_name.ilike(like))
        )
    if status_filter == "verified":
        base = base.where(User.kyc_status == KycStatus.approved)
    elif status_filter == "unverified":
        base = base.where(User.kyc_status != KycStatus.approved)

    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar()
    users = (
        await db.execute(
            base.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()

    items = []
    for u in users:
        va = (
            await db.execute(select(VirtualAccount).where(VirtualAccount.user_id == u.id))
        ).scalar_one_or_none()
        paid = (
            await db.execute(
                select(func.coalesce(func.sum(FinancialTransaction.amount_minor), 0)).where(
                    FinancialTransaction.user_id == u.id,
                    FinancialTransaction.type.in_([TxnType.salary_received, TxnType.admin_payin]),
                    FinancialTransaction.status == "success",
                )
            )
        ).scalar()
        items.append(
            {
                "id": u.id,
                "name": f"{u.first_name} {u.last_name}",
                "email": u.email,
                "country": u.country,
                "joined": u.created_at,
                "kyc_status": u.kyc_status.value,
                "kyc_method": u.kyc_method.value if u.kyc_method else None,
                "salary_account": (
                    {
                        "bank_name": va.bank_name,
                        "account_number_masked": mask_account(va.account_number or ""),
                        "status": va.status.value,
                    }
                    if va
                    else None
                ),
                "expected_salary_day": u.expected_salary_day,
                "total_paid_minor": int(paid),
                # pay-in eligibility (FR-32): verified + provisioned account
                "payin_eligible": bool(
                    u.kyc_status == KycStatus.approved
                    and va
                    and va.status.value == "active"
                    and va.account_number
                ),
            }
        )
    return {"users": items, "total": total, "page": page, "page_size": page_size}


@router.get("/users/{user_id}", summary="User detail (FR-31)")
async def user_detail(
    user_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    va = (await db.execute(select(VirtualAccount).where(VirtualAccount.user_id == u.id))).scalar_one_or_none()
    wallets = (
        await db.execute(select(Wallet).where(Wallet.user_id == u.id))
    ).scalars().all()
    beneficiaries = (
        await db.execute(select(Beneficiary).where(Beneficiary.user_id == u.id))
    ).scalars().all()
    rules = (
        await db.execute(
            select(SplitRule).where(
                SplitRule.user_id == u.id, SplitRule.status != "deleted"
            )
        )
    ).scalars().all()
    executions = (
        await db.execute(
            select(SplitExecution)
            .where(SplitExecution.user_id == u.id)
            .order_by(SplitExecution.created_at.desc())
            .limit(20)
        )
    ).scalars().all()

    return {
        "id": u.id,
        "name": f"{u.first_name} {u.last_name}",
        "email": u.email,
        "country": u.country,
        "phone": u.phone,
        "joined": u.created_at,
        "kyc_status": u.kyc_status.value,
        "kyc_method": u.kyc_method.value if u.kyc_method else None,
        "expected_salary_day": u.expected_salary_day,
        "salary_account": (
            {
                "account_number": va.account_number,
                "account_name": va.account_name,
                "bank_name": va.bank_name,
                "status": va.status.value,
            }
            if va
            else None
        ),
        "wallets": [
            {"id": w.id, "name": w.name, "category": w.category.value,
             "target_amount_minor": w.target_amount_minor}
            for w in wallets
        ],
        "beneficiaries": [
            {"id": b.id, "name": b.name, "category": b.category.value,
             "bank_name": b.bank_name,
             "account_number_masked": mask_account(b.account_number)}
            for b in beneficiaries
        ],
        "rules": [
            {"id": r.id, "name": r.name, "destination_type": r.destination_type.value,
             "method": r.method.value, "amount_minor": r.amount_minor,
             "percent_bps": r.percent_bps, "priority": r.priority,
             "status": r.status.value}
            for r in sorted(rules, key=lambda r: r.priority)
        ],
        "executions": [
            {"id": e.id, "reference": e.reference, "trigger": e.trigger.value,
             "pay_cycle": e.pay_cycle, "status": e.status.value,
             "salary_amount_minor": e.salary_amount_minor,
             "allocated_wallets_minor": e.allocated_wallets_minor,
             "transferred_beneficiaries_minor": e.transferred_beneficiaries_minor,
             "remaining_minor": e.remaining_minor, "created_at": e.created_at}
            for e in executions
        ],
        "payin_eligible": bool(
            u.kyc_status == KycStatus.approved and va and va.status.value == "active"
        ),
    }


@router.get("/transactions", summary="Platform salary transactions (FR-31)")
async def platform_transactions(
    q: str | None = None,
    user_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    base = select(FinancialTransaction).where(
        FinancialTransaction.type.in_([TxnType.salary_received, TxnType.admin_payin])
    )
    if user_id:
        base = base.where(FinancialTransaction.user_id == user_id)
    if q:
        like = f"%{q}%"
        base = base.where(
            FinancialTransaction.reference.ilike(like)
            | FinancialTransaction.provider_reference.ilike(like)
        )
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar()
    rows = (
        await db.execute(
            base.order_by(FinancialTransaction.created_at.desc())
            .offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()

    items = []
    for t in rows:
        u = (await db.execute(select(User).where(User.id == t.user_id))).scalar_one()
        items.append(
            {
                "reference": t.reference,
                "user": f"{u.first_name} {u.last_name}",
                "user_id": t.user_id,
                "amount_minor": t.amount_minor,
                "status": t.status.value,
                "created_at": t.created_at,
            }
        )
    return {"transactions": items, "total": total, "page": page, "page_size": page_size}


@router.post("/pay-ins", status_code=201, summary="Initiate admin salary pay-in (FR-32)")
async def initiate_payin(
    payload: PayinIn,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Records the instruction; the money arrives via the provider's real event
    flow (bank transfer to the user's virtual account — Monnify Bank Simulator
    in test mode), which triggers the webhook → salary posting → split."""
    u = (await db.execute(select(User).where(User.id == payload.user_id))).scalar_one_or_none()
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    if u.kyc_status != KycStatus.approved:
        raise HTTPException(
            status_code=409,
            detail={"code": "NOT_ELIGIBLE",
                    "message": "Only verified users can receive a test pay-in."},
        )
    va = (
        await db.execute(select(VirtualAccount).where(VirtualAccount.user_id == u.id))
    ).scalar_one_or_none()
    if va is None or va.status.value != "active" or not va.account_number:
        raise HTTPException(
            status_code=409,
            detail={"code": "NO_ACCOUNT",
                    "message": "User has no provisioned salary account."},
        )

    payin = AdminPayin(
        admin_id=admin.id, user_id=u.id, amount_minor=payload.amount_minor
    )
    db.add(payin)
    db.add(
        AuditLog(
            user_id=admin.id,
            action="admin.payin.initiated",
            entity_type="admin_payin",
            entity_id=None,
            metadata_={"target_user": u.id, "amount_minor": payload.amount_minor},
        )
    )
    await db.flush()
    payin_id = payin.id
    await db.commit()

    return {
        "payin_id": payin_id,
        "status": "initiated",
        "amount_minor": payload.amount_minor,
        "deliver_to": {
            "account_number": va.account_number,
            "account_name": va.account_name,
            "bank_name": va.bank_name,
        },
        "simulator_url": "https://websim.sdk.monnify.com/?#/bankingapp",
        "instructions": (
            "Send the amount to the account above using the bank simulator "
            "(test mode). The provider webhook will confirm the credit and the "
            "split runs automatically."
        ),
    }


@router.get("/pay-ins", summary="Admin run history (FR-32)")
async def payin_history(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AdminPayin).order_by(AdminPayin.created_at.desc()).limit(50)
        )
    ).scalars().all()
    items = []
    for p in rows:
        u = (await db.execute(select(User).where(User.id == p.user_id))).scalar_one()
        items.append(
            {
                "id": p.id,
                "user": f"{u.first_name} {u.last_name}",
                "user_id": p.user_id,
                "amount_minor": p.amount_minor,
                "status": p.status.value,
                "execution_id": p.execution_id,
                "created_at": p.created_at,
                "confirmed_at": p.confirmed_at,
            }
        )
    return {"payins": items}
