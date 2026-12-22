"""Binance public Spot REST client (spec section 11).

Only public market-data endpoints are used. No private/trading endpoints exist
in this class by design (spec section 56 — real trading forbidden).

Network access to api.binance.com is BLOCKED inside the development sandbox,
so unit tests exercise this client with httpx.MockTransport. Live verification
must happen on the user's machine (DIAGNOSTICS.bat) — status UNVERIFIED until
then.
"""

from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

logger = logging.getLogger(__name__)

BINANCE_SPOT_BASE_URL = "https://api.binance.com"

# Response used-weight window header (best-effort rate-limit observability).
_USED_WEIGHT_HEADER = "X-MBX-USED-WEIGHT-1M"


class BinanceAPIError(Exception):
    """Raised when Binance responds with an error or unreachable network."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        # Seconds from the Retry-After header on HTTP 429/418 — the stream
        # honours it instead of hammering a rate-limited API (audit AUD-14).
        self.retry_after = retry_after


class BinanceDataError(BinanceAPIError):
    """Response failed schema/field validation (controlled data error).

    Raised instead of leaking KeyError/InvalidOperation out of the parsers so
    the polling loop can log it, back off and retry instead of dying
    (audit AUD-STREAM-001). status_code stays None: the HTTP call succeeded;
    the payload itself was malformed. The data-quality gate counts these as
    rejected quotes (never published, last good quote kept — audit AUD-05).
    """


# Binance event/transaction time fields (milliseconds since epoch, UTC).
EVENT_TIME_KEYS = ("E", "T", "transactTime", "eventTime")
# Magnitude bands for normalization to epoch milliseconds (audit AUD-06):
#   raw < 10**11   → epoch SECONDS      (now ≈ 1.7e9)  → ×1000
#   raw < 10**14   → epoch MILLISECONDS (now ≈ 1.7e12)  → as-is
#   raw < 10**17   → epoch MICROSECONDS (now ≈ 1.7e15)  → ÷1000 (integer)
#   otherwise      → unknown (ns / garbage) → REJECTED, never guessed.
_EVENT_TIME_SECONDS_MAX = 10**11
_EVENT_TIME_MICROSECONDS_MAX = 10**14
_EVENT_TIME_UNKNOWN_MAX = 10**17


def extract_event_time_ms(data: dict[str, Any]) -> int | None:
    """Best-effort exchange event/transaction time in milliseconds (UTC).

    Spot bookTicker does not include any timestamp field; then this returns
    None and freshness MUST fall back to local receive time — the local fetch
    age is explicitly NOT confirmed market-event freshness (spec 12/60,
    audit AUD-DATA-001). If the source does provide one of EVENT_TIME_KEYS it
    is normalized by magnitude (seconds / milliseconds / microseconds — see
    the band constants above). Zero, negative, fractional, boolean or
    unknown-magnitude (≥ 10**17, e.g. nanoseconds) values raise
    BinanceDataError (never invented, never silently mis-scaled — audit
    AUD-06). A missing/None field returns None.
    """
    for key in EVENT_TIME_KEYS:
        if key not in data or data[key] is None:
            continue
        value = data[key]
        if isinstance(value, bool):
            raise BinanceDataError(f"Malformed event time field {key!r}: {value!r}")
        try:
            if isinstance(value, float) and not value.is_integer():
                # e.g. 1700000000.5 — truncating would invent precision.
                raise BinanceDataError(
                    f"Fractional event time field {key!r}: {value!r}"
                )
            raw = int(value) if isinstance(value, (int, float)) else int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise BinanceDataError(
                f"Malformed event time field {key!r}: {value!r}"
            ) from exc
        if raw <= 0:
            raise BinanceDataError(f"Non-positive event time field {key!r}: {value!r}")
        if raw < _EVENT_TIME_SECONDS_MAX:
            return raw * 1000
        if raw < _EVENT_TIME_MICROSECONDS_MAX:
            return raw
        if raw < _EVENT_TIME_UNKNOWN_MAX:
            return raw // 1000
        raise BinanceDataError(
            f"Unknown-magnitude event time field {key!r}: {value!r} "
            f"(expected s / ms / µs epoch)"
        )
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
        # Path of the most recent request (labels the latency in the UI).
        self.last_latency_endpoint: str | None = None
        # Last seen used-weight for the 1-minute window (None = not reported).
        self.last_used_weight: int | None = None

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        import time as _time

        started = _time.perf_counter()
        try:
            response = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            self.last_latency_ms = round((_time.perf_counter() - started) * 1000, 3)
            self.last_latency_endpoint = path
            raise BinanceAPIError(f"Network error calling {path}: {exc}") from exc
        self.last_latency_ms = round((_time.perf_counter() - started) * 1000, 3)
        self.last_latency_endpoint = path
        weight = response.headers.get(_USED_WEIGHT_HEADER)
        if weight is not None:
            try:
                self.last_used_weight = int(weight)
                logger.debug("binance used-weight %s for %s", weight, path)
            except ValueError:
                pass
        if response.status_code in (429, 418):
            # Rate limited: surface Retry-After so the stream can wait
            # instead of retrying into the same wall (audit AUD-14).
            retry_after: float | None = None
            header = response.headers.get("Retry-After")
            if header is not None:
                try:
                    retry_after = max(0.0, float(header))
                except ValueError:
                    retry_after = None
            raise BinanceAPIError(
                f"Binance returned {response.status_code} for {path} "
                f"(rate limited, retry_after={retry_after})",
                status_code=response.status_code,
                retry_after=retry_after,
            )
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
        # Symbol cross-check: a wrong-symbol payload must never be published
        # under the requested key (audit AUD-01).
        if data.get("symbol") != symbol:
            raise BinanceDataError(
                f"bookTicker symbol mismatch: requested {symbol}, "
                f"got {data.get('symbol')!r}"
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
        # NaN / Inf / non-positive prices and quantities are never published
        # (audit AUD-05): Decimal comparisons on NaN would raise anyway, so
        # reject explicitly and let the quality gate count the rejection.
        for field in ("bid_price", "ask_price", "bid_qty", "ask_qty"):
            value = parsed[field]
            if not value.is_finite() or value <= 0:
                raise BinanceDataError(
                    f"Invalid {field} for {symbol}: {value} (non-finite or non-positive)"
                )
        parsed["event_time_ms"] = extract_event_time_ms(data)
        return parsed

    async def ticker_24hr(self, symbol: str) -> dict[str, Any]:
        """GET /api/v3/ticker/24hr — 24h statistics for one symbol."""
        data = await self._get("/api/v3/ticker/24hr", {"symbol": symbol})
        if not isinstance(data, dict):
            raise BinanceDataError(
                f"ticker_24hr for {symbol} is not an object: {type(data).__name__}"
            )
        # Same symbol cross-check as bookTicker (audit AUD-01).
        if data.get("symbol") != symbol:
            raise BinanceDataError(
                f"ticker_24hr symbol mismatch: requested {symbol}, "
                f"got {data.get('symbol')!r}"
            )
        try:
            parsed: dict[str, Any] = {
                "symbol": data["symbol"],
                "last_price": Decimal(str(data["lastPrice"])),
                "price_change_percent": Decimal(str(data["priceChangePercent"])),
                "quote_volume": Decimal(str(data["quoteVolume"])),
                "high_price": Decimal(str(data["highPrice"])),
                "low_price": Decimal(str(data["lowPrice"])),
            }
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            raise BinanceDataError(f"Malformed ticker_24hr for {symbol}: {exc}") from exc
        # price_change_percent may legitimately be negative; prices/volume
        # may not be non-finite (audit AUD-05).
        for field in ("last_price", "quote_volume", "high_price", "low_price"):
            if not parsed[field].is_finite():
                raise BinanceDataError(
                    f"Non-finite {field} for {symbol}: {parsed[field]}"
                )
        if not parsed["price_change_percent"].is_finite():
            raise BinanceDataError(
                f"Non-finite price_change_percent for {symbol}: "
                f"{parsed['price_change_percent']}"
            )
        return parsed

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
        # Every malformed row must become BinanceDataError, never an
        # IndexError/InvalidOperation escaping into the endpoint as HTTP 500
        # or a NaN candle reaching the UI (audit AUD-04).
        if not isinstance(data, list):
            raise BinanceDataError(
                f"klines for {symbol} is not a list: {type(data).__name__}"
            )
        candles: list[dict[str, Any]] = []
        try:
            for row in data:
                if not isinstance(row, (list, tuple)) or len(row) < 8:
                    raise BinanceDataError(
                        f"Malformed kline row for {symbol}: {row!r}"
                    )
                open_ms = int(row[0])
                close_time_ms = int(row[6])
                candle = {
                    "open_time_ms": open_ms,
                    "open_time_utc": open_ms / 1000.0,
                    "open": Decimal(str(row[1])),
                    "high": Decimal(str(row[2])),
                    "low": Decimal(str(row[3])),
                    "close": Decimal(str(row[4])),
                    "volume": Decimal(str(row[5])),
                    "close_time_ms": close_time_ms,
                    "quote_volume": Decimal(str(row[7])),
                }
                for field in ("open", "high", "low", "close", "volume", "quote_volume"):
                    if not candle[field].is_finite():
                        raise BinanceDataError(
                            f"Non-finite {field} in klines for {symbol}: {candle[field]}"
                        )
                candles.append(candle)
        except BinanceDataError:
            raise
        except (InvalidOperation, ValueError, TypeError, IndexError) as exc:
            raise BinanceDataError(f"Malformed klines for {symbol}: {exc}") from exc
        return candles


def compute_spread(bid: Decimal, ask: Decimal) -> dict[str, Decimal] | None:
    """Compute spread in absolute terms, percent and basis points.

    Returns None when the quote is not internally consistent — non-finite
    (NaN/Inf), non-positive or bid > ask — so callers can flag data-quality
    issues instead of publishing a negative/NaN spread (spec sections 11/12:
    no data substitution; audit AUD-05).
    """
    # is_finite() must come first: Decimal comparisons involving NaN raise
    # InvalidOperation instead of returning False.
    if not bid.is_finite() or not ask.is_finite():
        return None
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
