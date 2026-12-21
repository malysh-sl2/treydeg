"""Freshness/staleness control and reconnect backoff (spec 11/12/60 groups 4-6)."""

from __future__ import annotations

import time

from app.market_data.stream import (
    BACKOFF_BASE_SECONDS,
    BACKOFF_MAX_SECONDS,
    CONNECTION_CONNECTED,
    CONNECTION_DISCONNECTED,
    CONNECTION_NO_DATA,
    CONNECTION_STALE,
    MarketDataStream,
)


async def test_stream_status_connected_after_poll(app_client):
    _client, app, _fake = app_client
    stream: MarketDataStream = app.state.stream
    assert stream.connection_status() == CONNECTION_CONNECTED


async def test_stream_no_data_before_first_poll(fake_binance, tmp_path):
    from app.market_data.binance_client import BinancePublicClient
    import httpx

    client = BinancePublicClient(transport=httpx.MockTransport(fake_binance.handler))
    stream = MarketDataStream(client, poll_interval=3600, stale_after=5)
    # Before any polling cycle there is genuinely no data yet (not "stale").
    assert stream.connection_status() == CONNECTION_NO_DATA
    assert stream.get_stats().cycles == 0
    await client.close()


async def test_stale_when_data_old(app_client):
    _client, app, _fake = app_client
    stream: MarketDataStream = app.state.stream
    quote = stream.get_quote("BTCUSDT")
    assert quote is not None and quote.received_at is not None
    # Age the quote artificially beyond the threshold
    quote.received_at = time.time() - (stream.stale_after + 1)
    status = stream.connection_status()
    assert status == CONNECTION_STALE
    report = stream.freshness_report()["BTCUSDT"]
    assert report["status"] == CONNECTION_STALE
    assert report["age_seconds"] > stream.stale_after


async def test_disconnected_when_very_old(app_client):
    _client, app, _fake = app_client
    stream: MarketDataStream = app.state.stream
    quote = stream.get_quote("BTCUSDT")
    quote.received_at = time.time() - (stream.stale_after * 4 + 1)
    assert stream.connection_status() == CONNECTION_DISCONNECTED


async def test_stale_does_not_fake_new_data(app_client):
    """Staleness must be flagged; the old value is kept, never replaced."""
    _client, app, _fake = app_client
    stream: MarketDataStream = app.state.stream
    quote = stream.get_quote("BTCUSDT")
    old_last = quote.last
    quote.received_at = time.time() - (stream.stale_after + 1)
    report = stream.freshness_report()["BTCUSDT"]
    assert report["status"] == CONNECTION_STALE
    # Value unchanged — no substitution
    assert quote.last == old_last


async def test_backoff_grows_exponentially_and_caps(fake_binance):
    import httpx
    from app.market_data.binance_client import BinancePublicClient

    fake_binance.failing_symbols.update(
        {"BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"}
    )
    client = BinancePublicClient(transport=httpx.MockTransport(fake_binance.handler))
    stream = MarketDataStream(client, poll_interval=3600, stale_after=5)

    delays = []
    for _ in range(8):
        ok = await stream.poll_once()
        assert ok is False
        delays.append(stream.get_stats().next_retry_delay)

    # 1, 2, 4, 8, 16, 32, 60, 60 — exponential then capped at 60
    assert delays[0] == BACKOFF_BASE_SECONDS
    assert delays[1] == BACKOFF_BASE_SECONDS * 2
    assert delays[2] == BACKOFF_BASE_SECONDS * 4
    assert max(delays) == BACKOFF_MAX_SECONDS
    assert stream.get_stats().consecutive_failures == 8
    await client.close()


async def test_recovery_after_failures(fake_binance):
    import httpx
    from app.market_data.binance_client import BinancePublicClient

    fake_binance.failing_symbols.update(
        {"BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"}
    )
    client = BinancePublicClient(transport=httpx.MockTransport(fake_binance.handler))
    stream = MarketDataStream(client, poll_interval=3600, stale_after=5)
    assert await stream.poll_once() is False
    assert stream.get_stats().consecutive_failures == 1
    # Failures cleared → next cycle succeeds and resets backoff
    fake_binance.failing_symbols.clear()
    assert await stream.poll_once() is True
    stats = stream.get_stats()
    assert stats.consecutive_failures == 0
    assert stats.next_retry_delay == 0.0
    assert stream.connection_status() == CONNECTION_CONNECTED
    await client.close()


async def test_inconsistent_quote_rejected_and_keeps_last_good(fake_binance):
    import httpx
    from app.market_data.binance_client import BinancePublicClient

    client = BinancePublicClient(transport=httpx.MockTransport(fake_binance.handler))
    stream = MarketDataStream(client, poll_interval=3600, stale_after=5)
    await stream.poll_once()
    good_bid = stream.get_quote("BTCUSDT").bid

    fake_binance.invert_bid_ask.add("BTCUSDT")
    await stream.poll_once()
    quote = stream.get_quote("BTCUSDT")
    assert quote.inconsistent_quote is True
    assert stream.get_stats().rejected_quotes == 1
    # Last GOOD quote preserved (no bad data published)
    assert quote.bid == good_bid
    await client.close()
