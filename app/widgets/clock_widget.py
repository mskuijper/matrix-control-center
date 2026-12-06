from __future__ import annotations

import time
from typing import Any, TYPE_CHECKING

from app.widgets.base import BaseWidget

if TYPE_CHECKING:
    from matrix.framebuffer import Framebuffer
    from matrix.renderer import Renderer


class ClockWidget(BaseWidget):
    widget_type = "clock"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.time_format: str = config.get("time_format", "%H:%M")
        self.show_seconds: bool = config.get("show_seconds", False)
        self.refresh_interval = 0.5

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        fmt = self.time_format
        if self.show_seconds and "%S" not in fmt:
            fmt = fmt.replace("%M", "%M:%S")
        text = time.strftime(fmt)
        renderer.draw_text(self.x, self.y, text, self.color, self.font, self.font_size)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["time_format"] = self.time_format
        d["show_seconds"] = self.show_seconds
        return d
