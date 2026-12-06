"""Layout manager — loads/saves widget layouts to/from JSON."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from app.widgets import widget_from_dict, BaseWidget

logger = logging.getLogger(__name__)

LAYOUTS_DIR = Path("layouts")


class LayoutService:
    def __init__(self, db_service: Any) -> None:
        self._db = db_service
        LAYOUTS_DIR.mkdir(exist_ok=True)

    def load_layout(self, name: str) -> list[BaseWidget]:
        # Try DB first, then filesystem
        data_str = self._db.load_layout(name)
        if not data_str:
            json_path = LAYOUTS_DIR / f"{name}.json"
            if json_path.exists():
                data_str = json_path.read_text()
            else:
                logger.warning("Layout '%s' not found", name)
                return []
        try:
            data = json.loads(data_str)
            widgets = data.get("widgets", data if isinstance(data, list) else [])
            return [widget_from_dict(w) for w in widgets]
        except Exception as exc:
            logger.error("Failed to load layout '%s': %s", name, exc)
            return []

    def save_layout(self, name: str, widgets: list[BaseWidget]) -> None:
        data = {"name": name, "widgets": [w.to_dict() for w in widgets]}
        data_str = json.dumps(data, indent=2)
        self._db.save_layout(name, data_str)
        json_path = LAYOUTS_DIR / f"{name}.json"
        json_path.write_text(data_str)

    def save_layout_json(self, name: str, layout_data: dict[str, Any]) -> None:
        data_str = json.dumps(layout_data, indent=2)
        self._db.save_layout(name, data_str)
        json_path = LAYOUTS_DIR / f"{name}.json"
        json_path.write_text(data_str)

    def list_layouts(self) -> list[str]:
        names: set[str] = set()
        for row in self._db.list_layouts():
            names.add(row["name"])
        for f in LAYOUTS_DIR.glob("*.json"):
            names.add(f.stem)
        return sorted(names)

    def get_layout_dict(self, name: str) -> Optional[dict[str, Any]]:
        data_str = self._db.load_layout(name)
        if not data_str:
            json_path = LAYOUTS_DIR / f"{name}.json"
            if json_path.exists():
                data_str = json_path.read_text()
        if data_str:
            return json.loads(data_str)
        return None

    def delete_layout(self, name: str) -> None:
        self._db.delete_layout(name)
        json_path = LAYOUTS_DIR / f"{name}.json"
        if json_path.exists():
            json_path.unlink()

    def duplicate_layout(self, source: str, dest: str) -> bool:
        data = self.get_layout_dict(source)
        if not data:
            return False
        data["name"] = dest
        self.save_layout_json(dest, data)
        return True
