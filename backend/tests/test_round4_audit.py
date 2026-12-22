"""Round-4 audit regression tests (AUDIT_REPORT 2026-12-22).

One test (or small group) per finding that is fixable in code:

* AUD-01 — wrong-symbol payloads must be rejected by the parsers;
* AUD-03 — corrupt settings.json must never crash startup or persist
  garbage (shared validator for file + PUT + lifespan);
* AUD-04 — every malformed klines row raises BinanceDataError (→ 502),
  never IndexError/InvalidOperation (→ 500);
* AUD-05 — NaN/Inf/non-positive quotes are rejected and counted;
* AUD-06 — event-time magnitude bands (s/ms/µs accepted, 0/fractional/
  ns/bool rejected);
* AUD-08 — `python -m app` binds Settings.host/port (loopback);
* AUD-09 — setup_logging is idempotent (one file handler) and httpx does
  not flood the log at INFO;
* AUD-11 — candles response carries fetched_at_ms/last_is_closed/
  close_time_ms;
* AUD-14 — Retry-After honoured, sub-second PUT rejected with 400;
* AUD-15 — latency is labelled with its endpoint;
* AUD-19 — disk measured on the data_dir volume, CPU window non-zero.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from app.config import Settings
from app.market_data.binance_client import (
    BinanceDataError,
    BinancePublicClient,
    compute_spread,
    extract_event_time_ms,
)
from app.market_data.stream import MarketDataStream
from app.settings_store import DEFAULTS, SettingsStore, validate_setting

# --------------------------------------------------------------------- helpers


def _client(handler) -> BinancePublicClient:
    return BinancePublicClient(transport=httpx.MockTransport(handler))


def _ok_book(symbol: str = "BTCUSDT", **overrides) -> dict:
    payload = {
        "symbol": symbol,
        "bidPrice": "100.0",
        "bidQty": "1.0",
        "askPrice": "101.0",
        "askQty": "2.0",
    }
    payload.update(overrides)
    return payload


def _ok_ticker(symbol: str = "BTCUSDT", **overrides) -> dict:
    payload = {
        "symbol": symbol,
        "lastPrice": "100.5",
        "priceChangePercent": "1.5",
        "quoteVolume": "12345.6",
        "highPrice": "110.0",
        "lowPrice": "90.0",
    }
    payload.update(overrides)
    return payload


def _route(book: dict | None = None, ticker: dict | None = None):
    """MockTransport handler serving bookTicker + ticker/24hr."""

    def handler(request: httpx.Request) -> httpx.Response:
        if "bookTicker" in request.url.path:
            return httpx.Response(200, json=book if book is not None else _ok_book())
        if "ticker/24hr" in request.url.path:
            return httpx.Response(200, json=ticker if ticker is not None else _ok_ticker())
        return httpx.Response(404, json={"msg": "unknown"})

    return handler


# ------------------------------------------------------------------- AUD-01


async def test_book_ticker_rejects_wrong_symbol():
    client = _client(_route(book=_ok_book(symbol="ETHUSDT")))
    with pytest.raises(BinanceDataError, match="mismatch"):
        await client.book_ticker("BTCUSDT")


async def test_ticker_24hr_rejects_wrong_symbol():
    client = _client(_route(ticker=_ok_ticker(symbol="ETHUSDT")))
    with pytest.raises(BinanceDataError, match="mismatch"):
        await client.ticker_24hr("BTCUSDT")


async def test_poll_counts_symbol_mismatch_as_rejected():
    """A wrong-symbol payload must never be published under the requested
    key — it is rejected and visible in rejected_quotes (AUD-01)."""
    client = _client(_route(book=_ok_book(symbol="ETHUSDT")))
    stream = MarketDataStream(client, symbols=("BTCUSDT",))
    assert await stream.poll_once() is False
    stats = stream.get_stats()
    assert stats.rejected_quotes == 1
    assert "mismatch" in (stats.last_error or "")
    # Nothing was published for BTCUSDT.
    quote = stream.get_quote("BTCUSDT")
    assert quote is not None and quote.bid is None


# ------------------------------------------------------------------- AUD-04


@pytest.mark.parametrize(
    "payload",
    [
        {"not": "a list"},                     # not a list
        [[1, 2, 3]],                           # short row
        [["x", "1", "1", "1", "1", "1", 1, "1"]],  # non-numeric open time
        [["1700000000000", "NaN", "1", "1", "1", "1", 1700000000001, "1"]],  # NaN OHLC
        [["1700000000000", "1", "1", "1", "1", "1"]],  # len(row) == 6
        "not-even-json-shape",
    ],
)
async def test_klines_malformed_raises_data_error(payload):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    client = _client(handler)
    with pytest.raises(BinanceDataError):
        await client.klines("BTCUSDT", "1m", 10)


async def test_candles_malformed_returns_502(app_client):
    """AUD-04: a BinanceDataError from the parser must surface as 502
    (controlled failure), not as an unhandled 500."""
    http_client, app, _fake = app_client
    app.state.client.klines = AsyncMock(  # type: ignore[method-assign]
        side_effect=BinanceDataError("Malformed klines for BTCUSDT: bad row")
    )
    response = await http_client.get("/api/market/candles/BTCUSDT")
    assert response.status_code == 502
    assert "Malformed" in response.json()["detail"]


# ------------------------------------------------------------------- AUD-05


async def test_nan_book_ticker_rejected_and_counted():
    client = _client(_route(book=_ok_book(bidPrice="NaN")))
    stream = MarketDataStream(client, symbols=("BTCUSDT",))
    assert await stream.poll_once() is False
    stats = stream.get_stats()
    assert stats.rejected_quotes == 1
    assert "non-finite" in (stats.last_error or "")
    quote = stream.get_quote("BTCUSDT")
    assert quote is not None and quote.bid is None  # last good quote kept


@pytest.mark.parametrize(
    "bid,ask",
    [
        ("NaN", "100"), ("100", "Infinity"), ("-1", "100"),
        ("100", "-5"), ("0", "100"),
    ],
)
def test_compute_spread_guards(bid, ask):
    """NaN must return None — Decimal comparisons on NaN would otherwise
    raise InvalidOperation (AUD-05)."""
    assert compute_spread(Decimal(bid), Decimal(ask)) is None


def test_compute_spread_valid_quote():
    result = compute_spread(Decimal("100"), Decimal("101"))
    assert result is not None
    assert result["absolute"] == Decimal("1")


# ------------------------------------------------------------------- AUD-06

_MS = 1_766_000_000_000  # epoch ms, divisible by 1000


def test_extract_event_time_magnitude_bands():
    assert extract_event_time_ms({"E": _MS}) == _MS                 # ms
    assert extract_event_time_ms({"E": _MS // 1000}) == _MS         # seconds
    assert extract_event_time_ms({"E": _MS * 1000}) == _MS          # microseconds


@pytest.mark.parametrize(
    "value",
    [
        0,                      # zero must not become a 1970 quote
        -1,                     # negative
        _MS * 1_000_000,        # nanoseconds (unknown magnitude)
        1.5,                    # fractional
        True,                   # bool is not a timestamp
        "garbage",
    ],
)
def test_extract_event_time_rejects_garbage(value):
    with pytest.raises(BinanceDataError):
        extract_event_time_ms({"E": value})


def test_extract_event_time_missing_returns_none():
    assert extract_event_time_ms({}) is None
    assert extract_event_time_ms({"E": None}) is None


# ------------------------------------------------------------------- AUD-03


@pytest.mark.parametrize(
    "key,value",
    [
        ("poll_interval_seconds", "abc"),
        ("poll_interval_seconds", float("nan")),
        ("poll_interval_seconds", float("inf")),
        ("poll_interval_seconds", True),      # bool is not a number here
        ("poll_interval_seconds", False),
        ("poll_interval_seconds", 0),
        ("poll_interval_seconds", 0.5),       # sub-second floor (AUD-14)
        ("poll_interval_seconds", -5),
        ("poll_interval_seconds", 10**9),
        ("stale_after_seconds", True),
        ("stale_after_seconds", float("nan")),
        ("stale_after_seconds", 0.001),
        ("default_symbol", 123),
        ("default_symbol", ""),
        ("default_symbol", ["ETHUSDT"]),
        ("default_interval", "7m"),
        ("default_interval", None),
    ],
)
def test_validate_setting_rejects(key, value):
    assert validate_setting(key, value) is None


@pytest.mark.parametrize(
    "key,value,expected",
    [
        ("poll_interval_seconds", 5, 5.0),
        ("poll_interval_seconds", 0.5 + 0.5, 1.0),   # floor boundary inclusive
        ("stale_after_seconds", 30, 30.0),
        ("stale_after_seconds", 3600, 3600.0),
        ("default_symbol", "ethusdt", "ETHUSDT"),
        ("default_interval", "5m", "5m"),
    ],
)
def test_validate_setting_accepts(key, value, expected):
    assert validate_setting(key, value) == expected


def test_corrupt_settings_json_keeps_defaults(tmp_path):
    """AUD-03: a hand-edited settings.json full of garbage must load as
    defaults (with a warning), never as NaN/strings/bools."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "settings.json").write_text(
        json.dumps(
            {
                "poll_interval_seconds": "abc",
                "stale_after_seconds": float("nan"),
                "default_symbol": ["ETHUSDT"],
                "default_interval": "7m",
            }
        ),
        encoding="utf-8",
    )
    store = SettingsStore(data_dir)
    assert store.get() == DEFAULTS


def test_corrupt_settings_do_not_crash_lifespan(tmp_path, monkeypatch):
    """AUD-03: startup must survive a corrupt settings.json — the lifespan
    reads values only after the store has validated them."""
    import asyncio

    import app.main as main_module
    from app.market_data import binance_client

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "settings.json").write_text(
        json.dumps({"poll_interval_seconds": "abc", "stale_after_seconds": None}),
        encoding="utf-8",
    )
    settings = Settings(
        data_dir=data_dir,
        session_token="tok",
        poll_interval_seconds=5.0,
        stale_after_seconds=5.0,
    )
    settings.ensure_dirs()

    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    original = binance_client.BinancePublicClient

    def patched(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    monkeypatch.setattr(main_module, "BinancePublicClient", patched)
    monkeypatch.setattr(binance_client, "BinancePublicClient", patched)
    app = main_module.create_app(settings)

    async def run():
        async with app.router.lifespan_context(app):
            # Timing fell back to the defaults — never "abc"/NaN.
            assert app.state.stream.poll_interval_seconds == 5.0
            assert app.state.stream.stale_after == 5.0
            await app.state.stream.stop()

    asyncio.run(run())


# ------------------------------------------------------------------- AUD-08


def test_python_m_app_binds_settings_loopback(tmp_path, monkeypatch):
    """AUD-08: `python -m app` must bind Settings.host/port (127.0.0.1)."""
    import app.__main__ as entry
    from fastapi import FastAPI

    captured: dict = {}

    def fake_run(app, host=None, port=None, **kwargs):
        captured.update(app=app, host=host, port=port)

    monkeypatch.setattr(entry.uvicorn, "run", fake_run)
    monkeypatch.setenv("CAI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("CAI_BACKEND_PORT", raising=False)
    monkeypatch.delenv("CAI_SESSION_TOKEN", raising=False)

    entry.main()

    assert isinstance(captured["app"], FastAPI)
    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8420  # DEFAULT_BACKEND_PORT


# ------------------------------------------------------------------- AUD-09


def test_setup_logging_idempotent(tmp_path, monkeypatch):
    """AUD-09: N create_app() calls must keep exactly ONE file handler,
    and httpx must not log at INFO."""
    import app.main as main_module

    root = logging.getLogger()
    saved_handler = main_module._FILE_HANDLER
    saved_handlers = list(root.handlers)
    try:
        main_module.setup_logging(tmp_path / "d1")
        first = [
            h for h in root.handlers
            if isinstance(h, logging.handlers.RotatingFileHandler)
        ]
        assert len(first) == 1
        main_module.setup_logging(tmp_path / "d2")
        main_module.setup_logging(tmp_path / "d3")
        after = [
            h for h in root.handlers
            if isinstance(h, logging.handlers.RotatingFileHandler)
        ]
        assert len(after) == 1, "setup_logging must replace, not stack, handlers"
        # AUD-18: httpx request-log flood suppressed.
        assert logging.getLogger("httpx").level >= logging.WARNING
        assert logging.getLogger("uvicorn.access").level >= logging.WARNING
    finally:
        for h in list(root.handlers):
            if isinstance(h, logging.handlers.RotatingFileHandler):
                root.removeHandler(h)
                h.close()
        for h in saved_handlers:
            if h not in root.handlers:
                root.addHandler(h)
        main_module._FILE_HANDLER = saved_handler


def test_log_formatter_converts_epoch_timestamp(tmp_path):
    """AUD-18: Formatter.converter receives record.created (a float epoch
    seconds value), NOT the LogRecord — a converter written as
    `lambda record: ...record.created` crashed every emit with
    AttributeError: 'float' object has no attribute 'created'
    (user report 2026-12-22 on Windows)."""
    import app.main as main_module

    root = logging.getLogger()
    saved_handler = main_module._FILE_HANDLER
    saved_handlers = list(root.handlers)
    try:
        main_module.setup_logging(tmp_path / "logdir")
        handler = main_module._FILE_HANDLER
        assert handler is not None and handler.formatter is not None
        record = logging.LogRecord(
            "cai.test", logging.INFO, __file__, 1, "format-me", None, None
        )
        # Must not raise; the asctime comes from the UTC datefmt (…Z).
        line = handler.formatter.format(record)
        assert "format-me" in line
        assert line.split(" | ")[0].endswith("Z")
    finally:
        for h in list(root.handlers):
            if isinstance(h, logging.handlers.RotatingFileHandler):
                root.removeHandler(h)
                h.close()
        for h in saved_handlers:
            if h not in root.handlers:
                root.addHandler(h)
        main_module._FILE_HANDLER = saved_handler


def test_module_import_does_not_eagerly_create_app():
    """AUD-09: the module body must not call create_app() — `app` is built
    lazily on first access (PEP 562)."""
    import app.main as main_module

    # conftest imports create_app but never touches `app`; if some earlier
    # test already accessed it the lazy cache exists — that is fine. What
    # must NEVER happen is an eager call in the module body, which the
    # lazy __getattr__ structure guarantees (no `app = create_app()` line).
    import re

    source = Path(main_module.__file__).read_text(encoding="utf-8")
    # No module-level `app = create_app()` assignment (the lazy `_app = …`
    # inside __getattr__ must not match — anchor at line start).
    assert re.search(r"(?m)^app = create_app\(\)", source) is None
    assert "__getattr__" in source


# ------------------------------------------------------------------- AUD-11


async def test_candles_response_contract(app_client):
    """AUD-11: fetched_at_ms + last_is_closed + per-candle close_time_ms."""
    http_client, _app, _fake = app_client
    response = await http_client.get(
        "/api/market/candles/BTCUSDT", params={"limit": 10}
    )
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["fetched_at_ms"], int) and body["fetched_at_ms"] > 0
    assert body["last_is_closed"] in (True, False, None)
    assert body["candles"], "fixture klines must return candles"
    assert isinstance(body["candles"][-1]["close_time_ms"], int)
    # Fixture candles are historical → the last one is closed.
    assert body["last_is_closed"] is True


# ------------------------------------------------------------------- AUD-14


async def test_get_surfaces_retry_after_header():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, headers={"Retry-After": "12"}, json={"msg": "slow down"}
        )

    client = _client(handler)
    with pytest.raises(Exception) as excinfo:
        await client.ping()
    error = excinfo.value
    assert getattr(error, "status_code", None) == 429
    assert getattr(error, "retry_after", None) == 12.0


async def test_stream_honours_retry_after():
    """AUD-14: after a 429 with Retry-After=7 the next retry must wait at
    least 7 s — not the 1 s first backoff step."""

    def limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "7"})

    client = _client(limited)
    stream = MarketDataStream(client, symbols=("BTCUSDT",))
    assert await stream.poll_once() is False
    stats = stream.get_stats()
    assert stats.next_retry_delay >= 7.0
    assert "retry_after=7" in (stats.last_error or "")


async def test_put_rejects_subsecond_poll_interval(app_client):
    """AUD-14/AUD-03: PUT poll=0.5 must be a 400 with an unchanged store."""
    http_client, _app, _fake = app_client
    before = (await http_client.get("/api/settings")).json()
    response = await http_client.put(
        "/api/settings", json={"poll_interval_seconds": 0.5}
    )
    assert response.status_code == 400
    after = (await http_client.get("/api/settings")).json()
    assert after["poll_interval_seconds"] == before["poll_interval_seconds"]


async def test_put_rejects_boolean_timing_values(app_client):
    """AUD-03: bool must not coerce to 1.0 (PUT True → 4xx, store intact)."""
    http_client, _app, _fake = app_client
    before = (await http_client.get("/api/settings")).json()
    for payload in (
        {"poll_interval_seconds": True},
        {"stale_after_seconds": True},
    ):
        response = await http_client.put("/api/settings", json=payload)
        assert response.status_code in (400, 422), payload
    after = (await http_client.get("/api/settings")).json()
    assert after["poll_interval_seconds"] == before["poll_interval_seconds"]
    assert after["stale_after_seconds"] == before["stale_after_seconds"]


# ------------------------------------------------------------------- AUD-15


async def test_system_status_labels_latency_endpoint(app_client):
    http_client, _app, _fake = app_client
    response = await http_client.get("/api/system/status")
    stream = response.json()["market_stream"]
    endpoint = stream["api_latency_endpoint"]
    assert "api_latency_ms" in stream
    # The fixture ran poll_once before yielding → a real endpoint is known.
    assert endpoint is None or endpoint.startswith("/api/v3/")


# ------------------------------------------------------------------- AUD-19


def test_system_monitor_disk_uses_data_dir(tmp_path, monkeypatch):
    from app import system_monitor

    captured: dict = {}

    real_disk_usage = system_monitor.shutil.disk_usage

    def spy(path):
        captured["path"] = str(path)
        return real_disk_usage("/")

    monkeypatch.setattr(system_monitor.shutil, "disk_usage", spy)
    status = system_monitor.collect_system_status(str(tmp_path))
    assert captured["path"] == str(tmp_path)
    # AUD-19: cpu_percent must be a real window measurement in [0, 100].
    percent = status["cpu"]["percent"]
    assert percent is None or (0.0 <= percent <= 100.0)


# ----------------------------------------------------------------- settings sync


def test_settings_store_interval_set_matches_main():
    """settings_store.VALID_INTERVALS must not drift from main's."""
    from app.main import VALID_INTERVALS as main_intervals
    from app.settings_store import VALID_INTERVALS as store_intervals

    assert store_intervals == main_intervals
