from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012


@dataclass(frozen=True)
class HotKeySpec:
    id: int
    vk: int
    display: str
    description: str


HOTKEY_TOGGLE_TRACKING = HotKeySpec(1, ord("T"), "Ctrl+Alt+T", "Pause / resume head tracking")
HOTKEY_SCROLL_MODE = HotKeySpec(2, ord("S"), "Ctrl+Alt+S", "Toggle scroll mode")
HOTKEY_RECENTER = HotKeySpec(3, ord("C"), "Ctrl+Alt+C", "Recenter cursor on screen")
HOTKEY_DRAG = HotKeySpec(4, ord("D"), "Ctrl+Alt+D", "Start / drop a drag")
HOTKEY_KEYBOARD = HotKeySpec(5, ord("K"), "Ctrl+Alt+K", "Show / hide virtual keyboard")

ALL_HOTKEYS = [HOTKEY_TOGGLE_TRACKING, HOTKEY_SCROLL_MODE, HOTKEY_RECENTER, HOTKEY_DRAG, HOTKEY_KEYBOARD]


class HotKeyManager:
    """System-wide global hotkeys via Win32 RegisterHotKey."""

    def __init__(self) -> None:
        self._handlers: dict[int, Callable[[], None]] = {}
        self._specs: list[HotKeySpec] = []
        self._thread: threading.Thread | None = None
        self._tid: int | None = None
        self._ready = threading.Event()

    def register_all(self, bindings: list[tuple[HotKeySpec, Callable[[], None]]]) -> None:
        self.unregister_all()
        self._specs = [spec for spec, _ in bindings]
        self._handlers = {spec.id: fn for spec, fn in bindings}
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="Optikinesis.HotKeys", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def unregister_all(self) -> None:
        if self._tid is not None:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._tid = None
        self._handlers.clear()
        self._specs.clear()

    def _run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        mods = MOD_CONTROL | MOD_ALT | MOD_NOREPEAT
        registered_ids: list[int] = []
        for spec in self._specs:
            if user32.RegisterHotKey(None, spec.id, mods, spec.vk):
                registered_ids.append(spec.id)
        self._ready.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                fn = self._handlers.get(int(msg.wParam))
                if fn is not None:
                    try:
                        fn()
                    except Exception:
                        pass
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        for hid in registered_ids:
            user32.UnregisterHotKey(None, hid)
