"""Market endpoints: symbols, prices, candles (spec section 11/68)."""

from __future__ import annotations

from decimal import Decimal


async def test_symbols_registry_five_coins(app_client):
    client, _app, _fake = app_client
    resp = await client.get("/api/market/symbols")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 5
    codes = {s["symbol"] for s in body["symbols"]}
    assert codes == {"BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"}
    for s in body["symbols"]:
        assert s["market"] == "spot"
        assert s["status"] in ("connected", "stale", "disconnected", "no_data")


async def test_price_btc_has_bid_ask_spread_volume(app_client):
    client, _app, _fake = app_client
    resp = await client.get("/api/market/prices/BTCUSDT")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "connected"
    data = body["data"]
    assert data["bid"] == "42000.10"
    assert data["ask"] == "42000.20"
    assert data["last"] == "42000.10"
    # Spread: independent expectation 0.10
    assert Decimal(data["spread_absolute"]) == Decimal("0.10")
    assert Decimal(data["spread_percent"]) > 0
    assert Decimal(data["spread_bps"]) > 0
    assert Decimal(data["quote_volume_24h"]) == Decimal("1234567.89")
    assert data["received_at_utc"] > 0


async def test_price_unknown_symbol_404(app_client):
    client, _app, _fake = app_client
    resp = await client.get("/api/market/prices/DOGEUSDT")
    assert resp.status_code == 404


async def test_lowercase_symbol_normalizes(app_client):
    client, _app, _fake = app_client
    resp = await client.get("/api/market/prices/ethusdt")
    assert resp.status_code == 200
    assert resp.json()["symbol"] == "ETHUSDT"


async def test_candles_shape_and_limit(app_client):
    client, _app, _fake = app_client
    resp = await client.get(
        "/api/market/candles/BTCUSDT", params={"interval": "1m", "limit": 50}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 50
    first = body["candles"][0]
    # Timestamps in ms must map to UTC seconds
    assert first["open_time_ms"] == first["open_time_utc"] * 1000
    for key in ("open", "high", "low", "close", "volume"):
        Decimal(first[key])  # must parse


async def test_candles_invalid_interval_400(app_client):
    client, _app, _fake = app_client
    resp = await client.get(
        "/api/market/candles/BTCUSDT", params={"interval": "7m", "limit": 10}
    )
    assert resp.status_code == 400


async def test_candles_limit_bounds(app_client):
    client, _app, _fake = app_client
    resp = await client.get(
        "/api/market/candles/BTCUSDT", params={"interval": "1m", "limit": 5000}
    )
    assert resp.status_code == 400
