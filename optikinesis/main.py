from __future__ import annotations

import ctypes
import queue
import sys
import tkinter as tk
import traceback
from pathlib import Path

from .app import AppController
from .ui.assets import apply_window_icon
from .ui.keyboard_window import VirtualKeyboardWindow
from .ui.main_window import MainWindow
from .ui.tour_window import TourWindow
from .ui.tray import TrayIcon


def _enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-Monitor DPI Aware v2
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    if "--smoke-test" in sys.argv:
        import cv2
        import numpy as np
        from PIL import Image, ImageTk
        import comtypes
        assert hasattr(cv2, "CascadeClassifier"), "cv2.CascadeClassifier missing"
        assert hasattr(cv2, "goodFeaturesToTrack"), "cv2.goodFeaturesToTrack missing"
        assert hasattr(cv2, "calcOpticalFlowPyrLK"), "cv2.calcOpticalFlowPyrLK missing"
        assert hasattr(cv2, "VideoCapture"), "cv2.VideoCapture missing"
        print("SMOKE_TEST_OK")
        sys.exit(0)

    _enable_dpi_awareness()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OptiKinesis.Desktop.App.1")
    except Exception:
        pass

    # Prevent multiple instances from fighting over the same webcam
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "OptiKinesisSingleInstanceMutex")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.user32.MessageBoxW(
            0,
            "OptiKinesis is already running. Check your Windows Taskbar or System Tray.",
            "OptiKinesis",
            0x40,
        )
        return

    root = tk.Tk()
    root.title("OptiKinesis")
    apply_window_icon(root)

    tray_only = "--tray" in sys.argv
    if tray_only:
        root.withdraw()

    ui_queue: queue.Queue = queue.Queue()

    def dispatch_ui(fn) -> None:
        ui_queue.put(fn)

    entry_script = str(Path(__file__).resolve().parent.parent / "run_optikinesis.py")
    controller = AppController(entry_script=entry_script)

    def _quit() -> None:
        tray.stop()
        controller.shutdown()
        root.quit()

    main_win = MainWindow(root, controller, on_quit=_quit)
    tour_win = TourWindow(root, controller, on_complete=lambda: main_win.show("setup"))
    keyboard_win = VirtualKeyboardWindow(root, controller.synth)
    tray = TrayIcon(controller, dispatch_ui)

    controller.on_state_change = lambda: dispatch_ui(tray.refresh)
    controller.on_open_settings = lambda: main_win.show()
    controller.on_open_tour = lambda: tour_win.show()
    controller.on_toggle_keyboard = lambda: dispatch_ui(keyboard_win.toggle)
    controller.on_show_keyboard = lambda: dispatch_ui(keyboard_win.show)
    controller.on_quit = _quit

    controller.start()

    if not controller.settings.has_completed_onboarding:
        tour_win.show()
    elif not tray_only:
        main_win.show()

    def _pump_ui() -> None:
        while True:
            try:
                fn = ui_queue.get_nowait()
                fn()
            except queue.Empty:
                break
        root.after(50, _pump_ui)

    root.after(50, _pump_ui)
    try:
        root.mainloop()
    finally:
        tray.stop()
        controller.shutdown()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        err = traceback.format_exc()
        try:
            ctypes.windll.user32.MessageBoxW(0, err[:1500], "OptiKinesis Startup Error", 0x10)
        except Exception:
            pass
