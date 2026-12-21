from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .actions import HeadGesture
from .math_utils import AngleMath, Vec2
from .motion import MotionDifferentiator, MotionSample
from .settings import DwellSettings, GestureSettings


@dataclass(frozen=True)
class GestureEvent:
    gesture: HeadGesture
    start_time: float
    time: float
    magnitude: float


@dataclass
class _Pose:
    t: float
    yaw: float
    pitch: float


class GestureDetector:
    """Detects deliberate head gestures (nod, shake, tilt) from head angle over time."""

    RE_NEUTRAL_AFTER: float = 4.0
    NOD_RETURN_FRACTION: float = 0.65
    CROSS_AXIS_ALLOWANCE: float = 0.6
    MIN_NOD_SPEED: float = 20.0
    MIN_SHAKE_SPEED: float = 25.0
    SHAKE_SWINGS: int = 4
    HISTORY_SPAN: float = 5.5
    SETTLED_SPEED: float = 25.0
    SETTLED_FOR: float = 0.15

    def __init__(self, settings: Optional[GestureSettings] = None) -> None:
        self.settings = settings or GestureSettings()
        self._history: list[_Pose] = []
        self._vshake_history: list[_Pose] = []
        self._last_raw_yaw: Optional[float] = None
        self._cooldown_until: float = float("-inf")
        self._vshake_cooldown_until: float = float("-inf")
        self._awaiting_still: bool = False
        self._still_since: Optional[float] = None
        self._roll_baseline: Optional[float] = None
        self._tilt_candidate: Optional[tuple[HeadGesture, float]] = None
        self._tilt_latched: bool = False
        self._off_neutral_since: Optional[float] = None

    def relative_roll(self, roll_degrees: float) -> float:
        if self._roll_baseline is None:
            return 0.0
        return AngleMath.wrapped_delta_degrees(roll_degrees, self._roll_baseline)

    def reset_tilt_baseline(self, to_roll_degrees: Optional[float] = None) -> None:
        self._roll_baseline = to_roll_degrees
        self._off_neutral_since = None
        self._tilt_candidate = None
        self._tilt_latched = False

    def reset(self) -> None:
        self._history.clear()
        self._vshake_history.clear()
        self._last_raw_yaw = None
        self._cooldown_until = float("-inf")
        self._vshake_cooldown_until = float("-inf")
        self._awaiting_still = False
        self._still_since = None
        self.reset_tilt_baseline()

    def process(self, sample: MotionSample, enabled: set[HeadGesture]) -> Optional[GestureEvent]:
        t = sample.timestamp
        raw_yaw = AngleMath.degrees(sample.yaw)
        pitch = AngleMath.degrees(sample.pitch)
        roll = AngleMath.degrees(sample.roll)

        if self._history and (t - self._history[-1].t > MotionDifferentiator.MAX_INTERVAL or t <= self._history[-1].t):
            self._history.clear()
            self._vshake_history.clear()
            self._last_raw_yaw = None

        if self._last_raw_yaw is not None and self._history:
            yaw = self._history[-1].yaw + AngleMath.wrapped_delta_degrees(raw_yaw, self._last_raw_yaw)
        else:
            yaw = raw_yaw
        self._last_raw_yaw = raw_yaw
        pose = _Pose(t=t, yaw=yaw, pitch=pitch)
        self._history.append(pose)
        self._vshake_history.append(pose)

        if self._history and (t - self._history[0].t > self.HISTORY_SPAN):
            self._history = [p for p in self._history if t - p.t <= self.HISTORY_SPAN]
        if self._vshake_history and (t - self._vshake_history[0].t > 2.5):
            self._vshake_history = [p for p in self._vshake_history if t - p.t <= 2.5]

        tilt = self._update_tilt(roll, t, enabled)

        # Allow 4x up-down keyboard gesture to detect even if swing 1-2 triggered a single nod.
        if HeadGesture.VERTICAL_SHAKE in enabled and t >= self._vshake_cooldown_until:
            ve = self._detect_vertical_shake(t)
            if ve is not None:
                self._vshake_cooldown_until = t + max(self.settings.cooldown, 0.8)
                self._vshake_history = self._vshake_history[-1:]
                return self._fire(ve)

        if self._awaiting_still:
            speed = (
                self._peak_speed_between(self._history[-2], self._history[-1])
                if len(self._history) >= 2
                else 0.0
            )
            if speed < self.SETTLED_SPEED:
                if self._still_since is None:
                    self._still_since = t
                if t - self._still_since >= self.SETTLED_FOR:
                    self._awaiting_still = False
                    self._still_since = None
                    self._history = self._history[-1:]
            else:
                self._still_since = None
            return None

        if t < self._cooldown_until:
            return None

        if HeadGesture.SHAKE in enabled:
            e = self._detect_shake(t)
            if e is not None:
                return self._fire(e)
        if HeadGesture.NOD in enabled:
            e = self._detect_nod(t)
            if e is not None:
                return self._fire(e)
        if tilt is not None:
            return self._fire(tilt)
        return None

    def _fire(self, event: GestureEvent) -> GestureEvent:
        self._cooldown_until = event.time + self.settings.cooldown
        self._awaiting_still = True
        self._still_since = None
        self._tilt_candidate = None
        if event.gesture == HeadGesture.SHAKE:
            self._history = self._history[-1:]
        return event

    @staticmethod
    def _peak_speed_between(a: _Pose, b: _Pose) -> float:
        if b.t <= a.t:
            return 0.0
        return max(abs(b.pitch - a.pitch), abs(b.yaw - a.yaw)) / (b.t - a.t)

    def _detect_nod(self, now: float) -> Optional[GestureEvent]:
        if len(self._history) < 3:
            return None
        current = self._history[-1]
        last_index = len(self._history) - 1

        for j in range(last_index - 1):
            if now - self._history[j].t > self.settings.nod_window:
                continue
            start = self._history[j]
            extreme = 0.0
            extreme_index = j
            for k in range(j + 1, last_index):
                d = self._history[k].pitch - start.pitch
                if abs(d) > abs(extreme):
                    extreme = d
                    extreme_index = k
            depth = abs(extreme)
            if depth < self.settings.nod_amplitude or extreme_index <= j:
                continue

            remaining = abs(current.pitch - start.pitch)
            if remaining > depth * (1.0 - self.NOD_RETURN_FRACTION):
                continue

            segment = self._history[j : last_index + 1]
            yaws = [p.yaw for p in segment]
            yaw_range = max(yaws) - min(yaws)
            if yaw_range > max(depth * self.CROSS_AXIS_ALLOWANCE, 3.0):
                continue
            if self._peak_speed(segment, "pitch") < self.MIN_NOD_SPEED:
                continue

            return GestureEvent(gesture=HeadGesture.NOD, start_time=start.t, time=now, magnitude=depth)
        return None

    def _detect_shake(self, now: float) -> Optional[GestureEvent]:
        window = [p for p in self._history if now - p.t <= max(self.settings.shake_window, 5.0)]
        if len(window) < 4:
            return None
        first = window[0]
        anchor = first.yaw
        direction = 0
        swings = 0
        largest = 0.0
        amp = max(self.settings.shake_amplitude, 12.0)

        for pose in window[1:]:
            d = pose.yaw - anchor
            if direction == 0:
                if abs(d) >= amp:
                    direction = 1 if d > 0 else -1
                    swings = 1
                    largest = abs(d)
                    anchor = pose.yaw
            elif direction == 1:
                if pose.yaw > anchor:
                    anchor = pose.yaw
                elif anchor - pose.yaw >= amp:
                    swings += 1
                    largest = max(largest, anchor - pose.yaw)
                    direction = -1
                    anchor = pose.yaw
            else:
                if pose.yaw < anchor:
                    anchor = pose.yaw
                elif pose.yaw - anchor >= amp:
                    swings += 1
                    largest = max(largest, pose.yaw - anchor)
                    direction = 1
                    anchor = pose.yaw

        if swings < self.SHAKE_SWINGS:
            return None

        pitches = [p.pitch for p in window]
        pitch_range = max(pitches) - min(pitches)
        if pitch_range > largest * 0.8:
            return None
        if self._peak_speed(window, "yaw") < self.MIN_SHAKE_SPEED:
            return None

        # Clear history so the next pause/resume starts fresh
        return GestureEvent(gesture=HeadGesture.SHAKE, start_time=first.t, time=now, magnitude=largest)

    def _detect_vertical_shake(self, now: float) -> Optional[GestureEvent]:
        window = [p for p in self._vshake_history if now - p.t <= 2.2]
        if len(window) < 4:
            return None
        first = window[0]
        anchor = first.pitch
        direction = 0
        swings = 0
        largest = 0.0
        amp = 4.0

        for pose in window[1:]:
            d = pose.pitch - anchor
            if direction == 0:
                if abs(d) >= amp:
                    direction = 1 if d > 0 else -1
                    swings = 1
                    largest = abs(d)
                    anchor = pose.pitch
            elif direction == 1:
                if pose.pitch > anchor:
                    anchor = pose.pitch
                elif anchor - pose.pitch >= amp:
                    swings += 1
                    largest = max(largest, anchor - pose.pitch)
                    direction = -1
                    anchor = pose.pitch
            else:
                if pose.pitch < anchor:
                    anchor = pose.pitch
                elif pose.pitch - anchor >= amp:
                    swings += 1
                    largest = max(largest, pose.pitch - anchor)
                    direction = 1
                    anchor = pose.pitch

        if swings < self.SHAKE_SWINGS:
            return None

        yaws = [p.yaw for p in window]
        yaw_range = max(yaws) - min(yaws)
        if yaw_range > max(largest * 0.9, 6.0):
            return None
        if self._peak_speed(window, "pitch") < 20.0:
            return None

        return GestureEvent(gesture=HeadGesture.VERTICAL_SHAKE, start_time=first.t, time=now, magnitude=largest)

    @staticmethod
    def _peak_speed(poses: list[_Pose], axis: str) -> float:
        best = 0.0
        prev: Optional[_Pose] = None
        for p in poses:
            if prev is not None and p.t > prev.t:
                best = max(best, abs(getattr(p, axis) - getattr(prev, axis)) / (p.t - prev.t))
            prev = p
        return best

    def _update_tilt(self, roll_degrees: float, t: float, enabled: set[HeadGesture]) -> Optional[GestureEvent]:
        if self._roll_baseline is None:
            self._roll_baseline = roll_degrees
            return None

        base = self._roll_baseline
        rel = AngleMath.wrapped_delta_degrees(roll_degrees, base)

        if abs(rel) < self.settings.tilt_angle * 0.5:
            self._roll_baseline = base + rel * 0.02
            self._tilt_latched = False
            self._tilt_candidate = None
            self._off_neutral_since = None
            return None

        if self._off_neutral_since is not None:
            if t - self._off_neutral_since > self.RE_NEUTRAL_AFTER:
                self._roll_baseline = roll_degrees
                self._off_neutral_since = None
                self._tilt_candidate = None
                self._tilt_latched = False
                return None
        else:
            self._off_neutral_since = t

        if not (HeadGesture.TILT_LEFT in enabled or HeadGesture.TILT_RIGHT in enabled) or self._tilt_latched:
            return None

        if abs(rel) < self.settings.tilt_angle:
            self._tilt_candidate = None
            return None

        gesture = HeadGesture.TILT_RIGHT if ((rel > 0) != self.settings.swap_tilt_direction) else HeadGesture.TILT_LEFT
        if self._tilt_candidate is None or self._tilt_candidate[0] != gesture:
            self._tilt_candidate = (gesture, t)
            return None
        if t - self._tilt_candidate[1] < self.settings.tilt_hold:
            return None

        self._tilt_latched = True
        since = self._tilt_candidate[1]
        self._tilt_candidate = None
        if gesture not in enabled or t < self._cooldown_until:
            return None
        return GestureEvent(gesture=gesture, start_time=since, time=t, magnitude=abs(rel))


@dataclass(frozen=True)
class DwellUpdate:
    progress: Optional[float]
    fired: bool


class DwellDetector:
    """Clicks when the cursor rests in one spot. Requires movement between clicks."""

    REVEAL_FRACTION: float = 0.2

    def __init__(self, settings: Optional[DwellSettings] = None) -> None:
        self.settings = settings or DwellSettings()
        self._anchor: Optional[Vec2] = None
        self._anchor_time: float = 0.0
        self._armed: bool = False
        self.anchor_id: int = 0
        self.anchor_position: Optional[Vec2] = None

    def reset(self) -> None:
        self._armed = False
        self._anchor = None

    def update(self, position: Vec2, time: float) -> DwellUpdate:
        if self._anchor is None:
            self._anchor = position
            self._anchor_time = time
            return DwellUpdate(progress=None, fired=False)

        if position.distance(self._anchor) > self.settings.radius:
            self._anchor = position
            self._anchor_time = time
            self._armed = True
            self.anchor_id += 1
            self.anchor_position = position
            return DwellUpdate(progress=None, fired=False)

        if not self._armed or self.settings.duration <= 0:
            return DwellUpdate(progress=None, fired=False)

        fraction = (time - self._anchor_time) / self.settings.duration
        if fraction >= 1.0:
            self._armed = False
            return DwellUpdate(progress=1.0, fired=True)

        return DwellUpdate(
            progress=fraction if fraction >= self.REVEAL_FRACTION else None,
            fired=False,
        )
