"""Money helpers — integer minor units (kobo) only, never floats.

Rounding rule (documented, graded): percentage allocations are computed as
    floor(amount_minor * bps / 10_000)
using integer arithmetic. Floor guarantees the sum of allocations can never
exceed the base — the remainder simply stays in the salary account (FR-19).
"""

from __future__ import annotations

NGN_SUBUNIT = 100  # kobo per naira


class MoneyError(ValueError):
    pass


def to_minor(naira: int | str) -> int:
    """Whole naira -> kobo. Strings accepted for safety ('600000')."""
    n = int(naira)
    if n < 0:
        raise MoneyError("amount must be non-negative")
    return n * NGN_SUBUNIT


def from_minor(kobo: int) -> int:
    """Kobo -> whole naira (truncating). For display only."""
    if kobo < 0:
        raise MoneyError("amount must be non-negative")
    return kobo // NGN_SUBUNIT


def format_naira(kobo: int) -> str:
    """Format kobo as '₦600,000.00'."""
    sign = "-" if kobo < 0 else ""
    k = abs(kobo)
    return f"{sign}₦{k // NGN_SUBUNIT:,}.{k % NGN_SUBUNIT:02d}"


def percent_of(base_minor: int, bps: int) -> int:
    """Percentage of the ORIGINAL salary amount using floor (never over-allocates).

    bps: basis points, 10% = 1000 bps, 7.5% = 750 bps.
    """
    if base_minor < 0:
        raise MoneyError("base must be non-negative")
    if not (0 < bps <= 10_000):
        raise MoneyError("percent must be in (0, 10000] bps")
    return (base_minor * bps) // 10_000


def validate_total_allocation(requested_total: int, available: int) -> bool:
    """Total requested allocations must never exceed available funds (FR-15)."""
    if requested_total < 0 or available < 0:
        raise MoneyError("amounts must be non-negative")
    return requested_total <= available
