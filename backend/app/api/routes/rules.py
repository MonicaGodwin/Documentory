"""Split rules: create/edit/pause/delete, one rule per destination (FR-14..FR-17)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_verified
from app.db import get_db
from app.services.split_engine import current_pay_cycle
from app.models import (
    Beneficiary,
    DestinationType,
    RuleExecution,
    RuleMethod,
    RuleStatus,
    SplitExecution,
    SplitRule,
    User,
    Wallet,
)

router = APIRouter(prefix="/rules", tags=["rules"])


class RuleCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    destination_type: DestinationType
    destination_id: str
    method: RuleMethod
    amount_minor: int | None = Field(default=None, gt=0)
    percent_bps: int | None = Field(default=None, gt=0, le=10_000)
    priority: int = Field(ge=1, le=10)
    status: RuleStatus = RuleStatus.active

    @model_validator(mode="after")
    def method_value_present(self) -> "RuleCreateIn":
        if self.method == RuleMethod.fixed and not self.amount_minor:
            raise ValueError("amount_minor is required for fixed rules")
        if self.method == RuleMethod.percentage and not self.percent_bps:
            raise ValueError("percent_bps is required for percentage rules")
        if self.method == RuleMethod.fixed and self.percent_bps is not None:
            raise ValueError("percent_bps must be empty for fixed rules")
        if self.method == RuleMethod.percentage and self.amount_minor is not None:
            raise ValueError("amount_minor must be empty for percentage rules")
        if self.status == RuleStatus.deleted:
            raise ValueError("cannot create a deleted rule")
        return self


class RuleUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    method: RuleMethod | None = None
    amount_minor: int | None = Field(default=None, gt=0)
    percent_bps: int | None = Field(default=None, gt=0, le=10_000)
    priority: int | None = Field(default=None, ge=1, le=10)
    status: RuleStatus | None = None  # active | paused (reconfigure from detail view)


def _out(rule: SplitRule, destination_name: str, allocated_minor: int = 0) -> dict:
    return {
        "id": rule.id,
        "name": rule.name,
        "destination_type": rule.destination_type.value,
        "destination_id": rule.destination_id,
        "destination_name": destination_name,
        "method": rule.method.value,
        "amount_minor": rule.amount_minor,
        "percent_bps": rule.percent_bps,
        "priority": rule.priority,
        "status": rule.status.value,
        "allocated_this_month_minor": allocated_minor,
        "created_at": rule.created_at,
    }


async def _destination_name(
    session: AsyncSession, rule: SplitRule
) -> str:
    if rule.destination_type == DestinationType.wallet:
        w = (
            await session.execute(select(Wallet).where(Wallet.id == rule.destination_id))
        ).scalar_one_or_none()
        return w.name if w else "(deleted wallet)"
    b = (
        await session.execute(
            select(Beneficiary).where(Beneficiary.id == rule.destination_id)
        )
    ).scalar_one_or_none()
    return b.name if b else "(deleted beneficiary)"


async def _ensure_destination(session: AsyncSession, user_id: str, payload: RuleCreateIn) -> None:
    model = Wallet if payload.destination_type == DestinationType.wallet else Beneficiary
    row = (
        await session.execute(
            select(model.id).where(model.id == payload.destination_id, model.user_id == user_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Destination not found")


@router.get("")
async def list_rules(
    status_filter: str | None = Query(None, alias="status"),
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    q = select(SplitRule).where(
        SplitRule.user_id == user.id, SplitRule.status != RuleStatus.deleted
    )
    if status_filter in ("active", "paused", "draft"):
        q = q.where(SplitRule.status == RuleStatus(status_filter))
    rules = (
        await db.execute(q.order_by(SplitRule.priority, SplitRule.created_at))
    ).scalars().all()

    # allocated this month per rule
    current_cycle = current_pay_cycle()
    alloc_rows = (
        await db.execute(
            select(RuleExecution.rule_id, func.coalesce(func.sum(RuleExecution.allocated_minor), 0))
            .join(SplitExecution, SplitExecution.id == RuleExecution.execution_id)
            .where(SplitExecution.pay_cycle == current_cycle)
            .group_by(RuleExecution.rule_id)
        )
    ).all()
    alloc = dict(alloc_rows)

    out = []
    for r in rules:
        out.append(
            _out(r, await _destination_name(db, r), alloc.get(r.id, 0))
        )
    return {"rules": out}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_rule(
    payload: RuleCreateIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    if payload.status == RuleStatus.active:
        # configuration is allowed pre-KYC (FR-06), execution stays blocked
        pass
    await _ensure_destination(db, user.id, payload)
    rule = SplitRule(user_id=user.id, **payload.model_dump())
    db.add(rule)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "DESTINATION_HAS_RULE",
                "message": "This destination already has a rule — reconfigure it instead.",
            },
        )
    await db.commit()
    return _out(rule, await _destination_name(db, rule))


@router.get("/{rule_id}")
async def rule_detail(
    rule_id: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    rule = (
        await db.execute(
            select(SplitRule).where(SplitRule.id == rule_id, SplitRule.user_id == user.id)
        )
    ).scalar_one_or_none()
    if rule is None or rule.status == RuleStatus.deleted:
        raise HTTPException(status_code=404, detail="Rule not found")
    return _out(rule, await _destination_name(db, rule))


@router.patch("/{rule_id}", summary="Edit / pause / resume / reconfigure (FR-17)")
async def update_rule(
    rule_id: str,
    payload: RuleUpdateIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    rule = (
        await db.execute(
            select(SplitRule).where(SplitRule.id == rule_id, SplitRule.user_id == user.id)
        )
    ).scalar_one_or_none()
    if rule is None or rule.status == RuleStatus.deleted:
        raise HTTPException(status_code=404, detail="Rule not found")

    data = payload.model_dump(exclude_unset=True)
    new_method = data.get("method", rule.method)
    if "method" in data:
        # switching method requires the matching value to be supplied
        if new_method == RuleMethod.fixed and not data.get("amount_minor"):
            raise HTTPException(422, "amount_minor required for fixed method")
        if new_method == RuleMethod.percentage and not data.get("percent_bps"):
            raise HTTPException(422, "percent_bps required for percentage method")
        if new_method == RuleMethod.fixed:
            rule.percent_bps = None
        else:
            rule.amount_minor = None
    elif new_method == RuleMethod.fixed and "amount_minor" in data:
        rule.percent_bps = None
    elif new_method == RuleMethod.percentage and "percent_bps" in data:
        rule.amount_minor = None

    if "status" in data and data["status"] == RuleStatus.deleted:
        data["status"] = RuleStatus.deleted

    for k, v in data.items():
        setattr(rule, k, v)
    await db.commit()
    return _out(rule, await _destination_name(db, rule))


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Soft delete — execution history and transactions are preserved (FR-17)."""
    rule = (
        await db.execute(
            select(SplitRule).where(SplitRule.id == rule_id, SplitRule.user_id == user.id)
        )
    ).scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    rule.status = RuleStatus.deleted
    await db.commit()
