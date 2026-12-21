"""Application configuration.

All paths and ports are resolved here so that the rest of the code never
hard-codes user-data locations. User data must live outside the install dir
(spec section 09/63): override with CAI_DATA_DIR.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_BACKEND_PORT = 8420


def default_data_dir() -> Path:
    """Resolve the per-user data directory (separate from install dir)."""
    override = os.environ.get("CAI_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    appdata = os.environ.get("APPDATA")
    if appdata:  # Windows
        return Path(appdata) / "CryptoAIScalperPro"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "crypto_ai_scalper_pro"
    return Path.home() / ".crypto_ai_scalper_pro"


@dataclass
class Settings:
    """Runtime settings loaded once at process start."""

    data_dir: Path = field(default_factory=default_data_dir)
    host: str = "127.0.0.1"  # spec 09: loopback only, never 0.0.0.0
    port: int = DEFAULT_BACKEND_PORT
    session_token: str = ""
    # Allowed browser origins for the renderer during development.
    allowed_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "null",  # Electron file:// renderer sends Origin: null
    )
    # Market data freshness thresholds in seconds (spec 11/12/68).
    stale_after_seconds: float = 5.0
    poll_interval_seconds: float = 5.0

    @classmethod
    def from_env(cls) -> "Settings":
        token = os.environ.get("CAI_SESSION_TOKEN", "").strip()
        if not token:
            token = secrets.token_urlsafe(32)
        port_raw = os.environ.get("CAI_BACKEND_PORT", str(DEFAULT_BACKEND_PORT))
        try:
            port = int(port_raw)
        except ValueError:
            port = DEFAULT_BACKEND_PORT
        settings = cls(session_token=token, port=port)
        stale = os.environ.get("CAI_STALE_AFTER_SECONDS")
        if stale:
            try:
                settings.stale_after_seconds = float(stale)
            except ValueError:
                pass
        interval = os.environ.get("CAI_POLL_INTERVAL_SECONDS")
        if interval:
            try:
                settings.poll_interval_seconds = float(interval)
            except ValueError:
                pass
        return settings

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "logs").mkdir(parents=True, exist_ok=True)
