from __future__ import annotations

import ctypes
import math
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.windll.user32


@dataclass(frozen=True)
class Rect:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def mid_x(self) -> float:
        return (self.left + self.right) * 0.5

    @property
    def mid_y(self) -> float:
        return (self.top + self.bottom) * 0.5

    def contains(self, x: float, y: float) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


_MONITORENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(_RECT), wintypes.LPARAM
)


class ScreenGeometry:
    """Display layout in global Windows virtual-screen coordinates."""

    def __init__(self) -> None:
        self.displays: list[Rect] = []
        self.refresh()

    def refresh(self) -> None:
        rects: list[Rect] = []

        @_MONITORENUMPROC
        def _cb(hmon, hdc, lprc, lparam):
            r = lprc.contents
            rects.append(Rect(float(r.left), float(r.top), float(r.right), float(r.bottom)))
            return True

        try:
            user32.EnumDisplayMonitors(0, 0, _cb, 0)
        except Exception:
            pass

        if not rects:
            w = float(user32.GetSystemMetrics(0) or 1920)
            h = float(user32.GetSystemMetrics(1) or 1080)
            rects = [Rect(0.0, 0.0, w, h)]
        self.displays = rects

    def display_containing(self, x: float, y: float) -> Rect:
        for d in self.displays:
            if d.contains(x, y):
                return d
        return min(
            self.displays,
            key=lambda d: math.hypot(d.mid_x - x, d.mid_y - y),
        )

    def clamp(self, x: float, y: float, prev_x: float, prev_y: float) -> tuple[float, float]:
        """Keeps the cursor on a real display; clamps to previous display if entering a gap."""
        for d in self.displays:
            if d.contains(x, y):
                return (x, y)
        r = self.display_containing(prev_x, prev_y)
        cx = min(max(x, r.left), r.right - 1.0)
        cy = min(max(y, r.top), r.bottom - 1.0)
        return (cx, cy)
