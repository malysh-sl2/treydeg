"""Persistent user settings (spec section 68: settings survive restart).

Stored as JSON in the per-user data directory — never inside the install dir.

Validation is centralized in :func:`validate_setting` (round-4 audit
AUD-03): ``_load`` (a hand-edited/corrupt settings.json must never crash
startup), ``update`` (PUT /api/settings) and the lifespan reader all go
through the same rules, so a stored garbage value can never reach
``float()``/the stream. Invalid values keep the previous/default value —
never NaN, never a half-applied state.
"""

from __future__ import annotations

import json
import logging
import math
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULTS: dict[str, Any] = {
    "default_symbol": "BTCUSDT",
    "default_interval": "1m",
    "poll_interval_seconds": 5.0,
    "stale_after_seconds": 5.0,
}

ALLOWED_KEYS = frozenset(DEFAULTS)

# Must stay identical to app.main.VALID_INTERVALS — asserted by
# backend/tests/test_repo_consistency.py (drift would silently weaken the
# file-level check).
VALID_INTERVALS = frozenset({"1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "1d"})

_NUMERIC_KEYS = ("poll_interval_seconds", "stale_after_seconds")
_MIN_SECONDS = 1.0  # floor per poll cycle (audit AUD-14)
_MAX_SECONDS = 3600.0


def validate_setting(key: str, value: Any) -> Any:
    """Validate one settings value; return the sanitized value or None.

    None means "invalid — caller keeps the default/previous value". Rules:

    * booleans are rejected explicitly (``bool`` is an ``int`` subclass, so
      ``float(True) == 1.0`` would otherwise slip through — AUD-03);
    * numbers must be finite and within ``[1.0, 3600.0]`` seconds — zero,
      negative, NaN, Inf and sub-second values are all invalid (0/negative
      crash the stream, NaN breaks staleness comparisons — AUD-03/AUD-14);
    * ``default_symbol``: non-empty string, ≤ 32 chars, upper-cased;
    * ``default_interval``: member of :data:`VALID_INTERVALS`.
    """
    if key in _NUMERIC_KEYS:
        if isinstance(value, bool):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(number) or number < _MIN_SECONDS or number > _MAX_SECONDS:
            return None
        return number
    if key == "default_symbol":
        if not isinstance(value, str):
            return None
        symbol = value.strip().upper()
        if not symbol or len(symbol) > 32:
            return None
        return symbol
    if key == "default_interval":
        if not isinstance(value, str) or value not in VALID_INTERVALS:
            return None
        return value
    return None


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
        if not isinstance(raw, dict):
            return
        for key in ALLOWED_KEYS:
            if key not in raw:
                continue
            sanitized = validate_setting(key, raw[key])
            if sanitized is None:
                logger.warning(
                    "settings.json: invalid %s=%r ignored, keeping default %r",
                    key,
                    raw[key],
                    DEFAULTS[key],
                )
                continue
            self._cache[key] = sanitized

    def get(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._cache)

    def update(self, values: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for key, value in values.items():
                if key not in ALLOWED_KEYS:
                    continue
                sanitized = validate_setting(key, value)
                if sanitized is None:
                    logger.warning(
                        "settings update: invalid %s=%r ignored", key, value
                    )
                    continue
                self._cache[key] = sanitized
            payload = json.dumps(self._cache, indent=2, ensure_ascii=False)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(self._path)  # atomic on same filesystem
            return dict(self._cache)
