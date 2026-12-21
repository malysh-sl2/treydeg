"""Regression tests: malformed data must not kill the polling task.

Covers audit findings AUD-STREAM-001 (malformed/unexpected response ends the
background task) and AUD-DATA-001 (receive time vs event time, repeated
payloads, timestamp units, missing source time).
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.market_data.binance_client import (
    BinanceAPIError,
    BinanceDataError,
    BinancePublicClient,
    extract_event_time_ms,
)
from app.market_data.stream import FRESHNESS_BASIS, MarketDataStream


def make_book(symbol: str, bid: str = "100.0", ask: str = "101.0") -> dict[str, Any]:
    return {
        "symbol": symbol,
        "bid_price": Decimal(bid),
        "bid_qty": Decimal("1"),
        "ask_price": Decimal(ask),
        "ask_qty": Decimal("1"),
        "event_time_ms": None,
    }


def make_ticker(symbol: str) -> dict[str, Any]:
    return {
        "last_price": Decimal("100.5"),
        "quote_volume": Decimal("1000"),
        "price_change_percent": Decimal("1.0"),
    }


class ScriptedClient:
    """Duck-typed stream client: scripted failures, then valid quotes."""

    def __init__(self, fail_first_n: int = 0, error: Exception | None = None) -> None:
        self.calls = 0
        self.fail_first_n = fail_first_n
        self.error = error or KeyError("bidPrice")

    async def book_ticker(self, symbol: str) -> dict[str, Any]:
        self.calls += 1
        if self.calls <= self.fail_first_n:
            raise self.error
        return make_book(symbol)

    async def ticker_24hr(self, symbol: str) -> dict[str, Any]:
        return make_ticker(symbol)


class EventTimeClient:
    """Client returning a payload with an exchange event time."""

    def __init__(self, event_time_ms: int | None) -> None:
        self.event_time_ms = event_time_ms

    async def book_ticker(self, symbol: str) -> dict[str, Any]:
        book = make_book(symbol)
        book["event_time_ms"] = self.event_time_ms
        return book

    async def ticker_24hr(self, symbol: str) -> dict[str, Any]:
        return make_ticker(symbol)


# ------------------------------------------------------------------ client


async def test_missing_key_raises_controlled_data_error():
    """Missing bidPrice must surface as BinanceDataError, not KeyError."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v3/ticker/bookTicker":
            return httpx.Response(200, json={"symbol": "BTCUSDT"})
        return httpx.Response(200, json={})

    client = BinancePublicClient(transport=httpx.MockTransport(handler))
    with pytest.raises(BinanceDataError) as excinfo:
        await client.book_ticker("BTCUSDT")
    assert not isinstance(excinfo.value, KeyError)
    assert isinstance(excinfo.value, BinanceAPIError)  # handled by poll loop
    await client.close()


async def test_non_numeric_field_raises_controlled_data_error():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v3/ticker/bookTicker":
            return httpx.Response(
                200,
                json={
                    "symbol": "BTCUSDT",
                    "bidPrice": "not-a-number",
                    "bidQty": "1",
                    "askPrice": "1",
                    "askQty": "1",
                },
            )
        return httpx.Response(200, json={})

    client = BinancePublicClient(transport=httpx.MockTransport(handler))
    with pytest.raises(BinanceDataError):
        await client.book_ticker("BTCUSDT")
    await client.close()


async def test_http_client_exception_is_wrapped():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = BinancePublicClient(transport=httpx.MockTransport(handler))
    with pytest.raises(BinanceAPIError) as excinfo:
        await client.book_ticker("BTCUSDT")
    assert "Network error" in str(excinfo.value)
    await client.close()


# ------------------------------------------------------------------ stream


async def test_poll_once_survives_keyerror_and_recovers():
    """A parser KeyError becomes a failed cycle; the next valid cycle recovers."""
    client = ScriptedClient(fail_first_n=1, error=KeyError("bidPrice"))
    stream = MarketDataStream(client, symbols=("BTCUSDT",), poll_interval=3600, stale_after=5)

    assert await stream.poll_once() is False  # no exception escapes
    stats = stream.get_stats()
    assert stats.failed_cycles == 1
    assert "KeyError" in (stats.last_error or "")
    assert stats.consecutive_failures == 1

    assert await stream.poll_once() is True  # recovery on next valid response
    stats = stream.get_stats()
    assert stats.successful_cycles == 1
    assert stats.consecutive_failures == 0
    assert stream.get_quote("BTCUSDT") is not None


async def test_poll_once_survives_unexpected_client_exception():
    client = ScriptedClient(fail_first_n=1, error=RuntimeError("boom"))
    stream = MarketDataStream(client, symbols=("BTCUSDT",), poll_interval=3600, stale_after=5)
    assert await stream.poll_once() is False
    assert "RuntimeError" in (stream.get_stats().last_error or "")
    assert await stream.poll_once() is True


async def test_background_task_survives_crashing_cycles():
    """_run() must keep the task alive across unexpected exceptions (AUD-STREAM-001)."""
    client = ScriptedClient(fail_first_n=10_000, error=RuntimeError("always"))
    stream = MarketDataStream(client, symbols=("BTCUSDT",), poll_interval=0.01, stale_after=5)
    stream.start()
    try:
        # Wait for at least two cycles (first failure -> ~1s backoff).
        for _ in range(300):
            if stream.get_stats().cycles >= 2:
                break
            await asyncio.sleep(0.05)
        stats = stream.get_stats()
        assert stats.cycles >= 2
        assert stats.failed_cycles >= 2
        assert stream._task is not None and not stream._task.done()
        # Recovery inside the running task once the client heals.
        client.fail_first_n = 0
        for _ in range(300):
            if stats.successful_cycles >= 1:
                break
            await asyncio.sleep(0.05)
        assert stream.get_stats().successful_cycles >= 1
        assert stream._task is not None and not stream._task.done()
    finally:
        await stream.stop()
    assert stream._task is None


# ------------------------------------------------------- event vs receive time


def test_extract_event_time_milliseconds_passthrough():
    assert extract_event_time_ms({"E": 1_700_000_000_123}) == 1_700_000_000_123


def test_extract_event_time_seconds_normalized_to_ms():
    # Values < 10^12 are epoch seconds -> normalized to milliseconds.
    assert extract_event_time_ms({"T": 1_700_000_000}) == 1_700_000_000_000


def test_extract_event_time_missing_returns_none():
    # Spot bookTicker has no timestamp — honest None, never invented.
    assert extract_event_time_ms({"symbol": "BTCUSDT"}) is None
    assert extract_event_time_ms({"E": None}) is None


def test_extract_event_time_garbage_raises_data_error():
    with pytest.raises(BinanceDataError):
        extract_event_time_ms({"E": "not-a-time"})
    with pytest.raises(BinanceDataError):
        extract_event_time_ms({"E": -1})


async def test_quote_records_event_time_when_source_provides_it():
    client = EventTimeClient(event_time_ms=1_700_000_000_123)
    stream = MarketDataStream(client, symbols=("BTCUSDT",), poll_interval=3600, stale_after=5)
    assert await stream.poll_once() is True
    assert stream.get_quote("BTCUSDT").event_time_ms == 1_700_000_000_123


async def test_repeated_payload_documents_receive_based_freshness():
    """Identical payloads: receive time updates, event time stays absent.

    This documents the CURRENT limitation honestly: freshness is local
    receive time (`freshness_basis`), and duplicate/gap detection (DATA-004)
    is NOT implemented for this endpoint — see requirements.csv DATA-004.
    """

    class StaticClient:
        async def book_ticker(self, symbol: str) -> dict[str, Any]:
            return make_book(symbol)

        async def ticker_24hr(self, symbol: str) -> dict[str, Any]:
            return make_ticker(symbol)

    stream = MarketDataStream(
        StaticClient(), symbols=("BTCUSDT",), poll_interval=3600, stale_after=5
    )
    assert await stream.poll_once() is True
    first = stream.get_quote("BTCUSDT")
    first_received = first.received_at
    await asyncio.sleep(0.01)
    assert await stream.poll_once() is True  # same payload again -> still "success"
    second = stream.get_quote("BTCUSDT")
    # Local receive time advanced; no event time exists to compare.
    assert second.received_at is not None and second.received_at > first_received
    assert second.event_time_ms is None
    report = stream.freshness_report()["BTCUSDT"]
    assert report["freshness_basis"] == FRESHNESS_BASIS == "local_receive_time"
