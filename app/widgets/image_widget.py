from __future__ import annotations

from typing import Any, TYPE_CHECKING

from app.widgets.base import BaseWidget

if TYPE_CHECKING:
    from matrix.framebuffer import Framebuffer
    from matrix.renderer import Renderer


class ImageWidget(BaseWidget):
    widget_type = "image"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self.path: str = config.get("path", "")
        self.refresh_interval = 60.0

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        if self.path:
            renderer.draw_image(self.x, self.y, self.path)

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d["path"] = self.path
        return d
