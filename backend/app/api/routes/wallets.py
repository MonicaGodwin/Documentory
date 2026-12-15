"""Wallets: CRUD, detail with derived balance/target progress, move-back (FR-09..FR-11)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_kyc, require_verified, utcnow
from app.db import get_db
from app.models import (
    DestinationType,
    EntryDirection,
    FinancialTransaction,
    LedgerAccountKind,
    RuleMethod,
    RuleStatus,
    SplitRule,
    TxnType,
    User,
    Wallet,
    WalletCategory,
)
from app.services import ledger
from app.services.split_engine import make_reference

router = APIRouter(prefix="/wallets", tags=["wallets"])


class WalletCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: WalletCategory
    target_amount_minor: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=500)
    accent_color: str = Field(default="#22C55E", pattern=r"^#[0-9A-Fa-f]{6}$")


class WalletUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    target_amount_minor: int | None = Field(default=None, gt=0)
    clear_target: bool = False
    description: str | None = None
    accent_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")


class MoveIn(BaseModel):
    amount_minor: int = Field(gt=0)


async def _balance(session: AsyncSession, wallet_id: str) -> int:
    from app.models import LedgerAccount
    acct = (
        await session.execute(
            select(LedgerAccount).where(
                LedgerAccount.wallet_id == wallet_id,
                LedgerAccount.kind == LedgerAccountKind.wallet,
            )
        )
    ).scalar_one_or_none()
    if acct is None:
        return 0
    return await ledger.balance_of(session, acct.id)


async def _linked_rule(session: AsyncSession, wallet_id: str) -> SplitRule | None:
    return (
        await session.execute(
            select(SplitRule).where(
                SplitRule.destination_type == DestinationType.wallet,
                SplitRule.destination_id == wallet_id,
                SplitRule.status != RuleStatus.deleted,
            )
        )
    ).scalars().first()


def _wallet_out(w: Wallet, balance: int, rule: SplitRule | None) -> dict:
    total = w.target_amount_minor
    return {
        "id": w.id,
        "name": w.name,
        "category": w.category.value,
        "description": w.description,
        "target_amount_minor": w.target_amount_minor,
        "accent_color": w.accent_color,
        "balance_minor": balance,
        "target_progress": (
            round(min(1.0, balance / total), 4) if total else None
        ),
        "linked_rule": (
            {
                "id": rule.id,
                "name": rule.name,
                "method": rule.method.value,
                "amount_minor": rule.amount_minor,
                "percent_bps": rule.percent_bps,
                "priority": rule.priority,
                "status": rule.status.value,
            }
            if rule
            else None
        ),
        "created_at": w.created_at,
    }


@router.get("")
async def list_wallets(
    user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    wallets = (
        await db.execute(
            select(Wallet).where(Wallet.user_id == user.id).order_by(Wallet.created_at)
        )
    ).scalars().all()
    out = []
    for w in wallets:
        out.append(
            _wallet_out(w, await _balance(db, w.id), await _linked_rule(db, w.id))
        )
    return {"wallets": out}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_wallet(
    payload: WalletCreateIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    wallet = Wallet(user_id=user.id, **payload.model_dump())
    db.add(wallet)
    await db.flush()
    await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.wallet, name=wallet.name,
        user_id=user.id, wallet_id=wallet.id,
    )
    await db.commit()
    return _wallet_out(wallet, 0, None)


@router.get("/{wallet_id}")
async def wallet_detail(
    wallet_id: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    w = (
        await db.execute(
            select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user.id)
        )
    ).scalar_one_or_none()
    if w is None:
        raise HTTPException(status_code=404, detail="Wallet not found")

    balance = await _balance(db, w.id)
    allocated = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(FinancialTransaction.amount_minor), 0)).where(
                    FinancialTransaction.wallet_id == w.id,
                    FinancialTransaction.type == TxnType.wallet_allocation,
                    FinancialTransaction.status == "success",
                )
            )
        ).scalar()
    )
    moved_back = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(FinancialTransaction.amount_minor), 0)).where(
                    FinancialTransaction.wallet_id == w.id,
                    FinancialTransaction.type == TxnType.wallet_to_salary,
                    FinancialTransaction.status == "success",
                )
            )
        ).scalar()
    )
    activity = (
        await db.execute(
            select(FinancialTransaction)
            .where(FinancialTransaction.wallet_id == w.id)
            .order_by(FinancialTransaction.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    out = _wallet_out(w, balance, await _linked_rule(db, w.id))
    out.update(
        {
            "total_allocated_minor": allocated,
            "total_moved_back_minor": moved_back,
            "activity": [
                {
                    "reference": t.reference,
                    "type": t.type.value,
                    "status": t.status.value,
                    "amount_minor": t.amount_minor,
                    "description": t.description,
                    "created_at": t.created_at,
                }
                for t in activity
            ],
        }
    )
    return out


@router.patch("/{wallet_id}")
async def update_wallet(
    wallet_id: str,
    payload: WalletUpdateIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    w = (
        await db.execute(
            select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user.id)
        )
    ).scalar_one_or_none()
    if w is None:
        raise HTTPException(status_code=404, detail="Wallet not found")
    data = payload.model_dump(exclude_unset=True)
    if payload.clear_target:
        w.target_amount_minor = None
        data.pop("target_amount_minor", None)
    for k, v in data.items():
        if v is not None:
            setattr(w, k, v)
    await db.commit()
    return _wallet_out(w, await _balance(db, w.id), await _linked_rule(db, w.id))


@router.delete("/{wallet_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_wallet(
    wallet_id: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    w = (
        await db.execute(
            select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user.id)
        )
    ).scalar_one_or_none()
    if w is None:
        raise HTTPException(status_code=404, detail="Wallet not found")
    if await _balance(db, w.id) != 0:
        raise HTTPException(
            status_code=409,
            detail="Wallet has a balance — move funds back to the salary account first",
        )
    rule = await _linked_rule(db, w.id)
    if rule is not None:
        rule.status = RuleStatus.deleted  # history preserved (FR-17)
    await db.delete(w)
    await db.commit()


@router.post("/{wallet_id}/move", summary="Move money back to salary account (FR-11)")
async def move_to_salary(
    wallet_id: str,
    payload: MoveIn,
    user: User = Depends(require_kyc),
    db: AsyncSession = Depends(get_db),
):
    w = (
        await db.execute(
            select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user.id)
        )
    ).scalar_one_or_none()
    if w is None:
        raise HTTPException(status_code=404, detail="Wallet not found")
    balance = await _balance(db, w.id)
    if payload.amount_minor > balance:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "INSUFFICIENT_WALLET_BALANCE",
                "message": f"Wallet balance is ₦{balance // 100:,}",
            },
        )

    salary_acct = await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.salary, name="Salary account", user_id=user.id
    )
    wallet_acct = await ledger.get_or_create_account(
        db, kind=LedgerAccountKind.wallet, name=w.name,
        user_id=user.id, wallet_id=w.id,
    )
    txn = await ledger.post_transaction(
        db,
        reference=await make_reference(db),
        user_id=user.id,
        txn_type=TxnType.wallet_to_salary,
        amount_minor=payload.amount_minor,
        entries=[
            (salary_acct.id, EntryDirection.debit, payload.amount_minor),
            (wallet_acct.id, EntryDirection.credit, payload.amount_minor),
        ],
        description=f"Move from {w.name} to salary account",
        wallet_id=w.id,
    )
    await db.commit()
    return {"reference": txn.reference, "status": txn.status.value}
