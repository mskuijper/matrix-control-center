"""Base class for all display widgets."""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from matrix.framebuffer import Framebuffer
    from matrix.renderer import Renderer


class BaseWidget:
    """
    Abstract base widget.

    Subclasses must implement render().
    """

    widget_type: str = "base"

    def __init__(self, config: dict[str, Any]) -> None:
        self.widget_id: str = config.get("id", "")
        self.x: int = config.get("x", 0)
        self.y: int = config.get("y", 0)
        self.width: int = config.get("width", 8)
        self.height: int = config.get("height", 8)
        self.visible: bool = config.get("visible", True)
        self.z_index: int = config.get("z_index", 0)
        self.refresh_interval: float = config.get("refresh_interval", 1.0)
        self.font: str = config.get("font", "5x8")
        self.font_size: int = config.get("font_size", 10)
        self.color: tuple[int, int, int] = tuple(config.get("color", [255, 255, 255]))  # type: ignore[assignment]
        self._last_refresh: float = 0.0

    def _needs_refresh(self) -> bool:
        now = time.monotonic()
        if now - self._last_refresh >= self.refresh_interval:
            self._last_refresh = now
            return True
        return False

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        raise NotImplementedError

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.widget_id,
            "type": self.widget_type,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "visible": self.visible,
            "z_index": self.z_index,
            "refresh_interval": self.refresh_interval,
            "font": self.font,
            "font_size": self.font_size,
            "color": list(self.color),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BaseWidget":
        return cls(data)
