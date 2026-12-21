from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Iterable

user32 = ctypes.windll.user32

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

# Virtual key codes
VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_LWIN = 0x5B
VK_S = 0x53

EXTENDED_VKS = {VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN, VK_LWIN}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class EventSynthesizer:
    """Posts synthetic mouse, scroll, and keyboard events using Win32 SendInput."""

    is_trusted: bool = True

    def __init__(self) -> None:
        self.is_left_button_down: bool = False

    def current_location(self) -> tuple[float, float]:
        pt = POINT()
        if user32.GetCursorPos(ctypes.byref(pt)):
            return (float(pt.x), float(pt.y))
        return (0.0, 0.0)

    def move(self, x: float, y: float) -> None:
        user32.SetCursorPos(int(round(x)), int(round(y)))

    def click(self, button: str, x: float, y: float, count: int = 1) -> None:
        self.move(x, y)
        if button == "left":
            down_flag, up_flag = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
        elif button == "right":
            down_flag, up_flag = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
        else:
            down_flag, up_flag = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP

        for i in range(max(1, count)):
            self._send_mouse(down_flag)
            time.sleep(0.025)
            self._send_mouse(up_flag)
            if i + 1 < count:
                time.sleep(0.05)

    def left_down(self, x: float, y: float) -> None:
        if self.is_left_button_down:
            return
        self.move(x, y)
        self._send_mouse(MOUSEEVENTF_LEFTDOWN)
        self.is_left_button_down = True

    def left_up(self, x: float, y: float) -> None:
        if not self.is_left_button_down:
            return
        self.move(x, y)
        self._send_mouse(MOUSEEVENTF_LEFTUP)
        self.is_left_button_down = False

    def scroll(self, vertical: int, horizontal: int) -> None:
        # Windows WHEEL_DELTA is 120 per notch; gentle multiplier for controlled scrolling.
        if vertical != 0:
            self._send_mouse(MOUSEEVENTF_WHEEL, data=int(vertical * 2))
        if horizontal != 0:
            self._send_mouse(MOUSEEVENTF_HWHEEL, data=int(-horizontal * 2))

    def key_combo(self, keys: Iterable[int]) -> None:
        """Presses all keys in order, then releases them in reverse order."""
        key_list = list(keys)
        inputs: list[INPUT] = []
        for vk in key_list:
            flags = KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0
            inputs.append(self._make_key_input(vk, flags))
        for vk in reversed(key_list):
            flags = KEYEVENTF_KEYUP | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0)
            inputs.append(self._make_key_input(vk, flags))
        if inputs:
            arr = (INPUT * len(inputs))(*inputs)
            user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def send_unicode_text(self, text: str) -> None:
        """Types Unicode characters directly into the currently focused Windows app."""
        if not text:
            return
        inputs: list[INPUT] = []
        for ch in text:
            code = ord(ch)
            inputs.append(
                INPUT(
                    type=INPUT_KEYBOARD,
                    union=_INPUT_UNION(
                        ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
                    ),
                )
            )
            inputs.append(
                INPUT(
                    type=INPUT_KEYBOARD,
                    union=_INPUT_UNION(
                        ki=KEYBDINPUT(
                            wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0
                        )
                    ),
                )
            )
        arr = (INPUT * len(inputs))(*inputs)
        user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def send_vk(self, vk: int) -> None:
        self.key_combo((vk,))

    @staticmethod
    def _send_mouse(flags: int, data: int = 0) -> None:
        inp = INPUT(
            type=INPUT_MOUSE,
            union=_INPUT_UNION(
                mi=MOUSEINPUT(
                    dx=0,
                    dy=0,
                    mouseData=ctypes.c_ulong(data & 0xFFFFFFFF).value,
                    dwFlags=flags,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    @staticmethod
    def _make_key_input(vk: int, flags: int) -> INPUT:
        return INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(
                ki=KEYBDINPUT(
                    wVk=vk,
                    wScan=0,
                    dwFlags=flags,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
