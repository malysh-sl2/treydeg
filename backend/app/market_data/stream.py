"""Polling market-data stream with staleness control and reconnect backoff.

Design notes (spec sections 11/12/68):
- The stream periodically fetches bookTicker + 24hr ticker for the registered
  symbols. Each successful update records a local receive timestamp.
- Data older than `stale_after_seconds` is reported as STALE — we never
  substitute fake prices for missing ones (spec section 66).
- Failures trigger exponential backoff (1s, 2s, 4s ... capped) — automatic
  reconnection without hammering the API.
- A bid>ask quote is rejected as inconsistent (data quality gate) and does
  not overwrite the last good quote.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.market_data.binance_client import (
    BinanceAPIError,
    BinancePublicClient,
    compute_spread,
)
from app.market_data.registry import DEFAULT_SYMBOLS

logger = logging.getLogger("cai.market_data")

BACKOFF_BASE_SECONDS = 1.0
BACKOFF_MAX_SECONDS = 60.0

CONNECTION_CONNECTED = "connected"
CONNECTION_STALE = "stale"
CONNECTION_DISCONNECTED = "disconnected"
CONNECTION_NO_DATA = "no_data"


@dataclass
class SymbolQuote:
    """Latest known quote for one symbol."""

    symbol: str
    bid: Decimal | None = None
    ask: Decimal | None = None
    last: Decimal | None = None
    quote_volume: Decimal | None = None
    price_change_percent: Decimal | None = None
    bid_qty: Decimal | None = None
    ask_qty: Decimal | None = None
    spread: dict[str, Decimal] | None = None
    received_at: float | None = None  # local monotonic-ish wall time (epoch)
    event_time_ms: int | None = None  # exchange event time if provided
    inconsistent_quote: bool = False

    def age_seconds(self, now: float | None = None) -> float | None:
        if self.received_at is None:
            return None
        return max(0.0, (now or time.time()) - self.received_at)


@dataclass
class StreamStats:
    cycles: int = 0
    successful_cycles: int = 0
    failed_cycles: int = 0
    rejected_quotes: int = 0
    last_error: str | None = None
    last_success_at: float | None = None
    consecutive_failures: int = 0
    next_retry_delay: float = 0.0
    reconnects: int = 0


class MarketDataStream:
    """Async polling loop over the five default symbols."""

    def __init__(
        self,
        client: BinancePublicClient,
        symbols: tuple[str, ...] | None = None,
        poll_interval: float = 5.0,
        stale_after: float = 5.0,
    ) -> None:
        self._client = client
        self._symbols = symbols or tuple(s.symbol for s in DEFAULT_SYMBOLS)
        self._poll_interval = poll_interval
        self._stale_after = stale_after
        self._quotes: dict[str, SymbolQuote] = {
            s: SymbolQuote(symbol=s) for s in self._symbols
        }
        self._stats = StreamStats()
        self._task: asyncio.Task | None = None
        self._running = False
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ state

    @property
    def symbols(self) -> tuple[str, ...]:
        return self._symbols

    @property
    def stale_after(self) -> float:
        return self._stale_after

    def get_quote(self, symbol: str) -> SymbolQuote | None:
        return self._quotes.get(symbol)

    def get_stats(self) -> StreamStats:
        return self._stats

    def connection_status(self, now: float | None = None) -> str:
        """Aggregate connection status for the whole stream."""
        now = now or time.time()
        quotes = list(self._quotes.values())
        if all(q.received_at is None for q in quotes):
            if self._stats.failed_cycles > 0:
                return CONNECTION_DISCONNECTED
            return CONNECTION_NO_DATA
        ages = [q.age_seconds(now) for q in quotes if q.received_at is not None]
        if not ages:
            return CONNECTION_NO_DATA
        worst = max(a for a in ages if a is not None)
        if worst > self._stale_after * 3:
            return CONNECTION_DISCONNECTED
        if worst > self._stale_after:
            return CONNECTION_STALE
        return CONNECTION_CONNECTED

    def freshness_report(self, now: float | None = None) -> dict[str, Any]:
        """Per-symbol age and status — used by /api/market endpoints."""
        now = now or time.time()
        report: dict[str, Any] = {}
        for symbol, quote in self._quotes.items():
            age = quote.age_seconds(now)
            if age is None:
                status = CONNECTION_NO_DATA
            elif age > self._stale_after * 3:
                status = CONNECTION_DISCONNECTED
            elif age > self._stale_after:
                status = CONNECTION_STALE
            else:
                status = CONNECTION_CONNECTED
            report[symbol] = {
                "age_seconds": age,
                "status": status,
                "stale_after_seconds": self._stale_after,
                "inconsistent_quote": quote.inconsistent_quote,
            }
        return report

    # ------------------------------------------------------------------ cycle

    async def poll_once(self) -> bool:
        """Run one polling cycle over all symbols. Returns True on success."""
        self._stats.cycles += 1
        ok = 0
        errors: list[str] = []
        for symbol in self._symbols:
            try:
                book = await self._client.book_ticker(symbol)
                ticker = await self._client.ticker_24hr(symbol)
            except BinanceAPIError as exc:
                errors.append(f"{symbol}: {exc}")
                continue
            await self._apply_quote(symbol, book, ticker)
            ok += 1

        if ok == len(self._symbols):
            self._stats.successful_cycles += 1
            self._stats.consecutive_failures = 0
            self._stats.next_retry_delay = 0.0
            self._stats.last_error = None
            self._stats.last_success_at = time.time()
            return True

        self._stats.failed_cycles += 1
        self._stats.consecutive_failures += 1
        self._stats.last_error = "; ".join(errors)[:500]
        delay = min(
            BACKOFF_MAX_SECONDS,
            BACKOFF_BASE_SECONDS * (2 ** (self._stats.consecutive_failures - 1)),
        )
        self._stats.next_retry_delay = delay
        if self._stats.consecutive_failures > 1:
            self._stats.reconnects += 1
        logger.warning(
            "market data cycle failed (%d/%d ok): %s; next retry in %.1fs",
            ok,
            len(self._symbols),
            self._stats.last_error,
            delay,
        )
        return False

    async def _apply_quote(
        self, symbol: str, book: dict[str, Any], ticker: dict[str, Any]
    ) -> None:
        bid: Decimal | None = book.get("bid_price")
        ask: Decimal | None = book.get("ask_price")
        quote = self._quotes[symbol]
        spread = None
        if bid is not None and ask is not None:
            spread = compute_spread(bid, ask)
        now = time.time()
        async with self._lock:
            if spread is None and bid is not None and ask is not None:
                # Data-quality gate: bid>ask (or non-positive) — keep last good
                # quote, mark inconsistency, do NOT publish a fake spread.
                quote.inconsistent_quote = True
                self._stats.rejected_quotes += 1
                logger.warning("rejected inconsistent quote for %s", symbol)
                return
            quote.inconsistent_quote = False
            quote.bid = bid
            quote.ask = ask
            quote.bid_qty = book.get("bid_qty")
            quote.ask_qty = book.get("ask_qty")
            quote.spread = spread
            quote.last = ticker.get("last_price")
            quote.quote_volume = ticker.get("quote_volume")
            quote.price_change_percent = ticker.get("price_change_percent")
            quote.received_at = now

    # ------------------------------------------------------------------ loop

    async def _run(self) -> None:
        logger.info(
            "market data stream started: symbols=%s interval=%.1fs stale_after=%.1fs",
            ",".join(self._symbols),
            self._poll_interval,
            self._stale_after,
        )
        while self._running:
            started = time.monotonic()
            success = await self.poll_once()
            elapsed = time.monotonic() - started
            if success:
                sleep_for = max(0.0, self._poll_interval - elapsed)
            else:
                sleep_for = self._stats.next_retry_delay
            await asyncio.sleep(sleep_for)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._running = True
            self._task = asyncio.get_event_loop().create_task(self._run())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
