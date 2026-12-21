"""Golden math for spread calculation (spec sections 11/18 style).

Expected values are computed independently in this test file, not via the
production helper, so a broken implementation cannot silently pass.
"""

from __future__ import annotations

from decimal import Decimal

from app.market_data.binance_client import compute_spread


def test_spread_btc_typical():
    bid = Decimal("42000.10")
    ask = Decimal("42000.20")
    result = compute_spread(bid, ask)
    assert result is not None
    # Independent expectation: absolute = 0.10; mid = 42000.15
    assert result["absolute"] == Decimal("0.10")
    expected_percent = Decimal("0.10") / Decimal("42000.15") * Decimal(100)
    assert abs(result["percent"] - expected_percent) < Decimal("1e-12")
    assert abs(result["bps"] - expected_percent * 100) < Decimal("1e-10")


def test_spread_wide_pair():
    bid = Decimal("0.5200")
    ask = Decimal("0.5201")
    result = compute_spread(bid, ask)
    assert result is not None
    assert result["absolute"] == Decimal("0.0001")
    mid = Decimal("0.52005")
    expected_percent = Decimal("0.0001") / mid * Decimal(100)
    assert abs(result["percent"] - expected_percent) < Decimal("1e-12")


def test_bid_greater_than_ask_rejected():
    # Data-quality gate: inconsistent quote must not produce a spread.
    assert compute_spread(Decimal("101"), Decimal("100")) is None


def test_zero_prices_rejected():
    assert compute_spread(Decimal("0"), Decimal("100")) is None
    assert compute_spread(Decimal("100"), Decimal("0")) is None


def test_equal_bid_ask_zero_spread():
    result = compute_spread(Decimal("100"), Decimal("100"))
    assert result is not None
    assert result["absolute"] == Decimal("0")
    assert result["percent"] == Decimal("0")
