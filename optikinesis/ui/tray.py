from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Optional

from PIL import Image, ImageDraw

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
shell32 = ctypes.windll.shell32
kernel32 = ctypes.windll.kernel32

WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_COMMAND = 0x0111
WM_DESTROY = 0x0002
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
MF_CHECKED = 0x00000008
TPM_RIGHTALIGN = 0x0008
TPM_BOTTOMALIGN = 0x0020
TPM_RETURNCMD = 0x0100

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
user32.DestroyMenu.argtypes = [wintypes.HMENU]
gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
gdi32.CreateBitmap.restype = wintypes.HBITMAP
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
user32.CreateIconIndirect.restype = wintypes.HICON


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def _create_hicon(active: bool) -> int:
    sz = 32
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Crisp white rounded-square background with subtle blue border
    d.rounded_rectangle((1, 1, sz - 2, sz - 2), radius=8, fill=(255, 255, 255, 255), outline=(210, 226, 250, 255), width=1)
    blue = (10, 102, 255, 255) if active else (130, 142, 160, 255)
    # Eye/cursor emblem
    d.arc((5, 7, 27, 23), start=195, end=345, fill=blue, width=2)
    d.arc((5, 9, 27, 25), start=15, end=165, fill=blue, width=2)
    d.ellipse((12, 12, 20, 20), fill=blue)
    # Status dot
    dot = (48, 209, 88, 255) if active else (160, 168, 180, 255)
    d.ellipse((23, 23, 30, 30), fill=dot, outline=(255, 255, 255, 255), width=1)

    r, g, b, a = img.split()
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
    hbm_color = gdi32.CreateBitmap(sz, sz, 1, 32, bgra)
    hbm_mask = gdi32.CreateBitmap(sz, sz, 1, 1, None)
    ii = ICONINFO(fIcon=True, xHotspot=0, yHotspot=0, hbmMask=hbm_mask, hbmColor=hbm_color)
    hicon = user32.CreateIconIndirect(ctypes.byref(ii))
    gdi32.DeleteObject(hbm_color)
    gdi32.DeleteObject(hbm_mask)
    return hicon


class TrayIcon:
    """Native Windows system tray icon with status and quick-action menu."""

    ID_TOGGLE = 1001
    ID_POINTER = 1002
    ID_SCROLL = 1003
    ID_DWELL = 1004
    ID_RECENTER = 1005
    ID_KEYBOARD = 1009
    ID_SETTINGS = 1006
    ID_TOUR = 1007
    ID_QUIT = 1008

    def __init__(self, controller, dispatch_ui: Callable[[Callable[[], None]], None]) -> None:
        self.controller = controller
        self.dispatch_ui = dispatch_ui
        self._hwnd: Optional[int] = None
        self._hicon_active = _create_hicon(True)
        self._hicon_paused = _create_hicon(False)
        self._wndproc_ref = WNDPROC(self._wndproc)
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="Optikinesis.Tray", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def refresh(self) -> None:
        if not self._hwnd:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_ICON | NIF_TIP
        nid.hIcon = self._hicon_active if self.controller.tracking_enabled else self._hicon_paused
        tip = f"Optikinesis — {self.controller.status_text}"[:127]
        nid.szTip = tip
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def stop(self) -> None:
        if self._hwnd:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self._hwnd
            nid.uID = 1
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
            user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)

    def _run(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "OptikinesisTrayClass"
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        user32.RegisterClassExW(ctypes.byref(wc))

        self._hwnd = user32.CreateWindowExW(0, cls_name, "OptikinesisTray", 0, 0, 0, 0, 0, None, None, hinst, None)
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self._hicon_active
        nid.szTip = "Optikinesis"
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        self._ready.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAYICON:
            if lparam in (WM_LBUTTONUP, WM_RBUTTONUP):
                self._show_menu(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self, hwnd: int) -> None:
        from ..app import TrackingMode

        hmenu = user32.CreatePopupMenu()
        c = self.controller
        user32.AppendMenuW(hmenu, MF_STRING | (MF_CHECKED if c.tracking_enabled else 0), self.ID_TOGGLE, f"Head tracking ({c.status_text})")
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING | (MF_CHECKED if c.mode == TrackingMode.POINTER else 0), self.ID_POINTER, "Pointer mode")
        user32.AppendMenuW(hmenu, MF_STRING | (MF_CHECKED if c.mode == TrackingMode.SCROLL else 0), self.ID_SCROLL, "Scroll mode")
        user32.AppendMenuW(hmenu, MF_STRING | (MF_CHECKED if c.settings.dwell.enabled else 0), self.ID_DWELL, "Hover click")
        user32.AppendMenuW(hmenu, MF_STRING, self.ID_RECENTER, "Recenter cursor (Ctrl+Alt+C)")
        user32.AppendMenuW(hmenu, MF_STRING, self.ID_KEYBOARD, "Virtual keyboard (Ctrl+Alt+K)")
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING, self.ID_SETTINGS, "Settings...")
        user32.AppendMenuW(hmenu, MF_STRING, self.ID_TOUR, "Guided tour...")
        user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(hmenu, MF_STRING, self.ID_QUIT, "Quit")

        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(hwnd)
        cmd = user32.TrackPopupMenu(hmenu, TPM_RIGHTALIGN | TPM_BOTTOMALIGN | TPM_RETURNCMD, pt.x, pt.y, 0, hwnd, None)
        user32.DestroyMenu(hmenu)

        if cmd == self.ID_TOGGLE:
            c.toggle_tracking()
        elif cmd == self.ID_POINTER:
            c.set_mode(TrackingMode.POINTER)
        elif cmd == self.ID_SCROLL:
            c.set_mode(TrackingMode.SCROLL)
        elif cmd == self.ID_DWELL:
            c.settings.dwell.enabled = not c.settings.dwell.enabled
            c.save_settings()
        elif cmd == self.ID_RECENTER:
            c.recenter_now()
        elif cmd == self.ID_KEYBOARD and c.on_toggle_keyboard:
            self.dispatch_ui(c.on_toggle_keyboard)
        elif cmd == self.ID_SETTINGS and c.on_open_settings:
            self.dispatch_ui(c.on_open_settings)
        elif cmd == self.ID_TOUR and c.on_open_tour:
            self.dispatch_ui(c.on_open_tour)
        elif cmd == self.ID_QUIT and c.on_quit:
            self.dispatch_ui(c.on_quit)
