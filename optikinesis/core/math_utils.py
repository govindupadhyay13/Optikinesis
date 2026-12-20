from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class Vec2:
    """Minimal 2D vector used by the pointer pipeline."""

    x: float = 0.0
    y: float = 0.0

    @property
    def length(self) -> float:
        return math.hypot(self.x, self.y)

    def distance(self, other: Vec2) -> float:
        return (self - other).length

    def __add__(self, other: Vec2) -> Vec2:
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: Vec2) -> Vec2:
        return Vec2(self.x - other.x, self.y - other.y)

    def __mul__(self, scalar: float) -> Vec2:
        return Vec2(self.x * scalar, self.y * scalar)

    def __rmul__(self, scalar: float) -> Vec2:
        return Vec2(self.x * scalar, self.y * scalar)


Vec2.ZERO = Vec2(0.0, 0.0)


class AngleMath:
    """Angle wrapping and conversion helpers."""

    @staticmethod
    def wrapped_delta(a: float, b: float) -> float:
        """Shortest signed difference `a - b` in radians, wrapped into (-pi, pi]."""
        return math.atan2(math.sin(a - b), math.cos(a - b))

    @staticmethod
    def wrapped_delta_degrees(a: float, b: float) -> float:
        """Shortest signed difference `a - b` in degrees, wrapped into (-180, 180]."""
        return AngleMath.degrees(
            AngleMath.wrapped_delta(AngleMath.radians(a), AngleMath.radians(b))
        )

    @staticmethod
    def degrees(radians: float) -> float:
        return radians * 180.0 / math.pi

    @staticmethod
    def radians(degrees: float) -> float:
        return degrees * math.pi / 180.0
