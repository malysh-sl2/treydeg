"""Settings persistence across restarts (spec section 68: restart restores)."""

from __future__ import annotations

import json

from app.config import Settings
from app.settings_store import SettingsStore


def test_defaults_written_on_update(tmp_path):
    store = SettingsStore(tmp_path)
    result = store.update({"default_symbol": "ETHUSDT"})
    assert result["default_symbol"] == "ETHUSDT"
    assert (tmp_path / "settings.json").exists()


def test_settings_survive_restart(tmp_path):
    store1 = SettingsStore(tmp_path)
    store1.update({"default_symbol": "SOLUSDT", "default_interval": "5m"})
    # Simulate restart
    store2 = SettingsStore(tmp_path)
    loaded = store2.get()
    assert loaded["default_symbol"] == "SOLUSDT"
    assert loaded["default_interval"] == "5m"


def test_unknown_keys_ignored(tmp_path):
    store = SettingsStore(tmp_path)
    store.update({"evil_key": "x", "default_symbol": "BNBUSDT"})
    assert "evil_key" not in store.get()
    assert store.get()["default_symbol"] == "BNBUSDT"


def test_invalid_numeric_values_rejected(tmp_path):
    store = SettingsStore(tmp_path)
    store.update({"poll_interval_seconds": -5, "stale_after_seconds": 0})
    data = store.get()
    assert data["poll_interval_seconds"] == 5.0  # default unchanged
    assert data["stale_after_seconds"] == 5.0


def test_invalid_interval_rejected_by_api(tmp_path):
    """String validation lives at the API boundary (input validation, spec 09)."""
    import httpx
    import pytest
    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        data_dir=tmp_path, session_token="tok", poll_interval_seconds=3600.0
    )
    settings.ensure_dirs()
    app = create_app(settings)

    async def scenario():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                client.headers["X-Session-Token"] = "tok"
                resp = await client.put("/api/settings", json={"default_interval": "7m"})
                assert resp.status_code == 400
                resp2 = await client.put(
                    "/api/settings", json={"default_symbol": "DOGEUSDT"}
                )
                assert resp2.status_code == 400
                resp3 = await client.put(
                    "/api/settings", json={"default_interval": "15m"}
                )
                assert resp3.status_code == 200
                assert resp3.json()["default_interval"] == "15m"

    import asyncio

    asyncio.run(scenario())


def test_corrupt_file_falls_back_to_defaults(tmp_path):
    (tmp_path / "settings.json").write_text("{not json", encoding="utf-8")
    store = SettingsStore(tmp_path)
    assert store.get()["default_symbol"] == "BTCUSDT"


def test_settings_outside_install_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CAI_DATA_DIR", str(tmp_path / "user_data"))
    settings = Settings.from_env()
    settings.ensure_dirs()
    assert settings.data_dir == (tmp_path / "user_data")
    assert settings.data_dir.exists()


def test_session_token_generated_when_missing(monkeypatch):
    monkeypatch.delenv("CAI_SESSION_TOKEN", raising=False)
    s1 = Settings.from_env()
    s2 = Settings.from_env()
    assert len(s1.session_token) >= 32
    assert s1.session_token != s2.session_token  # per-session, not static
