from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .math_utils import AngleMath


@dataclass(frozen=True)
class MotionSample:
    """One attitude reading from head tracking. Angles are in radians, timestamp in seconds."""

    timestamp: float
    yaw: float
    pitch: float
    roll: float


@dataclass(frozen=True)
class AngularRates:
    """Angular velocities in degrees per second, derived from consecutive attitude samples."""

    timestamp: float
    yaw: float
    pitch: float
    roll: float


class MotionDifferentiator:
    """Turns attitude samples into angular rates, handling wrap-around and rejecting gaps."""

    MIN_INTERVAL: float = 0.002
    MAX_INTERVAL: float = 0.25

    def __init__(self) -> None:
        self._last: Optional[MotionSample] = None

    def reset(self) -> None:
        self._last = None

    def push(self, sample: MotionSample) -> Optional[AngularRates]:
        previous = self._last
        self._last = sample
        if previous is None:
            return None
        dt = sample.timestamp - previous.timestamp
        if dt < self.MIN_INTERVAL or dt > self.MAX_INTERVAL:
            return None
        return AngularRates(
            timestamp=sample.timestamp,
            yaw=AngleMath.degrees(AngleMath.wrapped_delta(sample.yaw, previous.yaw)) / dt,
            pitch=AngleMath.degrees(AngleMath.wrapped_delta(sample.pitch, previous.pitch)) / dt,
            roll=AngleMath.degrees(AngleMath.wrapped_delta(sample.roll, previous.roll)) / dt,
        )
