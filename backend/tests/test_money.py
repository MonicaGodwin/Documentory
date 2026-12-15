"""Money helpers — integer arithmetic, floor rounding, no floats."""

import pytest

from app.core.money import (
    MoneyError,
    format_naira,
    from_minor,
    percent_of,
    to_minor,
    validate_total_allocation,
)


def test_to_minor():
    assert to_minor(600_000) == 60_000_000
    assert to_minor("50") == 5_000
    with pytest.raises(MoneyError):
        to_minor(-1)


def test_format():
    assert format_naira(60_000_000) == "₦600,000.00"
    assert format_naira(23_750_005) == "₦237,500.05"
    assert from_minor(60_000_005) == 600_000


def test_percent_floor_never_over_allocates():
    # 10% of ₦850,000 = ₦85,000
    assert percent_of(85_000_000, 1000) == 8_500_000
    # floor: odd kobo amounts never round up
    assert percent_of(12_345, 3333) == (12_345 * 3333) // 10_000
    # all 1000 bps of a prime-ish amount sums to <= base
    base = 99_999_999
    assert percent_of(base, 10_000) == base


def test_percent_bounds():
    with pytest.raises(MoneyError):
        percent_of(1000, 0)
    with pytest.raises(MoneyError):
        percent_of(1000, 10_001)


def test_total_allocation_check():
    assert validate_total_allocation(100, 100) is True
    assert validate_total_allocation(101, 100) is False
    with pytest.raises(MoneyError):
        validate_total_allocation(-1, 100)
