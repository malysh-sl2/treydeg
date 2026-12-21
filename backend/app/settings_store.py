"""Persistent user settings (spec section 68: settings survive restart).

Stored as JSON in the per-user data directory — never inside the install dir.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "default_symbol": "BTCUSDT",
    "default_interval": "1m",
    "poll_interval_seconds": 5.0,
    "stale_after_seconds": 5.0,
}

ALLOWED_KEYS = frozenset(DEFAULTS)


class SettingsStore:
    def __init__(self, data_dir: Path) -> None:
        self._path = data_dir / "settings.json"
        self._lock = threading.Lock()
        self._cache: dict[str, Any] = dict(DEFAULTS)
        self._load()

    @property
    def path(self) -> Path:
        return self._path

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, dict):
            for key in ALLOWED_KEYS:
                if key in raw:
                    self._cache[key] = raw[key]

    def get(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._cache)

    def update(self, values: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for key, value in values.items():
                if key not in ALLOWED_KEYS:
                    continue
                if key == "default_symbol" and not isinstance(value, str):
                    continue
                if key == "default_interval" and not isinstance(value, str):
                    continue
                if key in ("poll_interval_seconds", "stale_after_seconds"):
                    try:
                        value = float(value)
                    except (TypeError, ValueError):
                        continue
                    if value <= 0:
                        continue
                self._cache[key] = value
            payload = json.dumps(self._cache, indent=2, ensure_ascii=False)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(self._path)  # atomic on same filesystem
            return dict(self._cache)
