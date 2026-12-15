"""Auth flow: register → OTP email → verify → login → me (FR-01/FR-02)."""

import re

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app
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


def _last_code() -> str:
    assert email_service.outbox, "verification email not sent"
    msg = email_service.outbox[-1]
    part = msg.get_body(preferencelist=("plain",)) if msg.is_multipart() else msg
    body = part.get_content() if part else ""
    m = re.search(r"\b(\d{6})\b", body)
    assert m, "no code in email body"
    return m.group(1)


def test_register_sends_code_and_verifies(client):
    r = client.post(
        "/auth/register",
        json={
            "first_name": "Paul",
            "last_name": "Clarke",
            "email": "paul@example.com",
            "password": "Secret123",
            "confirm_password": "Secret123",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["email_verified"] is False
    assert len(email_service.outbox) == 1

    code = _last_code()
    r = client.post("/auth/verify-email", json={"email": "paul@example.com", "code": code})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["email_verified"] is True
    assert data["tokens"]["access_token"]

    # me works with the token
    r = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {data['tokens']['access_token']}"}
    )
    assert r.status_code == 200
    assert r.json()["email"] == "paul@example.com"


def test_duplicate_register_rejected(client):
    payload = {
        "first_name": "A",
        "last_name": "B",
        "email": "dup@example.com",
        "password": "Secret123",
        "confirm_password": "Secret123",
    }
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409


def test_weak_password_rejected(client):
    r = client.post(
        "/auth/register",
        json={
            "first_name": "A",
            "last_name": "B",
            "email": "weak@example.com",
            "password": "password",
            "confirm_password": "password",
        },
    )
    assert r.status_code == 422


def test_wrong_code_rejected(client):
    client.post(
        "/auth/register",
        json={
            "first_name": "A",
            "last_name": "B",
            "email": "x@example.com",
            "password": "Secret123",
            "confirm_password": "Secret123",
        },
    )
    r = client.post("/auth/verify-email", json={"email": "x@example.com", "code": "000000"})
    # correct code required — try the real one only after a wrong one fails
    assert r.status_code == 400
    code = _last_code()
    r = client.post("/auth/verify-email", json={"email": "x@example.com", "code": code})
    assert r.status_code == 200


def test_login_and_bad_password(client):
    client.post(
        "/auth/register",
        json={
            "first_name": "A",
            "last_name": "B",
            "email": "login@example.com",
            "password": "Secret123",
            "confirm_password": "Secret123",
        },
    )
    assert client.post(
        "/auth/login", json={"email": "login@example.com", "password": "nope"}
    ).status_code == 401
    r = client.post("/auth/login", json={"email": "login@example.com", "password": "Secret123"})
    assert r.status_code == 200
    assert r.json()["requires_verification"] is True


def test_me_requires_verified_email(client):
    """Unverified user cannot pass require_verified (FR-01)."""
    client.post(
        "/auth/register",
        json={
            "first_name": "A",
            "last_name": "B",
            "email": "gate@example.com",
            "password": "Secret123",
            "confirm_password": "Secret123",
        },
    )
    r = client.post("/auth/login", json={"email": "gate@example.com", "password": "Secret123"})
    token = r.json()["tokens"]["access_token"]
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"
