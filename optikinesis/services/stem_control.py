from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional

from ..core.actions import Trigger

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_QUIT = 0x0012

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
LLKHF_INJECTED = 0x00000010

HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class StemControlService:
    """Captures AirPods stem presses (AVRCP media keys) and tracks keyboard typing activity."""

    DEBOUNCE: float = 0.3

    def __init__(self) -> None:
        self.on_press: Optional[Callable[[Trigger], None]] = None
        self.is_active: bool = False
        self.consume_media_keys: bool = True
        self.last_key_time: float = 0.0

        self._last_single_press: float = 0.0
        self._hook_thread: Optional[threading.Thread] = None
        self._hook_tid: Optional[int] = None
        self._hook_handle: Optional[int] = None
        self._hook_proc_ref = HOOKPROC(self._ll_keyboard_proc)
        self._ready = threading.Event()

    def start(self) -> None:
        if self.is_active:
            return
        self.is_active = True
        self._ensure_hook_running()

    def stop(self) -> None:
        self.is_active = False

    def shutdown(self) -> None:
        self.is_active = False
        if self._hook_tid is not None:
            user32.PostThreadMessageW(self._hook_tid, WM_QUIT, 0, 0)
        if self._hook_thread is not None and self._hook_thread.is_alive():
            self._hook_thread.join(timeout=1.0)
        self._hook_thread = None
        self._hook_tid = None

    def ensure_typing_monitor(self) -> None:
        self._ensure_hook_running()

    def _ensure_hook_running(self) -> None:
        if self._hook_thread is not None and self._hook_thread.is_alive():
            return
        self._ready.clear()
        self._hook_thread = threading.Thread(target=self._run_hook, name="Optikinesis.MediaHook", daemon=True)
        self._hook_thread.start()
        self._ready.wait(timeout=2.0)

    def _run_hook(self) -> None:
        self._hook_tid = kernel32.GetCurrentThreadId()
        self._hook_handle = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc_ref, None, 0)
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        if self._hook_handle:
            user32.UnhookWindowsHookEx(self._hook_handle)
            self._hook_handle = None

    def _ll_keyboard_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code >= 0 and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
            kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            vk = int(kb.vkCode)
            injected = bool(kb.flags & LLKHF_INJECTED)

            if vk in (VK_MEDIA_PLAY_PAUSE, VK_MEDIA_NEXT_TRACK, VK_MEDIA_PREV_TRACK):
                if self.is_active:
                    trigger = {
                        VK_MEDIA_PLAY_PAUSE: Trigger.STEM_SINGLE,
                        VK_MEDIA_NEXT_TRACK: Trigger.STEM_DOUBLE,
                        VK_MEDIA_PREV_TRACK: Trigger.STEM_TRIPLE,
                    }[vk]
                    self._handle_trigger(trigger)
                    if self.consume_media_keys:
                        return 1
            elif not injected:
                self.last_key_time = time.perf_counter()

        return user32.CallNextHookEx(self._hook_handle, n_code, w_param, l_param)

    def _handle_trigger(self, trigger: Trigger) -> None:
        if trigger == Trigger.STEM_SINGLE:
            now = time.perf_counter()
            if now - self._last_single_press <= self.DEBOUNCE:
                return
            self._last_single_press = now
        if self.on_press is not None:
            try:
                self.on_press(trigger)
            except Exception:
                pass
