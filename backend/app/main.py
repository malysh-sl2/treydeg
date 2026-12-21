"""FastAPI application: local API for CRYPTO AI SCALPER PRO (Stage 01-02).

Endpoints:
  GET /api/health               — readiness (public, no token)
  GET /api/system/status        — CPU/RAM/disk snapshot
  GET  /api/market/symbols      — registered instruments + freshness
  GET  /api/market/prices/{sym} — last/bid/ask/spread/volumes + status
  GET  /api/market/candles/{sym} — OHLCV (fetched on demand)
  GET/PUT /api/settings         — persisted user settings

Security (spec section 09): loopback bind, session token, Origin validation,
no open CORS, input validation. No trading endpoints exist (spec section 56).
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import time
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import __version__
from app.config import Settings
from app.market_data.binance_client import BinanceAPIError, BinancePublicClient
from app.market_data.registry import DEFAULT_SYMBOLS, SYMBOL_BY_CODE
from app.market_data.stream import MarketDataStream
from app.security import LocalSecurityMiddleware
from app.settings_store import SettingsStore
from app.system_monitor import collect_system_status

logger = logging.getLogger("cai.backend")

VALID_INTERVALS = frozenset({"1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "1d"})


def setup_logging(data_dir: Path) -> None:
    """Structured-ish logging: English messages, rotating files + stderr."""
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    # UTC timestamps
    from datetime import datetime, timezone

    fmt.converter = lambda *args: time.gmtime()  # type: ignore[assignment]
    if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
        stream = logging.StreamHandler()
        stream.setFormatter(fmt)
        root.addHandler(stream)
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "backend.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)


def _dec_to_str(value: Decimal | None) -> str | None:
    return str(value) if value is not None else None


class SettingsPayload(BaseModel):
    default_symbol: str | None = Field(default=None, max_length=32)
    default_interval: str | None = Field(default=None, max_length=8)
    poll_interval_seconds: float | None = Field(default=None, gt=0, le=3600)
    stale_after_seconds: float | None = Field(default=None, gt=0, le=3600)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.ensure_dirs()
    setup_logging(settings.data_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client = BinancePublicClient()
        store = SettingsStore(settings.data_dir)
        # Stream timing precedence (audit AUD3-002): explicit env var
        # (CAI_POLL_INTERVAL_SECONDS / CAI_STALE_AFTER_SECONDS) > persisted
        # settings.json (only when the file exists — a fresh install keeps the
        # constructor/env value) > Settings defaults. This keeps
        # /api/settings, settings.json and the running stream consistent.
        poll_interval = settings.poll_interval_seconds
        stale_after = settings.stale_after_seconds
        if store.path.exists():
            stored = store.get()
            if not os.environ.get("CAI_POLL_INTERVAL_SECONDS"):
                poll_interval = float(
                    stored.get("poll_interval_seconds") or poll_interval
                )
            if not os.environ.get("CAI_STALE_AFTER_SECONDS"):
                stale_after = float(stored.get("stale_after_seconds") or stale_after)
        stream = MarketDataStream(
            client,
            poll_interval=poll_interval,
            stale_after=stale_after,
        )
        app.state.settings = settings
        app.state.client = client
        app.state.stream = stream
        app.state.settings_store = store
        app.state.started_at = time.time()
        stream.start()
        logger.info(
            "backend started version=%s port=%d data_dir=%s",
            __version__,
            settings.port,
            settings.data_dir,
        )
        try:
            yield
        finally:
            await stream.stop()
            await client.close()
            logger.info("backend stopped")

    app = FastAPI(
        title="Crypto AI Scalper Pro Backend",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(
        LocalSecurityMiddleware,
        session_token=settings.session_token,
        allowed_origins=settings.allowed_origins,
    )

    # ------------------------------------------------------------------ health

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    # ------------------------------------------------------------------ system

    @app.get("/api/system/status")
    async def system_status(request: Request) -> dict[str, Any]:
        stream: MarketDataStream = request.app.state.stream
        stats = stream.get_stats()
        return {
            **collect_system_status(str(settings.data_dir)),
            "market_stream": {
                "status": stream.connection_status(),
                "cycles": stats.cycles,
                "successful_cycles": stats.successful_cycles,
                "failed_cycles": stats.failed_cycles,
                "rejected_quotes": stats.rejected_quotes,
                "consecutive_failures": stats.consecutive_failures,
                "reconnects": stats.reconnects,
                "last_error": stats.last_error,
                "last_success_at": stats.last_success_at,
                "next_retry_delay_seconds": stats.next_retry_delay,
                # Actual poll interval and staleness threshold are DISTINCT
                # values (audit AUD-API-001).
                "poll_interval_seconds": stream.poll_interval_seconds,
                "stale_after_seconds": stream.stale_after,
                # Freshness comes from local receive time; Spot bookTicker
                # provides no exchange event time (audit AUD-DATA-001).
                "freshness_basis": "local_receive_time",
                "quotes_fetched": stats.quotes_fetched,
                "quotes_accepted": stats.quotes_accepted,
                # Measured round-trip latency of the last Binance request (ms);
                # None until the first request completes (audit AUD3-003).
                "api_latency_ms": request.app.state.client.last_latency_ms,
            },
        }

    # ----------------------------------------------------------------- market

    @app.get("/api/market/symbols")
    async def market_symbols(request: Request) -> dict[str, Any]:
        stream: MarketDataStream = request.app.state.stream
        freshness = stream.freshness_report()
        symbols = [
            {
                "symbol": info.symbol,
                "base_asset": info.base_asset,
                "quote_asset": info.quote_asset,
                "display_name": info.display_name,
                "market": "spot",
                **freshness.get(info.symbol, {}),
            }
            for info in DEFAULT_SYMBOLS
        ]
        return {"symbols": symbols, "total": len(symbols)}

    @app.get("/api/market/prices/{symbol}")
    async def market_price(symbol: str, request: Request) -> dict[str, Any]:
        symbol = symbol.upper()
        if symbol not in SYMBOL_BY_CODE:
            raise HTTPException(status_code=404, detail=f"Unknown symbol {symbol}")
        stream: MarketDataStream = request.app.state.stream
        quote = stream.get_quote(symbol)
        freshness = stream.freshness_report().get(symbol, {})
        if quote is None or quote.received_at is None:
            return {
                "symbol": symbol,
                "status": freshness.get("status", "no_data"),
                "data": None,
                "freshness": freshness,
            }
        return {
            "symbol": symbol,
            "status": freshness.get("status"),
            "data": {
                "last": _dec_to_str(quote.last),
                "bid": _dec_to_str(quote.bid),
                "ask": _dec_to_str(quote.ask),
                "bid_qty": _dec_to_str(quote.bid_qty),
                "ask_qty": _dec_to_str(quote.ask_qty),
                "spread_absolute": _dec_to_str(quote.spread["absolute"]) if quote.spread else None,
                "spread_percent": _dec_to_str(quote.spread["percent"]) if quote.spread else None,
                "spread_bps": _dec_to_str(quote.spread["bps"]) if quote.spread else None,
                "quote_volume_24h": _dec_to_str(quote.quote_volume),
                "price_change_percent_24h": _dec_to_str(quote.price_change_percent),
                # Separate time axes (audit AUD-DATA-001): exchange event time
                # when the source provides one (None for Spot bookTicker) vs
                # local receive time. Local age is NOT confirmed event freshness.
                "event_time_ms": quote.event_time_ms,
                "received_at_utc": quote.received_at,
                "inconsistent_quote": quote.inconsistent_quote,
            },
            "freshness": freshness,
        }

    @app.get("/api/market/candles/{symbol}")
    async def market_candles(
        symbol: str,
        request: Request,
        interval: str = "1m",
        limit: int = 200,
    ) -> dict[str, Any]:
        symbol = symbol.upper()
        if symbol not in SYMBOL_BY_CODE:
            raise HTTPException(status_code=404, detail=f"Unknown symbol {symbol}")
        if interval not in VALID_INTERVALS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid interval; allowed: {sorted(VALID_INTERVALS)}",
            )
        if limit < 1 or limit > 1000:
            raise HTTPException(status_code=400, detail="limit must be within [1, 1000]")
        client: BinancePublicClient = request.app.state.client
        try:
            candles = await client.klines(symbol, interval, limit)
        except BinanceAPIError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "symbol": symbol,
            "interval": interval,
            "count": len(candles),
            "candles": [
                {
                    "open_time_ms": c["open_time_ms"],
                    "open_time_utc": c["open_time_utc"],
                    "open": str(c["open"]),
                    "high": str(c["high"]),
                    "low": str(c["low"]),
                    "close": str(c["close"]),
                    "volume": str(c["volume"]),
                    "quote_volume": str(c["quote_volume"]),
                }
                for c in candles
            ],
        }

    # --------------------------------------------------------------- settings

    @app.get("/api/settings")
    async def get_settings(request: Request) -> dict[str, Any]:
        store: SettingsStore = request.app.state.settings_store
        return store.get()

    @app.put("/api/settings")
    async def put_settings(payload: SettingsPayload, request: Request) -> dict[str, Any]:
        store: SettingsStore = request.app.state.settings_store
        values = payload.model_dump(exclude_none=True)
        if "default_interval" in values and values["default_interval"] not in VALID_INTERVALS:
            raise HTTPException(status_code=400, detail="Invalid default_interval")
        if "default_symbol" in values and values["default_symbol"].upper() not in SYMBOL_BY_CODE:
            raise HTTPException(status_code=400, detail="Unknown default_symbol")
        if "default_symbol" in values:
            values["default_symbol"] = values["default_symbol"].upper()
        updated = store.update(values)
        # Apply timing to the LIVE stream immediately: settings.json,
        # /api/settings and /api/system/status must never contradict each
        # other (audit AUD3-002).
        stream: MarketDataStream = request.app.state.stream
        stream.set_timing(
            poll_interval=values.get("poll_interval_seconds"),
            stale_after=values.get("stale_after_seconds"),
        )
        return updated

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "code": "HTTP_ERROR"},
        )

    return app


app = create_app()
