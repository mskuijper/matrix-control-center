"""
Weather service — fetches from Open-Meteo (no API key), caches responses in
SQLite, and exposes parsed current-conditions and daily-forecast data to the
rest of the application.

Singleton pattern matches fan_service.py: a module-level ``_instance`` is set
by the app factory and accessed via ``get_weather_service()``.
"""
from __future__ import annotations

import datetime
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Optional

logger = logging.getLogger(__name__)

_instance: Optional["WeatherService"] = None


def get_weather_service() -> Optional["WeatherService"]:
    return _instance


# ── WMO weather-code mappings ─────────────────────────────────────────────────

_WMO_DESC: dict[int, str] = {
    0: "Sunny",          1: "Mainly clear",    2: "Partly cloudy",  3: "Overcast",
    45: "Fog",           48: "Fog",
    51: "Light drizzle", 53: "Drizzle",        55: "Dense drizzle",
    61: "Light rain",    63: "Rain",            65: "Heavy rain",
    71: "Light snow",    73: "Snow",            75: "Heavy snow",    77: "Snow grains",
    80: "Rain showers",  81: "Rain showers",    82: "Heavy showers",
    85: "Snow showers",  86: "Heavy snow showers",
    95: "Thunderstorm",  96: "Thunderstorm",    99: "Thunderstorm",
}

_WMO_ICON: dict[int, str] = {
    0: "sunny",       1: "sunny",          2: "partly_cloudy",  3: "cloudy",
    45: "fog",        48: "fog",
    51: "rain",       53: "rain",          55: "rain",
    61: "rain",       63: "rain",          65: "heavy_rain",
    71: "snow",       73: "snow",          75: "snow",          77: "snow",
    80: "rain",       81: "rain",          82: "heavy_rain",
    85: "snow",       86: "snow",
    95: "thunderstorm", 96: "thunderstorm", 99: "thunderstorm",
}

_DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

_WIND_DIR = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
_WIND_DIR_NL = ["N", "NO", "O", "ZO", "Z", "ZW", "W", "NW"]

_BASE_URL = "https://api.open-meteo.com/v1/forecast"


def _wind_compass(degrees: float, dutch: bool = False) -> str:
    dirs = _WIND_DIR_NL if dutch else _WIND_DIR
    return dirs[round(degrees / 45) % 8]


# ── Service ───────────────────────────────────────────────────────────────────

class WeatherService:
    def __init__(self, config: dict[str, Any], db_service: Any) -> None:
        global _instance
        _instance = self

        self._db = db_service

        # Read persisted settings; fall back to config file, then hard-coded defaults.
        self._city    = db_service.get_setting("weather_city")    or config.get("city",            "Castricum")
        self._lat     = float(db_service.get_setting("weather_lat") or config.get("latitude",  52.55))
        self._lon     = float(db_service.get_setting("weather_lon") or config.get("longitude", 4.67))
        self._refresh = int(db_service.get_setting("weather_refresh") or config.get("refresh_minutes", 15))

        self._data: Optional[dict[str, Any]] = None
        self._last_fetch: float = 0.0
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

        self._load_from_cache()

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(
            target=self._loop, name="weather-service", daemon=True
        )
        self._thread.start()
        logger.info(
            "Weather service started — %s (%.3f, %.3f), refresh=%dm",
            self._city, self._lat, self._lon, self._refresh,
        )

    def stop(self) -> None:
        self._running = False

    def _loop(self) -> None:
        while self._running:
            if time.monotonic() - self._last_fetch >= self._refresh * 60:
                self._fetch()
                self._last_fetch = time.monotonic()
            time.sleep(30)

    # ── Fetch & cache ─────────────────────────────────────────────────────────

    def _load_from_cache(self) -> None:
        try:
            cached = self._db.get_latest_weather_cache(self._lat, self._lon)
            if cached:
                with self._lock:
                    self._data = json.loads(cached)
                logger.info("Weather: loaded from cache")
        except Exception as exc:
            logger.warning("Weather: cache load failed: %s", exc)

    def _fetch(self) -> None:
        url = (
            f"{_BASE_URL}"
            f"?latitude={self._lat}&longitude={self._lon}"
            "&current=temperature_2m,apparent_temperature,weathercode,"
            "windspeed_10m,winddirection_10m,relativehumidity_2m"
            "&daily=weathercode,temperature_2m_max,temperature_2m_min,"
            "precipitation_sum,windspeed_10m_max"
            "&timezone=Europe%2FAmsterdam"
            "&forecast_days=7"
        )
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "MatrixControlCenter/1.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode()
            data = json.loads(raw)
            with self._lock:
                self._data = data
            self._db.save_weather_cache(self._lat, self._lon, raw)
            curr = data.get("current", {})
            if curr:
                self._db.log_weather_history(
                    curr.get("weathercode", 0),
                    curr.get("temperature_2m", 0.0),
                    curr.get("windspeed_10m", 0.0),
                )
            logger.info(
                "Weather fetched: %s %.1f°C",
                _WMO_DESC.get(curr.get("weathercode", 0), "?"),
                curr.get("temperature_2m", 0.0),
            )
        except Exception as exc:
            logger.warning("Weather fetch failed (%s) — using cached data", exc)

    # ── Data accessors ────────────────────────────────────────────────────────

    def get_current(self) -> dict[str, Any]:
        with self._lock:
            if not self._data:
                return {}
            curr = self._data.get("current", {})
            code = int(curr.get("weathercode", 0))
            return {
                "code":          code,
                "icon":          _WMO_ICON.get(code, "cloudy"),
                "description":   _WMO_DESC.get(code, "?"),
                "temp":          round(float(curr.get("temperature_2m", 0)), 1),
                "feels_like":    round(float(curr.get("apparent_temperature", 0)), 1),
                "humidity":      int(curr.get("relativehumidity_2m", 0)),
                "wind_speed":    round(float(curr.get("windspeed_10m", 0)), 1),
                "wind_dir":      int(curr.get("winddirection_10m", 0)),
                "wind_compass":  _wind_compass(float(curr.get("winddirection_10m", 0))),
                "wind_compass_nl": _wind_compass(float(curr.get("winddirection_10m", 0)), dutch=True),
                "city":          self._city,
            }

    def get_daily_forecast(self) -> list[dict[str, Any]]:
        with self._lock:
            if not self._data:
                return []
            daily   = self._data.get("daily", {})
            times   = daily.get("time", [])
            codes   = daily.get("weathercode", [])
            t_max   = daily.get("temperature_2m_max", [])
            t_min   = daily.get("temperature_2m_min", [])
            precip  = daily.get("precipitation_sum", [])
            result  = []
            for i, ts in enumerate(times):
                try:
                    d = datetime.date.fromisoformat(ts)
                    day_name = _DAY_NAMES[d.weekday()]
                except Exception:
                    day_name = "?"
                code = int(codes[i]) if i < len(codes) else 0
                result.append({
                    "date":        ts,
                    "day":         day_name,
                    "code":        code,
                    "icon":        _WMO_ICON.get(code, "cloudy"),
                    "description": _WMO_DESC.get(code, "?"),
                    "temp_max":    round(float(t_max[i]), 1) if i < len(t_max) else 0.0,
                    "temp_min":    round(float(t_min[i]), 1) if i < len(t_min) else 0.0,
                    "precip":      round(float(precip[i]), 1) if i < len(precip) else 0.0,
                })
            return result

    # ── Settings ──────────────────────────────────────────────────────────────

    def update_location(self, lat: float, lon: float, city: str, refresh: int) -> None:
        with self._lock:
            self._lat     = lat
            self._lon     = lon
            self._city    = city
            self._refresh = refresh
            self._data    = None          # discard stale data for old location
        self._db.set_setting("weather_lat",     str(lat))
        self._db.set_setting("weather_lon",     str(lon))
        self._db.set_setting("weather_city",    city)
        self._db.set_setting("weather_refresh", str(refresh))
        self._last_fetch = 0.0            # force immediate re-fetch

    @property
    def city(self) -> str:
        return self._city

    @property
    def latitude(self) -> float:
        return self._lat

    @property
    def longitude(self) -> float:
        return self._lon

    @property
    def refresh_minutes(self) -> int:
        return self._refresh

    @property
    def has_data(self) -> bool:
        with self._lock:
            return self._data is not None
