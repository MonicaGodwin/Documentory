"""Password reset flow (FR-33): forgot → emailed single-use code → reset → login.

Uses the same hashed one-time token machinery as email verification, and
asserts the anti-enumeration contract (same 202 whether or not the email exists).
"""

from __future__ import annotations

import re

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db import Base, SessionLocal, engine
from app.main import app
from app.models import KycStatus, User
from app.services import email as email_service


@pytest_asyncio.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    email_service.outbox.clear()
    yield
    await engine.dispose()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


async def _make_user(email: str = "reset@example.com") -> None:
    async with SessionLocal() as db:
        db.add(
            User(
                first_name="Rita",
                last_name="Tester",
                email=email,
                password_hash=hash_password("OldPass123"),
                email_verified=True,
                kyc_status=KycStatus.approved,
            )
        )
        await db.commit()


def _last_code() -> str:
    assert email_service.outbox, "reset email not sent"
    msg = email_service.outbox[-1]
    part = msg.get_body(preferencelist=("plain",)) if msg.is_multipart() else msg
    body = part.get_content() if part else ""
    m = re.search(r"\b(\d{6})\b", body)
    assert m, "no code in email body"
    return m.group(1)


@pytest.mark.asyncio
async def test_full_reset_flow(client):
    await _make_user("reset1@example.com")

    r = client.post("/auth/forgot-password", json={"email": "reset1@example.com"})
    assert r.status_code == 202, r.text
    assert len(email_service.outbox) == 1

    code = _last_code()
    r = client.post(
        "/auth/reset-password",
        json={
            "email": "reset1@example.com",
            "code": code,
            "new_password": "NewPass456",
        },
    )
    assert r.status_code == 200, r.text

    # old password dead, new password works
    r = client.post(
        "/auth/login",
        json={"email": "reset1@example.com", "password": "OldPass123"},
    )
    assert r.status_code == 401, r.text
    r = client.post(
        "/auth/login",
        json={"email": "reset1@example.com", "password": "NewPass456"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["tokens"]["access_token"]


@pytest.mark.asyncio
async def test_wrong_code_rejected(client):
    await _make_user("reset2@example.com")
    client.post("/auth/forgot-password", json={"email": "reset2@example.com"})
    r = client.post(
        "/auth/reset-password",
        json={
            "email": "reset2@example.com",
            "code": "000000",
            "new_password": "NewPass456",
        },
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid or expired code"


@pytest.mark.asyncio
async def test_unknown_email_returns_same_202(client):
    r = client.post("/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r.status_code == 202
    # no email sent, and the message must not reveal existence
    assert email_service.outbox == []
    assert "sent" in r.json()["message"]


@pytest.mark.asyncio
async def test_code_single_use(client):
    await _make_user("reset3@example.com")
    client.post("/auth/forgot-password", json={"email": "reset3@example.com"})
    code = _last_code()
    payload = {
        "email": "reset3@example.com",
        "code": code,
        "new_password": "NewPass456",
    }
    assert client.post("/auth/reset-password", json=payload).status_code == 200
    # replaying the same code must fail
    assert client.post("/auth/reset-password", json=payload).status_code == 400


@pytest.mark.asyncio
async def test_weak_new_password_rejected(client):
    await _make_user("reset4@example.com")
    client.post("/auth/forgot-password", json={"email": "reset4@example.com"})
    code = _last_code()
    r = client.post(
        "/auth/reset-password",
        json={
            "email": "reset4@example.com",
            "code": code,
            "new_password": "alllettersonly",
        },
    )
    assert r.status_code == 422  # fails the letter+number rule at the boundary
