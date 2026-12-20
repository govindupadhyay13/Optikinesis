from __future__ import annotations

import ctypes
import queue
import threading
import time
from ctypes import wintypes
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

SW_SHOWNOACTIVATE = 4
SW_HIDE = 0
HWND_TOPMOST = -1
SWP_NOACTIVATE = 0x0010
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_SHOWWINDOW = 0x0040
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0
WM_DESTROY = 0x0002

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
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p,
    wintypes.HDC, ctypes.c_void_p, wintypes.COLORREF, ctypes.c_void_p, wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.HANDLE, wintypes.DWORD]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]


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


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def _update_layered_pil(hwnd: wintypes.HWND, img: Image.Image, x: int, y: int) -> None:
    """Uploads an RGBA PIL image to a WS_EX_LAYERED HWND at screen position (x, y)."""
    w, h = img.size
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    # Convert RGBA -> premultiplied BGRA bottom-up/top-down DIB
    r, g, b, a = img.split()
    # Premultiply RGB by A for UpdateLayeredWindow
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes("raw", "RGBA")
    # Premultiply in Python/bytes only when needed; PIL's RGBa mode premultiplies!
    premult = img.convert("RGBa")
    pr, pg, pb, pa = premult.split()
    raw = Image.merge("RGBA", (pb, pg, pr, pa)).tobytes()

    hdc_screen = user32.GetDC(0)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = w
    bmi.bmiHeader.biHeight = -h  # top-down DIB
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0

    bits = ctypes.c_void_p()
    hbmp = gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
    if hbmp:
        ctypes.memmove(bits, raw, len(raw))
        old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

        pt_dst = POINT(x, y)
        pt_src = POINT(0, 0)
        sz = SIZE(w, h)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

        user32.UpdateLayeredWindow(
            hwnd,
            hdc_screen,
            ctypes.byref(pt_dst),
            ctypes.byref(sz),
            hdc_mem,
            ctypes.byref(pt_src),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )
        gdi32.SelectObject(hdc_mem, old_bmp)
        gdi32.DeleteObject(hbmp)

    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(0, hdc_screen)


class _OverlayThread:
    """Owns the Win32 layered overlay windows on a dedicated UI pump thread."""

    def __init__(self) -> None:
        self._cmd_q: queue.Queue[tuple] = queue.Queue()
        self._ready = threading.Event()
        self._cursor_hwnd: Optional[int] = None
        self._hud_hwnd: Optional[int] = None
        self._wndproc_ref = WNDPROC(self._wndproc)
        self._thread = threading.Thread(target=self._run, name="Optikinesis.Overlay", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    @staticmethod
    def _wndproc(hwnd, msg, wparam, lparam):
        if msg == WM_DESTROY:
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def post(self, cmd: tuple) -> None:
        self._cmd_q.put(cmd)

    def _run(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "OptikinesisOverlayClass"
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        user32.RegisterClassExW(ctypes.byref(wc))

        ex_style = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        self._cursor_hwnd = user32.CreateWindowExW(
            ex_style, cls_name, "OptikinesisCursorOverlay", WS_POPUP,
            0, 0, 72, 72, None, None, hinst, None
        )
        self._hud_hwnd = user32.CreateWindowExW(
            ex_style, cls_name, "OptikinesisHudOverlay", WS_POPUP,
            0, 0, 320, 48, None, None, hinst, None
        )
        self._ready.set()

        msg = wintypes.MSG()
        while True:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            try:
                while True:
                    cmd = self._cmd_q.get_nowait()
                    kind = cmd[0]
                    if kind == "quit":
                        if self._cursor_hwnd:
                            user32.DestroyWindow(self._cursor_hwnd)
                        if self._hud_hwnd:
                            user32.DestroyWindow(self._hud_hwnd)
                        return
                    elif kind == "cursor_draw":
                        _, img, x, y = cmd
                        if self._cursor_hwnd:
                            _update_layered_pil(self._cursor_hwnd, img, x, y)
                            user32.ShowWindow(self._cursor_hwnd, SW_SHOWNOACTIVATE)
                    elif kind == "cursor_hide":
                        if self._cursor_hwnd:
                            user32.ShowWindow(self._cursor_hwnd, SW_HIDE)
                    elif kind == "hud_draw":
                        _, img, x, y = cmd
                        if self._hud_hwnd:
                            _update_layered_pil(self._hud_hwnd, img, x, y)
                            user32.ShowWindow(self._hud_hwnd, SW_SHOWNOACTIVATE)
                    elif kind == "hud_hide":
                        if self._hud_hwnd:
                            user32.ShowWindow(self._hud_hwnd, SW_HIDE)
            except queue.Empty:
                pass
            time.sleep(0.008)


_SHARED_THREAD: Optional[_OverlayThread] = None


def _get_overlay_thread() -> _OverlayThread:
    global _SHARED_THREAD
    if _SHARED_THREAD is None:
        _SHARED_THREAD = _OverlayThread()
    return _SHARED_THREAD


class CursorOverlay:
    """Follows the cursor to draw the dwell-progress ring and click ripples."""

    SIZE = 72

    def __init__(self) -> None:
        self._visible = False
        self._pulse_until = 0.0
        self._last_progress_bucket = -1
        self._thread = _get_overlay_thread()

    def update(self, dwell_progress: Optional[float], x: float, y: float) -> None:
        now = time.perf_counter()
        pulsing = now < self._pulse_until
        show_ring = dwell_progress is not None

        if not show_ring and not pulsing:
            if self._visible:
                self._visible = False
                self._last_progress_bucket = -1
                self._thread.post(("cursor_hide",))
            return

        self._visible = True
        img = self._render(dwell_progress, pulse_frac=(self._pulse_until - now) / 0.25 if pulsing else None)
        ox = int(round(x - self.SIZE / 2))
        oy = int(round(y - self.SIZE / 2))
        self._thread.post(("cursor_draw", img, ox, oy))

    def pulse(self, x: float, y: float) -> None:
        self._pulse_until = time.perf_counter() + 0.25
        self.update(None, x, y)

    def hide(self) -> None:
        if self._visible:
            self._visible = False
            self._pulse_until = 0.0
            self._thread.post(("cursor_hide",))

    @classmethod
    def _render(cls, progress: Optional[float], pulse_frac: Optional[float]) -> Image.Image:
        scale = 2
        sz = cls.SIZE * scale
        img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        if progress is not None:
            p = min(max(progress, 0.0), 1.0)
            pad = 18 * scale
            bbox = (pad, pad, sz - pad, sz - pad)
            draw.ellipse(bbox, outline=(0, 0, 0, 75), width=4 * scale)
            start_deg = -90.0
            end_deg = start_deg + 360.0 * p
            if p > 0.01:
                draw.arc(bbox, start=start_deg, end=end_deg, fill=(10, 132, 255, 240), width=4 * scale)

        if pulse_frac is not None and pulse_frac > 0:
            t = 1.0 - min(max(pulse_frac, 0.0), 1.0)
            inset = int((22 - t * 14) * scale)
            alpha_fill = int(70 * (1.0 - t))
            alpha_stroke = int(220 * (1.0 - t))
            bbox = (inset, inset, sz - inset, sz - inset)
            draw.ellipse(
                bbox,
                fill=(10, 132, 255, alpha_fill),
                outline=(10, 132, 255, alpha_stroke),
                width=2 * scale,
            )

        return img.resize((cls.SIZE, cls.SIZE), Image.Resampling.LANCZOS)


class HUDController:
    """Small translucent toast at the bottom of the screen."""

    def __init__(self, screen_geometry=None) -> None:
        self._screens = screen_geometry
        self._thread = _get_overlay_thread()
        self._hide_timer: Optional[threading.Timer] = None
        try:
            self._font = ImageFont.truetype("segoeui.ttf", 14)
        except Exception:
            self._font = ImageFont.load_default()

    def show(self, text: str, x: float | None = None, y: float | None = None) -> None:
        if self._hide_timer is not None:
            self._hide_timer.cancel()

        img = self._render(text)
        w, h = img.size

        if self._screens is not None and x is not None and y is not None:
            r = self._screens.display_containing(x, y)
            px = int(round(r.mid_x - w / 2))
            py = int(round(r.bottom - 110 - h / 2))
        else:
            sw = user32.GetSystemMetrics(0) or 1920
            sh = user32.GetSystemMetrics(1) or 1080
            px = int(round(sw / 2 - w / 2))
            py = int(round(sh - 120 - h / 2))

        self._thread.post(("hud_draw", img, px, py))
        self._hide_timer = threading.Timer(1.4, self._hide)
        self._hide_timer.daemon = True
        self._hide_timer.start()

    def _hide(self) -> None:
        self._thread.post(("hud_hide",))

    def _render(self, text: str) -> Image.Image:
        dummy = Image.new("RGBA", (10, 10))
        d = ImageDraw.Draw(dummy)
        bbox = d.textbbox((0, 0), text, font=self._font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        w = min(460, max(180, tw + 52))
        h = 42
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            (0, 0, w - 1, h - 1),
            radius=12,
            fill=(28, 30, 36, 225),
            outline=(255, 255, 255, 40),
            width=1,
        )
        # Accent dot
        draw.ellipse((14, h // 2 - 4, 22, h // 2 + 4), fill=(10, 132, 255, 255))
        draw.text((32, (h - th) // 2 - 2), text, font=self._font, fill=(245, 247, 250, 255))
        return img
