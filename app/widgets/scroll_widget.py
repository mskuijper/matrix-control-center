from __future__ import annotations

import threading
import time
from typing import Any, TYPE_CHECKING

from app.widgets.base import BaseWidget

if TYPE_CHECKING:
    from matrix.framebuffer import Framebuffer
    from matrix.renderer import Renderer


class ScrollTextWidget(BaseWidget):
    """Horizontally scrolling text widget."""

    widget_type = "scroll_text"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.text: str = config.get("text", "Hello Matrix!")
        self.speed: float = config.get("speed", 2.0)   # pixels per frame
        self.loop_count: int = config.get("loop_count", 0)  # 0 = infinite
        self._offset: float = float(config.get("start_x", self.width))
        self._loops_done: int = 0
        self._text_width: int = 0
        self._lock = threading.Lock()
        self.refresh_interval = 0.0  # render every frame

    def _get_text_width(self, renderer: "Renderer") -> int:
        w, _ = renderer.measure_text(self.text, self.font, self.font_size)
        return w

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        with self._lock:
            if self._text_width == 0:
                self._text_width = self._get_text_width(renderer)

            if self.loop_count > 0 and self._loops_done >= self.loop_count:
                return

            renderer.draw_text(
                int(self._offset),
                self.y,
                self.text,
                self.color,
                self.font,
                self.font_size,
            )
            self._offset -= self.speed
            if self._offset < -self._text_width:
                self._offset = float(self.width)
                self._loops_done += 1

    def reset(self) -> None:
        with self._lock:
            self._offset = float(self.width)
            self._loops_done = 0

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["text"] = self.text
        d["speed"] = self.speed
        d["loop_count"] = self.loop_count
        return d
