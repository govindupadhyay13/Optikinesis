import math
import pytest

from optikinesis.core import (
    AngleMath,
    AngularRates,
    CursorHistory,
    MotionDifferentiator,
    MotionSample,
    PointerMapper,
    PointerSettings,
    PointerSmoother,
    ScrollMapper,
    Vec2,
)


def test_deadzone_holds_still():
    s = PointerSettings(deadzone=5.0)
    assert PointerMapper.axis_speed(4.9, s) == 0.0
    assert PointerMapper.axis_speed(-4.9, s) == 0.0
    assert PointerMapper.axis_speed(6.0, s) > 0.0


def test_speed_is_symmetric_and_monotonic():
    s = PointerSettings()
    previous = 0.0
    for rate in range(5, 305, 5):
        v = PointerMapper.axis_speed(float(rate), s)
        assert v == pytest.approx(-PointerMapper.axis_speed(-float(rate), s), abs=1e-9)
        assert v >= previous
        previous = v


def test_sensitivity_scales_linearly():
    s = PointerSettings()
    base = PointerMapper.axis_speed(40.0, s)
    s.sensitivity = 2.0
    assert PointerMapper.axis_speed(40.0, s) == pytest.approx(base * 2.0, abs=1e-9)


def test_directions_and_inversion():
    s = PointerSettings(deadzone=0.0)
    rates = AngularRates(timestamp=0.0, yaw=30.0, pitch=30.0, roll=0.0)
    v = PointerMapper.cursor_velocity(rates, s)
    assert v.x < 0
    assert v.y < 0

    s.invert_horizontal = True
    s.invert_vertical = True
    inv = PointerMapper.cursor_velocity(rates, s)
    assert inv.x == pytest.approx(-v.x, abs=1e-9)
    assert inv.y == pytest.approx(-v.y, abs=1e-9)


def test_differentiator_handles_wrap_around():
    d = MotionDifferentiator()
    assert d.push(MotionSample(timestamp=0.0, yaw=math.pi - 0.01, pitch=0.0, roll=0.0)) is None
    r = d.push(MotionSample(timestamp=0.04, yaw=-math.pi + 0.01, pitch=0.0, roll=0.0))
    assert r is not None
    assert r.yaw == pytest.approx(AngleMath.degrees(0.02) / 0.04, abs=1e-6)


def test_differentiator_rejects_gaps():
    d = MotionDifferentiator()
    d.push(MotionSample(timestamp=0.0, yaw=0.0, pitch=0.0, roll=0.0))
    assert d.push(MotionSample(timestamp=1.0, yaw=1.0, pitch=0.0, roll=0.0)) is None
    assert d.push(MotionSample(timestamp=1.04, yaw=1.01, pitch=0.0, roll=0.0)) is not None


def test_smoother_converges_and_stops_when_stale():
    s = PointerSmoother()
    s.set_target(Vec2(1000.0, 0.0), at=0.0)
    t = 0.0
    for _ in range(12):
        t += 1.0 / 120.0
        s.step(now=t, dt=1.0 / 120.0, smoothing=0.5)
    assert s.velocity.x == pytest.approx(1000.0, abs=30.0)

    for _ in range(120):
        t += 1.0 / 120.0
        s.step(now=t, dt=1.0 / 120.0, smoothing=0.5)
    assert s.velocity == Vec2(0.0, 0.0)


def test_smoother_zero_smoothing_is_immediate():
    s = PointerSmoother()
    s.set_target(Vec2(120.0, -60.0), at=0.0)
    delta = s.step(now=0.01, dt=0.01, smoothing=0.0)
    assert delta.x == pytest.approx(1.2, abs=1e-9)
    assert delta.y == pytest.approx(-0.6, abs=1e-9)


def test_cursor_history_lookup():
    h = CursorHistory(capacity=4)
    assert h.position(at=1.0) is None
    for i in range(6):
        h.append(Vec2(float(i), 0.0), at=float(i))
    assert h.position(at=3.5).x == 3.0
    assert h.position(at=100.0).x == 5.0
    assert h.position(at=-1.0).x == 2.0


def test_scroll_mapper_anchor_and_deadzone():
    s = PointerSettings()
    anchor = 5.0
    # Inside deadzone -> stays still (0) when returning to natural position
    assert ScrollMapper.vertical_speed(5.0, anchor, s) == 0.0
    assert ScrollMapper.vertical_speed(7.5, anchor, s) == 0.0
    assert ScrollMapper.vertical_speed(2.0, anchor, s) == 0.0

    # Looking down (< anchor - deadzone) -> negative wheel delta (scrolls down)
    assert ScrollMapper.vertical_speed(-3.0, anchor, s) < 0.0
    # Looking up (> anchor + deadzone) -> positive wheel delta (scrolls up)
    assert ScrollMapper.vertical_speed(13.0, anchor, s) > 0.0

    s.invert_scroll = True
    assert ScrollMapper.vertical_speed(-3.0, anchor, s) > 0.0
