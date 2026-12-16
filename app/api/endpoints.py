"""REST API endpoints."""
from __future__ import annotations

import json
import logging
from typing import Any

from flask import Blueprint, current_app, jsonify, request

logger = logging.getLogger(__name__)
api_bp = Blueprint("api", __name__, url_prefix="/api")


def _svc(name: str) -> Any:
    return current_app.extensions[name]


@api_bp.get("/debug/matrix")
def debug_matrix():
    engine = _svc("display_engine")
    return jsonify(engine.get_debug_info())


# ------------------------------------------------------------------
# System
# ------------------------------------------------------------------

@api_bp.get("/status")
def system_status():
    from app.services.system_service import get_system_stats
    stats = get_system_stats()
    matrix = _svc("matrix_service").get_status()
    fan = _svc("fan_service").get_stats()
    return jsonify({"system": stats, "matrix": matrix, "fan": fan})


# ------------------------------------------------------------------
# Matrix
# ------------------------------------------------------------------

@api_bp.get("/matrix/frame")
def get_frame():
    engine = _svc("display_engine")
    return jsonify({"frame": engine.fb.get_flat_frame()})


@api_bp.post("/matrix/brightness")
def set_brightness():
    data = request.get_json(force=True)
    value = int(data.get("brightness", 80))
    _svc("matrix_service").brightness = value
    return jsonify({"brightness": value})


@api_bp.post("/matrix/mode")
def set_matrix_mode():
    data = request.get_json(force=True)
    mode = str(data.get("mode", "single"))
    ok = _svc("matrix_service").set_mode(mode)
    return jsonify({"ok": ok, "mode": mode, "matrix_mode": _svc("matrix_service").mode})


@api_bp.post("/matrix/clear")
def clear_matrix():
    engine = _svc("display_engine")
    engine.fb.clear()
    return jsonify({"ok": True})


@api_bp.post("/matrix/deploy")
def deploy_layout():
    data = request.get_json(force=True)
    _svc("matrix_service").deploy_layout(data)
    return jsonify({"ok": True})


# ------------------------------------------------------------------
# Layouts
# ------------------------------------------------------------------

@api_bp.get("/layouts")
def list_layouts():
    names = _svc("layout_service").list_layouts()
    return jsonify({"layouts": names})


@api_bp.get("/layouts/<name>")
def get_layout(name: str):
    data = _svc("layout_service").get_layout_dict(name)
    if data is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(data)


@api_bp.post("/layouts/<name>")
def save_layout(name: str):
    data = request.get_json(force=True)
    _svc("layout_service").save_layout_json(name, data)
    return jsonify({"ok": True})


@api_bp.delete("/layouts/<name>")
def delete_layout(name: str):
    _svc("layout_service").delete_layout(name)
    return jsonify({"ok": True})


@api_bp.post("/layouts/<name>/load")
def load_layout(name: str):
    ok = _svc("matrix_service").load_layout(name)
    return jsonify({"ok": ok})


@api_bp.post("/layouts/<name>/duplicate")
def duplicate_layout(name: str):
    data = request.get_json(force=True)
    dest = data.get("dest", name + "_copy")
    ok = _svc("layout_service").duplicate_layout(name, dest)
    return jsonify({"ok": ok})


# ------------------------------------------------------------------
# Fan
# ------------------------------------------------------------------

@api_bp.get("/fan/stats")
def fan_stats():
    return jsonify(_svc("fan_service").get_stats())


@api_bp.get("/fan/history")
def fan_history():
    minutes = request.args.get("minutes", 5, type=int)
    minutes = max(5, min(10080, minutes))  # clamp: 5 min – 7 days
    rows = _svc("db_service").get_temp_history_range(minutes)
    return jsonify({"history": rows})


@api_bp.post("/fan/settings")
def fan_settings():
    data = request.get_json(force=True)
    svc = _svc("fan_service")
    if "temp_on" in data:
        svc.temp_on = float(data["temp_on"])
    if "temp_off" in data:
        svc.temp_off = float(data["temp_off"])
    if "auto_mode" in data:
        svc.auto_mode = bool(data["auto_mode"])
    return jsonify({"ok": True})


@api_bp.post("/fan/on")
def fan_on():
    _svc("fan_service").turn_on()
    return jsonify({"ok": True})


@api_bp.post("/fan/off")
def fan_off():
    _svc("fan_service").turn_off()
    return jsonify({"ok": True})


# ------------------------------------------------------------------
# Weather
# ------------------------------------------------------------------

@api_bp.get("/weather/current")
def weather_current():
    svc = _svc("weather_service")
    return jsonify(svc.get_current())


@api_bp.get("/weather/forecast")
def weather_forecast():
    svc = _svc("weather_service")
    return jsonify({"forecast": svc.get_daily_forecast()})


@api_bp.get("/weather/history")
def weather_history():
    hours = request.args.get("hours", 24, type=int)
    hours = max(1, min(168, hours))
    rows  = _svc("db_service").get_weather_history(hours)
    return jsonify({"history": rows})


@api_bp.post("/weather/settings")
def weather_settings_save():
    data    = request.get_json(force=True)
    svc     = _svc("weather_service")
    lat     = float(data.get("latitude",        svc.latitude))
    lon     = float(data.get("longitude",       svc.longitude))
    city    = str(data.get("city",             svc.city))
    refresh = int(data.get("refresh_minutes",  svc.refresh_minutes))
    svc.update_location(lat, lon, city, refresh)
    return jsonify({"ok": True, "city": city, "latitude": lat,
                    "longitude": lon, "refresh_minutes": refresh})


# ------------------------------------------------------------------
# Logs
# ------------------------------------------------------------------

@api_bp.get("/logs/<log_name>")
def get_log(log_name: str):
    import re
    if not re.match(r"^[a-z0-9_-]+$", log_name):
        return jsonify({"error": "invalid"}), 400
    from pathlib import Path
    log_file = Path("logs") / f"{log_name}.log"
    if not log_file.exists():
        return jsonify({"lines": []})
    lines = log_file.read_text(errors="replace").splitlines()[-200:]
    return jsonify({"lines": lines})
