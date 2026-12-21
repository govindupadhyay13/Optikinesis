"""Pure, deterministic core logic: pointer math, gesture & dwell detection, settings."""

from .actions import ActionMap, PointerAction, Trigger
from .gestures import DwellDetector, DwellUpdate, GestureDetector, GestureEvent, HeadGesture
from .math_utils import AngleMath, Vec2
from .motion import AngularRates, MotionDifferentiator, MotionSample
from .pointer import CursorHistory, PointerMapper, PointerSmoother, ScrollMapper
from .predictor import WordPredictor
from .settings import AppSettings, DwellSettings, GestureSettings, PointerSettings

__all__ = [
    "ActionMap",
    "AngleMath",
    "AngularRates",
    "AppSettings",
    "CursorHistory",
    "DwellDetector",
    "DwellSettings",
    "DwellUpdate",
    "GestureDetector",
    "GestureEvent",
    "GestureSettings",
    "HeadGesture",
    "MotionDifferentiator",
    "MotionSample",
    "PointerAction",
    "PointerMapper",
    "PointerSettings",
    "PointerSmoother",
    "ScrollMapper",
    "Trigger",
    "Vec2",
    "WordPredictor",
]
