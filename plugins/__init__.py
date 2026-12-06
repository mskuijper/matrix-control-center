"""Plugin loader."""
from __future__ import annotations

import importlib
import logging
from typing import Any

from plugins.base_plugin import BasePlugin

logger = logging.getLogger(__name__)

_PLUGIN_MODULES = [
    "plugins.fan.fan_plugin",
]


def load_plugins(config: dict[str, Any]) -> list[BasePlugin]:
    plugins: list[BasePlugin] = []
    for module_path in _PLUGIN_MODULES:
        try:
            mod = importlib.import_module(module_path)
            cls = getattr(mod, "Plugin", None)
            if cls and issubclass(cls, BasePlugin):
                plugin = cls(config)
                plugins.append(plugin)
                logger.info("Loaded plugin: %s", cls.plugin_name)
        except Exception as exc:
            logger.warning("Failed to load plugin %s: %s", module_path, exc)
    return plugins
