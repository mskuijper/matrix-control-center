"""
Thread-safe 64×32 RGB framebuffer — the single source of truth for every pixel.
Both the browser preview and the physical HUB75 matrix read from this buffer.
"""
from __future__ import annotations

import threading
from typing import List, Tuple

Pixel = Tuple[int, int, int]


class Framebuffer:
    """64×32 RGB framebuffer with brightness support."""

    def __init__(self, cols: int = 64, rows: int = 32) -> None:
        self.cols = cols
        self.rows = rows
        self._brightness: float = 1.0
        self._lock = threading.RLock()
        self._pixels: List[List[Pixel]] = [
            [(0, 0, 0)] * cols for _ in range(rows)
        ]

    # ------------------------------------------------------------------
    # Pixel access
    # ------------------------------------------------------------------

    def set_pixel(self, x: int, y: int, r: int, g: int, b: int) -> None:
        if 0 <= x < self.cols and 0 <= y < self.rows:
            with self._lock:
                self._pixels[y][x] = (
                    max(0, min(255, r)),
                    max(0, min(255, g)),
                    max(0, min(255, b)),
                )

    def get_pixel(self, x: int, y: int) -> Pixel:
        with self._lock:
            if 0 <= x < self.cols and 0 <= y < self.rows:
                return self._pixels[y][x]
            return (0, 0, 0)

    def clear(self) -> None:
        with self._lock:
            for y in range(self.rows):
                for x in range(self.cols):
                    self._pixels[y][x] = (0, 0, 0)

    def fill(self, r: int, g: int, b: int) -> None:
        with self._lock:
            for y in range(self.rows):
                for x in range(self.cols):
                    self._pixels[y][x] = (r, g, b)

    # ------------------------------------------------------------------
    # Brightness
    # ------------------------------------------------------------------

    @property
    def brightness(self) -> float:
        return self._brightness

    @brightness.setter
    def brightness(self, value: float) -> None:
        self._brightness = max(0.0, min(1.0, value))

    # ------------------------------------------------------------------
    # Frame serialization
    # ------------------------------------------------------------------

    def get_frame(self) -> List[List[Pixel]]:
        """Return a snapshot of the current frame with brightness applied."""
        b = self._brightness
        with self._lock:
            if b >= 1.0:
                return [row[:] for row in self._pixels]
            return [
                [
                    (int(r * b), int(g * b), int(bl * b))
                    for r, g, bl in row
                ]
                for row in self._pixels
            ]

    def get_flat_frame(self) -> List[List[int]]:
        """Return [[r,g,b], ...] in row-major order for JSON serialization."""
        frame = self.get_frame()
        return [list(px) for row in frame for px in row]

    def copy_from(self, other: "Framebuffer") -> None:
        """Copy pixels from another framebuffer."""
        with self._lock, other._lock:
            for y in range(min(self.rows, other.rows)):
                for x in range(min(self.cols, other.cols)):
                    self._pixels[y][x] = other._pixels[y][x]
