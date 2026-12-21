from __future__ import annotations

from enum import Enum
from typing import Any, Optional


class HeadGesture(str, Enum):
    NOD = "nod"
    SHAKE = "shake"
    VERTICAL_SHAKE = "verticalShake"
    TILT_LEFT = "tiltLeft"
    TILT_RIGHT = "tiltRight"


class Trigger(str, Enum):
    STEM_SINGLE = "stemSingle"
    STEM_DOUBLE = "stemDouble"
    STEM_TRIPLE = "stemTriple"
    NOD = "nod"
    SHAKE = "shake"
    VERTICAL_SHAKE = "verticalShake"
    TILT_LEFT = "tiltLeft"
    TILT_RIGHT = "tiltRight"
    DWELL = "dwell"

    @property
    def display_name(self) -> str:
        return {
            Trigger.STEM_SINGLE: "Press stem / play once",
            Trigger.STEM_DOUBLE: "Press stem / next twice",
            Trigger.STEM_TRIPLE: "Press stem / prev three times",
            Trigger.NOD: "Nod",
            Trigger.SHAKE: "Shake head (4× left-right)",
            Trigger.VERTICAL_SHAKE: "Head up-down (4×)",
            Trigger.TILT_LEFT: "Tilt head left",
            Trigger.TILT_RIGHT: "Tilt head right",
            Trigger.DWELL: "Hover (rest the pointer)",
        }[self]

    @property
    def is_stem(self) -> bool:
        return self in (Trigger.STEM_SINGLE, Trigger.STEM_DOUBLE, Trigger.STEM_TRIPLE)

    @property
    def head_gesture(self) -> Optional[HeadGesture]:
        return {
            Trigger.NOD: HeadGesture.NOD,
            Trigger.SHAKE: HeadGesture.SHAKE,
            Trigger.VERTICAL_SHAKE: HeadGesture.VERTICAL_SHAKE,
            Trigger.TILT_LEFT: HeadGesture.TILT_LEFT,
            Trigger.TILT_RIGHT: HeadGesture.TILT_RIGHT,
        }.get(self)

    @classmethod
    def from_gesture(cls, gesture: HeadGesture) -> Trigger:
        return {
            HeadGesture.NOD: cls.NOD,
            HeadGesture.SHAKE: cls.SHAKE,
            HeadGesture.VERTICAL_SHAKE: cls.VERTICAL_SHAKE,
            HeadGesture.TILT_LEFT: cls.TILT_LEFT,
            HeadGesture.TILT_RIGHT: cls.TILT_RIGHT,
        }[gesture]


class PointerAction(str, Enum):
    NONE = "none"
    LEFT_CLICK = "leftClick"
    RIGHT_CLICK = "rightClick"
    DOUBLE_CLICK = "doubleClick"
    MIDDLE_CLICK = "middleClick"
    TOGGLE_DRAG = "toggleDrag"
    TOGGLE_SCROLL_MODE = "toggleScrollMode"
    TOGGLE_TRACKING = "toggleTracking"
    TOGGLE_KEYBOARD = "toggleKeyboard"
    RECENTER = "recenter"
    TASK_VIEW = "taskView"
    APP_WINDOWS = "appWindows"
    PREVIOUS_DESKTOP = "previousDesktop"
    NEXT_DESKTOP = "nextDesktop"
    BACK = "back"
    FORWARD = "forward"
    SCREENSHOT = "screenshot"

    @property
    def display_name(self) -> str:
        return {
            PointerAction.NONE: "Do nothing",
            PointerAction.LEFT_CLICK: "Left click",
            PointerAction.RIGHT_CLICK: "Right click",
            PointerAction.DOUBLE_CLICK: "Double click",
            PointerAction.MIDDLE_CLICK: "Middle click",
            PointerAction.TOGGLE_DRAG: "Start / drop drag",
            PointerAction.TOGGLE_SCROLL_MODE: "Toggle scroll mode",
            PointerAction.TOGGLE_TRACKING: "Pause / resume tracking",
            PointerAction.TOGGLE_KEYBOARD: "Toggle virtual keyboard",
            PointerAction.RECENTER: "Recenter cursor",
            PointerAction.TASK_VIEW: "Task View (Win+Tab)",
            PointerAction.APP_WINDOWS: "Switch Windows (Alt+Tab)",
            PointerAction.PREVIOUS_DESKTOP: "Previous Desktop (Ctrl+Win+Left)",
            PointerAction.NEXT_DESKTOP: "Next Desktop (Ctrl+Win+Right)",
            PointerAction.BACK: "Back (Alt+Left)",
            PointerAction.FORWARD: "Forward (Alt+Right)",
            PointerAction.SCREENSHOT: "Screenshot (Win+Shift+S)",
        }[self]

    @property
    def is_click(self) -> bool:
        return self in (
            PointerAction.LEFT_CLICK,
            PointerAction.RIGHT_CLICK,
            PointerAction.DOUBLE_CLICK,
            PointerAction.MIDDLE_CLICK,
            PointerAction.TOGGLE_DRAG,
        )

    @classmethod
    def groups(cls) -> list[tuple[str, list[PointerAction]]]:
        return [
            ("", [cls.NONE]),
            ("Mouse", [cls.LEFT_CLICK, cls.RIGHT_CLICK, cls.DOUBLE_CLICK, cls.MIDDLE_CLICK, cls.TOGGLE_DRAG]),
            ("Optikinesis", [cls.TOGGLE_SCROLL_MODE, cls.TOGGLE_TRACKING, cls.TOGGLE_KEYBOARD, cls.RECENTER]),
            ("System", [cls.TASK_VIEW, cls.APP_WINDOWS, cls.PREVIOUS_DESKTOP, cls.NEXT_DESKTOP, cls.BACK, cls.FORWARD, cls.SCREENSHOT]),
        ]


class ActionMap:
    """Trigger -> action bindings. Unknown or missing entries fall back to defaults."""

    DEFAULTS: dict[Trigger, PointerAction] = {
        Trigger.STEM_SINGLE: PointerAction.LEFT_CLICK,
        Trigger.STEM_DOUBLE: PointerAction.RIGHT_CLICK,
        Trigger.STEM_TRIPLE: PointerAction.TOGGLE_SCROLL_MODE,
        Trigger.NOD: PointerAction.LEFT_CLICK,
        Trigger.SHAKE: PointerAction.TOGGLE_TRACKING,
        Trigger.VERTICAL_SHAKE: PointerAction.TOGGLE_KEYBOARD,
        Trigger.TILT_LEFT: PointerAction.TOGGLE_SCROLL_MODE,
        Trigger.TILT_RIGHT: PointerAction.TOGGLE_SCROLL_MODE,
        Trigger.DWELL: PointerAction.LEFT_CLICK,
    }

    def __init__(self, bindings: Optional[dict[Trigger, PointerAction]] = None) -> None:
        self._bindings: dict[Trigger, PointerAction] = dict(self.DEFAULTS)
        if bindings:
            self._bindings.update(bindings)

    def __getitem__(self, trigger: Trigger) -> PointerAction:
        return self._bindings.get(trigger, self.DEFAULTS.get(trigger, PointerAction.NONE))

    def __setitem__(self, trigger: Trigger, action: PointerAction) -> None:
        self._bindings[trigger] = action

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ActionMap):
            return NotImplemented
        return all(self[t] == other[t] for t in Trigger)

    @property
    def enabled_head_gestures(self) -> set[HeadGesture]:
        result: set[HeadGesture] = set()
        for t in Trigger:
            g = t.head_gesture
            if g is not None and self[t] != PointerAction.NONE:
                result.add(g)
        return result

    def triggers_for(self, action: PointerAction) -> list[Trigger]:
        return [t for t in Trigger if self[t] == action]

    @property
    def head_gesture_can_toggle_tracking(self) -> bool:
        return any(t.head_gesture is not None for t in self.triggers_for(PointerAction.TOGGLE_TRACKING))

    @property
    def stem_can_toggle_tracking(self) -> bool:
        return any(t.is_stem for t in self.triggers_for(PointerAction.TOGGLE_TRACKING))

    def to_dict(self) -> dict[str, str]:
        return {t.value: self[t].value for t in Trigger}

    @classmethod
    def from_dict(cls, raw: Any) -> ActionMap:
        result = cls()
        if isinstance(raw, dict):
            for k, v in raw.items():
                try:
                    t = Trigger(k)
                    a = PointerAction(v)
                    result[t] = a
                except ValueError:
                    continue
        return result
