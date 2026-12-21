"""Shared fixtures: isolated data dir + app with mocked Binance transport."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Callable

import httpx
import pytest

from app.config import Settings
from app.main import create_app


def make_book_ticker(symbol: str, bid: str, ask: str) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "bidPrice": bid,
        "bidQty": "1.5",
        "askPrice": ask,
        "askQty": "2.5",
    }


def make_ticker_24hr(symbol: str, last: str, change_pct: str, quote_vol: str) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "lastPrice": last,
        "priceChangePercent": change_pct,
        "quoteVolume": quote_vol,
        "highPrice": "100",
        "lowPrice": "90",
    }


def make_kline(open_ms: int, o: str, h: str, l: str, c: str, v: str) -> list[Any]:
    return [
        open_ms, o, h, l, c, v,
        open_ms + 59_999,  # close time
        "0",  # quote asset volume placeholder
        10,  # trades
        "0", "0", "0",
    ]


class FakeBinance:
    """Deterministic fake Binance REST API for httpx.MockTransport."""

    def __init__(self) -> None:
        self.prices: dict[str, tuple[str, str]] = {
            "BTCUSDT": ("42000.10", "42000.20"),
            "ETHUSDT": ("2200.50", "2200.60"),
            "SOLUSDT": ("98.10", "98.20"),
            "BNBUSDT": ("310.00", "310.10"),
            "XRPUSDT": ("0.5200", "0.5201"),
        }
        self.last_prices: dict[str, str] = {
            s: bid for s, (bid, _ask) in self.prices.items()
        }
        self.fail_next: set[str] = set()  # symbols that should fail once
        self.failing_symbols: set[str] = set()  # symbols failing until removed
        self.invert_bid_ask: set[str] = set()  # simulate inconsistent quotes
        self.requests: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = dict(request.url.params)
        self.requests.append(path)
        if path == "/api/v3/ping":
            return httpx.Response(200, json={})
        if path == "/api/v3/ticker/bookTicker":
            symbol = params["symbol"]
            if symbol in self.fail_next:
                self.fail_next.discard(symbol)
                return httpx.Response(500, json={"msg": "boom"})
            if symbol in self.failing_symbols:
                return httpx.Response(500, json={"msg": "persistent failure"})
            bid, ask = self.prices[symbol]
            if symbol in self.invert_bid_ask:
                bid, ask = ask, bid  # intentionally bad quote
            return httpx.Response(200, json=make_book_ticker(symbol, bid, ask))
        if path == "/api/v3/ticker/24hr":
            symbol = params["symbol"]
            last = self.last_prices[symbol]
            return httpx.Response(
                200, json=make_ticker_24hr(symbol, last, "1.25", "1234567.89")
            )
        if path == "/api/v3/klines":
            symbol = params["symbol"]
            limit = int(params.get("limit", "200"))
            base = 1_700_000_000_000
            rows = [
                make_kline(base + i * 60_000, "100", "101", "99", "100.5", "10")
                for i in range(limit)
            ]
            return httpx.Response(200, json=rows)
        return httpx.Response(404, json={"msg": "unknown path"})


@pytest.fixture
def fake_binance() -> FakeBinance:
    return FakeBinance()


@pytest.fixture
async def app_client(tmp_path, fake_binance: FakeBinance):
    settings = Settings(
        data_dir=tmp_path / "data",
        session_token="test-token",
        stale_after_seconds=5.0,
        poll_interval_seconds=3600.0,  # effectively manual polling in tests
    )
    settings.ensure_dirs()

    transport = httpx.MockTransport(fake_binance.handler)

    # Patch the client constructor used inside create_app lifespan.
    # main.py imports the symbol directly, so both module attrs must be patched.
    from app.market_data import binance_client
    import app.main as main_module

    original = binance_client.BinancePublicClient

    def patched(*args: Any, **kwargs: Any):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    binance_client.BinancePublicClient = patched  # type: ignore[assignment]
    main_module.BinancePublicClient = patched  # type: ignore[assignment]
    try:
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            # Trigger one polling cycle deterministically instead of sleeping.
            await app.state.stream.poll_once()
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                client.headers["X-Session-Token"] = "test-token"
                yield client, app, fake_binance
    finally:
        binance_client.BinancePublicClient = original  # type: ignore[assignment]
        main_module.BinancePublicClient = original  # type: ignore[assignment]
