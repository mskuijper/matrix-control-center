"""High-level matrix service — bridges layout service and display engine."""
from __future__ import annotations

import logging
from typing import Any, Optional

from matrix.display_engine import DisplayEngine

logger = logging.getLogger(__name__)


class MatrixService:
    def __init__(
        self,
        display_engine: DisplayEngine,
        layout_service: Any,
        db_service: Any,
    ) -> None:
        self._engine = display_engine
        self._layouts = layout_service
        self._db = db_service
        self._current_layout: str = db_service.get_setting("active_layout") or "clock"

    def start(self) -> None:
        self.load_layout(self._current_layout)
        self._engine.start()

    def stop(self) -> None:
        self._engine.stop()

    @property
    def current_layout(self) -> str:
        return self._current_layout

    @property
    def brightness(self) -> int:
        return self._engine.brightness

    @brightness.setter
    def brightness(self, value: int) -> None:
        self._engine.brightness = value
        self._db.set_setting("matrix_brightness", str(value))

    def load_layout(self, name: str) -> bool:
        widgets = self._layouts.load_layout(name)
        if widgets is not None:
            self._engine.set_widgets(widgets)
            self._current_layout = name
            self._db.set_setting("active_layout", name)
            logger.info("Loaded layout '%s' (%d widgets)", name, len(widgets))
            return True
        return False

    def deploy_layout(self, layout_data: dict[str, Any]) -> None:
        from app.widgets import widget_from_dict
        widgets = [widget_from_dict(w) for w in layout_data.get("widgets", [])]
        self._engine.set_widgets(widgets)

    def get_status(self) -> dict[str, Any]:
        return {
            "current_layout": self._current_layout,
            "brightness": self.brightness,
            "simulation_mode": self._engine._simulation,
            "fps": self._engine._fps,
            "widget_count": len(self._engine.get_widgets()),
        }
