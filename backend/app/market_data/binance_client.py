"""Binance public Spot REST client (spec section 11).

Only public market-data endpoints are used. No private/trading endpoints exist
in this class by design (spec section 56 — real trading forbidden).

Network access to api.binance.com is BLOCKED inside the development sandbox,
so unit tests exercise this client with httpx.MockTransport. Live verification
must happen on the user's machine (DIAGNOSTICS.bat) — status UNVERIFIED until
then.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

BINANCE_SPOT_BASE_URL = "https://api.binance.com"


class BinanceAPIError(Exception):
    """Raised when Binance responds with an error or unreachable network."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class BinanceDataError(BinanceAPIError):
    """Response failed schema/field validation (controlled data error).

    Raised instead of leaking KeyError/InvalidOperation out of the parsers so
    the polling loop can log it, back off and retry instead of dying
    (audit AUD-STREAM-001). status_code stays None: the HTTP call succeeded;
    the payload itself was malformed.
    """


# Binance event/transaction time fields (milliseconds since epoch, UTC).
EVENT_TIME_KEYS = ("E", "T", "transactTime", "eventTime")
# Values below this are treated as epoch SECONDS and normalized to ms.
_EVENT_TIME_S_TO_MS_THRESHOLD = 10**12


def extract_event_time_ms(data: dict[str, Any]) -> int | None:
    """Best-effort exchange event/transaction time in milliseconds (UTC).

    Spot bookTicker does not include any timestamp field; then this returns
    None and freshness MUST fall back to local receive time — the local fetch
    age is explicitly NOT confirmed market-event freshness (spec 12/60,
    audit AUD-DATA-001). If the source does provide one of EVENT_TIME_KEYS it
    is normalized: values < 10**12 are epoch seconds, otherwise milliseconds.
    A present-but-garbage value raises BinanceDataError (never invented).
    """
    for key in EVENT_TIME_KEYS:
        if key not in data or data[key] is None:
            continue
        value = data[key]
        if isinstance(value, bool):
            raise BinanceDataError(f"Malformed event time field {key!r}: {value!r}")
        try:
            raw = int(value) if isinstance(value, (int, float)) else int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise BinanceDataError(
                f"Malformed event time field {key!r}: {value!r}"
            ) from exc
        if raw < 0:
            raise BinanceDataError(f"Negative event time field {key!r}: {value!r}")
        return raw * 1000 if raw < _EVENT_TIME_S_TO_MS_THRESHOLD else raw
    return None


class BinancePublicClient:
    """Minimal async client for public Binance Spot market data."""

    def __init__(
        self,
        base_url: str = BINANCE_SPOT_BASE_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout_seconds,
            transport=transport,
            headers={"User-Agent": "CryptoAIScalperPro/0.1 (paper-trading research)"},
        )
        # Round-trip latency of the most recent request, milliseconds.
        # Measured (perf_counter), never estimated — spec section 50 (SYS-015).
        self.last_latency_ms: float | None = None

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        import time as _time

        started = _time.perf_counter()
        try:
            response = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            self.last_latency_ms = round((_time.perf_counter() - started) * 1000, 3)
            raise BinanceAPIError(f"Network error calling {path}: {exc}") from exc
        self.last_latency_ms = round((_time.perf_counter() - started) * 1000, 3)
        if response.status_code != 200:
            raise BinanceAPIError(
                f"Binance returned {response.status_code} for {path}",
                status_code=response.status_code,
            )
        try:
            return response.json()
        except ValueError as exc:
            raise BinanceAPIError(f"Invalid JSON from {path}") from exc

    async def ping(self) -> bool:
        """GET /api/v3/ping — connectivity check."""
        await self._get("/api/v3/ping")
        return True

    async def book_ticker(self, symbol: str) -> dict[str, Any]:
        """GET /api/v3/ticker/bookTicker — best bid/ask for one symbol.

        Spot bookTicker payload carries no timestamp, so `event_time_ms` is
        None unless the source includes an event/transaction time field (see
        `extract_event_time_ms`). Malformed payloads raise BinanceDataError
        instead of leaking KeyError/InvalidOperation (audit AUD-STREAM-001).
        """
        data = await self._get("/api/v3/ticker/bookTicker", {"symbol": symbol})
        if not isinstance(data, dict):
            raise BinanceDataError(
                f"bookTicker for {symbol} is not an object: {type(data).__name__}"
            )
        try:
            parsed: dict[str, Any] = {
                "symbol": data["symbol"],
                "bid_price": Decimal(str(data["bidPrice"])),
                "bid_qty": Decimal(str(data["bidQty"])),
                "ask_price": Decimal(str(data["askPrice"])),
                "ask_qty": Decimal(str(data["askQty"])),
            }
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            raise BinanceDataError(f"Malformed bookTicker for {symbol}: {exc}") from exc
        parsed["event_time_ms"] = extract_event_time_ms(data)
        return parsed

    async def ticker_24hr(self, symbol: str) -> dict[str, Any]:
        """GET /api/v3/ticker/24hr — 24h statistics for one symbol."""
        data = await self._get("/api/v3/ticker/24hr", {"symbol": symbol})
        if not isinstance(data, dict):
            raise BinanceDataError(
                f"ticker_24hr for {symbol} is not an object: {type(data).__name__}"
            )
        try:
            return {
                "symbol": data["symbol"],
                "last_price": Decimal(str(data["lastPrice"])),
                "price_change_percent": Decimal(str(data["priceChangePercent"])),
                "quote_volume": Decimal(str(data["quoteVolume"])),
                "high_price": Decimal(str(data["highPrice"])),
                "low_price": Decimal(str(data["lowPrice"])),
            }
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            raise BinanceDataError(f"Malformed ticker_24hr for {symbol}: {exc}") from exc

    async def klines(
        self, symbol: str, interval: str, limit: int = 200
    ) -> list[dict[str, Any]]:
        """GET /api/v3/klines — OHLCV candles.

        Timestamps from Binance are milliseconds (spec section 12). We normalize
        to UTC seconds and keep the raw ms value for traceability.
        """
        if limit < 1 or limit > 1000:
            raise ValueError("limit must be within [1, 1000]")
        data = await self._get(
            "/api/v3/klines",
            {"symbol": symbol, "interval": interval, "limit": limit},
        )
        candles: list[dict[str, Any]] = []
        for row in data:
            open_ms = int(row[0])
            candles.append(
                {
                    "open_time_ms": open_ms,
                    "open_time_utc": open_ms / 1000.0,
                    "open": Decimal(str(row[1])),
                    "high": Decimal(str(row[2])),
                    "low": Decimal(str(row[3])),
                    "close": Decimal(str(row[4])),
                    "volume": Decimal(str(row[5])),
                    "close_time_ms": int(row[6]),
                    "quote_volume": Decimal(str(row[7])),
                }
            )
        return candles


def compute_spread(bid: Decimal, ask: Decimal) -> dict[str, Decimal] | None:
    """Compute spread in absolute terms, percent and basis points.

    Returns None when the quote is not internally consistent (bid > ask),
    so callers can flag data-quality issues instead of publishing a
    negative spread (spec sections 11/12: no data substitution).
    """
    if bid <= 0 or ask <= 0 or bid > ask:
        return None
    spread = ask - bid
    mid = (ask + bid) / 2
    percent = (spread / mid) * Decimal(100)
    bps = percent * Decimal(100)
    return {"absolute": spread, "percent": percent, "bps": bps}


def parse_decimal(value: Any) -> Decimal | None:
    """Safely parse a numeric-ish value into Decimal; None on failure."""
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
