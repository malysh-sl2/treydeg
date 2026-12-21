"""API contract regressions: distinct poll/stale fields, freshness basis.

Covers audit findings AUD-API-001 (`poll_interval_seconds` contained the
stale threshold) and AUD-DATA-001 (receive time must be labeled as such).
"""

from __future__ import annotations


async def test_poll_interval_and_stale_threshold_reported_separately(app_client):
    """AUD-API-001: the two distinct settings must appear in distinct fields.

    conftest app_client sets poll_interval_seconds=3600 and
    stale_after_seconds=5 — different values, so a mix-up is detectable.
    """
    client, _app, _fake = app_client
    resp = await client.get("/api/system/status")
    assert resp.status_code == 200
    stream_block = resp.json()["market_stream"]
    assert stream_block["poll_interval_seconds"] == 3600.0
    assert stream_block["stale_after_seconds"] == 5.0
    assert stream_block["poll_interval_seconds"] != stream_block["stale_after_seconds"]


async def test_freshness_basis_labeled_everywhere(app_client):
    """AUD-DATA-001: local receive time must be explicitly labeled."""
    client, _app, _fake = app_client

    status = (await client.get("/api/system/status")).json()
    assert status["market_stream"]["freshness_basis"] == "local_receive_time"

    symbols = (await client.get("/api/market/symbols")).json()
    for symbol in symbols["symbols"]:
        assert symbol["freshness_basis"] == "local_receive_time"

    price = (await client.get("/api/market/prices/BTCUSDT")).json()
    assert price["freshness"]["freshness_basis"] == "local_receive_time"
    # Separate time axes: exchange event time (absent for Spot bookTicker)
    # vs local receive time — never conflated.
    assert price["data"]["event_time_ms"] is None
    assert price["data"]["received_at_utc"] > 0


async def test_stream_counters_expose_transport_vs_accepted(app_client):
    """AUD-STREAM-003: transport success and accepted quotes are separate.

    The fixture runs at least one full good cycle (its explicit poll_once);
    the background task may add more, so assert >= 5 rather than an exact
    total. Accepted can never exceed fetched.
    """
    client, _app, _fake = app_client
    stream_block = (await client.get("/api/system/status")).json()["market_stream"]
    assert stream_block["quotes_fetched"] >= 5  # one good cycle in fixture
    assert stream_block["quotes_accepted"] == stream_block["quotes_fetched"]
    assert stream_block["rejected_quotes"] == 0
