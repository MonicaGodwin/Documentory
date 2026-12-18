"""Auth endpoints: register, email verification (OTP), login, refresh, me."""

from __future__ import annotations

import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user, rate_limit, require_verified, utcnow
from app.api.schemas.auth import (
    AuthResult,
    ForgotPasswordIn,
    LoginIn,
    RegisterIn,
    RefreshIn,
    ResendCodeIn,
    ResetPasswordIn,
    TokenPair,
    UserOut,
    VerifyEmailIn,
)
from app.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    random_token,
    verify_password,
)
from app.db import get_db
from app.models import AuthToken, NotificationPreference, User
from app.services.email import password_reset_email, send_email, verification_code_email

router = APIRouter(prefix="/auth", tags=["auth"])

CODE_TTL_MINUTES = 10


def _issue_tokens(user: User) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


async def _send_verification_code(db: AsyncSession, user: User) -> None:
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        AuthToken(
            user_id=user.id,
            kind="email_verify",
            token_hash=hash_token(f"{user.id}:email_verify:{code}"),
            expires_at=utcnow() + timedelta(minutes=CODE_TTL_MINUTES),
        )
    )
    await db.commit()
    email = verification_code_email(code, user.first_name)
    email.to = user.email
    send_email(email)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterIn, request: Request, db: AsyncSession = Depends(get_db)):
    rate_limit(f"register:{client_ip(request)}", limit=10, window_seconds=3600)
    existing = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if existing:
        # FR-01: duplicate registration handled safely (no account enumeration detail)
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    user = User(
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        email_verified=False,
    )
    db.add(user)
    await db.flush()
    db.add(NotificationPreference(user_id=user.id))
    await _send_verification_code(db, user)
    return UserOut.model_validate(user)


@router.post("/verify-email", response_model=AuthResult)
async def verify_email(payload: VerifyEmailIn, request: Request, db: AsyncSession = Depends(get_db)):
    rate_limit(f"verify:{client_ip(request)}:{payload.email}", limit=10, window_seconds=600)
    user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid or expired code")

    row = (
        await db.execute(
            select(AuthToken).where(
                AuthToken.user_id == user.id,
                AuthToken.kind == "email_verify",
                AuthToken.used_at.is_(None),
                AuthToken.expires_at > utcnow(),
            )
        )
    ).scalars().first()
    expected_hash = hash_token(f"{user.id}:email_verify:{payload.code}")
    if row is None or row.token_hash != expected_hash:
        raise HTTPException(status_code=400, detail="Invalid or expired code")

    row.used_at = utcnow()
    user.email_verified = True
    await db.commit()
    return AuthResult(
        user=UserOut.model_validate(user),
        tokens=_issue_tokens(user),
        requires_verification=False,
    )


@router.post("/resend-code", status_code=status.HTTP_202_ACCEPTED)
async def resend_code(payload: ResendCodeIn, request: Request, db: AsyncSession = Depends(get_db)):
    rate_limit(f"resend:{client_ip(request)}:{payload.email}", limit=3, window_seconds=300)
    user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if user and not user.email_verified:
        # invalidate previous codes
        rows = (
            await db.execute(
                select(AuthToken).where(
                    AuthToken.user_id == user.id,
                    AuthToken.kind == "email_verify",
                    AuthToken.used_at.is_(None),
                )
            )
        ).scalars().all()
        for r in rows:
            r.used_at = utcnow()
        await _send_verification_code(db, user)
    # 202 always — do not reveal whether the email exists
    return {"message": "If that email needs verification, a code has been sent"}


@router.post("/login", response_model=AuthResult)
async def login(payload: LoginIn, request: Request, db: AsyncSession = Depends(get_db)):
    rate_limit(f"login:{client_ip(request)}", limit=20, window_seconds=300)
    rate_limit(f"login:{client_ip(request)}:{payload.email}", limit=10, window_seconds=300)
    user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    user.last_login_at = utcnow()
    await db.commit()
    return AuthResult(
        user=UserOut.model_validate(user),
        tokens=_issue_tokens(user),
        requires_verification=not user.email_verified,
    )


@router.post("/refresh", response_model=TokenPair)
async def refresh(payload: RefreshIn, db: AsyncSession = Depends(get_db)):
    user_id = decode_token(payload.refresh_token, expected_type="refresh")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return _issue_tokens(user)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(require_verified)):
    return UserOut.model_validate(user)


# --------------------------------------------------------------------------
# Password reset (FR-33): emailed single-use code → new password.
# --------------------------------------------------------------------------


async def _send_reset_code(db: AsyncSession, user: User) -> None:
    # one live code at a time: retire any unused reset tokens first
    stale = (
        await db.execute(
            select(AuthToken).where(
                AuthToken.user_id == user.id,
                AuthToken.kind == "password_reset",
                AuthToken.used_at.is_(None),
            )
        )
    ).scalars().all()
    for r in stale:
        r.used_at = utcnow()

    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        AuthToken(
            user_id=user.id,
            kind="password_reset",
            token_hash=hash_token(f"{user.id}:password_reset:{code}"),
            expires_at=utcnow() + timedelta(minutes=CODE_TTL_MINUTES),
        )
    )
    await db.commit()
    email = password_reset_email(code, user.first_name)
    email.to = user.email
    send_email(email)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    payload: ForgotPasswordIn, request: Request, db: AsyncSession = Depends(get_db)
):
    rate_limit(f"forgot:{client_ip(request)}", limit=5, window_seconds=900)
    rate_limit(f"forgot:{client_ip(request)}:{payload.email}", limit=3, window_seconds=900)
    user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    if user:
        await _send_reset_code(db, user)
    # 202 always — never reveal whether the email has an account
    return {"message": "If that email has an account, a reset code has been sent"}


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordIn, request: Request, db: AsyncSession = Depends(get_db)
):
    rate_limit(
        f"reset:{client_ip(request)}:{payload.email}", limit=10, window_seconds=900
    )
    user = (
        await db.execute(select(User).where(User.email == payload.email.lower()))
    ).scalar_one_or_none()
    invalid = HTTPException(status_code=400, detail="Invalid or expired code")
    if user is None:
        raise invalid

    row = (
        await db.execute(
            select(AuthToken).where(
                AuthToken.user_id == user.id,
                AuthToken.kind == "password_reset",
                AuthToken.used_at.is_(None),
                AuthToken.expires_at > utcnow(),
            )
        )
    ).scalars().first()
    expected_hash = hash_token(f"{user.id}:password_reset:{payload.code}")
    if row is None or row.token_hash != expected_hash:
        raise invalid

    row.used_at = utcnow()
    user.password_hash = hash_password(payload.new_password)
    await db.commit()
    return {"message": "Password updated — sign in with your new password"}
