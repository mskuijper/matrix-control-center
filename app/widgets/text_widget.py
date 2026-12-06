from __future__ import annotations

from typing import Any, TYPE_CHECKING

from app.widgets.base import BaseWidget

if TYPE_CHECKING:
    from matrix.framebuffer import Framebuffer
    from matrix.renderer import Renderer


class StaticTextWidget(BaseWidget):
    widget_type = "static_text"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.text: str = config.get("text", "")

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        renderer.draw_text(self.x, self.y, self.text, self.color, self.font, self.font_size)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["text"] = self.text
        return d


class DateWidget(BaseWidget):
    widget_type = "date"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.date_format: str = config.get("date_format", "%d-%m-%Y")
        self.refresh_interval = 60.0

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        import time
        text = time.strftime(self.date_format)
        renderer.draw_text(self.x, self.y, text, self.color, self.font, self.font_size)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["date_format"] = self.date_format
        return d
