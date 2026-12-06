"""SQLite database service with simple version-based migration."""
from __future__ import annotations

import datetime
import logging
import sqlite3
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


class DatabaseService:
    def __init__(self, db_path: str) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_db(self) -> None:
        schema_file = Path(__file__).parent.parent.parent / "database" / "schema.sql"
        with self._connect() as conn:
            if schema_file.exists():
                conn.executescript(schema_file.read_text())
            self._run_migrations(conn)
        logger.info("Database initialised at %s", self._path)

    def _run_migrations(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS migrations "
            "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT (datetime('now')))"
        )
        row = conn.execute(
            "SELECT MAX(version) as v FROM migrations"
        ).fetchone()
        current = row["v"] or 0
        if current < SCHEMA_VERSION:
            conn.execute(
                "INSERT OR IGNORE INTO migrations (version) VALUES (?)",
                (SCHEMA_VERSION,),
            )
            conn.commit()

    def execute(
        self,
        query: str,
        params: tuple[Any, ...] = (),
        *,
        commit: bool = False,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            cur = conn.execute(query, params)
            if commit:
                conn.commit()
            if cur.description:
                return [dict(row) for row in cur.fetchall()]
            return []

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        rows = self.execute("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0]["value"] if rows else default

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO settings (key,value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
            commit=True,
        )

    def log_fan_metric(self, temperature: float, fan_on: bool) -> None:
        self.execute(
            "INSERT INTO fan_metrics (temperature, fan_on) VALUES (?,?)",
            (temperature, int(fan_on)),
            commit=True,
        )

    def log_temp_sample(self, temperature: float, fan_on: bool) -> None:
        """Periodic time-series sample; separate from state-change events."""
        self.execute(
            "INSERT INTO fan_temp_samples (temperature, fan_on) VALUES (?,?)",
            (temperature, int(fan_on)),
            commit=True,
        )

    def get_fan_metrics(self, limit: int = 300) -> list[dict[str, Any]]:
        return self.execute(
            "SELECT * FROM fan_metrics ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        )

    def get_temp_history_range(self, minutes: int = 5) -> list[dict[str, Any]]:
        """
        Return temperature samples for the past N minutes, downsampled to ≤300
        points so the chart stays responsive regardless of range.
        """
        cutoff = (
            datetime.datetime.utcnow() - datetime.timedelta(minutes=int(minutes))
        ).strftime("%Y-%m-%d %H:%M:%S")
        rows = self.execute(
            "SELECT timestamp, temperature, fan_on FROM fan_temp_samples "
            "WHERE timestamp >= ? ORDER BY timestamp",
            (cutoff,),
        )
        if len(rows) > 300:
            step = max(1, len(rows) // 300)
            rows = rows[::step]
        return rows

    def get_temp_history_size(self) -> int:
        rows = self.execute("SELECT COUNT(*) AS cnt FROM fan_temp_samples")
        return int(rows[0]["cnt"]) if rows else 0

    def get_today_fan_runtime(self) -> float:
        """
        Compute total fan-on seconds today by pairing ON/OFF events in fan_metrics.
        Returns seconds as a float.
        """
        events = self.execute(
            "SELECT timestamp, fan_on FROM fan_metrics "
            "WHERE date(timestamp) = date('now') ORDER BY timestamp",
        )
        runtime = 0.0
        last_on: Optional[datetime.datetime] = None
        fmt = "%Y-%m-%d %H:%M:%S"
        for ev in events:
            ts = datetime.datetime.strptime(ev["timestamp"], fmt)
            if ev["fan_on"]:
                last_on = ts
            elif last_on is not None:
                runtime += (ts - last_on).total_seconds()
                last_on = None
        return round(runtime, 1)

    # ------------------------------------------------------------------
    # Weather
    # ------------------------------------------------------------------

    def save_weather_cache(self, lat: float, lon: float, response_json: str) -> None:
        self.execute(
            "INSERT INTO weather_cache (latitude, longitude, response_json) VALUES (?,?,?)",
            (lat, lon, response_json),
            commit=True,
        )
        # Keep only the 10 most recent cache rows to bound storage.
        self.execute(
            "DELETE FROM weather_cache WHERE id NOT IN "
            "(SELECT id FROM weather_cache ORDER BY id DESC LIMIT 10)",
            commit=True,
        )

    def get_latest_weather_cache(self, lat: float, lon: float) -> Optional[str]:
        rows = self.execute(
            "SELECT response_json FROM weather_cache "
            "WHERE ABS(latitude - ?) < 0.02 AND ABS(longitude - ?) < 0.02 "
            "ORDER BY id DESC LIMIT 1",
            (lat, lon),
        )
        return rows[0]["response_json"] if rows else None

    def log_weather_history(self, weather_code: int, temperature: float, wind_speed: float) -> None:
        self.execute(
            "INSERT INTO weather_history (weather_code, temperature, wind_speed) VALUES (?,?,?)",
            (weather_code, temperature, wind_speed),
            commit=True,
        )
        # Prune to 30 days of hourly samples to bound table growth.
        self.execute(
            "DELETE FROM weather_history WHERE id NOT IN "
            "(SELECT id FROM weather_history ORDER BY id DESC LIMIT 43200)",
            commit=True,
        )

    def get_weather_history(self, hours: int = 24) -> list[dict[str, Any]]:
        cutoff = (
            datetime.datetime.utcnow() - datetime.timedelta(hours=int(hours))
        ).strftime("%Y-%m-%d %H:%M:%S")
        return self.execute(
            "SELECT timestamp, temperature, weather_code FROM weather_history "
            "WHERE timestamp >= ? ORDER BY timestamp",
            (cutoff,),
        )

    def save_layout(self, name: str, data: str) -> None:
        self.execute(
            "INSERT INTO layouts (name, data) VALUES (?,?) "
            "ON CONFLICT(name) DO UPDATE SET data=excluded.data, updated_at=datetime('now')",
            (name, data),
            commit=True,
        )

    def load_layout(self, name: str) -> Optional[str]:
        rows = self.execute("SELECT data FROM layouts WHERE name=?", (name,))
        return rows[0]["data"] if rows else None

    def list_layouts(self) -> list[dict[str, Any]]:
        return self.execute(
            "SELECT id, name, created_at, updated_at FROM layouts ORDER BY name"
        )

    def delete_layout(self, name: str) -> None:
        self.execute("DELETE FROM layouts WHERE name=?", (name,), commit=True)
