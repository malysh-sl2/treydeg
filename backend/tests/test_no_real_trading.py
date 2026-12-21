"""Guard tests: the backend must expose NO real-trading functionality.

Spec section 56: real trading forbidden. These tests fail if someone adds
private Binance endpoints or order-placement routes later (spec 60 group 44).
"""

from __future__ import annotations

import inspect

from fastapi.routing import APIRoute

from app.main import create_app
from app.market_data import binance_client


def test_no_order_routes_in_app():
    app = create_app.__wrapped__ if hasattr(create_app, "__wrapped__") else None
    # Build a fresh app to enumerate routes
    from app.config import Settings
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(data_dir=Path(tmp), session_token="x")
        app = create_app(settings)
        paths = [r.path for r in app.routes if isinstance(r, APIRoute)]
    forbidden_fragments = (
        "order", "trade", "cancel", "account", "withdraw", "deposit",
        "listenkey", "userdata", "leverage", "position",
    )
    for path in paths:
        lower = path.lower()
        for frag in forbidden_fragments:
            assert frag not in lower, f"Forbidden trading-related route registered: {path}"


def test_client_has_only_public_methods():
    public = [
        name
        for name, _ in inspect.getmembers(
            binance_client.BinancePublicClient, predicate=inspect.isfunction
        )
        if not name.startswith("_")
    ]
    assert set(public) <= {"close", "ping", "book_ticker", "ticker_24hr", "klines"}


def test_no_private_endpoint_paths_in_client_source():
    source = inspect.getsource(binance_client)
    forbidden = (
        "/api/v3/order",
        "/api/v3/account",
        "/api/v3/userDataStream",
        "/sapi/",
        "X-MBX-APIKEY",
        "secret",
        "hmac_sha256",
    )
    for frag in forbidden:
        assert frag not in source, f"Private trading artifact found: {frag}"
