"""Provider ports (Scope Appendix B) — the core never imports a vendor SDK."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class ProviderError(Exception):
    """Provider rejected/failed the call. `retryable` hints at safe retry."""

    def __init__(self, message: str, *, retryable: bool = False, code: str | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.code = code


@dataclass(frozen=True)
class ResolvedAccount:
    bank_code: str
    bank_name: str
    account_number: str
    account_name: str


@dataclass(frozen=True)
class VirtualAccountResult:
    provider_account_id: str
    reference: str
    bank_code: str
    bank_name: str
    account_number: str
    account_name: str
    status: str  # Active | Pending | Failed


@dataclass(frozen=True)
class TransferResult:
    provider_reference: str
    status: str  # Pending | Processing | Succeeded | Failed | Reversed
    amount_minor: int
    fee_minor: int = 0
    failure_reason: str | None = None


@runtime_checkable
class PaymentProvider(Protocol):
    """Payments port: pay-ins (virtual accounts), payouts (transfers), lookup."""

    async def create_virtual_account(
        self, *, reference: str, customer_email: str, customer_name: str,
        external_id: str, identity_type: str, identity_number: str,
    ) -> VirtualAccountResult: ...

    async def resolve_account(
        self, *, bank_code: str, account_number: str, currency: str = "NGN"
    ) -> ResolvedAccount: ...

    async def create_transfer(
        self, *, reference: str, amount_minor: int, bank_code: str,
        account_number: str, account_name: str, narration: str,
        idempotency_key: str, metadata: dict | None = None,
    ) -> TransferResult: ...

    async def get_transfer(self, provider_reference: str) -> TransferResult: ...

    def verify_webhook_signature(self, raw_body: bytes, header: str) -> bool: ...


@runtime_checkable
class VerificationProvider(Protocol):
    """KYC port: identity + liveness. Region router picks the adapter."""

    async def start_kyc(
        self, *, user_id: str, method: str, identifier: str
    ) -> dict: ...

    async def get_status(self, provider_reference: str) -> dict: ...

    def normalize_status(self, provider_status: str) -> str: ...
