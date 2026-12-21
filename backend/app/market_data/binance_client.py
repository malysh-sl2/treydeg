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

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        try:
            response = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise BinanceAPIError(f"Network error calling {path}: {exc}") from exc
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
        """GET /api/v3/ticker/bookTicker — best bid/ask for one symbol."""
        data = await self._get("/api/v3/ticker/bookTicker", {"symbol": symbol})
        return {
            "symbol": data["symbol"],
            "bid_price": Decimal(data["bidPrice"]),
            "bid_qty": Decimal(data["bidQty"]),
            "ask_price": Decimal(data["askPrice"]),
            "ask_qty": Decimal(data["askQty"]),
        }

    async def ticker_24hr(self, symbol: str) -> dict[str, Any]:
        """GET /api/v3/ticker/24hr — 24h statistics for one symbol."""
        data = await self._get("/api/v3/ticker/24hr", {"symbol": symbol})
        return {
            "symbol": data["symbol"],
            "last_price": Decimal(data["lastPrice"]),
            "price_change_percent": Decimal(data["priceChangePercent"]),
            "quote_volume": Decimal(data["quoteVolume"]),
            "high_price": Decimal(data["highPrice"]),
            "low_price": Decimal(data["lowPrice"]),
        }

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
