from __future__ import annotations

import ctypes
import json
import os
import threading
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

from .core import (
    AngleMath,
    AppSettings,
    CursorHistory,
    DwellDetector,
    GestureDetector,
    HeadGesture,
    MotionDifferentiator,
    MotionSample,
    PointerAction,
    PointerMapper,
    PointerSmoother,
    ScrollMapper,
    Trigger,
    Vec2,
)
from .overlay import CursorOverlay, HUDController
from .services.bluetooth_audio import (
    BluetoothAudioDevice,
    is_windows_camera_allowed,
    list_paired_audio_devices,
)
from .services.clickable_probe import ClickableProbe
from .services.diagnostics import DiagnosticsSnapshot, log, system_summary
from .services.event_synthesizer import (
    VK_CONTROL,
    VK_LEFT,
    VK_LWIN,
    VK_MENU,
    VK_RIGHT,
    VK_S,
    VK_SHIFT,
    VK_TAB,
    EventSynthesizer,
)
from .services.hotkeys import (
    HOTKEY_DRAG,
    HOTKEY_KEYBOARD,
    HOTKEY_RECENTER,
    HOTKEY_SCROLL_MODE,
    HOTKEY_TOGGLE_TRACKING,
    HotKeyManager,
)
from .services.motion_sources import UdpMotionReceiver, WebcamHeadTracker
from .services.screen_geometry import ScreenGeometry
from .services.stem_control import StemControlService


class TrackingMode(str, Enum):
    POINTER = "pointer"
    SCROLL = "scroll"

    @property
    def title(self) -> str:
        return "Pointer" if self == TrackingMode.POINTER else "Scroll"


@dataclass
class LiveReadout:
    has_data: bool = False
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    yaw_rate: float = 0.0
    pitch_rate: float = 0.0
    relative_roll: float = 0.0


@dataclass
class TriggerEvent:
    trigger: Trigger
    action: PointerAction
    timestamp: float


class SettingsStore:
    @staticmethod
    def path() -> Path:
        appdata = os.environ.get("APPDATA") or str(Path.home())
        return Path(appdata) / "Optikinesis" / "settings.json"

    @classmethod
    def load(cls) -> AppSettings:
        p = cls.path()
        try:
            if p.exists():
                raw = json.loads(p.read_text(encoding="utf-8"))
                return AppSettings.from_dict(raw).migrated()
        except Exception:
            pass
        return AppSettings()

    @classmethod
    def save(cls, settings: AppSettings) -> None:
        p = cls.path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(settings.to_dict(), indent=2), encoding="utf-8")
        except Exception:
            pass


_ACTION_KEY_COMBOS: dict[PointerAction, tuple[int, ...]] = {
    PointerAction.TASK_VIEW: (VK_LWIN, VK_TAB),
    PointerAction.APP_WINDOWS: (VK_MENU, VK_TAB),
    PointerAction.PREVIOUS_DESKTOP: (VK_CONTROL, VK_LWIN, VK_LEFT),
    PointerAction.NEXT_DESKTOP: (VK_CONTROL, VK_LWIN, VK_RIGHT),
    PointerAction.BACK: (VK_MENU, VK_LEFT),
    PointerAction.FORWARD: (VK_MENU, VK_RIGHT),
    PointerAction.SCREENSHOT: (VK_LWIN, VK_SHIFT, ord("S")),
}


class AppController:
    """Owns the 120 Hz pipeline: head motion -> pointer/gestures -> Windows synthetic input."""

    CALIBRATION_NOD_AMPLITUDE = 4.0

    def __init__(self, entry_script: str = "") -> None:
        self.entry_script = entry_script
        self.settings: AppSettings = SettingsStore.load()
        SettingsStore.save(self.settings)

        self.tracking_enabled: bool = False
        self.mode: TrackingMode = TrackingMode.POINTER
        self.is_dragging: bool = False
        self.motion_streaming: bool = False
        self.live: LiveReadout = LiveReadout()
        self.last_trigger_description: Optional[str] = None
        self.last_trigger_event: Optional[TriggerEvent] = None
        self.last_nod_depth: Optional[float] = None
        self.paired_headphones: list[BluetoothAudioDevice] = []
        self.last_error: Optional[str] = None
        self.diagnostics: DiagnosticsSnapshot = DiagnosticsSnapshot()

        self.screens = ScreenGeometry()
        self.synth = EventSynthesizer()
        self.probe = ClickableProbe()
        self.stem = StemControlService()
        self.hotkeys = HotKeyManager()
        self.hud = HUDController(self.screens)
        self.cursor_overlay = CursorOverlay()

        self.udp = UdpMotionReceiver(port=self.settings.udp_port)
        self.webcam = WebcamHeadTracker(camera_index=self.settings.camera_index)

        self._differentiator = MotionDifferentiator()
        self._gestures = GestureDetector(self.settings.gestures)
        self._smoother = PointerSmoother()
        self._dwell = DwellDetector(self.settings.dwell)
        self._history = CursorHistory(capacity=360)

        self._lock = threading.RLock()
        self._started = False
        self._stop_event = threading.Event()
        self._frame_thread: Optional[threading.Thread] = None
        self._housekeeping_thread: Optional[threading.Thread] = None

        self._last_frame: Optional[float] = None
        self._cursor: Optional[tuple[float, float]] = None
        self._last_posted: list[tuple[float, float]] = []
        self._last_frame_delta: float = 0.0
        self._scroll_remainder = Vec2(0.0, 0.0)
        self._latest_pitch_deg: Optional[float] = None
        self._natural_pitch_deg: Optional[float] = None
        self._scroll_anchor_pitch: Optional[float] = None
        self._last_sample_time: float = 0.0
        self._last_live_publish: float = 0.0
        self._sample_count: int = 0
        self._last_motion_error: Optional[str] = None

        self._nod_calibration: Optional[list[float]] = None
        self._probed_anchor: int = -1
        self._anchor_clickable: Optional[bool] = None
        self.permissions_granted: bool = self.settings.has_completed_onboarding

        self.on_state_change: Optional[Callable[[], None]] = None
        self.on_open_settings: Optional[Callable[[], None]] = None
        self.on_open_tour: Optional[Callable[[], None]] = None
        self.on_toggle_keyboard: Optional[Callable[[], None]] = None
        self.on_show_keyboard: Optional[Callable[[], None]] = None
        self.on_quit: Optional[Callable[[], None]] = None

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        log.info("Optikinesis starting on %s", system_summary())

        # Enable 1 ms Windows timer resolution for smooth 120 Hz loop
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
        except Exception:
            pass

        self.udp.on_sample = self._handle_sample
        self.udp.on_error = self._on_motion_error
        self.webcam.on_sample = self._handle_sample
        self.webcam.on_error = self._on_motion_error
        self.stem.on_press = lambda trig: self._handle_trigger(trig, None)
        self.stem.consume_media_keys = self.settings.consume_stem_media_keys
        self.stem.ensure_typing_monitor()

        self._register_hotkeys()

        self._stop_event.clear()
        self._frame_thread = threading.Thread(target=self._frame_loop, name="Optikinesis.Frame120Hz", daemon=True)
        self._frame_thread.start()

        self._housekeeping_thread = threading.Thread(target=self._housekeeping_loop, name="Optikinesis.Housekeeping", daemon=True)
        self._housekeeping_thread.start()

        self.refresh_devices_async()
        # Do not hijack cursor control before first-run onboarding & permissions are granted.
        if self.settings.has_completed_onboarding:
            self.set_tracking(True, announce=False)
        else:
            self._publish_diagnostics()
            self._notify_ui()

    def shutdown(self) -> None:
        self._stop_event.set()
        self._release_buttons()
        self.stem.shutdown()
        self.udp.stop()
        self.webcam.stop()
        self.hotkeys.unregister_all()
        self.cursor_overlay.hide()
        try:
            ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass

    def save_settings(self) -> None:
        SettingsStore.save(self.settings)
        self._apply_settings()
        self._notify_ui()

    def _apply_settings(self) -> None:
        with self._lock:
            self._gestures.settings = self.settings.gestures
            if self._nod_calibration is not None:
                self._gestures.settings.nod_amplitude = min(
                    self.settings.gestures.nod_amplitude, self.CALIBRATION_NOD_AMPLITUDE
                )
            self._dwell.settings = self.settings.dwell
            self.stem.consume_media_keys = self.settings.consume_stem_media_keys
            if not self.settings.dwell.enabled:
                self.cursor_overlay.hide()
        self._update_services()

    def toggle_tracking(self) -> None:
        self.set_tracking(not self.tracking_enabled)

    def set_tracking(self, on: bool, announce: bool = True) -> None:
        with self._lock:
            if on == self.tracking_enabled and self._started:
                self._update_services()
                return
            self.tracking_enabled = on
            self._differentiator.reset()
            self._smoother.reset()
            self._cursor = None
            self._last_frame = None
            if not on:
                self._release_buttons()
                self._dwell.reset()
                self.cursor_overlay.hide()
        self._update_services()
        if announce:
            self.toast("Head tracking on" if on else "Head tracking paused")
        self._notify_ui()

    def set_mode(self, new_mode: TrackingMode) -> None:
        with self._lock:
            if new_mode == self.mode:
                return
            if self.is_dragging:
                pos = self._cursor or self.synth.current_location()
                self._end_drag(pos[0], pos[1])
            self.mode = new_mode
            self._scroll_remainder = Vec2(0.0, 0.0)
            if new_mode == TrackingMode.SCROLL:
                self._scroll_anchor_pitch = (
                    self._natural_pitch_deg if self._natural_pitch_deg is not None else self._latest_pitch_deg
                )
            else:
                self._scroll_anchor_pitch = None
            self._smoother.reset()
            self._dwell.reset()
            self.cursor_overlay.hide()
        self.toast("Scroll mode — move your head to scroll" if new_mode == TrackingMode.SCROLL else "Pointer mode")
        self._notify_ui()

    def recenter_now(self) -> None:
        pos = self._cursor or self.synth.current_location()
        self._perform(PointerAction.RECENTER, pos[0], pos[1])

    def reset_settings(self) -> None:
        onboarded = self.settings.has_completed_onboarding
        fresh = AppSettings()
        fresh.has_completed_onboarding = onboarded
        self.settings = fresh
        self._gestures.reset()
        self.save_settings()
        self.toast("Settings reset")

    def begin_nod_calibration(self) -> None:
        with self._lock:
            if self._nod_calibration is not None:
                return
            self._nod_calibration = []
            self._gestures.settings.nod_amplitude = min(
                self.settings.gestures.nod_amplitude, self.CALIBRATION_NOD_AMPLITUDE
            )

    def end_nod_calibration(self) -> None:
        with self._lock:
            depths = self._nod_calibration
            self._nod_calibration = None
            if not depths:
                self._gestures.settings = self.settings.gestures
                return
            depths_sorted = sorted(depths)
            median = depths_sorted[len(depths_sorted) // 2]
            tuned = round(min(max(median * 0.7, 5.0), 14.0) * 2.0) / 2.0
            self.settings.gestures.nod_amplitude = tuned
            self._gestures.settings = self.settings.gestures
        self.save_settings()

    def grant_onboarding_permissions(self) -> tuple[bool, str]:
        """Checks Windows camera privacy, grants permissions, and starts head tracking once."""
        if not is_windows_camera_allowed():
            return False, "Windows Camera Privacy is turned off for desktop apps. Enable it in Windows Settings."
        if not self.webcam.is_available and self.settings.motion_source == "webcam":
            return False, "Webcam dependencies are unavailable on this system."
        self.permissions_granted = True
        self._last_motion_error = None
        self._update_services()
        self._notify_ui()
        return True, "Starting camera — look at your screen..."

    def complete_onboarding(self) -> None:
        self.settings.has_completed_onboarding = True
        self.save_settings()
        self.set_tracking(True, announce=False)
        self.toast("You're all set — Optikinesis lives in the system tray")

    def refresh_devices_async(self) -> None:
        def _run():
            devs = list_paired_audio_devices()
            if devs != self.paired_headphones:
                self.paired_headphones = devs
                self._publish_diagnostics()
                self._notify_ui()

        threading.Thread(target=_run, name="Optikinesis.BtScan", daemon=True).start()

    def _update_services(self) -> None:
        want_motion = (
            self.tracking_enabled
            or self.permissions_granted
            or (
                self.settings.has_completed_onboarding
                and self.settings.actions.head_gesture_can_toggle_tracking
            )
        )

        src = self.settings.motion_source
        if want_motion:
            # UDP listener always runs in "auto" or "udp" mode so AirPods bridges work seamlessly
            if src in ("auto", "udp"):
                if not self.udp.is_running or self.udp.port != self.settings.udp_port:
                    self.udp.stop()
                    self.udp.start(self.settings.udp_port)
            else:
                self.udp.stop()

            if src in ("auto", "webcam") and self.webcam.is_available:
                if not self.webcam.is_running or self.webcam.camera_index != self.settings.camera_index:
                    self.webcam.stop()
                    self.webcam.start(self.settings.camera_index)
            else:
                self.webcam.stop()
        else:
            self.udp.stop()
            self.webcam.stop()
            self.motion_streaming = False

        stem_needed = self.settings.stem_controls_enabled and (
            self.tracking_enabled
            or (self.settings.has_completed_onboarding and self.settings.actions.stem_can_toggle_tracking)
        )
        if stem_needed:
            self.stem.start()
        else:
            self.stem.stop()

        self._publish_diagnostics()

    def _on_motion_error(self, msg: str) -> None:
        self._last_motion_error = msg or None
        if msg:
            log.warning("Motion error: %s", msg)
        self._publish_diagnostics()

    def _handle_sample(self, sample: MotionSample) -> None:
        host_now = time.perf_counter()
        with self._lock:
            self._last_sample_time = host_now
            self._sample_count += 1
            if not self.motion_streaming:
                self.motion_streaming = True
                self._last_motion_error = None
                log.info("First motion sample received (streaming active)")

            enabled = set(self.settings.actions.enabled_head_gestures)
            if self.mode == TrackingMode.SCROLL:
                # While scrolling, only allow tilt gestures to exit scroll mode; prevent accidental shake-pause or nod-click.
                enabled = {g for g in enabled if g in (HeadGesture.TILT_LEFT, HeadGesture.TILT_RIGHT)}
            if self._nod_calibration is not None:
                enabled.add(HeadGesture.NOD)

            event = self._gestures.process(sample, enabled)
            if event is not None:
                log.info("Gesture %s (%.1f deg)", event.gesture.value, event.magnitude)
                if event.gesture == HeadGesture.NOD:
                    self.last_nod_depth = event.magnitude
                    if self._nod_calibration is not None:
                        self._nod_calibration.append(event.magnitude)
                start = event.start_time + (host_now - sample.timestamp)
                self._handle_trigger(Trigger.from_gesture(event.gesture), start)

            rates = self._differentiator.push(sample)
            if rates is None:
                return

            roll_deg = AngleMath.degrees(sample.roll)
            pitch_deg = AngleMath.degrees(sample.pitch)
            self._latest_pitch_deg = pitch_deg
            if self.mode == TrackingMode.POINTER and abs(rates.pitch) < 15.0:
                if self._natural_pitch_deg is None:
                    self._natural_pitch_deg = pitch_deg
                else:
                    self._natural_pitch_deg += AngleMath.wrapped_delta_degrees(pitch_deg, self._natural_pitch_deg) * 0.03
            if self.tracking_enabled:
                vel = PointerMapper.cursor_velocity(rates, self.settings.pointer)
                self._smoother.set_target(vel, host_now)

            if host_now - self._last_live_publish > 0.1:
                self._last_live_publish = host_now
                self.live = LiveReadout(
                    has_data=True,
                    yaw=AngleMath.degrees(sample.yaw),
                    pitch=AngleMath.degrees(sample.pitch),
                    roll=roll_deg,
                    yaw_rate=rates.yaw,
                    pitch_rate=rates.pitch,
                    relative_roll=self._gestures.relative_roll(roll_deg),
                )

    def _frame_loop(self) -> None:
        target_dt = 1.0 / 120.0
        while not self._stop_event.is_set():
            t0 = time.perf_counter()
            if self.tracking_enabled:
                try:
                    self._frame_tick(t0)
                except Exception:
                    log.exception("Error in 120Hz frame tick")
            elapsed = time.perf_counter() - t0
            sleep_for = target_dt - elapsed
            if sleep_for > 0.0005:
                time.sleep(sleep_for)

    def _frame_tick(self, now: float) -> None:
        with self._lock:
            dt = min(max(now - (self._last_frame or now), 0.0), 0.05)
            self._last_frame = now

            delta = self._smoother.step(now=now, dt=dt, smoothing=self.settings.pointer.smoothing)
            self._sync_cursor_with_system()
            if self._cursor is None:
                return
            px, py = self._cursor

            if self.mode == TrackingMode.POINTER:
                if delta.length > 0.01:
                    nx, ny = self.screens.clamp(px + delta.x, py + delta.y, px, py)
                    self._last_frame_delta = ((nx - px) ** 2 + (ny - py) ** 2) ** 0.5
                    px, py = nx, ny
                    self._cursor = (px, py)
                    self._post(px, py)
                else:
                    self._last_frame_delta = 0.0
            else:
                self._scroll_remainder = self._scroll_remainder + delta * (0.25 * self.settings.pointer.scroll_speed)
                sx = int(self._scroll_remainder.x)
                sy = int(self._scroll_remainder.y)
                if sx != 0 or sy != 0:
                    self._scroll_remainder = self._scroll_remainder - Vec2(float(sx), float(sy))
                    sign = 1 if self.settings.pointer.invert_scroll else -1
                    self.synth.scroll(vertical=sy * sign, horizontal=sx * sign)

            self._history.append(Vec2(px, py), now)

            user_typing = (now - self.stem.last_key_time) < 1.5
            if (
                self.mode == TrackingMode.POINTER
                and self.settings.dwell.enabled
                and self.settings.actions[Trigger.DWELL] != PointerAction.NONE
                and self.motion_streaming
                and not self.is_dragging
                and not user_typing
            ):
                upd = self._dwell.update(Vec2(px, py), now)
                progress = upd.progress
                fired = upd.fired
                if self.settings.dwell.smart:
                    anchor = self._dwell.anchor_id
                    if (progress is not None or fired) and self._probed_anchor != anchor:
                        self._probed_anchor = anchor
                        self._anchor_clickable = None
                        self.probe.check(px, py, lambda ok, a=anchor: self._set_anchor_clickable(a, ok))
                    if self._anchor_clickable is not True:
                        progress = None
                        fired = False
                self.cursor_overlay.update(progress, px, py)
                if fired:
                    self._handle_trigger(Trigger.DWELL, None)
            else:
                self.cursor_overlay.update(None, px, py)

    def _set_anchor_clickable(self, anchor: int, clickable: bool) -> None:
        with self._lock:
            if self._probed_anchor == anchor:
                self._anchor_clickable = clickable

    def _sync_cursor_with_system(self) -> None:
        actual = self.synth.current_location()
        if self._cursor is None:
            self._cursor = actual
            self._last_posted = [actual]
            return
        tolerance = max(6.0, self._last_frame_delta * 2.0 + 6.0)
        candidates = self._last_posted if self._last_posted else [self._cursor]
        is_ours = any(
            ((cx - actual[0]) ** 2 + (cy - actual[1]) ** 2) ** 0.5 <= tolerance
            for cx, cy in candidates
        )
        if not is_ours:
            self._cursor = actual
            self._last_posted = [actual]
            self._smoother.reset()
            self._dwell.reset()

    def _post(self, x: float, y: float) -> None:
        self.synth.move(x, y)
        self._last_posted.append((x, y))
        if len(self._last_posted) > 3:
            self._last_posted = self._last_posted[-3:]

    def _handle_trigger(self, trigger: Trigger, gesture_start: Optional[float]) -> None:
        action = self.settings.actions[trigger]
        if action == PointerAction.NONE:
            return
        if not self.tracking_enabled and action != PointerAction.TOGGLE_TRACKING:
            return
        if action == PointerAction.TOGGLE_TRACKING and trigger.head_gesture is not None and not self.settings.has_completed_onboarding:
            return

        pos = self._cursor or self.synth.current_location()
        px, py = pos
        if gesture_start is not None and self.tracking_enabled and self.mode == TrackingMode.POINTER:
            before = self._history.position(gesture_start - 0.06)
            if before is not None:
                px, py = before.x, before.y
                self._cursor = (px, py)
                self._post(px, py)
                self._smoother.reset()

        self.last_trigger_description = f"{trigger.display_name} -> {action.display_name}"
        self._perform(action, px, py)
        self.last_trigger_event = TriggerEvent(trigger=trigger, action=action, timestamp=time.perf_counter())
        self._notify_ui()

    def _perform(self, action: PointerAction, x: float, y: float) -> None:
        if action == PointerAction.NONE:
            return
        elif action == PointerAction.LEFT_CLICK:
            if self.is_dragging:
                self._end_drag(x, y)
            else:
                self.synth.click("left", x, y)
                self._click_feedback(x, y)
                self._maybe_open_keyboard_for_text_field(x, y)
        elif action == PointerAction.RIGHT_CLICK:
            if self.is_dragging:
                self._end_drag(x, y)
            self.synth.click("right", x, y)
            self._click_feedback(x, y)
        elif action == PointerAction.DOUBLE_CLICK:
            if self.is_dragging:
                self._end_drag(x, y)
            self.synth.click("left", x, y, count=2)
            self._click_feedback(x, y)
            self._maybe_open_keyboard_for_text_field(x, y)
        elif action == PointerAction.MIDDLE_CLICK:
            self.synth.click("middle", x, y)
            self._click_feedback(x, y)
        elif action == PointerAction.TOGGLE_DRAG:
            if self.is_dragging:
                self._end_drag(x, y)
            else:
                self._begin_drag(x, y)
        elif action == PointerAction.TOGGLE_SCROLL_MODE:
            self.set_mode(TrackingMode.SCROLL if self.mode == TrackingMode.POINTER else TrackingMode.POINTER)
        elif action == PointerAction.TOGGLE_TRACKING:
            self.toggle_tracking()
        elif action == PointerAction.TOGGLE_KEYBOARD:
            if self.on_toggle_keyboard is not None:
                self.on_toggle_keyboard()
        elif action == PointerAction.RECENTER:
            r = self.screens.display_containing(x, y)
            cx, cy = r.mid_x, r.mid_y
            self._cursor = (cx, cy)
            self._post(cx, cy)
            self._smoother.reset()
            self._gestures.reset_tilt_baseline()
            self._natural_pitch_deg = self._latest_pitch_deg
            if self.mode == TrackingMode.SCROLL:
                self._scroll_anchor_pitch = self._natural_pitch_deg
            self.toast("Recentered")
        elif action in _ACTION_KEY_COMBOS:
            self.synth.key_combo(_ACTION_KEY_COMBOS[action])
            self.toast(action.display_name)

        if action.is_click:
            self._dwell.reset()

    def _maybe_open_keyboard_for_text_field(self, x: float, y: float) -> None:
        if not self.settings.has_completed_onboarding or self.on_show_keyboard is None:
            return
        self.probe.check_text_input(
            x,
            y,
            lambda is_text: self.on_show_keyboard() if (is_text and self.on_show_keyboard is not None) else None,
        )

    def _begin_drag(self, x: float, y: float) -> None:
        self.synth.left_down(x, y)
        self.is_dragging = True
        self._click_feedback(x, y)
        self.toast("Dragging — click again to drop")

    def _end_drag(self, x: float, y: float) -> None:
        self.synth.left_up(x, y)
        self.is_dragging = False
        self._click_feedback(x, y)

    def _release_buttons(self) -> None:
        if self.synth.is_left_button_down:
            pos = self._cursor or self.synth.current_location()
            self.synth.left_up(pos[0], pos[1])
        self.is_dragging = False

    def _click_feedback(self, x: float, y: float) -> None:
        if self.settings.show_click_pulse:
            self.cursor_overlay.pulse(x, y)

    def toast(self, text: str) -> None:
        if not self.settings.show_hud:
            return
        pos = self._cursor or self.synth.current_location()
        self.hud.show(text, pos[0], pos[1])

    def _register_hotkeys(self) -> None:
        self.hotkeys.register_all(
            [
                (HOTKEY_TOGGLE_TRACKING, self.toggle_tracking),
                (
                    HOTKEY_SCROLL_MODE,
                    lambda: self.set_mode(
                        TrackingMode.SCROLL if self.mode == TrackingMode.POINTER else TrackingMode.POINTER
                    )
                    if self.tracking_enabled
                    else None,
                ),
                (HOTKEY_RECENTER, self.recenter_now),
                (
                    HOTKEY_DRAG,
                    lambda: self._perform(
                        PointerAction.TOGGLE_DRAG,
                        *(self._cursor or self.synth.current_location()),
                    )
                    if self.tracking_enabled
                    else None,
                ),
                (
                    HOTKEY_KEYBOARD,
                    lambda: self.on_toggle_keyboard() if self.on_toggle_keyboard is not None else None,
                ),
            ]
        )

    def _housekeeping_loop(self) -> None:
        ticks = 0
        while not self._stop_event.is_set():
            time.sleep(1.0)
            ticks += 1
            now = time.perf_counter()
            if ticks % 5 == 1:
                self.refresh_devices_async()
            if self.motion_streaming and (now - self._last_sample_time) > 1.5:
                with self._lock:
                    self.motion_streaming = False
                    self._smoother.reset()
                    if self.is_dragging:
                        pos = self._cursor or self.synth.current_location()
                        self._end_drag(pos[0], pos[1])
            self._publish_diagnostics()
            self._notify_ui()

    def _publish_diagnostics(self) -> None:
        now = time.perf_counter()
        connected_name = self.paired_headphones[0].name if self.paired_headphones else None
        self.diagnostics = DiagnosticsSnapshot(
            input_injection=True,
            motion_source=self.settings.motion_source,
            webcam_available=self.webcam.is_available,
            udp_active=self.udp.is_running,
            udp_port=self.settings.udp_port,
            motion_active=self.udp.is_running or self.webcam.is_running,
            samples_received=self._sample_count,
            seconds_since_last_sample=(now - self._last_sample_time) if self._last_sample_time > 0 else None,
            stem_controls=self.stem.is_active,
            tracking_enabled=self.tracking_enabled,
            connected_headphones=connected_name,
            system=system_summary(),
            last_motion_error=self._last_motion_error,
        )

    @property
    def status_text(self) -> str:
        if not self.tracking_enabled:
            return "Paused"
        if not self.motion_streaming:
            return "Waiting for head motion..."
        if self.is_dragging:
            return "Dragging"
        return "Scrolling" if self.mode == TrackingMode.SCROLL else "Tracking your head"

    def _notify_ui(self) -> None:
        if self.on_state_change is not None:
            try:
                self.on_state_change()
            except Exception:
                pass
