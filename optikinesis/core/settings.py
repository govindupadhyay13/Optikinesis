from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any, Optional

from .actions import ActionMap


def _from_dict(cls: type, data: Any) -> Any:
    """Leniently decode a dataclass from a dict, falling back to defaults on missing/bad values."""
    default_inst = cls()
    if not isinstance(data, dict):
        return default_inst
    kwargs = {}
    for f in fields(cls):
        if f.name in data:
            val = data[f.name]
            default_val = getattr(default_inst, f.name)
            if isinstance(default_val, bool):
                if isinstance(val, bool):
                    kwargs[f.name] = val
            elif isinstance(default_val, int) and not isinstance(default_val, bool):
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    kwargs[f.name] = int(val)
            elif isinstance(default_val, float):
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    kwargs[f.name] = float(val)
            elif isinstance(default_val, str) or default_val is None:
                if val is None or isinstance(val, str):
                    kwargs[f.name] = val
    return cls(**kwargs)


@dataclass
class PointerSettings:
    sensitivity: float = 1.0
    vertical_sensitivity: float = 1.65
    acceleration: float = 0.6
    deadzone: float = 3.0
    smoothing: float = 0.55
    invert_horizontal: bool = False
    invert_vertical: bool = False
    scroll_speed: float = 1.0
    invert_scroll: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "sensitivity": self.sensitivity,
            "vertical_sensitivity": self.vertical_sensitivity,
            "acceleration": self.acceleration,
            "deadzone": self.deadzone,
            "smoothing": self.smoothing,
            "invert_horizontal": self.invert_horizontal,
            "invert_vertical": self.invert_vertical,
            "scroll_speed": self.scroll_speed,
            "invert_scroll": self.invert_scroll,
        }

    @classmethod
    def from_dict(cls, data: Any) -> PointerSettings:
        return _from_dict(cls, data)


@dataclass
class GestureSettings:
    nod_amplitude: float = 5.5
    nod_window: float = 0.8
    shake_amplitude: float = 8.5
    shake_window: float = 1.4
    tilt_angle: float = 15.0
    tilt_hold: float = 2.0
    swap_tilt_direction: bool = False
    cooldown: float = 0.5

    def to_dict(self) -> dict[str, Any]:
        return {
            "nod_amplitude": self.nod_amplitude,
            "nod_window": self.nod_window,
            "shake_amplitude": self.shake_amplitude,
            "shake_window": self.shake_window,
            "tilt_angle": self.tilt_angle,
            "tilt_hold": self.tilt_hold,
            "swap_tilt_direction": self.swap_tilt_direction,
            "cooldown": self.cooldown,
        }

    @classmethod
    def from_dict(cls, data: Any) -> GestureSettings:
        return _from_dict(cls, data)


@dataclass
class DwellSettings:
    enabled: bool = True
    smart: bool = True
    duration: float = 0.8
    radius: float = 16.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "smart": self.smart,
            "duration": self.duration,
            "radius": self.radius,
        }

    @classmethod
    def from_dict(cls, data: Any) -> DwellSettings:
        return _from_dict(cls, data)


@dataclass
class AppSettings:
    CURRENT_VERSION = 8

    version: int = CURRENT_VERSION
    pointer: PointerSettings = field(default_factory=PointerSettings)
    gestures: GestureSettings = field(default_factory=GestureSettings)
    dwell: DwellSettings = field(default_factory=DwellSettings)
    actions: ActionMap = field(default_factory=ActionMap)
    stem_controls_enabled: bool = True
    consume_stem_media_keys: bool = True
    show_hud: bool = True
    show_click_pulse: bool = True
    has_completed_onboarding: bool = False
    motion_source: str = "auto"  # "auto", "webcam", "udp"
    udp_port: int = 4242
    camera_index: int = 0
    user_profile: str = "Productivity & Multitasking"
    control_style: str = "Hover + Nod"

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "pointer": self.pointer.to_dict(),
            "gestures": self.gestures.to_dict(),
            "dwell": self.dwell.to_dict(),
            "actions": self.actions.to_dict(),
            "stem_controls_enabled": self.stem_controls_enabled,
            "consume_stem_media_keys": self.consume_stem_media_keys,
            "show_hud": self.show_hud,
            "show_click_pulse": self.show_click_pulse,
            "has_completed_onboarding": self.has_completed_onboarding,
            "motion_source": self.motion_source,
            "udp_port": self.udp_port,
            "camera_index": self.camera_index,
            "user_profile": self.user_profile,
            "control_style": self.control_style,
        }

    @classmethod
    def from_dict(cls, data: Any) -> AppSettings:
        if not isinstance(data, dict):
            return cls()
        defaults = cls()
        ver = data.get("version", 1)
        if not isinstance(ver, int) or isinstance(ver, bool):
            ver = 1
        motion_src = data.get("motion_source", defaults.motion_source)
        if motion_src not in ("auto", "webcam", "udp"):
            motion_src = defaults.motion_source
        udp_port = data.get("udp_port", defaults.udp_port)
        if not isinstance(udp_port, int) or isinstance(udp_port, bool) or not (1024 <= udp_port <= 65535):
            udp_port = defaults.udp_port
        cam_idx = data.get("camera_index", defaults.camera_index)
        if not isinstance(cam_idx, int) or isinstance(cam_idx, bool) or cam_idx < 0:
            cam_idx = defaults.camera_index

        return cls(
            version=ver,
            pointer=PointerSettings.from_dict(data.get("pointer")),
            gestures=GestureSettings.from_dict(data.get("gestures")),
            dwell=DwellSettings.from_dict(data.get("dwell")),
            actions=ActionMap.from_dict(data.get("actions")),
            stem_controls_enabled=bool(data["stem_controls_enabled"]) if isinstance(data.get("stem_controls_enabled"), bool) else defaults.stem_controls_enabled,
            consume_stem_media_keys=bool(data["consume_stem_media_keys"]) if isinstance(data.get("consume_stem_media_keys"), bool) else defaults.consume_stem_media_keys,
            show_hud=bool(data["show_hud"]) if isinstance(data.get("show_hud"), bool) else defaults.show_hud,
            show_click_pulse=bool(data["show_click_pulse"]) if isinstance(data.get("show_click_pulse"), bool) else defaults.show_click_pulse,
            has_completed_onboarding=bool(data["has_completed_onboarding"]) if isinstance(data.get("has_completed_onboarding"), bool) else defaults.has_completed_onboarding,
            motion_source=motion_src,
            udp_port=udp_port,
            camera_index=cam_idx,
            user_profile=str(data["user_profile"]) if isinstance(data.get("user_profile"), str) else defaults.user_profile,
            control_style=str(data["control_style"]) if isinstance(data.get("control_style"), str) else defaults.control_style,
        )

    def migrated(self) -> AppSettings:
        """Upgrades settings saved by older builds."""
        import copy

        s = copy.deepcopy(self)
        if s.version < 2:
            s.dwell = DwellSettings()
            s.gestures.nod_amplitude = GestureSettings().nod_amplitude
        if s.version < 3:
            s.gestures.shake_amplitude = GestureSettings().shake_amplitude
            s.gestures.shake_window = GestureSettings().shake_window
        if s.version < 4:
            from .actions import PointerAction, Trigger

            s.gestures.tilt_angle = GestureSettings().tilt_angle
            s.gestures.tilt_hold = GestureSettings().tilt_hold
            s.actions[Trigger.TILT_LEFT] = PointerAction.TOGGLE_SCROLL_MODE
            s.actions[Trigger.TILT_RIGHT] = PointerAction.TOGGLE_SCROLL_MODE
        if s.version < 5:
            s.gestures.shake_amplitude = GestureSettings().shake_amplitude
        if s.version < 6:
            from .actions import PointerAction, Trigger

            s.actions[Trigger.VERTICAL_SHAKE] = PointerAction.TOGGLE_KEYBOARD
        if s.version < 7:
            from .actions import PointerAction, Trigger

            # Remove automatic scroll mode switching so it never hijacks pointer control.
            for trig in (Trigger.TILT_LEFT, Trigger.TILT_RIGHT, Trigger.STEM_TRIPLE):
                if s.actions[trig] == PointerAction.TOGGLE_SCROLL_MODE:
                    s.actions[trig] = PointerAction.NONE
        if s.version < 8:
            from .actions import PointerAction, Trigger

            # Auto-open keyboard on text fields instead of vertical shake (avoids nod-click conflicts).
            if s.actions[Trigger.VERTICAL_SHAKE] == PointerAction.TOGGLE_KEYBOARD:
                s.actions[Trigger.VERTICAL_SHAKE] = PointerAction.NONE
        s.version = self.CURRENT_VERSION
        return s
