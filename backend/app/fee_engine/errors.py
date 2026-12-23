"""Fee-engine exceptions (spec section 17)."""

from __future__ import annotations


class FeeEngineError(Exception):
    """Base class for fee-engine errors."""


class FeeScheduleError(FeeEngineError):
    """Invalid tariff configuration (rate/discount/vip out of range)."""


class UnknownFeeRateError(FeeEngineError):
    """No tariff resolves for the requested market/side/symbol/VIP."""
