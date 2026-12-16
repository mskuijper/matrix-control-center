"""
Display engine: orchestrates widget rendering into the framebuffer,
pushes frames to WebSocket clients, and writes to the physical matrix.
"""
from __future__ import annotations

import datetime
import logging
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, Optional

from matrix.framebuffer import Framebuffer
from matrix.renderer import Renderer

if TYPE_CHECKING:
    from app.widgets.base import BaseWidget

logger = logging.getLogger(__name__)

# Try to import the hardware matrix library; fall back to simulation.
try:
    from rgbmatrix import RGBMatrix, RGBMatrixOptions  # type: ignore[import]
    import rgbmatrix as _rgbmatrix_mod
    _HW_AVAILABLE = True
    logger.info(
        "rgbmatrix loaded OK — executable: %s  module: %s",
        sys.executable,
        _rgbmatrix_mod.__file__,
    )
    del _rgbmatrix_mod
except Exception as _hw_import_exc:
    import traceback as _tb_mod
    _HW_AVAILABLE = False
    logger.warning(
        "rpi-rgb-led-matrix not available — running in simulation mode\n"
        "  Python executable : %s\n"
        "  sys.path          : %s\n"
        "  Exception         : %s\n"
        "%s",
        sys.executable,
        sys.path,
        _hw_import_exc,
        _tb_mod.format_exc(),
    )
    # Report where Python resolved (or failed to resolve) the package.
    try:
        import importlib.util as _ilu
        _spec = _ilu.find_spec("rgbmatrix")
        logger.warning(
            "  rgbmatrix package found at: %s",
            _spec.origin if _spec else "NOT FOUND — not on sys.path",
        )
    except Exception:
        pass
    del _tb_mod


class DisplayEngine:
    """
    Central display engine.

    Usage:
        engine = DisplayEngine(config, socketio)
        engine.set_widgets([ClockWidget(...), ...])
        engine.start()
    """

    def __init__(self, config: dict[str, Any], socketio: Any) -> None:
        self._config = config
        self._socketio = socketio
        self._fps: int = config.get("display", {}).get("fps", 20)
        self._simulation: bool = config.get("matrix", {}).get("simulation_mode", True)

        matrix_cfg = dict(config.get("matrix", {}))
        self.chain_length = int(matrix_cfg.get("chain_length", 1))
        self._panel_cols = self._compute_panel_cols(matrix_cfg.get("cols", 64), self.chain_length, matrix_cfg.get("panel_cols"))
        matrix_cfg.setdefault("cols", 64)
        matrix_cfg.setdefault("rows", 32)
        matrix_cfg["panel_cols"] = self._panel_cols
        matrix_cfg["chain_length"] = self.chain_length
        self._config["matrix"] = matrix_cfg
        self.fb = Framebuffer(
            cols=int(matrix_cfg.get("cols", 64)),
            rows=int(matrix_cfg.get("rows", 32)),
        )
        self.fb.brightness = matrix_cfg.get("brightness", 80) / 100.0
        self.renderer = Renderer(self.fb)

        self._widgets: list[BaseWidget] = []
        self._widgets_lock = threading.Lock()

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._hw_matrix: Any = None
        # Single reusable canvas; swapped via SwapOnVSync to avoid pool exhaustion.
        self._hw_canvas: Any = None
        self._last_flush: Optional[str] = None
        self._last_flush_pixels: int = 0

        logger.info(
            "DisplayEngine init: simulation=%s _HW_AVAILABLE=%s cols=%d rows=%d",
            self._simulation, _HW_AVAILABLE,
            matrix_cfg.get("cols", 64), matrix_cfg.get("rows", 32),
        )

        if not self._simulation and _HW_AVAILABLE:
            self._init_hardware(matrix_cfg)

    # ------------------------------------------------------------------
    # Hardware init
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_panel_cols(cols: int, chain_length: int, panel_cols: Any = None) -> int:
        if panel_cols is not None:
            return int(panel_cols)
        if chain_length > 1:
            return int(max(1, cols // max(1, chain_length)))
        return int(max(1, cols))

    def resize(self, cols: int, rows: int, chain_length: int | None = None) -> None:
        new_chain_length = chain_length if chain_length is not None else self.chain_length
        self.chain_length = int(max(1, new_chain_length))
        matrix_cfg = dict(self._config.get("matrix", {}))
        panel_cols = self._compute_panel_cols(
            cols if cols is not None else int(matrix_cfg.get("cols", 64)),
            self.chain_length,
            matrix_cfg.get("panel_cols"),
        )
        matrix_cfg.update({
            "cols": int(cols),
            "rows": int(rows),
            "panel_cols": panel_cols,
            "chain_length": self.chain_length,
        })
        self._config["matrix"] = matrix_cfg
        self._panel_cols = panel_cols

        if self._hw_matrix is not None and not self._simulation:
            self._hw_matrix = None
            self._hw_canvas = None
            self._init_hardware(matrix_cfg)

        old_fb = self.fb
        self.fb = Framebuffer(cols=int(cols), rows=int(rows))
        self.fb.brightness = old_fb.brightness
        self.renderer = Renderer(self.fb)
        self._push_to_browser()

    def _init_hardware(self, cfg: dict[str, Any]) -> None:
        rows = cfg.get("rows", 32)
        panel_cols = self._compute_panel_cols(cfg.get("cols", 64), int(cfg.get("chain_length", 1)), cfg.get("panel_cols"))
        cols = int(cfg.get("cols", panel_cols))
        hw_mapping = cfg.get("hardware_mapping", "adafruit-hat")
        brightness = cfg.get("brightness", 80)
        slowdown = cfg.get("gpio_slowdown", 4)

        logger.info(
            "Hardware init: rows=%d cols=%d panel_cols=%d chain_length=%d hardware_mapping=%s brightness=%d gpio_slowdown=%d",
            rows, cols, panel_cols, cfg.get("chain_length", 1), hw_mapping, brightness, slowdown,
        )
        try:
            options = RGBMatrixOptions()
            options.rows = rows
            options.cols = panel_cols
            options.chain_length = cfg.get("chain_length", 1)
            options.parallel = cfg.get("parallel", 1)
            options.hardware_mapping = hw_mapping
            # Keep hardware PWM at full; brightness is applied by the framebuffer in
            # software so it is not double-applied by the driver.
            options.brightness = 100
            options.gpio_slowdown = slowdown
            options.drop_privileges = False
            self._hw_matrix = RGBMatrix(options=options)
            # Allocate the offscreen canvas once; it is reused every frame via the
            # return value of SwapOnVSync() to avoid exhausting the 2-canvas pool.
            self._hw_canvas = self._hw_matrix.CreateFrameCanvas()
            logger.info(
                "Hardware matrix initialised: %dx%d (panel cols=%d, chain_length=%d) hw_mapping=%s gpio_slowdown=%d",
                cols, rows, panel_cols, cfg.get("chain_length", 1), hw_mapping, slowdown,
            )
        except Exception as exc:
            logger.warning("Hardware matrix init failed: %s — continuing in sim mode", exc)
            self._hw_matrix = None
            self._hw_canvas = None

    # ------------------------------------------------------------------
    # Widget management
    # ------------------------------------------------------------------

    def set_widgets(self, widgets: list[BaseWidget]) -> None:
        with self._widgets_lock:
            self._widgets = sorted(widgets, key=lambda w: w.z_index)

    def get_widgets(self) -> list[BaseWidget]:
        with self._widgets_lock:
            return list(self._widgets)

    # ------------------------------------------------------------------
    # Brightness
    # ------------------------------------------------------------------

    @property
    def brightness(self) -> int:
        return int(self.fb.brightness * 100)

    @brightness.setter
    def brightness(self, value: int) -> None:
        self.fb.brightness = max(0, min(100, value)) / 100.0
        # Hardware PWM brightness is fixed at 100; all dimming is done in software
        # by the framebuffer to avoid double-application.

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._loop, name="display-engine", daemon=True
        )
        self._thread.start()
        logger.info("Display engine started at %d fps", self._fps)

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._hw_matrix:
            self.fb.clear()
            self._flush_to_hardware()
        logger.info("Display engine stopped")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def _loop(self) -> None:
        interval = 1.0 / self._fps
        while self._running:
            t0 = time.monotonic()
            try:
                self._render_frame()
            except Exception as exc:
                logger.exception("Display loop error: %s", exc)
            elapsed = time.monotonic() - t0
            sleep_time = interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    def _render_frame(self) -> None:
        self.renderer.begin_frame()
        with self._widgets_lock:
            widgets = list(self._widgets)
        for widget in widgets:
            if widget.visible:
                try:
                    widget.render(self.fb, self.renderer)
                except Exception as exc:
                    logger.debug("Widget %s render error: %s", widget.widget_id, exc)
        self.renderer.end_frame()
        self._push_to_browser()
        if self._hw_matrix:
            self._flush_to_hardware()

    def _push_to_browser(self) -> None:
        try:
            flat = self.fb.get_flat_frame()
            self._socketio.emit(
                "frame_update",
                {
                    "frame": flat,
                    "matrix_width": self.fb.cols,
                    "matrix_height": self.fb.rows,
                },
                namespace="/matrix",
            )
        except Exception:
            pass

    def _flush_to_hardware(self) -> None:
        try:
            self._hw_canvas.Clear()
            frame = self.fb.get_frame()
            lit = 0
            for y, row in enumerate(frame):
                for x, (r, g, b) in enumerate(row):
                    if r or g or b:
                        lit += 1
                    self._hw_canvas.SetPixel(x, y, r, g, b)
            # SwapOnVSync returns the previously-displayed canvas for reuse next frame.
            self._hw_canvas = self._hw_matrix.SwapOnVSync(self._hw_canvas)
            self._last_flush = datetime.datetime.now(datetime.timezone.utc).isoformat()
            self._last_flush_pixels = lit
        except Exception as exc:
            logger.error("Hardware flush error: %s", exc)

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    def get_debug_info(self) -> dict[str, Any]:
        """Return diagnostic state for the /api/debug/matrix endpoint."""
        frame = self.fb.get_flat_frame()
        lit = sum(1 for px in frame if px[0] or px[1] or px[2])
        first_10_nonblack = [
            {"index": i, "x": i % self.fb.cols, "y": i // self.fb.cols, "rgb": px}
            for i, px in enumerate(frame)
            if px[0] or px[1] or px[2]
        ][:10]
        return {
            "simulation": self._simulation,
            "hardware_available": _HW_AVAILABLE,
            "matrix_initialized": self._hw_matrix is not None,
            "frame_lit_pixels": lit,
            "first_10_lit_pixels": first_10_nonblack,
            "last_flush": self._last_flush,
            "last_flush_pixels": self._last_flush_pixels,
            "matrix_width": self.fb.cols,
            "matrix_height": self.fb.rows,
            "brightness_pct": self.brightness,
            "fps": self._fps,
            "running": self._running,
        }
