"""HePaid adapter — implements PaymentProvider against the HePaid test sandbox.

All calls carry the secret key server-side and an Idempotency-Key on writes.
Docs: docs/hepaid-integration.md
"""

from __future__ import annotations

import hashlib
import hmac
import time

import httpx
import structlog

from app.adapters.base import (
    ProviderError,
    ResolvedAccount,
    TransferResult,
    VirtualAccountResult,
)
from app.config import settings

logger = structlog.get_logger("hepaid")

STATUS_MAP = {
    "pending": "pending",
    "processing": "pending",
    "succeeded": "success",
    "failed": "failed",
    "reversed": "reversed",
    "active": "active",
    "completed": "success",
}


class HePaidAdapter:
    def __init__(self, base_url: str | None = None, secret_key: str | None = None,
                 timeout: float = 20.0):
        self.base_url = (base_url or settings.hepaid_base_url).rstrip("/")
        self.secret_key = secret_key or settings.hepaid_secret_key
        self._client = httpx.AsyncClient(timeout=timeout)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        idempotency_key: str | None = None,
        params: dict | None = None,
    ) -> dict:
        headers = {"Authorization": f"Bearer {self.secret_key}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            resp = await self._client.request(
                method, f"{self.base_url}{path}",
                json=json_body, params=params, headers=headers,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"HePaid unreachable: {exc}", retryable=True) from exc
        try:
            body = resp.json()
        except ValueError as exc:
            raise ProviderError("HePaid returned non-JSON", retryable=True) from exc
        if resp.status_code >= 400 or not body.get("success"):
            err = body.get("error") or {}
            code = err.get("code") or f"http_{resp.status_code}"
            raise ProviderError(
                err.get("message") or f"HePaid error {code}",
                retryable=resp.status_code >= 500 or resp.status_code == 429,
                code=code,
            )
        return body["data"]

    async def create_virtual_account(
        self, *, reference: str, customer_email: str, customer_name: str,
        external_id: str, identity_type: str, identity_number: str,
    ) -> VirtualAccountResult:
        data = await self._request(
            "POST", "/virtual-accounts",
            json_body={
                "reference": reference,
                "customer": {
                    "email": customer_email,
                    "name": customer_name,
                    "externalId": external_id,
                },
                "accountName": f"PaySplit - {customer_name}",
                "currency": "NGN",
                "identity": {"type": identity_type.upper(), "number": identity_number},
                "metadata": {"userId": external_id},
            },
            idempotency_key=f"va_{external_id}",
        )
        accounts = data.get("accounts") or []
        first = accounts[0] if accounts else {}
        return VirtualAccountResult(
            provider_account_id=data["id"],
            reference=data["reference"],
            bank_code=first.get("bankCode", ""),
            bank_name=first.get("bankName", ""),
            account_number=first.get("accountNumber", ""),
            account_name=first.get("accountName", customer_name),
            status=str(data.get("status", "Pending")).lower(),
        )

    async def resolve_account(
        self, *, bank_code: str, account_number: str, currency: str = "NGN"
    ) -> ResolvedAccount:
        data = await self._request(
            "GET", "/banks/resolve",
            params={"currency": currency, "bankCode": bank_code,
                    "accountNumber": account_number},
        )
        return ResolvedAccount(
            bank_code=data["bankCode"],
            bank_name=data.get("bankName") or "",
            account_number=data["accountNumber"],
            account_name=data["accountName"],
        )

    async def create_transfer(
        self, *, reference: str, amount_minor: int, bank_code: str,
        account_number: str, account_name: str, narration: str,
        idempotency_key: str, metadata: dict | None = None,
    ) -> TransferResult:
        data = await self._request(
            "POST", "/transfers",
            json_body={
                "reference": reference,
                "amount": amount_minor,
                "currency": "NGN",
                "recipient": {
                    "bankCode": bank_code,
                    "accountNumber": account_number,
                    "accountName": account_name,
                },
                "narration": narration,
                "metadata": metadata or {},
            },
            idempotency_key=idempotency_key,
        )
        return TransferResult(
            provider_reference=data["id"],
            status=str(data.get("status", "Pending")),
            amount_minor=int(data.get("amount", amount_minor)),
            fee_minor=int(data.get("fee", 0) or 0),
            failure_reason=data.get("failureReason"),
        )

    async def get_transfer(self, provider_reference: str) -> TransferResult:
        data = await self._request("GET", f"/transfers/{provider_reference}")
        return TransferResult(
            provider_reference=data["id"],
            status=str(data.get("status", "Pending")),
            amount_minor=int(data.get("amount", 0)),
            fee_minor=int(data.get("fee", 0) or 0),
            failure_reason=data.get("failureReason"),
        )

    async def verify_transaction(self, reference: str) -> dict:
        return await self._request(
            "POST", f"/transactions/{reference}/verify",
            idempotency_key=f"verify_{reference}_{int(time.time())}",
        )

    def verify_webhook_signature(self, raw_body: bytes, header: str) -> bool:
        """HMAC-SHA256 over '{t}.{raw_body}' with whsec_… secret, 5-min tolerance."""
        secret = settings.hepaid_webhook_secret
        if not secret or not header:
            return False
        parts = dict(
            p.split("=", 1) for p in header.split(",") if "=" in p
        )
        t, v1 = parts.get("t", ""), parts.get("v1", "")
        if not t.isdigit():
            return False
        expected = hmac.new(
            secret.encode(), f"{t}.".encode() + raw_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(v1, expected) and abs(time.time() - int(t)) <= 300

    async def aclose(self) -> None:
        await self._client.aclose()
