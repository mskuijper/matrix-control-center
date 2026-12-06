"""Base class for all plugins."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class BasePlugin:
    """
    All plugins must extend this class.

    Plugins are discovered at startup and may:
      - register additional widgets
      - add Flask routes
      - start background services
    """

    plugin_id: str = "base"
    plugin_name: str = "Base Plugin"
    plugin_version: str = "0.1.0"
    enabled: bool = False

    def __init__(self, config: dict[str, Any]) -> None:
        self._config = config
        self._logger = logging.getLogger(f"plugin.{self.plugin_id}")

    def initialize(self, app: Any) -> None:
        """Called once at application startup."""

    def get_widgets(self) -> list[type]:
        """Return list of widget classes this plugin provides."""
        return []

    def get_blueprint(self) -> Any:
        """Return a Flask Blueprint, or None."""
        return None

    def start(self) -> None:
        """Start any background threads."""

    def stop(self) -> None:
        """Stop background threads."""

    def get_status(self) -> dict[str, Any]:
        return {"plugin_id": self.plugin_id, "enabled": self.enabled}
