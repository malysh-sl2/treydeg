"""Paper Trading (spec section 20) — ручні віртуальні угоди, Етап 05.

Public contract::

    from app.paper_trading import PaperEngine
    engine = PaperEngine(wallet, fee_engine, bnb_price="600")
    buy  = engine.submit_market("BTCUSDT", "BUY", "0.1", "60000")
    sell = engine.submit_limit("BTCUSDT", "SELL", "0.1", "61000")
    engine.process_fill(sell.order_id, "0.1", "61000", "MAKER")

Balances and the journal live in ``financial_ledger`` only; fills and
their fees are posted in one atomic batch.
"""

from __future__ import annotations

from .engine import PaperEngine
from .models import (
    ALLOWED_TRANSITIONS,
    TERMINAL_STATES,
    Fill,
    FillError,
    Order,
    OrderState,
    OrderStateError,
    OrderValidationError,
    transition,
)

__all__ = [
    "ALLOWED_TRANSITIONS",
    "TERMINAL_STATES",
    "Fill",
    "FillError",
    "Order",
    "OrderState",
    "OrderStateError",
    "OrderValidationError",
    "PaperEngine",
    "transition",
]
