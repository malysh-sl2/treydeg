"""SYS-011 evidence: the backend binds loopback only (audit AUD3-001).

The requirement was marked VERIFIED with a "unit test config" claim that had
no corresponding test. These tests ARE that evidence: configuration defaults,
the absence of any env override that could widen the bind, and every launch
path (Electron spawn, START.bat, start.sh) explicitly using 127.0.0.1.
"""

from __future__ import annotations

from pathlib import Path

from app.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_settings_default_host_is_loopback():
    settings = Settings(session_token="t")
    assert settings.host == "127.0.0.1"
    assert settings.host not in ("0.0.0.0", "::", "[::]")


def test_from_env_cannot_widen_bind_host(monkeypatch):
    """No documented/undocumented env var may turn loopback into a wildcard."""
    monkeypatch.setenv("CAI_HOST", "0.0.0.0")
    monkeypatch.setenv("HOST", "0.0.0.0")
    settings = Settings.from_env()
    assert settings.host == "127.0.0.1"


def test_electron_spawn_binds_loopback():
    main_ts = (REPO_ROOT / "desktop" / "src" / "main.ts").read_text(encoding="utf-8")
    assert '"--host", "127.0.0.1"' in main_ts, "Electron must spawn uvicorn on loopback"
    assert '"--host", "0.0.0.0"' not in main_ts
    assert '"--host", "::1"' not in main_ts


def test_launch_scripts_bind_loopback():
    start_bat = (REPO_ROOT / "scripts" / "START.bat").read_text(encoding="utf-8")
    assert "--host 127.0.0.1" in start_bat
    start_sh = (REPO_ROOT / "scripts" / "start.sh").read_text(encoding="utf-8")
    assert "--host 127.0.0.1" in start_sh
    for script in ("START.bat", "start.sh", "SETUP.bat", "DIAGNOSTICS.bat"):
        text = (REPO_ROOT / "scripts" / script).read_text(encoding="utf-8")
        assert "--host 0.0.0.0" not in text, f"{script} binds the wildcard address"
