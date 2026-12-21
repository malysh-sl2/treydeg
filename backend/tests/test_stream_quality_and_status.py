"""Regression tests: quality-gate vs transport success, aggregate status.

Covers audit findings AUD-STREAM-003 (rejected quote counted as success) and
AUD-STREAM-002 (aggregate `connected` ignoring symbols without data).
"""

from __future__ import annotations

import time

import httpx

from app.market_data.binance_client import BinancePublicClient
from app.market_data.stream import (
    CONNECTION_CONNECTED,
    CONNECTION_DEGRADED,
    CONNECTION_DISCONNECTED,
    CONNECTION_NO_DATA,
    CONNECTION_STALE,
    MarketDataStream,
)

ALL_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT")


def make_stream(fake_binance) -> tuple[MarketDataStream, BinancePublicClient]:
    client = BinancePublicClient(transport=httpx.MockTransport(fake_binance.handler))
    stream = MarketDataStream(client, poll_interval=3600, stale_after=5)
    return stream, client


# ------------------------------------------------------- AUD-STREAM-003


async def test_all_accepted_cycle_counts_as_success(fake_binance):
    stream, client = make_stream(fake_binance)
    assert await stream.poll_once() is True
    stats = stream.get_stats()
    assert stats.quotes_fetched == 5
    assert stats.quotes_accepted == 5
    assert stats.rejected_quotes == 0
    assert stats.successful_cycles == 1
    await client.close()


async def test_all_rejected_cycle_is_not_a_success(fake_binance):
    """Every quote fails the quality gate -> cycle must NOT count as successful."""
    stream, client = make_stream(fake_binance)
    assert await stream.poll_once() is True  # baseline: good quotes
    good_last_success = stream.get_stats().last_success_at

    fake_binance.invert_bid_ask.update(ALL_SYMBOLS)
    assert await stream.poll_once() is False  # transport OK, quality gate failed
    stats = stream.get_stats()
    assert stats.quotes_fetched == 10  # 5 + 5 transport successes
    assert stats.quotes_accepted == 5  # only the first cycle's quotes
    assert stats.rejected_quotes == 5
    assert stats.successful_cycles == 1  # unchanged: no full valid set
    assert stats.last_success_at == good_last_success  # not updated by rejects
    assert stats.failed_cycles == 1
    # Last known-good quotes preserved, flagged inconsistent.
    for symbol in ALL_SYMBOLS:
        quote = stream.get_quote(symbol)
        assert quote.inconsistent_quote is True
        assert quote.bid is not None
    await client.close()


async def test_partial_rejected_cycle_is_not_a_success(fake_binance):
    stream, client = make_stream(fake_binance)
    assert await stream.poll_once() is True

    fake_binance.invert_bid_ask.add("BTCUSDT")
    assert await stream.poll_once() is False  # 4/5 accepted < full valid set
    stats = stream.get_stats()
    assert stats.quotes_fetched == 10
    assert stats.quotes_accepted == 9  # 5 + 4
    assert stats.rejected_quotes == 1
    assert stats.successful_cycles == 1  # unchanged
    assert stats.failed_cycles == 1
    await client.close()


async def test_recovery_to_full_success_after_rejection(fake_binance):
    stream, client = make_stream(fake_binance)
    fake_binance.invert_bid_ask.update(ALL_SYMBOLS)
    assert await stream.poll_once() is False
    fake_binance.invert_bid_ask.clear()
    assert await stream.poll_once() is True
    stats = stream.get_stats()
    assert stats.successful_cycles == 1
    assert stats.consecutive_failures == 0
    assert stats.quotes_accepted == 5
    await client.close()


# ------------------------------------------------------- AUD-STREAM-002


async def test_partial_coverage_is_degraded_not_connected(fake_binance):
    """BTC has fresh data, the other four never received any -> degraded."""
    stream, client = make_stream(fake_binance)
    fake_binance.failing_symbols.update(("ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"))
    assert await stream.poll_once() is False

    # The bug: aggregate used to ignore symbols without received_at and
    # reported 'connected'. Now partial coverage must be visible.
    assert stream.connection_status() == CONNECTION_DEGRADED

    report = stream.freshness_report()
    assert report["BTCUSDT"]["status"] == CONNECTION_CONNECTED
    for symbol in ("ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"):
        assert report[symbol]["status"] == CONNECTION_NO_DATA
    await client.close()


async def test_all_no_data_with_failures_is_disconnected(fake_binance):
    stream, client = make_stream(fake_binance)
    fake_binance.failing_symbols.update(ALL_SYMBOLS)
    assert await stream.poll_once() is False
    assert stream.connection_status() == CONNECTION_DISCONNECTED
    await client.close()


async def test_all_fresh_is_connected(fake_binance):
    stream, client = make_stream(fake_binance)
    assert await stream.poll_once() is True
    assert stream.connection_status() == CONNECTION_CONNECTED
    await client.close()


async def test_fresh_plus_stale_is_stale(fake_binance):
    stream, client = make_stream(fake_binance)
    assert await stream.poll_once() is True
    quote = stream.get_quote("BTCUSDT")
    quote.received_at = time.time() - (stream.stale_after + 1)
    assert stream.connection_status() == CONNECTION_STALE
    await client.close()


async def test_fresh_plus_disconnected_age_is_disconnected(fake_binance):
    stream, client = make_stream(fake_binance)
    assert await stream.poll_once() is True
    quote = stream.get_quote("BTCUSDT")
    quote.received_at = time.time() - (stream.stale_after * 4 + 1)
    assert stream.connection_status() == CONNECTION_DISCONNECTED
    await client.close()


async def test_stale_plus_no_data_reports_stale_worst_wins(fake_binance):
    stream, client = make_stream(fake_binance)
    fake_binance.failing_symbols.add("XRPUSDT")
    assert await stream.poll_once() is False  # XRP never received data
    quote = stream.get_quote("BTCUSDT")
    quote.received_at = time.time() - (stream.stale_after + 1)
    assert stream.connection_status() == CONNECTION_STALE
    await client.close()


async def test_reconnects_counts_recoveries_not_retries(fake_binance):
    """AUD3-008: `reconnects` must count failure->success recoveries.

    Previously every 2nd+ consecutive failed cycle incremented it, i.e. it
    counted raw retries (duplicating failed_cycles).
    """
    stream, client = make_stream(fake_binance)
    fake_binance.failing_symbols.update(ALL_SYMBOLS)

    assert await stream.poll_once() is False
    assert await stream.poll_once() is False
    assert await stream.poll_once() is False
    stats = stream.get_stats()
    assert stats.failed_cycles == 3  # retries live here...
    assert stats.reconnects == 0  # ...and NOT here

    fake_binance.failing_symbols.clear()
    assert await stream.poll_once() is True  # recovery
    assert stream.get_stats().reconnects == 1

    assert await stream.poll_once() is True  # healthy again — no new reconnect
    assert stream.get_stats().reconnects == 1
    await client.close()
