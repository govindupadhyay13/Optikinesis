import json
import math
import struct
import pytest

from optikinesis.core import (
    ActionMap,
    AngleMath,
    AppSettings,
    DwellDetector,
    DwellSettings,
    GestureDetector,
    GestureSettings,
    HeadGesture,
    MotionSample,
    PointerAction,
    Trigger,
    Vec2,
    WordPredictor,
)
from optikinesis.services.motion_sources import parse_opentrack_packet
from optikinesis.services.screen_geometry import Rect, ScreenGeometry

ALL = set(HeadGesture)
HZ = 25.0


def feed(d: GestureDetector, pitch, yaw=None, roll=None, start=0.0, enabled=None):
    out = []
    for i, p in enumerate(pitch):
        s = MotionSample(
            timestamp=start + i / HZ,
            yaw=AngleMath.radians(yaw[i] if yaw is not None else 0.0),
            pitch=AngleMath.radians(p),
            roll=AngleMath.radians(roll[i] if roll is not None else 0.0),
        )
        e = d.process(s, enabled if enabled is not None else ALL)
        if e is not None:
            out.append(e)
    return out


def dip(depth: float, over: float, lead: int = 5, tail: int = 8):
    n = max(2, int(over * HZ))
    curve = [depth * math.sin(math.pi * i / n) for i in range(n + 1)]
    return [0.0] * lead + curve + [0.0] * tail


def test_natural_nod_detected():
    d = GestureDetector()
    events = feed(d, pitch=dip(-12.0, over=0.4))
    assert [e.gesture for e in events] == [HeadGesture.NOD]
    assert events[0].magnitude == pytest.approx(12.0, abs=1.0)
    assert events[0].start_time <= 5 / HZ + 0.01


def test_gentle_and_upward_nod():
    assert [e.gesture for e in feed(GestureDetector(), pitch=dip(-7.0, over=0.5))] == [HeadGesture.NOD]
    assert [e.gesture for e in feed(GestureDetector(), pitch=dip(10.0, over=0.4))] == [HeadGesture.NOD]


def test_non_nods_rejected():
    assert feed(GestureDetector(), pitch=dip(-3.0, over=0.3)) == []
    assert feed(GestureDetector(), pitch=dip(-15.0, over=2.0)) == []
    stayed = [0.0] * 5 + [-1.5 * i for i in range(11)] + [-15.0] * 30
    assert feed(GestureDetector(), pitch=stayed) == []

    p = dip(-10.0, over=0.4)
    y = [i * 1.5 for i in range(len(p))]
    assert feed(GestureDetector(), pitch=p, yaw=y, enabled={HeadGesture.NOD}) == []


def test_nod_burst_fires_once_and_separate_fire_twice():
    d = GestureDetector()
    nod_rebound = dip(-12.0, over=0.4, tail=0) + dip(6.0, over=0.3, lead=0)
    assert len(feed(d, pitch=nod_rebound)) == 1

    d2 = GestureDetector()
    burst = dip(-10.0, over=0.4, tail=0) + dip(-10.0, over=0.4, lead=0, tail=0) + dip(-10.0, over=0.4, lead=0)
    assert len(feed(d2, pitch=burst, enabled={HeadGesture.NOD})) == 1

    d3 = GestureDetector()
    two = dip(-10.0, over=0.4, tail=15) + dip(-10.0, over=0.4, lead=0)
    assert [e.gesture for e in feed(d3, pitch=two, enabled={HeadGesture.NOD})] == [HeadGesture.NOD, HeadGesture.NOD]


def test_shake_detection_and_rejection():
    d = GestureDetector()
    n = int(1.1 * HZ)
    yaw = [0.0] * 4 + [15.0 * math.sin(2 * math.pi * i / (0.5 * HZ)) for i in range(n + 1)] + [0.0] * 4
    assert [e.gesture for e in feed(d, pitch=[0.0] * len(yaw), yaw=yaw)] == [HeadGesture.SHAKE]

    # Long shake fires once
    d2 = GestureDetector()
    n2 = int(2.0 * HZ)
    yaw2 = [14.0 * math.sin(2 * math.pi * i / (0.45 * HZ)) for i in range(n2 + 1)] + [0.0] * 10
    assert [e.gesture for e in feed(d2, pitch=[0.0] * len(yaw2), yaw=yaw2)] == [HeadGesture.SHAKE]

    # Glance left-right-back (3 swings) is not a shake
    yaw3 = [0.0] * 4 + [-18.0 * i / 6.0 for i in range(7)] + [-18.0 + 36.0 * i / 10.0 for i in range(11)] + [18.0 - 18.0 * i / 6.0 for i in range(7)] + [0.0] * 6
    assert feed(GestureDetector(), pitch=[0.0] * len(yaw3), yaw=yaw3) == []

    # Wrap-around around ±180° is continuous
    yaw4 = [179.0 if i % 2 == 0 else -179.0 for i in range(30)]
    assert feed(GestureDetector(), pitch=[0.0] * len(yaw4), yaw=yaw4) == []


def test_tilt_and_stale_neutral():
    s = GestureSettings(tilt_angle=20.0, tilt_hold=0.3)
    d = GestureDetector(s)
    ev = feed(d, pitch=[0.0] * 35, roll=[0.0] * 5 + [30.0] * 30)
    assert [e.gesture for e in ev] == [HeadGesture.TILT_RIGHT]
    ev2 = feed(d, pitch=[0.0] * 20, roll=[0.0] * 5 + [-30.0] * 15, start=35 / HZ)
    assert [e.gesture for e in ev2] == [HeadGesture.TILT_LEFT]

    # Swap direction
    d2 = GestureDetector(GestureSettings(tilt_angle=20.0, tilt_hold=0.3, swap_tilt_direction=True))
    assert [e.gesture for e in feed(d2, pitch=[0.0] * 21, roll=[0.0] + [30.0] * 20)] == [HeadGesture.TILT_LEFT]

    # Stale neutral recovers
    d3 = GestureDetector(GestureSettings(tilt_angle=20.0, tilt_hold=0.3))
    feed(d3, pitch=[0.0], roll=[50.0])
    feed(d3, pitch=[0.0] * 150, roll=[0.0] * 150, start=1 / HZ)
    assert d3.relative_roll(0.0) == pytest.approx(0.0, abs=1.0)
    ev3 = feed(d3, pitch=[0.0] * 20, roll=[30.0] * 20, start=151 / HZ)
    assert [e.gesture for e in ev3] == [HeadGesture.TILT_RIGHT]


def test_two_second_tilt_toggles_scroll_mode_default():
    d = GestureDetector()
    # Holding tilt < 2.0s (e.g. 1.2s = 30 frames) does not fire
    assert feed(d, pitch=[0.0] * 35, roll=[0.0] * 5 + [20.0] * 30) == []
    # Holding tilt >= 2.0s (55 frames = 2.2s) fires once
    ev = feed(d, pitch=[0.0] * 60, roll=[0.0] * 5 + [20.0] * 55, start=2.0)
    assert [e.gesture for e in ev] == [HeadGesture.TILT_RIGHT]
    # Automatic scroll mode switching is disabled by default so it never hijacks the pointer
    assert ActionMap.DEFAULTS[Trigger.TILT_LEFT] == PointerAction.NONE
    assert ActionMap.DEFAULTS[Trigger.TILT_RIGHT] == PointerAction.NONE


def test_dwell_detector():
    s = DwellSettings(enabled=True, duration=1.0, radius=10.0)
    d = DwellDetector(s)
    d.update(Vec2(0, 0), 0.0)
    d.update(Vec2(50, 0), 0.1)
    fires = 0
    t = 0.1
    while t < 4.0:
        t += 1.0 / 60.0
        if d.update(Vec2(52, 1), t).fired:
            fires += 1
    assert fires == 1

    # Reset disarms
    d2 = DwellDetector(s)
    d2.update(Vec2(0, 0), 0.0)
    d2.update(Vec2(40, 0), 0.0)
    assert d2.update(Vec2(40, 0), 0.1).progress is None
    assert d2.update(Vec2(40, 0), 0.5).progress == pytest.approx(0.5, abs=1e-9)
    d2.reset()
    assert not d2.update(Vec2(40, 0), 2.0).fired


def test_settings_roundtrip_and_migration():
    s = AppSettings()
    s.pointer.sensitivity = 2.5
    s.actions[Trigger.NOD] = PointerAction.DOUBLE_CLICK
    s.dwell.enabled = True
    decoded = AppSettings.from_dict(json.loads(json.dumps(s.to_dict())))
    assert decoded == s

    # Unknown keys fall back to defaults
    partial = {"pointer": {"sensitivity": 3}, "actions": {"nod": "rightClick", "bogus": "leftClick", "shake": "bad"}, "futureKey": 1}
    s2 = AppSettings.from_dict(partial)
    assert s2.pointer.sensitivity == 3.0
    assert s2.pointer.deadzone == 3.0
    assert s2.actions[Trigger.NOD] == PointerAction.RIGHT_CLICK
    assert s2.actions[Trigger.SHAKE] == ActionMap.DEFAULTS[Trigger.SHAKE]

    # v1 migration
    v1 = {"dwell": {"enabled": False, "duration": 1.0}, "gestures": {"nod_amplitude": 9}, "pointer": {"sensitivity": 2}}
    migrated = AppSettings.from_dict(v1).migrated()
    assert migrated.dwell.enabled is True
    assert migrated.dwell.smart is True
    assert migrated.gestures.nod_amplitude == GestureSettings().nod_amplitude
    assert migrated.pointer.sensitivity == 2.0
    assert migrated.version == AppSettings.CURRENT_VERSION


def test_opentrack_udp_packet_and_screen_clamp():
    pkt = struct.pack("<6d", 0.0, 0.0, 0.0, 15.0, -10.0, 5.0)
    sample = parse_opentrack_packet(pkt, timestamp=1.23)
    assert sample is not None
    assert AngleMath.degrees(sample.yaw) == pytest.approx(15.0)
    assert AngleMath.degrees(sample.pitch) == pytest.approx(-10.0)
    assert AngleMath.degrees(sample.roll) == pytest.approx(5.0)

    js_sample = parse_opentrack_packet(b'{"yaw": -20, "pitch": 12, "roll": 0}', timestamp=2.0)
    assert js_sample is not None
    assert AngleMath.degrees(js_sample.yaw) == pytest.approx(-20.0)

    sg = ScreenGeometry()
    sg.displays = [Rect(0, 0, 1920, 1080), Rect(1920, 0, 3840, 1080)]
    assert sg.clamp(2000, 500, 1900, 500) == (2000, 500)
    assert sg.clamp(-50, 500, 10, 500) == (0.0, 500.0)


def test_vertical_shake_triggers_keyboard_and_predictor_suggests():
    d = GestureDetector()
    n = int(1.1 * HZ)
    pitch = [0.0] * 4 + [10.0 * math.sin(2 * math.pi * i / (0.5 * HZ)) for i in range(n + 1)] + [0.0] * 4
    # Must fire even when NOD is also enabled (real runtime condition!)
    events = feed(d, pitch=pitch, enabled={HeadGesture.NOD, HeadGesture.VERTICAL_SHAKE})
    assert HeadGesture.VERTICAL_SHAKE in [e.gesture for e in events]
    # Disabled by default in v8 so repeated nod-clicks don't open the keyboard accidentally
    assert ActionMap.DEFAULTS[Trigger.VERTICAL_SHAKE] == PointerAction.NONE

    wp = WordPredictor()
    sugg = wp.suggest("applicat", limit=4)
    assert sugg[0] == "applicat"
    assert "application" in sugg or "applicator" in sugg

    nxt = wp.suggest("", prev_word="thank", limit=4)
    assert "you" in nxt
