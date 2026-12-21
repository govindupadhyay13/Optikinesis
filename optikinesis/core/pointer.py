from __future__ import annotations

from collections import deque
from typing import Optional

from .math_utils import AngleMath, Vec2
from .motion import AngularRates
from .settings import PointerSettings


class ScrollMapper:
    """Reference-point (joystick) vertical scroll relative to the neutral anchor pitch."""

    DEADZONE_DEGREES: float = 3.0
    UNITS_PER_DEGREE_SEC: float = 24.0

    @staticmethod
    def vertical_speed(pitch_deg: float, anchor_pitch_deg: float, settings: PointerSettings) -> float:
        offset = AngleMath.wrapped_delta_degrees(pitch_deg, anchor_pitch_deg)
        magnitude = abs(offset)
        if magnitude <= ScrollMapper.DEADZONE_DEGREES:
            return 0.0
        effective = magnitude - ScrollMapper.DEADZONE_DEGREES
        speed = effective * ScrollMapper.UNITS_PER_DEGREE_SEC * settings.scroll_speed
        # Looking up (+offset) -> scroll up (+); looking down (-offset) -> scroll down (-).
        direction = 1.0 if offset > 0 else -1.0
        if settings.invert_scroll:
            direction = -direction
        return direction * speed


class PointerMapper:
    """Maps head angular velocity (deg/s) to cursor velocity (px/s)."""

    PIXELS_PER_DEGREE: float = 28.0

    @staticmethod
    def axis_speed(rate: float, settings: PointerSettings) -> float:
        magnitude = abs(rate)
        if magnitude <= settings.deadzone:
            return 0.0
        effective = magnitude - settings.deadzone
        boost = 1.0 + settings.acceleration * min(effective / 60.0, 3.0)
        speed = effective * PointerMapper.PIXELS_PER_DEGREE * settings.sensitivity * boost
        return -speed if rate < 0 else speed

    @staticmethod
    def cursor_velocity(rates: AngularRates, settings: PointerSettings) -> Vec2:
        """Turning head left (+yaw) moves cursor left (-x); looking up (+pitch) moves up (-y)."""
        dx = -PointerMapper.axis_speed(rates.yaw, settings)
        dy = -PointerMapper.axis_speed(rates.pitch, settings) * settings.vertical_sensitivity
        if settings.invert_horizontal:
            dx = -dx
        if settings.invert_vertical:
            dy = -dy
        return Vec2(dx, dy)


class PointerSmoother:
    """Eases cursor velocity at 120 Hz and stops promptly when samples go stale."""

    STALE_AFTER: float = 0.12

    def __init__(self) -> None:
        self.velocity: Vec2 = Vec2(0.0, 0.0)
        self._target: Vec2 = Vec2(0.0, 0.0)
        self._target_time: float = float("-inf")

    def set_target(self, v: Vec2, at: float) -> None:
        self._target = v
        self._target_time = at

    def reset(self) -> None:
        self.velocity = Vec2(0.0, 0.0)
        self._target = Vec2(0.0, 0.0)
        self._target_time = float("-inf")

    def step(self, now: float, dt: float, smoothing: float) -> Vec2:
        if dt <= 0:
            return Vec2(0.0, 0.0)
        goal = Vec2(0.0, 0.0) if (now - self._target_time) > self.STALE_AFTER else self._target
        s = min(max(smoothing, 0.0), 0.97)
        alpha = 1.0 - (s ** (dt * 60.0))
        self.velocity = self.velocity + (goal - self.velocity) * alpha
        if goal == Vec2(0.0, 0.0) and self.velocity.length < 2.0:
            self.velocity = Vec2(0.0, 0.0)
        return self.velocity * dt


class CursorHistory:
    """Ring buffer of recent cursor positions for pre-gesture target restore."""

    def __init__(self, capacity: int = 360) -> None:
        self.capacity = max(1, capacity)
        self._buffer: deque[tuple[float, Vec2]] = deque(maxlen=self.capacity)

    def append(self, position: Vec2, at: float) -> None:
        self._buffer.append((at, position))

    def remove_all(self) -> None:
        self._buffer.clear()

    def position(self, at: float) -> Optional[Vec2]:
        if not self._buffer:
            return None
        best = self._buffer[0][1]
        for entry_time, pos in self._buffer:
            if entry_time <= at:
                best = pos
            else:
                break
        return best
