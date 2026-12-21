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


async def test_timing_put_applied_to_live_stream(app_client):
    """AUD3-002: PUT settings must change the RUNNING stream, not just JSON.

    The auditor observed settings.json showing 10/30 while system/status
    still reported the startup values 5/5 — persisted but never applied.
    """
    client, _app, _fake = app_client
    resp = await client.put(
        "/api/settings", json={"poll_interval_seconds": 10, "stale_after_seconds": 30}
    )
    assert resp.status_code == 200
    assert resp.json()["poll_interval_seconds"] == 10

    ms = (await client.get("/api/system/status")).json()["market_stream"]
    assert ms["poll_interval_seconds"] == 10  # fixture started at 3600
    assert ms["stale_after_seconds"] == 30  # fixture started at 5

    settings = (await client.get("/api/settings")).json()
    assert settings["poll_interval_seconds"] == 10
    assert settings["stale_after_seconds"] == 30
    # No contradiction between the three views of the same values.
    assert ms["poll_interval_seconds"] == settings["poll_interval_seconds"]
    assert ms["stale_after_seconds"] == settings["stale_after_seconds"]


async def test_api_latency_is_measured(app_client):
    """AUD3-003: SYS-015 LATENCY exists in the API and is really measured."""
    client, _app, _fake = app_client
    ms = (await client.get("/api/system/status")).json()["market_stream"]
    assert "api_latency_ms" in ms
    # The fixture performed real (mock-transport) requests during poll_once.
    assert ms["api_latency_ms"] is not None
    assert ms["api_latency_ms"] >= 0


def test_persisted_timing_applied_at_startup(tmp_path):
    """AUD3-002: values persisted across restart must drive the NEW stream."""
    import asyncio
    import json

    import httpx

    from app.config import Settings
    from app.main import create_app
    from app.market_data import binance_client
    import app.main as main_module

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "settings.json").write_text(
        json.dumps(
            {
                "default_symbol": "BTCUSDT",
                "default_interval": "1m",
                "poll_interval_seconds": 10,
                "stale_after_seconds": 30,
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(data_dir=data_dir, session_token="tok")
    settings.ensure_dirs()

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("bookTicker"):
            return httpx.Response(
                200,
                json={
                    "symbol": "BTCUSDT",
                    "bidPrice": "1",
                    "bidQty": "1",
                    "askPrice": "2",
                    "askQty": "1",
                },
            )
        if path.endswith("24hr"):
            return httpx.Response(
                200,
                json={
                    "symbol": "BTCUSDT",
                    "lastPrice": "1",
                    "priceChangePercent": "0",
                    "quoteVolume": "1",
                    "highPrice": "1",
                    "lowPrice": "1",
                },
            )
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(handler)
    original = binance_client.BinancePublicClient

    def patched(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    binance_client.BinancePublicClient = patched  # type: ignore[assignment]
    main_module.BinancePublicClient = patched  # type: ignore[assignment]
    try:
        app = create_app(settings)

        async def scenario():
            async with app.router.lifespan_context(app):
                stream = app.state.stream
                # Persisted 10/30 — NOT the Settings defaults 5/5.
                assert stream.poll_interval_seconds == 10
                assert stream.stale_after == 30

        asyncio.run(scenario())
    finally:
        binance_client.BinancePublicClient = original  # type: ignore[assignment]
        main_module.BinancePublicClient = original  # type: ignore[assignment]
