from __future__ import annotations

import ctypes
import queue
import tkinter as tk
from pathlib import Path

from .app import AppController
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
    _enable_dpi_awareness()

    root = tk.Tk()
    root.withdraw()

    ui_queue: queue.Queue = queue.Queue()

    def dispatch_ui(fn) -> None:
        ui_queue.put(fn)

    entry_script = str(Path(__file__).resolve().parent.parent / "run_optikinesis.py")
    controller = AppController(entry_script=entry_script)
    main_win = MainWindow(root, controller)
    tour_win = TourWindow(root, controller)
    tray = TrayIcon(controller, dispatch_ui)

    def _quit() -> None:
        tray.stop()
        controller.shutdown()
        root.quit()

    controller.on_state_change = lambda: dispatch_ui(tray.refresh)
    controller.on_open_settings = lambda: main_win.show()
    controller.on_open_tour = lambda: tour_win.show()
    controller.on_quit = _quit

    controller.start()

    if not controller.settings.has_completed_onboarding:
        root.after(400, tour_win.show)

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
    main()
