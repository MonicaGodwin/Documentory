"""KYC: profile setup, BVN/NIN identity, liveness, status (FR-03..FR-06)."""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import ProviderError
from app.adapters.dojah import DojahAdapter
from app.api.deps import (
    client_ip,
    get_current_user,
    rate_limit,
    require_kyc,
    require_verified,
    utcnow,
)
from app.db import get_db
from app.models import KycStatus, KycVerification, User, VerificationMethod, VirtualAccount
from app.services.crypto import decrypt, encrypt, mask_identifier
from app.services.email import Email, send_email

router = APIRouter(prefix="/kyc", tags=["kyc"])
logger = structlog.get_logger("kyc")

dojah = DojahAdapter()


class ProfileSetupIn(BaseModel):
    country: str = Field(min_length=2, max_length=2, pattern=r"^[A-Z]{2}$")
    phone: str = Field(min_length=7, max_length=20, pattern=r"^\+?[0-9 ]{7,20}$")
    expected_salary_day: int | None = Field(default=None, ge=1, le=31)


class VerifyIdentityIn(BaseModel):
    method: VerificationMethod
    identifier: str = Field(min_length=11, max_length=11, pattern=r"^\d{11}$")


class LivenessIn(BaseModel):
    selfie_image: str = Field(
        min_length=100, description="Base64 selfie without data: prefix"
    )


class KycStatusOut(BaseModel):
    kyc_status: str
    method: str | None
    identifier_masked: str | None
    liveness_completed: bool
    virtual_account: dict | None
    can_disburse: bool


@router.post("/profile", summary="Country, phone, expected salary day (FR-03/FR-08)")
async def setup_profile(
    payload: ProfileSetupIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    user.country = payload.country
    user.phone = payload.phone
    if payload.expected_salary_day is not None:
        user.expected_salary_day = payload.expected_salary_day
    await db.commit()
    return {"message": "Profile saved"}


@router.post("/verify-identity", status_code=status.HTTP_201_CREATED)
async def verify_identity(
    payload: VerifyIdentityIn,
    request: Request,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Step 1: validate BVN/NIN through Dojah (real sandbox lookup)."""
    rate_limit(f"kyc:{user.id}", limit=10, window_seconds=3600)
    try:
        await dojah.lookup_identity(
            method=payload.method.value, identifier=payload.identifier
        )
    except ProviderError as exc:
        raise HTTPException(
            status_code=422 if not exc.retryable else 503,
            detail={"code": exc.code or "kyc_provider_error", "message": str(exc)},
        ) from exc

    record = (
        await db.execute(
            select(KycVerification).where(
                KycVerification.user_id == user.id,
                KycVerification.status.in_(
                    [KycStatus.in_progress, KycStatus.pending_review]
                ),
            )
        )
    ).scalars().first()
    if record is None:
        record = KycVerification(user_id=user.id, provider="dojah", method=payload.method)
        db.add(record)
    record.identifier_masked = mask_identifier(payload.identifier)
    record.payload = {"identifier_enc": encrypt(payload.identifier)}
    record.status = KycStatus.in_progress
    user.kyc_status = KycStatus.in_progress
    user.kyc_method = payload.method
    await db.commit()
    return {
        "message": "Identity verified — complete the liveness check",
        "identifier_masked": record.identifier_masked,
    }


@router.post("/liveness", summary="Step 2: selfie match → approve (FR-04)")
async def liveness(
    payload: LivenessIn,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    record = (
        await db.execute(
            select(KycVerification).where(
                KycVerification.user_id == user.id,
                KycVerification.status == KycStatus.in_progress,
            )
        )
    ).scalars().first()
    if record is None or not record.payload or "identifier_enc" not in record.payload:
        raise HTTPException(status_code=400, detail="Complete identity verification first")

    identifier = decrypt(record.payload["identifier_enc"])
    try:
        result = await dojah.verify_liveness(
            method=record.method.value,
            identifier=identifier,
            selfie_image_b64=payload.selfie_image,
        )
    except ProviderError as exc:
        raise HTTPException(
            status_code=422 if not exc.retryable else 503,
            detail={"code": exc.code or "kyc_provider_error", "message": str(exc)},
        ) from exc

    # keep only encrypted identifier (needed for VA provisioning) + liveness signal —
    # the raw value never persists in plaintext
    record.payload = {
        **(record.payload or {}),
        "liveness_confidence": result.get("confidence"),
    }
    record.liveness_completed = bool(result.get("matched"))

    if result.get("matched"):
        record.status = KycStatus.approved
        user.kyc_status = KycStatus.approved
        await db.commit()
        # FR-07: provision dedicated salary account once eligible (best-effort;
        # user can retry via POST /kyc/provision-account if the provider fails)
        await _provision_virtual_account(user, db)
        send_email(
            Email(
                to=user.email,
                subject="PaySplit — identity verified",
                text=(
                    f"Hi {user.first_name},\n\nYou're verified! You now have full "
                    "access to PaySplit features.\n\n— PaySplit"
                ),
            )
        )
        return {"status": "approved", "message": "Identity Approved!"}

    record.status = KycStatus.action_required
    user.kyc_status = KycStatus.action_required
    await db.commit()
    raise HTTPException(
        status_code=422,
        detail={
            "code": "LIVENESS_FAILED",
            "message": "We couldn't match your selfie. Try again in better light.",
        },
    )


async def _provision_virtual_account(user: User, db: AsyncSession) -> dict:
    """Create the user's dedicated collection account via HePaid (FR-07)."""
    from app.adapters.base import ProviderError
    from app.adapters.hepaid import HePaidAdapter
    from app.models import VirtualAccountStatus

    existing = (
        await db.execute(select(VirtualAccount).where(VirtualAccount.user_id == user.id))
    ).scalar_one_or_none()
    if existing and existing.status == VirtualAccountStatus.active:
        return {"status": "active"}

    identifier = ""
    record = (
        await db.execute(
            select(KycVerification).where(KycVerification.user_id == user.id)
        )
    ).scalars().first()
    if record and record.payload and "identifier_enc" in (record.payload or {}):
        identifier = decrypt(record.payload["identifier_enc"])

    va = existing or VirtualAccount(
        user_id=user.id, reference=f"salary_{user.id}", status=VirtualAccountStatus.pending
    )
    if existing is None:
        db.add(va)
        await db.flush()

    if not identifier:
        va.status = VirtualAccountStatus.failed
        va.failure_reason = "No verified identifier on file"
        await db.commit()
        return {"status": "failed"}

    hepaid = HePaidAdapter()
    try:
        result = await hepaid.create_virtual_account(
            reference=f"salary_{user.id}",
            customer_email=user.email,
            customer_name=f"{user.first_name} {user.last_name}",
            external_id=user.id,
            identity_type=user.kyc_method.value if user.kyc_method else "bvn",
            identity_number=identifier,
        )
        va.provider_account_id = result.provider_account_id
        va.bank_code = result.bank_code
        va.bank_name = result.bank_name
        va.account_number = result.account_number
        va.account_name = result.account_name
        va.status = (
            VirtualAccountStatus.active
            if result.status == "active"
            else VirtualAccountStatus.pending
        )
        va.failure_reason = None
    except ProviderError as exc:
        va.status = VirtualAccountStatus.failed
        va.failure_reason = str(exc)[:400]
        logger.warning("va.provision_failed", user_id=user.id, error=str(exc)[:200])
    finally:
        await hepaid.aclose()
    await db.commit()
    return {"status": va.status.value, "failure_reason": va.failure_reason}


@router.post("/provision-account", summary="Retry salary account provisioning (FR-07)")
async def provision_account(
    user: User = Depends(require_kyc),
    db: AsyncSession = Depends(get_db),
):
    result = await _provision_virtual_account(user, db)
    if result.get("status") == "failed":
        raise HTTPException(
            status_code=503,
            detail={
                "code": "PROVISIONING_FAILED",
                "message": result.get("failure_reason")
                or "Account provisioning failed — try again.",
            },
        )
    return result


@router.get("/status", response_model=KycStatusOut)
async def kyc_status(user: User = Depends(require_verified), db: AsyncSession = Depends(get_db)):
    record = (
        await db.execute(
            select(KycVerification)
            .where(KycVerification.user_id == user.id)
            .order_by(KycVerification.created_at.desc())
        )
    ).scalars().first()
    va = (
        await db.execute(select(VirtualAccount).where(VirtualAccount.user_id == user.id))
    ).scalar_one_or_none()
    return KycStatusOut(
        kyc_status=user.kyc_status.value,
        method=record.method.value if record else None,
        identifier_masked=record.identifier_masked if record else None,
        liveness_completed=record.liveness_completed if record else False,
        virtual_account=(
            {
                "bank_name": va.bank_name,
                "account_number": va.account_number,
                "account_name": va.account_name,
                "status": va.status.value,
            }
            if va
            else None
        ),
        can_disburse=user.kyc_status == KycStatus.approved,
    )
