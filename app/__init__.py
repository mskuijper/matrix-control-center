"""Flask application factory."""
from __future__ import annotations

import json
import logging
import logging.handlers
from pathlib import Path
from typing import Any

from flask import Flask
from flask_socketio import SocketIO

socketio = SocketIO()


def create_app(config_path: str = "config.json") -> Flask:
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    cfg = _load_config(config_path)
    app.config["MCC_CONFIG"] = cfg
    app.config["SECRET_KEY"] = cfg["app"].get("secret_key", "dev-secret")
    # Always reload templates from disk so file edits take effect without
    # restarting the process (Jinja2 checks mtime on every render).
    app.config["TEMPLATES_AUTO_RELOAD"] = True

    _setup_logging(cfg)

    socketio.init_app(
        app,
        cors_allowed_origins="*",
        async_mode="threading",
        logger=False,
        engineio_logger=False,
    )

    # --- Services ---
    from app.services.db_service import DatabaseService
    from app.services.fan_service import FanService
    from app.services.layout_service import LayoutService
    from app.services.matrix_service import MatrixService
    from app.services.weather_service import WeatherService
    from matrix.display_engine import DisplayEngine

    db = DatabaseService(cfg["database"]["path"])
    engine = DisplayEngine(cfg, socketio)
    fan = FanService(cfg["fan"], db, defer_gpio_init=True)
    layout_svc = LayoutService(db)
    matrix_svc = MatrixService(engine, layout_svc, db, cfg)
    weather_svc = WeatherService(cfg.get("weather", {}), db)

    app.extensions["db_service"] = db
    app.extensions["fan_service"] = fan
    app.extensions["layout_service"] = layout_svc
    app.extensions["display_engine"] = engine
    app.extensions["matrix_service"] = matrix_svc
    app.extensions["weather_service"] = weather_svc

    # --- Blueprints ---
    from app.routes.dashboard import dashboard_bp
    from app.routes.designer import designer_bp
    from app.routes.clock import clock_bp
    from app.routes.scrolltext import scrolltext_bp
    from app.routes.fanshim import fanshim_bp
    from app.routes.logs import logs_bp
    from app.routes.weather import weather_bp
    from app.api.endpoints import api_bp

    for bp in (dashboard_bp, designer_bp, clock_bp, scrolltext_bp, fanshim_bp, logs_bp, weather_bp, api_bp):
        app.register_blueprint(bp)

    # --- SocketIO events ---
    _register_socketio_events(app, engine, fan, matrix_svc, weather_svc)

    # --- Start background services ---
    with app.app_context():
        matrix_svc.start()
        fan.start()
        weather_svc.start()

    _seed_default_layouts(layout_svc)

    return app


def _load_config(path: str) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        example = Path("config.json.example")
        if example.exists():
            p.write_text(example.read_text())
        else:
            return _default_config()
    try:
        return json.loads(p.read_text())
    except Exception:
        return _default_config()


def _default_config() -> dict[str, Any]:
    return {
        "app": {"host": "0.0.0.0", "port": 5000, "debug": False, "secret_key": "dev"},
        "matrix": {"rows": 32, "cols": 128, "chain_length": 2, "brightness": 80, "simulation_mode": True, "fps": 20, "mode": "extended"},
        "fan": {"enabled": True, "gpio_pin": 18, "temp_on": 65.0, "temp_off": 55.0, "auto_mode": True, "simulation_mode": True},
        "display": {"fps": 20, "default_layout": "clock"},
        "database": {"path": "database/matrix.db"},
        "logs": {"dir": "logs", "max_bytes": 1048576, "backup_count": 5},
        "weather": {"city": "Castricum", "latitude": 52.55, "longitude": 4.67, "refresh_minutes": 15},
    }


def _setup_logging(cfg: dict[str, Any]) -> None:
    log_dir = Path(cfg.get("logs", {}).get("dir", "logs"))
    log_dir.mkdir(exist_ok=True)
    max_bytes = cfg.get("logs", {}).get("max_bytes", 1_048_576)
    backup = cfg.get("logs", {}).get("backup_count", 5)

    root = logging.getLogger()
    root.setLevel(logging.INFO)

    if not root.handlers:
        fmt = logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s")
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        fh = logging.handlers.RotatingFileHandler(
            log_dir / "matrix.log", maxBytes=max_bytes, backupCount=backup
        )
        fh.setFormatter(fmt)
        root.addHandler(ch)
        root.addHandler(fh)


def _register_socketio_events(
    app: Flask, engine: Any, fan: Any, matrix_svc: Any, weather_svc: Any
) -> None:
    import threading
    import time
    from app.services.system_service import get_system_stats

    @socketio.on("connect", namespace="/matrix")
    def on_matrix_connect():
        # Send current frame immediately on connect
        frame = engine.fb.get_flat_frame()
        socketio.emit("frame_update", {"frame": frame}, namespace="/matrix", to="")  # type: ignore[call-arg]

    @socketio.on("connect", namespace="/stats")
    def on_stats_connect():
        pass

    def _stats_pusher() -> None:
        while True:
            time.sleep(1)
            with app.app_context():
                try:
                    stats = get_system_stats()
                    fan_stats = fan.get_stats()
                    matrix_status = matrix_svc.get_status()
                    weather_current = weather_svc.get_current()
                    socketio.emit(
                        "stats_update",
                        {
                            "system": stats,
                            "fan": fan_stats,
                            "matrix": matrix_status,
                            "weather": weather_current,
                        },
                        namespace="/stats",
                    )
                except Exception:
                    pass

    t = threading.Thread(target=_stats_pusher, name="stats-pusher", daemon=True)
    t.start()


def _seed_default_layouts(layout_svc: Any) -> None:
    """Create built-in layouts if they don't exist."""
    import json

    clock_layout = {
        "name": "clock",
        "widgets": [
            {"id": "clock1", "type": "clock", "x": 2, "y": 1, "width": 40, "height": 8,
             "font": "5x8", "color": [0, 220, 255], "time_format": "%H:%M", "z_index": 0},
            {"id": "date1", "type": "date", "x": 2, "y": 11, "width": 60, "height": 8,
             "font": "5x8", "color": [180, 180, 180], "date_format": "%d-%m-%Y", "z_index": 0},
        ],
    }

    dashboard_layout = {
        "name": "dashboard",
        "widgets": [
            {"id": "clock1", "type": "clock", "x": 2, "y": 0, "width": 40, "height": 8,
             "font": "5x8", "color": [0, 220, 255], "time_format": "%H:%M", "z_index": 0},
            {"id": "temp1", "type": "cpu_temp", "x": 2, "y": 10, "width": 30, "height": 8,
             "font": "5x8", "color": [255, 100, 50], "z_index": 0},
            {"id": "fan1", "type": "fan_status", "x": 36, "y": 10, "width": 28, "height": 8,
             "font": "5x8", "color": [100, 255, 100], "z_index": 0},
            {"id": "mem1", "type": "free_mem", "x": 2, "y": 22, "width": 30, "height": 8,
             "font": "5x8", "color": [255, 255, 0], "z_index": 0},
        ],
    }

    sensorpanel_layout = {
        "name": "sensorpanel",
        "widgets": [
            {"id": "scroll1", "type": "scroll_text", "x": 0, "y": 12, "width": 64, "height": 8,
             "font": "5x8", "color": [255, 200, 0], "text": "Matrix Control Center — Raspberry Pi 4B", "speed": 2.0, "z_index": 0},
            {"id": "temp1", "type": "cpu_temp", "x": 2, "y": 2, "width": 30, "height": 8,
             "font": "5x8", "color": [255, 80, 80], "z_index": 0},
        ],
    }

    for layout in (clock_layout, dashboard_layout, sensorpanel_layout):
        name = layout["name"]
        if not layout_svc.get_layout_dict(name):
            layout_svc.save_layout_json(name, layout)

    # ── Weather layouts ──────────────────────────────────────────────────────
    _WX_BASE = {"type": "weather", "x": 0, "y": 0, "width": 64, "height": 32,
                "color": [0, 200, 255], "z_index": 0}

    weather_layouts = [
        {"name": "clock_weather",   "widgets": [{**_WX_BASE, "id": "wx1", "mode": "clock_weather"}]},
        {"name": "weather_current", "widgets": [{**_WX_BASE, "id": "wx1", "mode": "current"}]},
        {"name": "weather_today",   "widgets": [{**_WX_BASE, "id": "wx1", "mode": "today"}]},
        {"name": "weather_carousel","widgets": [{**_WX_BASE, "id": "wx1", "mode": "carousel",
                                                 "carousel_interval": 3.0}]},
        {"name": "weather_ticker",  "widgets": [{**_WX_BASE, "id": "wx1", "mode": "ticker",
                                                 "ticker_speed": 1.5}]},
        {"name": "weather_ticker_nl","widgets": [{**_WX_BASE, "id": "wx1", "mode": "ticker_nl",
                                                  "ticker_speed": 1.5, "lang": "nl"}]},
        {"name": "weather_dashboard","widgets": [{**_WX_BASE, "id": "wx1", "mode": "dashboard"}]},
    ]
    for layout in weather_layouts:
        if not layout_svc.get_layout_dict(layout["name"]):
            layout_svc.save_layout_json(layout["name"], layout)
