"""Instrument registry for Stage 02: the initial five Binance Spot symbols.

Spec section 11: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SymbolInfo:
    symbol: str
    base_asset: str
    quote_asset: str
    display_name: str


DEFAULT_SYMBOLS: tuple[SymbolInfo, ...] = (
    SymbolInfo("BTCUSDT", "BTC", "USDT", "Bitcoin"),
    SymbolInfo("ETHUSDT", "ETH", "USDT", "Ethereum"),
    SymbolInfo("SOLUSDT", "SOL", "USDT", "Solana"),
    SymbolInfo("BNBUSDT", "BNB", "USDT", "BNB"),
    SymbolInfo("XRPUSDT", "XRP", "USDT", "XRP"),
)

SYMBOL_BY_CODE = {s.symbol: s for s in DEFAULT_SYMBOLS}
