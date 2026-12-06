"""System information service: CPU, memory, uptime."""
from __future__ import annotations

import time
from typing import Any

_BOOT_TIME: float = time.time()


def get_system_stats() -> dict[str, Any]:
    try:
        import psutil
        cpu_pct = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        ram_pct = vm.percent
        ram_used_mb = vm.used // (1024 * 1024)
        ram_total_mb = vm.total // (1024 * 1024)
        uptime_s = int(time.time() - psutil.boot_time())
    except Exception:
        cpu_pct = 0.0
        ram_pct = 0.0
        ram_used_mb = 0
        ram_total_mb = 0
        uptime_s = int(time.time() - _BOOT_TIME)

    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            cpu_temp = int(f.read().strip()) / 1000.0
    except Exception:
        cpu_temp = 0.0

    h, rem = divmod(uptime_s, 3600)
    m, s = divmod(rem, 60)
    uptime_str = f"{h}h {m:02d}m {s:02d}s"

    return {
        "cpu_temp": round(cpu_temp, 1),
        "cpu_load": round(cpu_pct, 1),
        "ram_percent": round(ram_pct, 1),
        "ram_used_mb": ram_used_mb,
        "ram_total_mb": ram_total_mb,
        "uptime_s": uptime_s,
        "uptime_str": uptime_str,
    }
