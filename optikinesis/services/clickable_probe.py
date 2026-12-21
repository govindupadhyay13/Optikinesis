from __future__ import annotations

import ctypes
import os
import queue
import tempfile
import threading
from ctypes import wintypes
from typing import Callable

user32 = ctypes.windll.user32

# Windows UI Automation ControlType IDs
UIA_BUTTON = 50000
UIA_CHECKBOX = 50002
UIA_COMBOBOX = 50003
UIA_EDIT = 50004
UIA_HYPERLINK = 50005
UIA_LISTITEM = 50007
UIA_MENUBAR = 50010
UIA_MENUITEM = 50011
UIA_RADIOBUTTON = 50013
UIA_TABITEM = 50019
UIA_TREEITEM = 50024
UIA_DOCUMENT = 50030
UIA_SPLITBUTTON = 50031
UIA_WINDOW = 50032
UIA_PANE = 50033

CLICKABLE_TYPES = {
    UIA_BUTTON,
    UIA_HYPERLINK,
    UIA_MENUITEM,
    UIA_MENUBAR,
    UIA_CHECKBOX,
    UIA_RADIOBUTTON,
    UIA_COMBOBOX,
    UIA_EDIT,
    UIA_TABITEM,
    UIA_SPLITBUTTON,
}

COMPACT_CLICKABLE_TYPES = {UIA_LISTITEM, UIA_TREEITEM}
BOUNDARY_TYPES = {UIA_WINDOW, UIA_DOCUMENT}


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _CURSORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hCursor", wintypes.HANDLE),
        ("ptScreenPos", _POINT),
    ]


_IDC_IBEAM = 32513
_IDC_HAND = 32649
_IBEAM_CURSOR = user32.LoadCursorW(0, _IDC_IBEAM)
_HAND_CURSOR = user32.LoadCursorW(0, _IDC_HAND)


def cursor_looks_clickable() -> bool:
    """True when the system cursor is the pointing hand (links, custom web buttons)."""
    ci = _CURSORINFO()
    ci.cbSize = ctypes.sizeof(_CURSORINFO)
    if user32.GetCursorInfo(ctypes.byref(ci)):
        return bool(_HAND_CURSOR and ci.hCursor == _HAND_CURSOR)
    return False


def cursor_looks_text() -> bool:
    """True when the system cursor is the I-beam text cursor (any input/search/editor)."""
    ci = _CURSORINFO()
    ci.cbSize = ctypes.sizeof(_CURSORINFO)
    if user32.GetCursorInfo(ctypes.byref(ci)):
        return bool(_IBEAM_CURSOR and ci.hCursor == _IBEAM_CURSOR)
    return False


TEXT_INPUT_TYPES = {UIA_EDIT, UIA_COMBOBOX}


class ClickableProbe:
    """Asynchronously checks whether the UI element under (x, y) is clickable or a text box."""

    def __init__(self) -> None:
        self._own_pid = os.getpid()
        self._queue: queue.Queue[tuple[str, float, float, Callable[[bool], None]]] = queue.Queue(maxsize=6)
        self._thread = threading.Thread(target=self._worker, name="Optikinesis.ClickableProbe", daemon=True)
        self._thread.start()

    def check(self, x: float, y: float, callback: Callable[[bool], None]) -> None:
        self._enqueue("clickable", x, y, callback)

    def check_text_input(self, x: float, y: float, callback: Callable[[bool], None]) -> None:
        self._enqueue("text_input", x, y, callback)

    def _enqueue(self, kind: str, x: float, y: float, callback: Callable[[bool], None]) -> None:
        # Drop stale pending probes if full
        while self._queue.full():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        try:
            self._queue.put_nowait((kind, x, y, callback))
        except queue.Full:
            pass

    def _worker(self) -> None:
        uia = None
        walker = None
        try:
            import comtypes
            import comtypes.client

            comtypes.CoInitialize()
            comtypes.client.gen_dir = tempfile.gettempdir()
            uia_mod = comtypes.client.GetModule("UIAutomationCore.dll")
            uia = comtypes.client.CreateObject(
                "{ff48dba4-60ef-4201-aa87-54103eef594e}",
                interface=uia_mod.IUIAutomation,
            )
            walker = uia.ControlViewWalker
        except Exception:
            uia = None
            walker = None

        while True:
            kind, x, y, cb = self._queue.get()
            if kind == "text_input":
                verdict = self._probe_text_input(uia, walker, x, y)
            else:
                verdict = self._probe_point(uia, walker, x, y)
                if verdict is None:
                    verdict = True if uia is None else cursor_looks_clickable()
            try:
                cb(bool(verdict))
            except Exception:
                pass

    def _probe_text_input(self, uia, walker, x: float, y: float) -> bool:
        from .diagnostics import log

        ibeam = cursor_looks_text()
        if ibeam:
            log.info("Text field detected via I-beam cursor at (%d, %d)", int(x), int(y))
            return True
        if uia is None or walker is None:
            return False
        try:
            pt = _POINT(int(round(x)), int(round(y)))
            el = uia.ElementFromPoint(pt)
            if el is None or el.CurrentProcessId == self._own_pid:
                return False
            for _ in range(4):
                ctype = el.CurrentControlType
                if ctype in TEXT_INPUT_TYPES:
                    log.info("Text field detected via UIA (%s) at (%d, %d)", ctype, int(x), int(y))
                    return True
                if ctype == UIA_DOCUMENT:
                    # Check if editable document / contenteditable box
                    try:
                        if el.CurrentIsKeyboardFocusable:
                            log.info("Text field detected via focusable Document at (%d, %d)", int(x), int(y))
                            return True
                    except Exception:
                        pass
                    break
                if ctype == UIA_WINDOW:
                    break
                parent = walker.GetParentElement(el)
                if parent is None:
                    break
                el = parent
            return False
        except Exception:
            return False

    def _probe_point(self, uia, walker, x: float, y: float) -> bool | None:
        if uia is None or walker is None:
            return None
        try:
            pt = _POINT(int(round(x)), int(round(y)))
            el = uia.ElementFromPoint(pt)
            if el is None:
                return None
            if el.CurrentProcessId == self._own_pid:
                # Allow clicking inside our own interactive UI windows
                return True

            for depth in range(6):
                ctype = el.CurrentControlType
                if ctype in BOUNDARY_TYPES:
                    break
                if ctype in CLICKABLE_TYPES:
                    return True
                if depth <= 3 and ctype in COMPACT_CLICKABLE_TYPES and self._is_compact(el):
                    return True
                if depth <= 2 and ctype == UIA_PANE and self._is_compact(el) and cursor_looks_clickable():
                    return True
                if depth <= 1 and cursor_looks_text():
                    return True
                parent = walker.GetParentElement(el)
                if parent is None:
                    break
                el = parent
            return False
        except Exception:
            return None

    @staticmethod
    def _is_compact(el) -> bool:
        try:
            r = el.CurrentBoundingRectangle
            w = r.right - r.left
            h = r.bottom - r.top
            return 0 < w <= 600 and 0 < h <= 240 and (w * h) <= 90_000
        except Exception:
            return False
