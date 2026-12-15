"""Dojah adapter — Nigeria KYC (BVN/NIN lookup + selfie liveness).

Real endpoints (docs.dojah.io):
  GET  /api/v1/kyc/bvn?bvn=…            identity lookup
  GET  /api/v1/kyc/nin?nin=…            identity lookup
  POST /api/v1/kyc/bvn/verify           {bvn, selfie_image, threshold} → identity + liveness
  POST /api/v1/kyc/nin/verify           {nin, selfie_image, threshold}
Headers: `Authorization: {secret_key}` (raw, NO Bearer) + `AppId: {app_id}`.
Sandbox: https://sandbox.dojah.io (test BVN 22222222222, NIN 70123456789).
Raw identifiers are never stored by the app — only encrypted at rest, masked in APIs.
"""

from __future__ import annotations

import httpx
import structlog

from app.adapters.base import ProviderError
from app.config import settings

logger = structlog.get_logger("dojah")

# Dojah status → normalized set (Scope Appendix B)
STATUS_MAP = {
    "success": "approved",
    "approved": "approved",
    "completed": "approved",
    "failed": "rejected",
    "rejected": "rejected",
    "pending": "pending_review",
    "in_review": "pending_review",
    "processing": "in_progress",
}


class DojahAdapter:
    def __init__(self, timeout: float = 25.0):
        self.base_url = settings.dojah_base_url.rstrip("/")
        self.app_id = settings.dojah_app_id
        self.secret = settings.dojah_secret_key
        self._client = httpx.AsyncClient(timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.app_id and self.secret)

    def _headers(self) -> dict:
        return {
            "Authorization": self.secret,  # raw secret — Dojah does not use Bearer
            "AppId": self.app_id,
            "Content-Type": "application/json",
        }

    def _require_config(self) -> None:
        if not self.configured:
            raise ProviderError("Dojah not configured", retryable=False,
                                code="not_configured")

    async def _get(self, path: str, params: dict) -> dict:
        self._require_config()
        try:
            resp = await self._client.get(
                f"{self.base_url}{path}", params=params, headers=self._headers()
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Dojah unreachable: {exc}", retryable=True) from exc
        return self._parse(resp)

    async def _post(self, path: str, body: dict) -> dict:
        self._require_config()
        try:
            resp = await self._client.post(
                f"{self.base_url}{path}", json=body, headers=self._headers()
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Dojah unreachable: {exc}", retryable=True) from exc
        return self._parse(resp)

    @staticmethod
    def _parse(resp: httpx.Response) -> dict:
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ProviderError("Dojah returned non-JSON", retryable=True) from exc
        if resp.status_code >= 400:
            err = payload.get("error") or payload.get("message") or {}
            message = err.get("message") if isinstance(err, dict) else str(err)
            code = str(
                err.get("code") if isinstance(err, dict) else resp.status_code
            )
            # 404 = unknown identifier, 424 = upstream down, 402 = out of credit
            raise ProviderError(
                message or f"Dojah error {resp.status_code}",
                retryable=resp.status_code in (424, 429, 500, 502, 503),
                code=code,
            )
        return payload.get("entity", payload)

    async def lookup_identity(self, *, method: str, identifier: str) -> dict:
        """BVN/NIN existence + identity record. Raises ProviderError if not found."""
        gov = method.lower()
        data = await self._get(f"/api/v1/kyc/{gov}", {gov: identifier})
        return {
            "first_name": data.get("first_name"),
            "last_name": data.get("last_name"),
            "dob": data.get("dob") or data.get("date_of_birth"),
            "found": True,
        }

    async def verify_liveness(
        self, *, method: str, identifier: str, selfie_image_b64: str,
        threshold: int = 90,
    ) -> dict:
        """Single call: identity record + selfie match (liveness) — FR-04."""
        gov = method.lower()
        body = {
            gov: identifier,
            "selfie_image": selfie_image_b64,
            "threshold": threshold,
        }
        data = await self._post(f"/api/v1/kyc/{gov}/verify", body)
        selfie = data.get("selfie_verification") or {}
        matched = bool(selfie.get("match"))
        return {
            "matched": matched,
            "confidence": selfie.get("confidence_value"),
            "entity": {k: v for k, v in data.items() if k != "image"},
        }

    def normalize_status(self, provider_status: str) -> str:
        return STATUS_MAP.get(provider_status.lower(), "in_progress")

    async def aclose(self) -> None:
        await self._client.aclose()
