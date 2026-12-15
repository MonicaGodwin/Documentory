"""End-to-end API flow: register → verify → profile → KYC → wallet → rule → run → history.

KYC provider calls are exercised at the adapter level; here we set status=approved
directly (the Dojah sandbox path is covered by the adapter contract).
"""

import re

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import select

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


def _register_and_verify(client, email="flow@example.com") -> dict:
    r = client.post(
        "/auth/register",
        json={"first_name": "Paul", "last_name": "Clarke", "email": email,
              "password": "Secret123", "confirm_password": "Secret123"},
    )
    assert r.status_code == 201, r.text
    msg = email_service.outbox[-1]
    part = msg.get_body(preferencelist=("plain",)) if msg.is_multipart() else msg
    code = re.search(r"\b(\d{6})\b", part.get_content()).group(1)
    r = client.post("/auth/verify-email", json={"email": email, "code": code})
    assert r.status_code == 200, r.text
    return r.json()["tokens"]["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_full_customer_flow(client):
    token = _register_and_verify(client)
    h = _auth(token)

    # profile setup (FR-03/FR-08)
    r = client.post("/kyc/profile", json={
        "country": "NG", "phone": "+2348012345678", "expected_salary_day": 25,
    }, headers=h)
    assert r.status_code == 200, r.text

    # unverified-KYC user can configure but NOT disburse (FR-06)
    r = client.post("/wallets", json={
        "name": "Emergency", "category": "emergency",
        "target_amount_minor": 50_000_000,
    }, headers=h)
    assert r.status_code == 201, r.text
    wallet_id = r.json()["id"]

    r = client.post("/rules", json={
        "name": "Emergency top-up", "destination_type": "wallet",
        "destination_id": wallet_id, "method": "percentage",
        "percent_bps": 2000, "priority": 1,
    }, headers=h)
    assert r.status_code == 201, r.text

    # Run Now blocked pre-KYC
    r = client.post("/splits/run", headers=h)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "KYC_REQUIRED"

    # approve KYC directly (provider path is adapter-tested)
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == "flow@example.com"))).scalar_one()
        user.kyc_status = KycStatus.approved
        user.email_verified = True
        await db.commit()

    # post a salary pay-in directly in the ledger (webhook path tested separately)
    from app.models import EntryDirection, TxnType
    from app.services import ledger
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == "flow@example.com"))).scalar_one()
        salary = await ledger.get_or_create_account(
            db, kind=ledger.LedgerAccountKind.salary, name="S", user_id=user.id
        )
        src = await ledger.get_or_create_account(
            db, kind=ledger.LedgerAccountKind.external_in, name="X"
        )
        await ledger.post_transaction(
            db, reference="PAY-E2E-1", user_id=user.id,
            txn_type=TxnType.salary_received, amount_minor=85_000_000,
            entries=[(salary.id, EntryDirection.debit, 85_000_000),
                     (src.id, EntryDirection.credit, 85_000_000)],
        )
        await db.commit()

    # preview (FR-18 review step)
    r = client.get("/splits/preview", headers=h)
    assert r.status_code == 200, r.text
    preview = r.json()
    assert preview["available_minor"] == 85_000_000
    assert preview["rules"][0]["outcome"] == "will_run"

    # Run Now — wallet-only rule completes without external provider
    r = client.post("/splits/run", headers=h)
    assert r.status_code == 200, r.text
    run = r.json()
    assert run["status"] == "successful"
    assert run["allocated_wallets_minor"] == 17_000_000  # 20% of 850k
    assert run["remaining_minor"] == 68_000_000

    # dashboard reflects ledger truth (FR-21)
    r = client.get("/dashboard", headers=h)
    assert r.status_code == 200, r.text
    dash = r.json()
    assert dash["salary_account"]["balance_minor"] == 68_000_000
    assert dash["wallets"]["total_minor"] == 17_000_000
    assert dash["setup"]["progress_percent"] > 50

    # wallet detail: balance, target progress, linked rule (FR-10)
    r = client.get(f"/wallets/{wallet_id}", headers=h)
    detail = r.json()
    assert detail["balance_minor"] == 17_000_000
    assert detail["target_progress"] == 17_000_000 / 50_000_000
    assert detail["linked_rule"]["percent_bps"] == 2000
    assert detail["total_allocated_minor"] == 17_000_000

    # history + breakdown (FR-20)
    r = client.get("/splits", headers=h)
    execs = r.json()["executions"]
    assert len(execs) == 1
    r = client.get(f"/splits/{execs[0]['id']}", headers=h)
    breakdown = r.json()
    assert breakdown["rules"][0]["status"] == "success"

    # transactions list + detail (FR-22)
    r = client.get("/transactions", headers=h)
    txns = r.json()["transactions"]
    assert txns, "expected transactions"
    ref = txns[0]["reference"]
    r = client.get(f"/transactions/{ref}", headers=h)
    assert r.status_code == 200
    r = client.get(f"/transactions/{ref}/receipt", headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"

    # statement CSV (FR-23)
    r = client.get("/transactions/export/statement?fmt=csv", headers=h)
    assert r.status_code == 200
    assert "Reference" in r.text

    # move wallet → salary requires KYC and validates balance (FR-11)
    r = client.post(f"/wallets/{wallet_id}/move",
                    json={"amount_minor": 999_000_000}, headers=h)
    assert r.status_code == 409
    r = client.post(f"/wallets/{wallet_id}/move",
                    json={"amount_minor": 5_000_000}, headers=h)
    assert r.status_code == 200, r.text
    r = client.get("/dashboard", headers=h)
    assert r.json()["salary_account"]["balance_minor"] == 73_000_000
    assert r.json()["wallets"]["total_minor"] == 12_000_000


@pytest.mark.asyncio
async def test_one_rule_per_destination(client):
    token = _register_and_verify(client, email="dupe@example.com")
    h = _auth(token)
    w = client.post("/wallets", json={"name": "W", "category": "savings"},
                    headers=h).json()
    payload = {"name": "R1", "destination_type": "wallet", "destination_id": w["id"],
               "method": "fixed", "amount_minor": 100_000, "priority": 1}
    assert client.post("/rules", json=payload, headers=h).status_code == 201
    r = client.post("/rules", json={**payload, "name": "R2"}, headers=h)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "DESTINATION_HAS_RULE"
