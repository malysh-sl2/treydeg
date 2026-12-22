"""Polling market-data stream with staleness control and reconnect backoff.

Design notes (spec sections 11/12/68):
- The stream periodically fetches bookTicker + 24hr ticker for the registered
  symbols. Each accepted update records a LOCAL receive timestamp.
- Freshness basis: the Spot bookTicker REST endpoint does not provide an
  exchange event time, so ages are computed from local receive time only.
  That local fetch age is NOT confirmed market-event freshness (audit
  AUD-DATA-001); API responses expose `freshness_basis =
  "local_receive_time"` to make the limitation explicit. When a source does
  provide an event time, it is stored separately in `event_time_ms`.
- Data older than `stale_after_seconds` is reported as STALE — we never
  substitute fake prices for missing ones (spec section 66).
- Any bad cycle (transport error, malformed payload, unexpected parser
  exception) is logged and handled with exponential backoff (1s, 2s, 4s ...
  capped) — the background task survives every single bad cycle and recovers
  on the next valid response (audit AUD-STREAM-001).
- Data-quality gate: bid>ask or an incomplete quote is rejected and the last
  known-good quote is kept. A cycle counts as successful ONLY when every
  symbol passed the gate (full valid set, audit AUD-STREAM-003); transport
  success and accepted quotes are counted separately in `StreamStats`.
- Aggregate status considers ALL registered symbols: a partially covered
  stream (some symbols without any data) reports `degraded`, never fully
  `connected` (audit AUD-STREAM-002). Per-symbol detail stays available via
  `freshness_report()`.

Aggregate status rule (documented, worst state wins):
  1. every symbol connected                        -> "connected"
  2. no symbol has data at all                     -> "disconnected" if any
     cycle failed so far, otherwise "no_data"
  3. any symbol older than 3x stale_after          -> "disconnected"
  4. any symbol older than stale_after             -> "stale"
  5. some symbols have data, others never received -> "degraded"
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.market_data.binance_client import (
    BinanceAPIError,
    BinanceDataError,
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
CONNECTION_DEGRADED = "degraded"

FRESHNESS_BASIS = "local_receive_time"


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
    received_at: float | None = None  # LOCAL receive time (epoch, wall clock)
    event_time_ms: int | None = None  # exchange event time when the source
    # provides one; None for Spot bookTicker (no timestamp in payload)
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
    quotes_fetched: int = 0  # transport-level success (HTTP + parse ok)
    quotes_accepted: int = 0  # passed the data-quality gate and was published
    # Rejections by the data-quality gate OR malformed/mismatched payloads —
    # both keep the last good quote and must be visible in the counter
    # (round-4 audit AUD-05).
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

    @property
    def poll_interval_seconds(self) -> float:
        """Configured poll interval (distinct from the staleness threshold)."""
        return self._poll_interval

    def set_timing(
        self, poll_interval: float | None = None, stale_after: float | None = None
    ) -> None:
        """Apply updated timing at runtime (settings PUT / startup, AUD3-002).

        The running stream must match what /api/settings and /api/system/status
        report — persisted-but-unapplied values are a contradiction, not a feature.
        """
        if poll_interval is not None:
            self._poll_interval = poll_interval
        if stale_after is not None:
            self._stale_after = stale_after

    def get_quote(self, symbol: str) -> SymbolQuote | None:
        return self._quotes.get(symbol)

    def get_stats(self) -> StreamStats:
        return self._stats

    def _symbol_status(self, quote: SymbolQuote, now: float) -> str:
        """Per-symbol status from LOCAL receive age (see module docstring)."""
        age = quote.age_seconds(now)
        if age is None:
            return CONNECTION_NO_DATA
        if age > self._stale_after * 3:
            return CONNECTION_DISCONNECTED
        if age > self._stale_after:
            return CONNECTION_STALE
        return CONNECTION_CONNECTED

    def connection_status(self, now: float | None = None) -> str:
        """Aggregate status over ALL registered symbols.

        Rule documented in the module docstring: worst state wins; partial
        coverage (some symbols with data, others never received any) is
        `degraded`, never fully `connected` (audit AUD-STREAM-002).
        """
        now = now or time.time()
        statuses = [self._symbol_status(q, now) for q in self._quotes.values()]
        if all(s == CONNECTION_CONNECTED for s in statuses):
            return CONNECTION_CONNECTED
        if all(s == CONNECTION_NO_DATA for s in statuses):
            if self._stats.failed_cycles > 0:
                return CONNECTION_DISCONNECTED
            return CONNECTION_NO_DATA
        if CONNECTION_DISCONNECTED in statuses:
            return CONNECTION_DISCONNECTED
        if CONNECTION_STALE in statuses:
            return CONNECTION_STALE
        if CONNECTION_NO_DATA in statuses:
            return CONNECTION_DEGRADED
        return CONNECTION_DEGRADED  # defensive: mixed residual states

    def freshness_report(self, now: float | None = None) -> dict[str, Any]:
        """Per-symbol age and status — used by /api/market endpoints.

        `freshness_basis` states explicitly that age comes from local receive
        time, not from a confirmed exchange event time (audit AUD-DATA-001).
        """
        now = now or time.time()
        report: dict[str, Any] = {}
        for symbol, quote in self._quotes.items():
            report[symbol] = {
                "age_seconds": quote.age_seconds(now),
                "status": self._symbol_status(quote, now),
                "stale_after_seconds": self._stale_after,
                "inconsistent_quote": quote.inconsistent_quote,
                "freshness_basis": FRESHNESS_BASIS,
            }
        return report

    # ------------------------------------------------------------------ cycle

    def _register_failure(
        self,
        errors: list[str],
        fetched: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        """Record a failed cycle and compute the backoff delay (never raises).

        ``retry_after`` carries the largest Retry-After header seen this
        cycle (HTTP 429/418): when present the wait is at least that long —
        retrying into a rate limit only extends it (audit AUD-14).
        """
        self._stats.failed_cycles += 1
        self._stats.consecutive_failures += 1
        self._stats.last_error = "; ".join(errors)[:500]
        delay = min(
            BACKOFF_MAX_SECONDS,
            BACKOFF_BASE_SECONDS * (2 ** (self._stats.consecutive_failures - 1)),
        )
        if retry_after is not None and retry_after > delay:
            delay = retry_after
        self._stats.next_retry_delay = delay
        fetched_part = (
            f"{fetched}/{len(self._symbols)} fetched" if fetched is not None else "cycle error"
        )
        logger.warning(
            "market data cycle failed (%s): %s; next retry in %.1fs",
            fetched_part,
            self._stats.last_error,
            delay,
        )

    async def poll_once(self) -> bool:
        """Run one polling cycle over all symbols.

        Returns True only when EVERY symbol was fetched AND accepted by the
        data-quality gate (a full valid set — audit AUD-STREAM-003).
        Per-symbol errors (including malformed payloads, AUD-STREAM-001) are
        caught here and turned into a failed cycle with backoff; they never
        propagate out of this method.
        """
        self._stats.cycles += 1
        fetched = 0
        accepted = 0
        errors: list[str] = []
        retry_after: float | None = None
        for symbol in self._symbols:
            try:
                book = await self._client.book_ticker(symbol)
                ticker = await self._client.ticker_24hr(symbol)
                fetched += 1
                if await self._apply_quote(symbol, book, ticker):
                    accepted += 1
                else:
                    errors.append(f"{symbol}: rejected by data-quality gate")
            except BinanceDataError as exc:
                # Malformed/mismatched payload: HTTP worked, the DATA is
                # unusable — count it as a quality rejection so
                # `rejected_quotes` reflects reality (audit AUD-05), and
                # keep the last good quote (no substitution).
                errors.append(f"{symbol}: {exc}")
                self._stats.rejected_quotes += 1
            except BinanceAPIError as exc:
                # Transport-level (network / HTTP status), incl. rate limits.
                errors.append(f"{symbol}: {exc}")
                if exc.retry_after is not None:
                    retry_after = max(retry_after or 0.0, exc.retry_after)
            except Exception as exc:  # noqa: BLE001 — one bad symbol must not kill the cycle
                errors.append(f"{symbol}: unexpected {type(exc).__name__}: {exc}")

        self._stats.quotes_fetched += fetched
        self._stats.quotes_accepted += accepted

        if accepted == len(self._symbols):
            if self._stats.consecutive_failures > 0:
                # Recovery after a failure episode — this is what "reconnects"
                # means; raw retries are already counted by failed_cycles
                # (audit AUD3-008).
                self._stats.reconnects += 1
            self._stats.successful_cycles += 1
            self._stats.consecutive_failures = 0
            self._stats.next_retry_delay = 0.0
            self._stats.last_error = None
            self._stats.last_success_at = time.time()
            return True

        self._register_failure(errors, fetched=fetched, retry_after=retry_after)
        return False

    async def _apply_quote(
        self, symbol: str, book: dict[str, Any], ticker: dict[str, Any]
    ) -> bool:
        """Publish a quote if it passes the data-quality gate.

        Returns True when accepted. A rejected quote (inconsistent bid>ask or
        incomplete book) keeps the last known-good quote untouched, flags
        `inconsistent_quote` and increments `stats.rejected_quotes`
        (spec 11/66: no data substitution).
        """
        bid: Decimal | None = book.get("bid_price")
        ask: Decimal | None = book.get("ask_price")
        spread = compute_spread(bid, ask) if bid is not None and ask is not None else None
        quote = self._quotes[symbol]
        now = time.time()
        async with self._lock:
            if bid is None or ask is None or spread is None:
                # Quality gate: inconsistent (bid>ask / non-positive) or
                # incomplete quote — do NOT publish, keep last good data.
                quote.inconsistent_quote = True
                self._stats.rejected_quotes += 1
                logger.warning(
                    "rejected %s quote for %s (quality gate)",
                    "inconsistent" if bid is not None and ask is not None else "incomplete",
                    symbol,
                )
                return False
            quote.inconsistent_quote = False
            quote.bid = bid
            quote.ask = ask
            quote.bid_qty = book.get("bid_qty")
            quote.ask_qty = book.get("ask_qty")
            quote.spread = spread
            quote.last = ticker.get("last_price")
            quote.quote_volume = ticker.get("quote_volume")
            quote.price_change_percent = ticker.get("price_change_percent")
            quote.event_time_ms = book.get("event_time_ms")
            quote.received_at = now
            return True

    # -------------------------------------------------------------------- loop

    async def _run(self) -> None:
        logger.info(
            "market data stream started: symbols=%s interval=%.1fs stale_after=%.1fs",
            ",".join(self._symbols),
            self._poll_interval,
            self._stale_after,
        )
        while self._running:
            started = time.monotonic()
            try:
                success = await self.poll_once()
            except Exception as exc:  # noqa: BLE001 — last-resort guard: a crashed
                # cycle must never kill the background task (AUD-STREAM-001).
                logger.exception("market data cycle crashed; stream stays alive")
                self._register_failure([f"cycle crashed: {type(exc).__name__}: {exc}"])
                success = False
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
