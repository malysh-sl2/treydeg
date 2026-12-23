"""Віртуальні гаманці та експериментальні рахунки (spec section 16).

Public contract::

    from app.wallets import ExperimentRegistry, SpotWallet
    registry = ExperimentRegistry(data_dir)
    exp = registry.create("baseline", initial_usdt="1000")
    wallet = SpotWallet(registry, exp.id)
    wallet.top_up("100")            # DEPOSIT  — не прибуток
    wallet.withdraw("50")           # WITHDRAWAL — не торговий збиток
    wallet.buy_bnb("600", "600")    # TRADE-ліги USDT → BNB
    summary = wallet.summary(prices={"BTC": "60000", "BNB": "600"})

Balances come only from ``financial_ledger``; metrics are derived from
the journal + a price snapshot (no shadow state).
"""

from __future__ import annotations

from .compose import compose_buy, compose_sell, quant8
from .metrics import PortfolioSummary, compute_summary
from .registry import (
    INITIAL_BALANCE_PRESETS,
    Experiment,
    ExperimentRegistry,
    WalletError,
)
from .wallet import SpotWallet

__all__ = [
    "INITIAL_BALANCE_PRESETS",
    "Experiment",
    "ExperimentRegistry",
    "PortfolioSummary",
    "SpotWallet",
    "WalletError",
    "compose_buy",
    "compose_sell",
    "compute_summary",
    "quant8",
]
