"""Beneficiaries: create with REAL account resolution, manage, mask (FR-12/FR-13)."""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import ProviderError
from app.adapters.hepaid import HePaidAdapter
from app.api.deps import client_ip, rate_limit, require_verified
from app.db import get_db
from app.models import (
    Beneficiary,
    BeneficiaryCategory,
    DestinationType,
    FinancialTransaction,
    RuleStatus,
    SplitRule,
    User,
)
from app.services.crypto import mask_account

router = APIRouter(prefix="/beneficiaries", tags=["beneficiaries"])
logger = structlog.get_logger("beneficiaries")


class BeneficiaryCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    category: BeneficiaryCategory
    bank_code: str = Field(min_length=1, max_length=20)
    account_number: str = Field(min_length=10, max_length=10, pattern=r"^\d{10}$")
    narration: str | None = Field(default=None, max_length=255)


class BeneficiaryUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    category: BeneficiaryCategory | None = None
    narration: str | None = None


def _out(b: Beneficiary, rule: SplitRule | None = None) -> dict:
    return {
        "id": b.id,
        "name": b.name,
        "category": b.category.value,
        "bank_code": b.bank_code,
        "bank_name": b.bank_name,
        "account_number_masked": mask_account(b.account_number),
        "account_name": b.account_name,
        "narration": b.narration,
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
        "created_at": b.created_at,
    }


async def _linked_rule(session: AsyncSession, beneficiary_id: str) -> SplitRule | None:
    return (
        await session.execute(
            select(SplitRule).where(
                SplitRule.destination_type == DestinationType.beneficiary,
                SplitRule.destination_id == beneficiary_id,
                SplitRule.status != RuleStatus.deleted,
            )
        )
    ).scalars().first()


@router.get("")
async def list_beneficiaries(
    user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.execute(
            select(Beneficiary)
            .where(Beneficiary.user_id == user.id)
            .order_by(Beneficiary.created_at)
        )
    ).scalars().all()
    return {
        "beneficiaries": [
            _out(b, await _linked_rule(db, b.id)) for b in rows
        ]
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_beneficiary(
    payload: BeneficiaryCreateIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    # FR-12: validate through the provider's name enquiry before saving
    hepaid = HePaidAdapter()
    try:
        resolved = await hepaid.resolve_account(
            bank_code=payload.bank_code, account_number=payload.account_number
        )
    except ProviderError as exc:
        raise HTTPException(
            status_code=422 if not exc.retryable else 503,
            detail={
                "code": exc.code or "account_lookup_failed",
                "message": (
                    "We couldn't verify that account number. Check it and try again."
                    if not exc.retryable
                    else "Verification service is temporarily unavailable — try again."
                ),
            },
        ) from exc
    finally:
        await hepaid.aclose()

    b = Beneficiary(
        user_id=user.id,
        name=payload.name.strip(),
        category=payload.category,
        bank_code=resolved.bank_code,
        bank_name=resolved.bank_name or payload.bank_code,
        account_number=resolved.account_number,
        account_name=resolved.account_name,
        narration=payload.narration,
    )
    db.add(b)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="You already saved this account")
    await db.commit()
    return _out(b, None)


@router.get("/banks", summary="Bank list for the beneficiary form")
async def list_banks(user: User = Depends(require_verified)):
    """Banks via HePaid; falls back to a static list if the provider is down."""
    hepaid = HePaidAdapter()
    try:
        data = await hepaid._request("GET", "/banks")
        banks = data if isinstance(data, list) else data.get("banks", [])
        return {
            "banks": [
                {"code": str(b.get("code") or b.get("bankCode")),
                 "name": b.get("name") or b.get("bankName")}
                for b in banks
            ]
        }
    except ProviderError:
        return {
            "banks": [
                {"code": "058", "name": "GTBank"},
                {"code": "033", "name": "UBA"},
                {"code": "044", "name": "Access Bank"},
                {"code": "232", "name": "Sterling Bank"},
                {"code": "076", "name": "Polaris Bank"},
                {"code": "057", "name": "Fidelity Bank"},
                {"code": "011", "name": "First Bank"},
                {"code": "035", "name": "Wema Bank"},
                {"code": "234", "name": "Zenith Bank"},
                {"code": "050", "name": "Ecobank"},
            ]
        }
    finally:
        await hepaid.aclose()


@router.get("/resolve", summary="Account name lookup ('All Details ✓')")
async def resolve_account(
    bank_code: str,
    account_number: str,
    user: User = Depends(require_verified),
):
    rate_limit(f"resolve:{user.id}", limit=30, window_seconds=300)
    hepaid = HePaidAdapter()
    try:
        resolved = await hepaid.resolve_account(
            bank_code=bank_code, account_number=account_number
        )
    except ProviderError as exc:
        raise HTTPException(
            status_code=422 if not exc.retryable else 503,
            detail={"code": exc.code or "lookup_failed",
                    "message": "We couldn't verify that account number."},
        ) from exc
    finally:
        await hepaid.aclose()
    return {
        "bank_code": resolved.bank_code,
        "bank_name": resolved.bank_name,
        "account_number": resolved.account_number,
        "account_name": resolved.account_name,
    }


@router.get("/{beneficiary_id}")
async def beneficiary_detail(
    beneficiary_id: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    b = (
        await db.execute(
            select(Beneficiary).where(
                Beneficiary.id == beneficiary_id, Beneficiary.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if b is None:
        raise HTTPException(status_code=404, detail="Beneficiary not found")

    transfers = (
        await db.execute(
            select(FinancialTransaction)
            .where(FinancialTransaction.beneficiary_id == b.id)
            .order_by(FinancialTransaction.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    out = _out(b, await _linked_rule(db, b.id))
    out["transfers"] = [
        {
            "reference": t.reference,
            "status": t.status.value,
            "amount_minor": t.amount_minor,
            "description": t.description,
            "created_at": t.created_at,
        }
        for t in transfers
    ]
    return out


@router.patch("/{beneficiary_id}")
async def update_beneficiary(
    beneficiary_id: str,
    payload: BeneficiaryUpdateIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    b = (
        await db.execute(
            select(Beneficiary).where(
                Beneficiary.id == beneficiary_id, Beneficiary.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if b is None:
        raise HTTPException(status_code=404, detail="Beneficiary not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(b, k, v)
    await db.commit()
    return _out(b, await _linked_rule(db, b.id))


@router.delete("/{beneficiary_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_beneficiary(
    beneficiary_id: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    b = (
        await db.execute(
            select(Beneficiary).where(
                Beneficiary.id == beneficiary_id, Beneficiary.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if b is None:
        raise HTTPException(status_code=404, detail="Beneficiary not found")
    rule = await _linked_rule(db, b.id)
    if rule is not None:
        rule.status = RuleStatus.deleted  # financial history preserved (FR-12)
    await db.delete(b)
    await db.commit()
