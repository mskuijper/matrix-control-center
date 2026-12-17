"""
Weather widget — renders current conditions and forecasts onto the HUB75 matrix
using the existing Widget → Renderer → Framebuffer pipeline.

Pixel-art weather icons are drawn with PIL ImageDraw on a small off-screen
image that is then blitted into the renderer via draw_image_obj().  No new
renderer methods are required.

Display modes
─────────────
  current       Large icon + temperature + description
  today         "TODAY" header + today's icon + high/low
  carousel      Rotates through daily forecast every N seconds
  ticker        Scrolling ASCII ticker   "Mon 13°C Rain | Tue 16°C …"
  ticker_nl     Same ticker in Dutch     "Ma REGEN 13°C | Di ZON …"
  clock_weather Clock (top) + icon + temp (bottom)
  dashboard     5-screen rotating dashboard (clock → current → tomorrow
                → system stats → ticker)
"""
from __future__ import annotations

import datetime
import math
import time
from typing import TYPE_CHECKING, Any, Optional

from PIL import Image, ImageDraw

from app.widgets.base import BaseWidget

if TYPE_CHECKING:
    from matrix.framebuffer import Framebuffer
    from matrix.renderer import Renderer


# ── Colour palette ────────────────────────────────────────────────────────────
_YEL = (255, 220,   0)   # sun disk
_RAY = (255, 165,   0)   # sun rays / partly-cloudy accent
_WHT = (230, 230, 240)   # cloud highlight
_GRY = (165, 170, 190)   # normal cloud fill
_DRK = ( 90,  95, 115)   # dark cloud (storm / heavy rain)
_BLU = ( 80, 150, 255)   # rain drops
_CYN = (200, 240, 255)   # snow / ice
_LTN = (255, 240,  60)   # lightning bolt
_FOG = (130, 135, 155)   # fog bars


# ── Cloud primitive ───────────────────────────────────────────────────────────

def _cloud(d: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, fill: tuple) -> None:
    """
    Draw a three-bump cloud at pixel-box (x, y, x+w, y+h).
    Uses three overlapping ellipses (left, centre-tall, right) plus a base
    rectangle so the whole shape is filled solid.
    """
    r_side = max(1, h // 3)
    r_mid  = max(2, h * 5 // 12)
    cy_lr  = y + h - r_side          # vertical centre for left/right bumps
    cx_l   = x + r_side
    cx_m   = x + w // 2
    cx_r   = x + w - r_side

    # Base rectangle (bottom portion)
    d.rectangle([x, cy_lr, x + w - 1, y + h - 1], fill=fill)
    # Left bump
    d.ellipse([cx_l - r_side, cy_lr - r_side, cx_l + r_side, cy_lr + r_side], fill=fill)
    # Centre bump (taller — reaches higher up)
    d.ellipse([cx_m - r_mid, y, cx_m + r_mid, y + r_mid * 2], fill=fill)
    # Right bump
    d.ellipse([cx_r - r_side, cy_lr - r_side, cx_r + r_side, cy_lr + r_side], fill=fill)


# ── Icon factory ──────────────────────────────────────────────────────────────

def make_icon(name: str, size: int, frame: int) -> Image.Image:
    """
    Return a *size × size* RGB PIL image with the weather icon on a black
    background.  *frame* drives animations (rain, snow, sun pulse).
    """
    img = Image.new("RGB", (size, size), (0, 0, 0))
    d   = ImageDraw.Draw(img)
    c   = size // 2
    cld_h = max(4, size * 7 // 16)      # cloud height for rain/snow/storm modes

    # ── Sunny ─────────────────────────────────────────────────────────────────
    if name == "sunny":
        r = max(2, size * 3 // 10)
        # Rays pulse between full-length and 1 pixel shorter on a slow sine
        ray_ext = 2 + int(math.sin(frame * 0.12) > 0)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            x0 = round(c + (r + 1) * math.cos(rad))
            y0 = round(c + (r + 1) * math.sin(rad))
            x1 = round(c + (r + ray_ext) * math.cos(rad))
            y1 = round(c + (r + ray_ext) * math.sin(rad))
            d.line([(x0, y0), (x1, y1)], fill=_RAY)
        d.ellipse([c - r, c - r, c + r, c + r], fill=_YEL)

    # ── Partly cloudy ─────────────────────────────────────────────────────────
    elif name == "partly_cloudy":
        # Small sun shifted upper-right
        sr = max(2, size // 5)
        sx = size * 3 // 4
        sy = size // 4
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            x0 = round(sx + (sr + 1) * math.cos(rad))
            y0 = round(sy + (sr + 1) * math.sin(rad))
            x1 = round(sx + (sr + 2) * math.cos(rad))
            y1 = round(sy + (sr + 2) * math.sin(rad))
            d.line([(x0, y0), (x1, y1)], fill=_RAY)
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=_YEL)
        # Cloud lower-left, slightly covering sun
        cw = size * 3 // 4
        ch = size // 2
        _cloud(d, 0, size - ch, cw, ch, _GRY)

    # ── Cloudy ────────────────────────────────────────────────────────────────
    elif name == "cloudy":
        margin = max(1, size // 10)
        _cloud(d, margin, margin, size - margin * 2, size - margin * 2, _GRY)

    # ── Rain ─────────────────────────────────────────────────────────────────
    elif name in ("rain", "heavy_rain"):
        dark   = (name == "heavy_rain")
        cfill  = _DRK if dark else _GRY
        n_drops = 5 if dark else 3
        _cloud(d, 0, 0, size, cld_h, cfill)
        gap = size - cld_h - 1
        for i in range(n_drops):
            rx = max(1, 1 + i * max(1, (size - 2) // n_drops))
            phase = (frame * 2 + i * max(1, gap // n_drops)) % max(1, gap)
            ry = cld_h + 1 + phase
            if ry + 2 < size:
                d.line([(rx, ry), (rx, ry + 2)], fill=_BLU)

    # ── Snow ──────────────────────────────────────────────────────────────────
    elif name == "snow":
        _cloud(d, 0, 0, size, cld_h, _GRY)
        gap = max(1, size - cld_h - 2)
        for i in range(4):
            sx_i = max(1, 1 + i * max(1, (size - 2) // 4))
            phase = (frame // 4 + i * max(1, gap // 4)) % gap
            sy_i = cld_h + 1 + phase
            if sy_i < size:
                d.point([(sx_i, sy_i)], fill=_CYN)
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nx, ny = sx_i + dx, sy_i + dy
                    if 0 <= nx < size and 0 <= ny < size:
                        d.point([(nx, ny)], fill=_CYN)

    # ── Thunderstorm ──────────────────────────────────────────────────────────
    elif name == "thunderstorm":
        _cloud(d, 0, 0, size, cld_h, _DRK)
        # Lightning bolt: narrow zig-zag below cloud
        lx, ly = c, cld_h + 1
        seg = max(2, (size - cld_h) // 3)
        bolt = [
            (lx + 2, ly),
            (lx - 1, ly + seg),
            (lx + 1, ly + seg),
            (lx - 2, ly + seg * 2 + 1),
        ]
        d.line(bolt, fill=_LTN, width=max(1, size // 8))

    # ── Fog ───────────────────────────────────────────────────────────────────
    elif name == "fog":
        n_bars = 4
        gap = max(1, size // (n_bars + 1))
        for i in range(n_bars):
            gy = gap + i * gap
            # Bars are slightly shorter as they go lower (perspective effect)
            indent = i * max(1, size // 12)
            d.line(
                [(1 + indent, gy), (size - 2 - indent, gy)],
                fill=_FOG, width=1,
            )

    # ── Wind ─────────────────────────────────────────────────────────────────
    elif name == "wind":
        for i in range(3):
            gy   = size // 4 + i * (size // 4)
            shift = (frame // 3 + i * 5) % max(1, size // 4)
            lw   = max(4, size * 2 // 3)
            x0   = max(0, shift - size // 4)
            x1   = min(size - 1, x0 + lw)
            d.line([(x0, gy), (x1, gy)], fill=_FOG)
            if x1 < size - 1:
                d.line([(x1 - 2, gy - 1), (x1, gy), (x1 - 2, gy + 1)], fill=_FOG)

    # ── Fallback: generic cloud ───────────────────────────────────────────────
    else:
        m = max(1, size // 10)
        _cloud(d, m, m, size - m * 2, size - m * 2, _GRY)

    return img


# ── Helper: Dutch translations ────────────────────────────────────────────────

_NL_DESC: dict[str, str] = {
    "sunny":         "ZON",
    "partly_cloudy": "HALF BWK",
    "cloudy":        "BEWOLKT",
    "rain":          "REGEN",
    "heavy_rain":    "ZWARE REGEN",
    "snow":          "SNEEUW",
    "thunderstorm":  "ONWEER",
    "fog":           "MIST",
    "wind":          "WIND",
}
_NL_DAYS = ["MA", "DI", "WO", "DO", "VR", "ZA", "ZO"]


# ── Widget ────────────────────────────────────────────────────────────────────

class WeatherWidget(BaseWidget):
    """
    Displays weather data fetched by WeatherService onto the matrix via the
    standard Renderer/Framebuffer pipeline.
    """

    widget_type = "weather"

    # Dashboard screen rotation: (name, seconds to show)
    _DASH_SCREENS  = ("clock", "current", "tomorrow", "system", "ticker")
    _DASH_DURATIONS = (5, 5, 5, 4, 7)

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self._mode:     str   = config.get("mode", "current")
        self._lang:     str   = config.get("lang", "en")
        # Override base color with weather-specific default
        raw = config.get("color", [0, 200, 255])
        self._wx_color: tuple[int, int, int] = tuple(raw)  # type: ignore[assignment]

        self._carousel_interval: float = float(config.get("carousel_interval", 3.0))
        self._ticker_speed:      float = float(config.get("ticker_speed", 1.5))

        # Animation / state
        self._frame:          int   = 0
        self._carousel_idx:   int   = 0
        self._carousel_last:  float = 0.0
        self._ticker_offset:  float = float(self.width)
        self._ticker_text:    str   = ""
        self._ticker_text_w:  int   = 0
        self._ticker_key:     str   = ""   # cache-bust key

        self._dash_idx:   int   = 0
        self._dash_last:  float = 0.0

        self.refresh_interval = 0.0   # render every frame (animation)

    # ── Serialisation ─────────────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        d = super().to_dict()
        d.update({
            "mode":               self._mode,
            "lang":               self._lang,
            "carousel_interval":  self._carousel_interval,
            "ticker_speed":       self._ticker_speed,
            "color":              list(self._wx_color),
        })
        return d

    # ── Entry point ───────────────────────────────────────────────────────────

    def render(self, fb: "Framebuffer", renderer: "Renderer") -> None:
        self._frame += 1

        try:
            from app.services.weather_service import get_weather_service
            svc = get_weather_service()
        except Exception:
            svc = None

        if svc is None or not svc.has_data:
            renderer.draw_text(self.x + 1, self.y + 1, "No weather", (80, 80, 80), "5x8")
            return

        mode = self._mode
        if   mode == "current":       self._draw_current(renderer, svc)
        elif mode == "today":         self._draw_today(renderer, svc)
        elif mode == "carousel":      self._draw_carousel(renderer, svc)
        elif mode in ("ticker", "ticker_nl"):
            self._draw_ticker(renderer, svc, dutch=(mode == "ticker_nl"))
        elif mode == "clock_weather": self._draw_clock_weather(renderer, svc)
        elif mode == "dashboard":     self._draw_dashboard(renderer, svc)
        else:                         self._draw_current(renderer, svc)

    # ── Icon helper ───────────────────────────────────────────────────────────

    def _blit(self, renderer: "Renderer", icon: str, x: int, y: int, size: int) -> None:
        renderer.draw_image_obj(x, y, make_icon(icon, size, self._frame))

    # ── Mode: current weather ─────────────────────────────────────────────────

    def _draw_current(self, renderer: "Renderer", svc: Any) -> None:
        cur = svc.get_current()
        if not cur:
            return

        icon_sz = min(self.height - 2, self.width // 3, 20)
        ix = self.x + 1
        iy = self.y + (self.height - icon_sz) // 2
        self._blit(renderer, cur["icon"], ix, iy, icon_sz)

        tx = self.x + icon_sz + 3
        # Temperature in large font
        renderer.draw_text(tx, self.y + 1,
                           f"{cur['temp']:.0f}\u00b0C", self._wx_color, "9x18")
        # Description (clipped to avoid overflow)
        renderer.draw_text(tx, self.y + 20,
                           cur["description"][:10], (140, 140, 140), "5x8")
        # Wind
        if cur.get("wind_speed"):
            renderer.draw_text(tx, self.y + self.height - 9,
                               f"W:{cur['wind_compass']} {cur['wind_speed']:.0f}", (100, 100, 100), "5x8")

    # ── Mode: today's forecast ────────────────────────────────────────────────

    def _draw_today(self, renderer: "Renderer", svc: Any) -> None:
        fc = svc.get_daily_forecast()
        cur = svc.get_current()
        if not fc:
            self._draw_current(renderer, svc)
            return

        today = fc[0]
        label = "NOW"
        renderer.draw_text(self.x + 1, self.y, label, (200, 200, 200), "5x8")

        icon_sz = 12
        self._blit(renderer, today["icon"], self.x + 1, self.y + 9, icon_sz)

        temp_x = self.x + 18
        renderer.draw_text(temp_x, self.y + 2,
                           f"{today['temp_max']:.0f}\u00b0C", self._wx_color, "9x18")
        renderer.draw_text(temp_x, self.y + 23,
                           f"Low {today['temp_min']:.0f}\u00b0C", (160, 170, 205), "5x8")

        if cur:
            renderer.draw_text(self.x + 62, self.y,
                               f"Feels {cur['feels_like']:.1f}\u00b0C",
                               (160, 200, 255), "5x8")
            renderer.draw_text(self.x + 62, self.y + 9,
                               f"Wind {cur['wind_compass']} {cur['wind_speed']:.1f}",
                               (120, 220, 150), "5x8")
            renderer.draw_text(self.x + 62, self.y + 18,
                               f"Hum {cur['humidity']}%",
                               (180, 180, 200), "5x8")

    # ── Mode: carousel ────────────────────────────────────────────────────────

    def _draw_carousel(self, renderer: "Renderer", svc: Any) -> None:
        fc = svc.get_daily_forecast()
        cur = svc.get_current()
        if not fc:
            self._draw_current(renderer, svc)
            return

        now = time.monotonic()
        if now - self._carousel_last >= self._carousel_interval * 1.3:
            self._carousel_idx = (self._carousel_idx + 1) % len(fc)
            self._carousel_last = now
        day = fc[self._carousel_idx]
        label = "NOW" if self._carousel_idx == 0 else day["day"].upper()
        renderer.draw_text(self.x + 1, self.y, label, (200, 200, 200), "5x8")

        icon_sz = 12
        self._blit(renderer, day["icon"], self.x + 1, self.y + 9, icon_sz)

        temp_x = self.x + 18
        renderer.draw_text(temp_x, self.y + 2,
                           f"{day['temp_max']:.0f}\u00b0C", self._wx_color, "9x18")
        renderer.draw_text(temp_x, self.y + 23,
                           f"Low {day['temp_min']:.0f}\u00b0C", (160, 170, 205), "5x8")

        if self._carousel_idx == 0 and cur:
            renderer.draw_text(self.x + 62, self.y,
                               f"Feels {cur['feels_like']:.1f}\u00b0C",
                               (160, 200, 255), "5x8")
            renderer.draw_text(self.x + 62, self.y + 9,
                               f"Wind {cur['wind_compass']} {cur['wind_speed']:.1f}",
                               (120, 220, 150), "5x8")
            renderer.draw_text(self.x + 62, self.y + 18,
                               f"Hum {cur['humidity']}%",
                               (180, 180, 200), "5x8")

    # ── Mode: ticker (en / nl) ────────────────────────────────────────────────

    def _draw_ticker(self, renderer: "Renderer", svc: Any, dutch: bool = False) -> None:
        cur = svc.get_current()
        fc  = svc.get_daily_forecast()
        key = f"{cur.get('temp', 0)},{cur.get('code', 0)},{dutch}"
        if key != self._ticker_key or not self._ticker_text:
            self._ticker_text = (
                self._build_ticker_nl(cur, fc) if dutch
                else self._build_ticker_en(cur, fc)
            )
            self._ticker_key    = key
            w, _                = renderer.measure_text(self._ticker_text, "5x8", 10)
            self._ticker_text_w = w

        ty = self.y + (self.height - 8) // 2
        renderer.draw_text(
            self.x + int(self._ticker_offset), ty,
            self._ticker_text, self._wx_color, "5x8",
        )
        self._ticker_offset -= self._ticker_speed
        if self._ticker_offset < -self._ticker_text_w:
            self._ticker_offset = float(self.width)

    def _build_ticker_en(self, cur: dict, fc: list) -> str:
        parts = []
        if cur:
            parts.append(
                f"{cur.get('city', '')} {cur.get('temp', 0):.0f}\u00b0C"
                f" {cur.get('description', '')}"
            )
        for day in fc[1:6]:
            parts.append(
                f"{day['day']} {day['temp_max']:.0f}\u00b0C {day['description']}"
            )
        return "   |   ".join(parts) + "      "

    def _build_ticker_nl(self, cur: dict, fc: list) -> str:
        parts = []
        if cur:
            desc_nl = _NL_DESC.get(cur.get("icon", ""), cur.get("description", ""))
            parts.append(
                f"\u2600 {cur.get('city', '')} {cur.get('temp', 0):.0f}\u00b0C {desc_nl}"
            )
            if cur.get("wind_speed", 0) > 5:
                parts.append(
                    f"Wind {cur.get('wind_compass_nl', '')} {cur.get('wind_speed', 0):.0f}km/u"
                )
        try:
            today_dow = datetime.date.today().weekday()
        except Exception:
            today_dow = 0
        for i, day in enumerate(fc[1:6], 1):
            dow_nl = _NL_DAYS[(today_dow + i) % 7]
            d_nl   = _NL_DESC.get(day.get("icon", ""), day.get("description", ""))
            label  = "Morgen" if i == 1 else dow_nl
            parts.append(f"{label} {d_nl} {day['temp_max']:.0f}\u00b0C")
        return "   |   ".join(parts) + "      "

    # ── Mode: clock + weather ─────────────────────────────────────────────────

    def _draw_clock_weather(self, renderer: "Renderer", svc: Any) -> None:
        now = datetime.datetime.now()
        time_str = now.strftime("%H:%M")
        # Clock in top half
        tw, _ = renderer.measure_text(time_str, "9x18", 10)
        cx = self.x + max(0, (self.width - tw) // 2)
        renderer.draw_text(cx, self.y, time_str, self._wx_color, "9x18")
        # Weather in bottom half
        cur = svc.get_current()
        if not cur:
            return
        bottom_y = self.y + self.height // 2
        icon_sz  = min(10, self.height // 2 - 2)
        self._blit(renderer, cur["icon"], self.x + 1, bottom_y, icon_sz)
        renderer.draw_text(
            self.x + icon_sz + 3, bottom_y + 1,
            f"{cur['temp']:.0f}\u00b0C", self._wx_color, "5x8",
        )

    # ── Mode: dashboard ───────────────────────────────────────────────────────

    def _draw_dashboard(self, renderer: "Renderer", svc: Any) -> None:
        now = time.monotonic()
        dur = self._DASH_DURATIONS[self._dash_idx % len(self._DASH_DURATIONS)]
        if now - self._dash_last >= dur:
            self._dash_idx  = (self._dash_idx + 1) % len(self._DASH_SCREENS)
            self._dash_last = now

        screen = self._DASH_SCREENS[self._dash_idx % len(self._DASH_SCREENS)]

        if screen == "clock":
            ts = datetime.datetime.now().strftime("%H:%M")
            tw, _ = renderer.measure_text(ts, "9x18", 10)
            renderer.draw_text(
                self.x + max(0, (self.width - tw) // 2), self.y + 7,
                ts, self._wx_color, "9x18",
            )

        elif screen == "current":
            self._draw_current(renderer, svc)

        elif screen == "tomorrow":
            fc = svc.get_daily_forecast()
            if fc and len(fc) > 1:
                tm = fc[1]
                renderer.draw_text(self.x + 1, self.y, "MORGEN", (200, 200, 200), "5x8")
                icon_sz = min(14, self.height - 12)
                self._blit(renderer, tm["icon"], self.x + 1, self.y + 10, icon_sz)
                tx = self.x + icon_sz + 3
                renderer.draw_text(tx, self.y + 10,
                                   f"{tm['temp_max']:.0f}\u00b0", self._wx_color, "5x8")
                renderer.draw_text(tx, self.y + 20,
                                   tm["description"][:8], (140, 140, 140), "5x8")

        elif screen == "system":
            try:
                from app.services.fan_service import fan_service as _fs
                temp   = round(_fs.current_temp, 1) if _fs else 0.0
                fan_on = _fs.is_running          if _fs else False
            except Exception:
                temp, fan_on = 0.0, False
            renderer.draw_text(self.x + 2, self.y + 2,  "CPU",  (200, 200, 200), "5x8")
            renderer.draw_text(self.x + 2, self.y + 12,
                               f"{temp:.0f}\u00b0C", (255, 100, 50), "5x8")
            renderer.draw_text(
                self.x + 2, self.y + 22,
                "FAN " + ("ON" if fan_on else "OFF"),
                (0, 220, 100) if fan_on else (120, 120, 120), "5x8",
            )

        elif screen == "ticker":
            self._draw_ticker(renderer, svc)
