from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import app.__init__ as app_init


class StartupSequenceTests(unittest.TestCase):
    def _write_config(self, *, matrix_simulation: bool, fan_simulation: bool) -> str:
        cfg = {
            "app": {"host": "127.0.0.1", "port": 5000, "debug": False, "secret_key": "test"},
            "matrix": {
                "rows": 32,
                "cols": 128,
                "mode": "extended",
                "chain_length": 2,
                "parallel": 1,
                "hardware_mapping": "adafruit-hat",
                "brightness": 80,
                "gpio_slowdown": 4,
                "simulation_mode": matrix_simulation,
            },
            "fan": {
                "enabled": True,
                "gpio_pin": 18,
                "temp_on": 65.0,
                "temp_off": 55.0,
                "auto_mode": True,
                "simulation_mode": fan_simulation,
            },
            "display": {"fps": 20, "default_layout": "clock"},
            "database": {"path": "database/matrix.db"},
            "logs": {"dir": "logs", "max_bytes": 1048576, "backup_count": 5},
            "weather": {"city": "Castricum", "latitude": 52.55, "longitude": 4.67, "refresh_minutes": 15},
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fp:
            json.dump(cfg, fp)
            return fp.name

    def _build_app(self, *, matrix_simulation: bool, fan_simulation: bool, matrix_init_fails: bool = False) -> list[str]:
        events: list[str] = []

        class FakeDB:
            def __init__(self, path: str) -> None:
                self.path = path
                events.append("db_init")

            def get_setting(self, key: str) -> Any:
                return None

            def set_setting(self, key: str, value: str) -> None:
                events.append(f"db_set:{key}")

        class FakeLayoutService:
            def __init__(self, db: Any) -> None:
                self.db = db
                events.append("layout_init")

            def get_layout_dict(self, name: str) -> Any:
                return {"name": name, "widgets": []}

            def save_layout_json(self, name: str, payload: dict[str, Any]) -> None:
                events.append(f"layout_saved:{name}")

        class FakeDisplayEngine:
            def __init__(self, cfg: dict[str, Any], sio: Any) -> None:
                events.append("display_ctor")
                events.append(f"display_matrix_sim={cfg['matrix'].get('simulation_mode')}")
                if matrix_init_fails:
                    events.append("display_hw_init_failed")
                else:
                    events.append("display_hw_init_done")
                self._simulation = cfg["matrix"].get("simulation_mode", True)
                self.chain_length = int(cfg["matrix"].get("chain_length", 1))
                self.fb = type("FB", (), {"cols": int(cfg["matrix"].get("cols", 64)), "rows": int(cfg["matrix"].get("rows", 32))})()

            def resize(self, cols: int, rows: int, chain_length: int | None = None) -> None:
                events.append("display_resize")
                self.fb.cols = cols
                self.fb.rows = rows
                if chain_length is not None:
                    self.chain_length = chain_length

            def start(self) -> None:
                events.append("display_start")

        class FakeFanService:
            def __init__(self, cfg: dict[str, Any], db: Any, *, defer_gpio_init: bool = False) -> None:
                self.cfg = cfg
                self.db = db
                self.defer_gpio_init = defer_gpio_init
                events.append(f"fan_ctor_defer={defer_gpio_init}")
                events.append(f"fan_sim={cfg.get('simulation_mode')}")

            def start(self) -> None:
                events.append("fan_gpio_acquired")

            def get_stats(self) -> dict[str, Any]:
                return {}

        class FakeMatrixService:
            def __init__(self, engine: Any, layout_svc: Any, db: Any, cfg: dict[str, Any]) -> None:
                self.engine = engine
                events.append("matrix_ctor")

            def start(self) -> None:
                events.append("matrix_start")

            def get_status(self) -> dict[str, Any]:
                return {}

        class FakeWeatherService:
            def __init__(self, cfg: dict[str, Any], db: Any) -> None:
                events.append("weather_ctor")

            def start(self) -> None:
                events.append("weather_start")

            def get_current(self) -> dict[str, Any]:
                return {}

        cfg_path = self._write_config(matrix_simulation=matrix_simulation, fan_simulation=fan_simulation)
        try:
            with (
                patch("app.services.db_service.DatabaseService", FakeDB),
                patch("app.services.layout_service.LayoutService", FakeLayoutService),
                patch("matrix.display_engine.DisplayEngine", FakeDisplayEngine),
                patch("app.services.fan_service.FanService", FakeFanService),
                patch("app.services.matrix_service.MatrixService", FakeMatrixService),
                patch("app.services.weather_service.WeatherService", FakeWeatherService),
                patch("app.__init__._register_socketio_events", lambda *args, **kwargs: None),
                patch("app.__init__._seed_default_layouts", lambda *args, **kwargs: None),
            ):
                app_init.create_app(cfg_path)
        finally:
            Path(cfg_path).unlink(missing_ok=True)

        return events

    def test_hardware_init_completes_before_fan_gpio_acquire(self) -> None:
        events = self._build_app(matrix_simulation=False, fan_simulation=False)

        self.assertIn("display_hw_init_done", events)
        self.assertIn("matrix_start", events)
        self.assertIn("fan_gpio_acquired", events)
        self.assertLess(events.index("display_hw_init_done"), events.index("fan_gpio_acquired"))
        self.assertLess(events.index("matrix_start"), events.index("fan_gpio_acquired"))
        self.assertIn("fan_ctor_defer=True", events)

    def test_matrix_simulation_does_not_force_fan_simulation(self) -> None:
        events = self._build_app(matrix_simulation=True, fan_simulation=False)

        self.assertIn("display_matrix_sim=True", events)
        self.assertIn("fan_sim=False", events)
        self.assertIn("matrix_start", events)
        self.assertIn("fan_gpio_acquired", events)

    def test_matrix_hw_init_failure_does_not_crash_startup(self) -> None:
        events = self._build_app(matrix_simulation=False, fan_simulation=False, matrix_init_fails=True)

        self.assertIn("display_hw_init_failed", events)
        self.assertIn("matrix_start", events)
        self.assertEqual(events.count("fan_gpio_acquired"), 1)


if __name__ == "__main__":
    unittest.main()
