"""API health, auth and origin checks (spec sections 09/60 group 42)."""

from __future__ import annotations

import httpx
import pytest


async def test_health_public_without_token(app_client):
    client, _app, _fake = app_client
    # Health endpoint must not require the token (readiness probes).
    resp = await client.get("/api/health", headers={"X-Session-Token": ""})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body
    assert body["time_utc"].endswith("Z")


async def test_api_requires_session_token(app_client):
    client, _app, _fake = app_client
    for path in ("/api/system/status", "/api/market/symbols", "/api/settings"):
        resp = await client.get(path, headers={"X-Session-Token": ""})
        assert resp.status_code == 401, path
        assert resp.json()["code"] == "UNAUTHORIZED"


async def test_wrong_token_rejected(app_client):
    client, _app, _fake = app_client
    resp = await client.get("/api/market/symbols", headers={"X-Session-Token": "wrong"})
    assert resp.status_code == 401


async def test_foreign_origin_rejected(app_client):
    client, _app, _fake = app_client
    resp = await client.get(
        "/api/market/symbols",
        headers={"X-Session-Token": "test-token", "Origin": "http://evil.example"},
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "ORIGIN_FORBIDDEN"


async def test_allowed_origin_accepted(app_client):
    client, _app, _fake = app_client
    resp = await client.get(
        "/api/market/symbols",
        headers={"X-Session-Token": "test-token", "Origin": "http://localhost:5173"},
    )
    assert resp.status_code == 200


async def test_system_status_shape(app_client):
    client, _app, _fake = app_client
    resp = await client.get("/api/system/status")
    assert resp.status_code == 200
    body = resp.json()
    assert "cpu" in body and "ram" in body and "disk" in body
    assert body["market_stream"]["status"] in (
        "connected", "stale", "disconnected", "no_data"
    )
