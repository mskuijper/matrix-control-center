from __future__ import annotations

import os
from typing import Any, TYPE_CHECKING

from app.widgets.base import BaseWidget

if TYPE_CHECKING:
    from matrix.framebuffer import Framebuffer
    from matrix.renderer import Renderer


def _read_cpu_temp() -> float:
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return int(f.read().strip()) / 1000.0
    except Exception:
        return 0.0


def _read_cpu_load() -> float:
    try:
        import psutil
        return psutil.cpu_percent(interval=None)
    except Exception:
        return 0.0


def _read_ram_percent() -> float:
    try:
        import psutil
        return psutil.virtual_memory().percent
    except Exception:
        return 0.0


class CpuTempWidget(BaseWidget):
    widget_type = "cpu_temp"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.unit: str = config.get("unit", "C")
        self.refresh_interval = config.get("refresh_interval", 2.0)
        self._cached: str = ""

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        if self._needs_refresh():
            temp = _read_cpu_temp()
            if self.unit == "F":
                temp = temp * 9 / 5 + 32
            self._cached = f"{temp:.0f}\xb0{self.unit}"
        renderer.draw_text(self.x, self.y, self._cached, self.color, self.font, self.font_size)


class FanStatusWidget(BaseWidget):
    widget_type = "fan_status"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.refresh_interval = 2.0
        self._cached: str = "FAN:OFF"

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        from app.services.fan_service import fan_service
        if self._needs_refresh() and fan_service:
            self._cached = "FAN:ON " if fan_service.is_running else "FAN:OFF"
        renderer.draw_text(self.x, self.y, self._cached, self.color, self.font, self.font_size)


class FreeMemWidget(BaseWidget):
    widget_type = "free_mem"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.refresh_interval = 5.0
        self._cached: str = ""

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        if self._needs_refresh():
            try:
                import psutil
                vm = psutil.virtual_memory()
                free_mb = vm.available // (1024 * 1024)
                self._cached = f"{free_mb}MB"
            except Exception:
                self._cached = "?MB"
        renderer.draw_text(self.x, self.y, self._cached, self.color, self.font, self.font_size)
