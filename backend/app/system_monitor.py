"""Basic system monitor: CPU, RAM, disk (spec sections 04/50).

GPU/VRAM are intentionally omitted until NVML is available on the target
machine — we never fabricate metrics (spec section 66).
"""

from __future__ import annotations

import platform
import shutil
import time
from pathlib import Path
from typing import Any

import psutil

from app import __version__


def collect_system_status(data_dir: str) -> dict[str, Any]:
    """Collect a snapshot of system metrics for /api/system/status."""
    vm = psutil.virtual_memory()
    # Measure the volume that actually holds the app's data/logs (the
    # data dir may live on another drive than "/" — audit AUD-19).
    probe_dir = data_dir if Path(data_dir).exists() else "/"
    disk = shutil.disk_usage(probe_dir)
    try:
        # Non-zero interval: cpu_percent(interval=0.0) reports the average
        # since the PREVIOUS call, which is 0.0% right after startup —
        # an interval measurement is always a real window (AUD-19).
        cpu_percent = psutil.cpu_percent(interval=0.1)
    except Exception:  # pragma: no cover - defensive
        cpu_percent = None
    return {
        "app_version": __version__,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "uptime_seconds": time.time() - psutil.boot_time(),
        "cpu": {
            "percent": cpu_percent,
            "logical_cores": psutil.cpu_count(logical=True),
            "physical_cores": psutil.cpu_count(logical=False),
        },
        "ram": {
            "total_bytes": vm.total,
            "available_bytes": vm.available,
            "percent": vm.percent,
        },
        "disk": {
            "total_bytes": disk.total,
            "free_bytes": disk.free,
            "percent": round((disk.used / disk.total) * 100, 1) if disk.total else None,
        },
        "gpu": {"available": False, "note": "Not measured on this host (spec: no fabricated metrics)"},
        "data_dir": data_dir,
    }
