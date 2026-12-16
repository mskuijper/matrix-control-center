"""High-level matrix service — bridges layout service and display engine."""
from __future__ import annotations

import logging
from typing import Any, Optional

from matrix.display_engine import DisplayEngine

logger = logging.getLogger(__name__)


class MatrixService:
    MATRIX_MODES = {
        "single": {"cols": 64, "rows": 32, "panel_cols": 64, "chain_length": 1, "label": "64×32 (1 board)"},
        "extended": {"cols": 128, "rows": 32, "panel_cols": 64, "chain_length": 2, "label": "128×32 (2 boards)"},
    }

    def __init__(
        self,
        display_engine: DisplayEngine,
        layout_service: Any,
        db_service: Any,
        config: Optional[dict[str, Any]] = None,
    ) -> None:
        self._engine = display_engine
        self._layouts = layout_service
        self._db = db_service
        self._config = config or {}
        self._current_layout: str = db_service.get_setting("active_layout") or "clock"
        self._mode: str = self._resolve_mode_name(
            db_service.get_setting("matrix_mode") or self._config.get("matrix", {}).get("mode") or "single"
        )

    def _resolve_mode_name(self, value: str) -> str:
        mode = str(value).strip().lower()
        if mode in self.MATRIX_MODES:
            return mode
        return "single"

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def mode_label(self) -> str:
        return self.MATRIX_MODES[self._mode]["label"]

    def get_modes(self) -> list[dict[str, str | int]]:
        return [
            {"value": key, "label": spec["label"], "chain_length": spec["chain_length"]}
            for key, spec in self.MATRIX_MODES.items()
        ]

    def set_mode(self, mode: str) -> bool:
        resolved = self._resolve_mode_name(mode)
        spec = self.MATRIX_MODES[resolved]

        should_resize = (
            resolved != self._mode
            or self._engine.fb.cols != spec["cols"]
            or self._engine.fb.rows != spec["rows"]
            or self._engine.chain_length != spec["chain_length"]
        )

        if not should_resize:
            self._mode = resolved
            self._db.set_setting("matrix_mode", resolved)
            return True

        self._mode = resolved
        self._db.set_setting("matrix_mode", resolved)
        self._engine.resize(
            cols=spec["cols"],
            rows=spec["rows"],
            chain_length=spec["chain_length"],
        )
        logger.info("Matrix mode switched to %s (%s)", resolved, self.mode_label)
        return True

    def start(self) -> None:
        self.set_mode(self._mode)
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
            "matrix_mode": self._mode,
            "matrix_mode_label": self.mode_label,
            "matrix_width": self._engine.fb.cols,
            "matrix_height": self._engine.fb.rows,
            "chain_length": self._engine.chain_length,
        }
