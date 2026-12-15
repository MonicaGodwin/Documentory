"""Encryption for sensitive identifiers (BVN/NIN) at rest.

Key derived from SECRET_KEY via SHA-256 → Fernet. Identifiers are stored
encrypted and only decrypted in-memory when calling the KYC provider.
APIs always expose masked values (e.g. 222****222).
"""

from __future__ import annotations

from base64 import urlsafe_b64encode
from hashlib import sha256

from cryptography.fernet import Fernet

from app.config import settings


def _fernet() -> Fernet:
    key = urlsafe_b64encode(sha256(settings.secret_key.encode()).digest())
    return Fernet(key)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def mask_identifier(value: str) -> str:
    if len(value) <= 4:
        return "****"
    return f"{value[:3]}{'*' * (len(value) - 6)}{value[-3:]}"


def mask_account(value: str) -> str:
    return f"{'*' * max(0, len(value) - 4)}{value[-4:]}" if len(value) > 4 else "****"
