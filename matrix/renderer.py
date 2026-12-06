"""
PIL-based renderer — draws text, rectangles, images onto a Framebuffer.
Supports BDF fonts from rpi-rgb-led-matrix and PIL truetype/bitmap fonts.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from matrix.framebuffer import Framebuffer

Color = Tuple[int, int, int]

FONTS_DIR = Path("/home/mkuijper/rpi-rgb-led-matrix/fonts")
PIL_FONTS: dict[str, ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _load_font(name: str, size: int = 10) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cache_key = f"{name}:{size}"
    if cache_key in PIL_FONTS:
        return PIL_FONTS[cache_key]

    # Try BDF font from rpi-rgb-led-matrix
    bdf_path = FONTS_DIR / f"{name}.bdf"
    if bdf_path.exists():
        try:
            font = ImageFont.load(str(bdf_path))
            PIL_FONTS[cache_key] = font
            return font
        except Exception:
            pass

    # Try truetype
    for ext in (".ttf", ".otf"):
        ttf = FONTS_DIR / f"{name}{ext}"
        if ttf.exists():
            try:
                font = ImageFont.truetype(str(ttf), size)
                PIL_FONTS[cache_key] = font
                return font
            except Exception:
                pass

    # Fallback to PIL default
    font = ImageFont.load_default()
    PIL_FONTS[cache_key] = font
    return font


class Renderer:
    """Renders primitives and text onto a Framebuffer via PIL."""

    def __init__(self, fb: Framebuffer) -> None:
        self.fb = fb
        self._img = Image.new("RGB", (fb.cols, fb.rows), (0, 0, 0))
        self._draw = ImageDraw.Draw(self._img)

    # ------------------------------------------------------------------
    # Buffer management
    # ------------------------------------------------------------------

    def begin_frame(self) -> None:
        """Clear the PIL image to black before composing a new frame."""
        self._img.paste((0, 0, 0), [0, 0, self.fb.cols, self.fb.rows])

    def end_frame(self) -> None:
        """Flush the PIL image into the framebuffer."""
        pixels = self._img.load()
        for y in range(self.fb.rows):
            for x in range(self.fb.cols):
                r, g, b = pixels[x, y]  # type: ignore[index]
                self.fb.set_pixel(x, y, r, g, b)

    # ------------------------------------------------------------------
    # Drawing primitives
    # ------------------------------------------------------------------

    def clear(self) -> None:
        self._img.paste((0, 0, 0), [0, 0, self.fb.cols, self.fb.rows])

    def draw_pixel(self, x: int, y: int, color: Color) -> None:
        self._draw.point((x, y), fill=color)

    def draw_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        color: Color,
        fill: Optional[Color] = None,
    ) -> None:
        self._draw.rectangle([x, y, x + w - 1, y + h - 1], outline=color, fill=fill)

    def draw_line(
        self, x0: int, y0: int, x1: int, y1: int, color: Color
    ) -> None:
        self._draw.line([(x0, y0), (x1, y1)], fill=color)

    # ------------------------------------------------------------------
    # Text
    # ------------------------------------------------------------------

    def draw_text(
        self,
        x: int,
        y: int,
        text: str,
        color: Color,
        font_name: str = "5x8",
        font_size: int = 10,
    ) -> int:
        """Draw text and return the pixel width used."""
        font = _load_font(font_name, font_size)
        self._draw.text((x, y), text, fill=color, font=font)
        try:
            bbox = font.getbbox(text)
            return bbox[2] - bbox[0]
        except AttributeError:
            return len(text) * 6

    def measure_text(
        self, text: str, font_name: str = "5x8", font_size: int = 10
    ) -> Tuple[int, int]:
        """Return (width, height) of text in pixels."""
        font = _load_font(font_name, font_size)
        try:
            bbox = font.getbbox(text)
            return bbox[2] - bbox[0], bbox[3] - bbox[1]
        except AttributeError:
            return len(text) * 6, 8

    # ------------------------------------------------------------------
    # Image
    # ------------------------------------------------------------------

    def draw_image(self, x: int, y: int, path: str) -> None:
        try:
            img = Image.open(path).convert("RGB")
            w = min(img.width, self.fb.cols - x)
            h = min(img.height, self.fb.rows - y)
            self._img.paste(img.crop((0, 0, w, h)), (x, y))
        except Exception:
            pass

    def draw_image_obj(self, x: int, y: int, img: Image.Image) -> None:
        w = min(img.width, self.fb.cols - x)
        h = min(img.height, self.fb.rows - y)
        self._img.paste(img.convert("RGB").crop((0, 0, w, h)), (x, y))
