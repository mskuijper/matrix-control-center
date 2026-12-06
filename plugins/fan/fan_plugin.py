from __future__ import annotations

from typing import Any

from plugins.base_plugin import BasePlugin


class Plugin(BasePlugin):
    plugin_id = "fan"
    plugin_name = "Fan SHIM"
    plugin_version = "1.0.0"
    enabled = True

    def get_widgets(self) -> list[type]:
        from app.widgets.sensor_widget import FanStatusWidget
        return [FanStatusWidget]
