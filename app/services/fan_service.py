"""
Fan Shim controller.
Controls a fan on GPIO18, reads CPU temperature, and logs events.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Global singleton set after init
fan_service: Optional["FanService"] = None


def _read_temp() -> float:
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return int(f.read().strip()) / 1000.0
    except Exception:
        return 45.0  # safe default for simulation


class FanService:
    def __init__(
        self,
        config: dict[str, Any],
        db_service: Any,
        *,
        defer_gpio_init: bool = False,
    ) -> None:
        global fan_service
        fan_service = self

        self._config = config
        self._db = db_service
        self._enabled: bool = bool(config.get("enabled", True))
        self._gpio_pin: int = config.get("gpio_pin", 18)
        self._temp_on: float = float(
            db_service.get_setting("fan_temp_on") or config.get("temp_on", 65.0)
        )
        self._temp_off: float = float(
            db_service.get_setting("fan_temp_off") or config.get("temp_off", 55.0)
        )
        self._auto_mode: bool = bool(
            int(db_service.get_setting("fan_auto_mode") or "1")
        )
        self._simulation: bool = config.get("simulation_mode", True)
        self._defer_gpio_init = defer_gpio_init

        self._fan_on: bool = False
        self._requested_fan_on: bool = False
        self._last_command_ok: bool = True
        self._last_command_error: Optional[str] = None
        self._current_temp: float = 0.0
        self._start_time: Optional[float] = None
        self._total_runtime: float = 0.0
        self._start_count: int = 0
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self._fan_logger = self._setup_fan_logger()
        self._gpio = None if self._defer_gpio_init else self._init_gpio()

    # ------------------------------------------------------------------
    # GPIO
    # ------------------------------------------------------------------

    def _ensure_gpio_initialized(self) -> None:
        if self._gpio is not None or self._simulation:
            return
        self._gpio = self._init_gpio()

    def _init_gpio(self) -> Any:
        if self._simulation:
            return None
        try:
            from gpiozero import OutputDevice
            return OutputDevice(self._gpio_pin, active_high=True, initial_value=False)
        except Exception as exc:
            logger.warning("GPIO init failed: %s — fan simulation mode", exc)
            return None

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def _setup_fan_logger(self) -> logging.Logger:
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        fan_log = logging.getLogger("fanshim")
        fan_log.setLevel(logging.INFO)
        if not fan_log.handlers:
            handler = RotatingFileHandler(
                log_dir / "fanshim.log",
                maxBytes=1_048_576,
                backupCount=5,
            )
            handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s %(message)s")
            )
            fan_log.addHandler(handler)
        return fan_log

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._fan_on

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def current_temp(self) -> float:
        with self._lock:
            return self._current_temp

    @property
    def temp_on(self) -> float:
        return self._temp_on

    @temp_on.setter
    def temp_on(self, value: float) -> None:
        self._temp_on = value
        self._db.set_setting("fan_temp_on", str(value))

    @property
    def temp_off(self) -> float:
        return self._temp_off

    @temp_off.setter
    def temp_off(self, value: float) -> None:
        self._temp_off = value
        self._db.set_setting("fan_temp_off", str(value))

    @property
    def auto_mode(self) -> bool:
        return self._auto_mode

    @auto_mode.setter
    def auto_mode(self, value: bool) -> None:
        self._auto_mode = value
        self._db.set_setting("fan_auto_mode", "1" if value else "0")

    # ------------------------------------------------------------------
    # Fan control
    # ------------------------------------------------------------------

    def turn_on(self) -> bool:
        if not self._enabled:
            with self._lock:
                self._requested_fan_on = True
                self._last_command_ok = False
                self._last_command_error = "fan_disabled"
            self._fan_logger.warning("Fan ON requested while fan subsystem is disabled")
            return False

        with self._lock:
            self._requested_fan_on = True
            if self._fan_on:
                self._last_command_ok = True
                self._last_command_error = None
                return True

        if self._gpio:
            try:
                self._gpio.on()
            except Exception as exc:
                with self._lock:
                    self._fan_on = False
                    self._last_command_ok = False
                    self._last_command_error = str(exc)
                self._fan_logger.error("Fan ON command failed: %s", exc)
                return False
        elif not self._simulation:
            with self._lock:
                self._fan_on = False
                self._last_command_ok = False
                self._last_command_error = "gpio_unavailable"
            self._fan_logger.error("Fan ON command failed: GPIO unavailable")
            return False

        with self._lock:
            self._fan_on = True
            self._start_time = time.monotonic()
            self._start_count += 1
            self._last_command_ok = True
            self._last_command_error = None
        self._fan_logger.info("Fan ON (temp=%.1f°C)", self._current_temp)
        self._db.log_fan_metric(self._current_temp, True)
        return True

    def turn_off(self) -> bool:
        with self._lock:
            self._requested_fan_on = False
            was_on = self._fan_on
            current_temp = self._current_temp

        if self._gpio:
            try:
                self._gpio.off()
            except Exception as exc:
                with self._lock:
                    self._last_command_ok = False
                    self._last_command_error = str(exc)
                self._fan_logger.error("Fan OFF command failed: %s", exc)
                return False
        elif not self._simulation:
            with self._lock:
                self._last_command_ok = False
                self._last_command_error = "gpio_unavailable"
            self._fan_logger.error("Fan OFF command failed: GPIO unavailable")
            return False

        with self._lock:
            self._fan_on = False
            if was_on and self._start_time:
                self._total_runtime += time.monotonic() - self._start_time
                self._start_time = None
            self._last_command_ok = True
            self._last_command_error = None

        if was_on:
            self._fan_logger.info("Fan OFF (temp=%.1f°C)", current_temp)
            self._db.log_fan_metric(current_temp, False)
        return True

    # ------------------------------------------------------------------
    # Background thread
    # ------------------------------------------------------------------

    def start(self) -> None:
        if self._running:
            return
        self._ensure_gpio_initialized()
        self._running = True
        self._thread = threading.Thread(
            target=self._loop, name="fan-service", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        self.turn_off()

    def _loop(self) -> None:
        _last_sample: float = 0.0
        while self._running:
            temp = _read_temp()
            with self._lock:
                self._current_temp = temp
            if self._enabled and self._auto_mode:
                if temp >= self._temp_on and not self._fan_on:
                    self.turn_on()
                elif temp <= self._temp_off and self._fan_on:
                    self.turn_off()
            elif not self._enabled and self._fan_on:
                self.turn_off()
            # Persist a temperature sample every 60 s regardless of state changes.
            now = time.monotonic()
            if now - _last_sample >= 60.0:
                self._db.log_temp_sample(temp, self._fan_on)
                _last_sample = now
            time.sleep(2)

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            runtime = self._total_runtime
            if self._fan_on and self._start_time:
                runtime += time.monotonic() - self._start_time
            fan_on = self._fan_on
            current_temp = self._current_temp
            auto_mode = self._auto_mode
            requested_fan_on = self._requested_fan_on
            last_command_ok = self._last_command_ok
            last_command_error = self._last_command_error

        rows = self._db.execute(
            "SELECT AVG(temperature) as avg_t, MAX(temperature) as max_t "
            "FROM fan_metrics"
        )
        avg_t = (rows[0]["avg_t"] or 0.0) if rows else 0.0
        max_t = (rows[0]["max_t"] or 0.0) if rows else 0.0

        today_rows = self._db.execute(
            "SELECT SUM(CASE WHEN fan_on=1 THEN 1 ELSE 0 END) as starts "
            "FROM fan_metrics WHERE date(timestamp)=date('now')"
        )
        today_starts = (today_rows[0]["starts"] or 0) if today_rows else 0

        return {
            "enabled": self._enabled,
            "fan_on": fan_on,
            "requested_fan_on": requested_fan_on,
            "last_command_ok": last_command_ok,
            "last_command_error": last_command_error,
            "physical_verified": False,
            "current_temp": round(current_temp, 1),
            "auto_mode": auto_mode,
            "temp_on": self._temp_on,
            "temp_off": self._temp_off,
            "total_runtime_s": round(runtime, 1),
            "start_count": self._start_count,
            "today_starts": today_starts,
            "today_runtime_s": self._db.get_today_fan_runtime(),
            "avg_temp": round(avg_t, 1),
            "peak_temp": round(max_t, 1),
            "history_size": self._db.get_temp_history_size(),
        }
