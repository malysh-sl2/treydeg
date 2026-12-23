"""BNB Fee Engine (spec section 17) + golden financial tests (section 18).

Public contract::

    from app.fee_engine import FeeEngine, Fill, Market
    engine = FeeEngine(vip_level=0, bnb_balance="1")
    quote  = engine.quote(Fill(Market.SPOT, "BTCUSDT", "TAKER",
                               notional="1000", bnb_price="600"))
    payment = engine.pay(quote-fill)          # BNB first, fallback model
    stats  = engine.stats(bnb_price_now="600")

Conditional parameters are editable and never presented as guaranteed
Binance tariffs; funding is never BNB-discounted; no negative balances.
"""

from __future__ import annotations

from .engine import (
    BNB_QUANT,
    FEE_QUANT,
    FeeEngine,
    FeePayment,
    FeeQuote,
    FeeStats,
    Fill,
    break_even_price,
    fee_in_received_asset,
    funding_fee,
    plan_payment,
)
from .errors import FeeEngineError, FeeScheduleError, UnknownFeeRateError
from .schedule import FeeRate, FeeSchedule, Liquidity, Market, default_rates

__all__ = [
    "BNB_QUANT",
    "FEE_QUANT",
    "FeeEngine",
    "FeeEngineError",
    "FeePayment",
    "FeeQuote",
    "FeeRate",
    "FeeSchedule",
    "FeeScheduleError",
    "FeeStats",
    "Fill",
    "Liquidity",
    "Market",
    "UnknownFeeRateError",
    "break_even_price",
    "default_rates",
    "fee_in_received_asset",
    "funding_fee",
    "plan_payment",
]
