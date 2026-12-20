from __future__ import annotations

import tkinter as tk

from ..app import AppController
from ..core.actions import Trigger

BG = "#14161A"
STAGE_BG = "#1B1E24"
CARD_BG = "#1F232B"
FG = "#F3F5F8"
MUTED = "#9CA3AF"
ACCENT = "#0A84FF"
GOOD = "#30D158"


class TourWindow:
    """First-run guided tour with live head visualizer and automatic nod calibration."""

    STEPS = ["welcome", "setup", "tryit", "done"]

    def __init__(self, root: tk.Tk, controller: AppController) -> None:
        self.root = root
        self.controller = controller
        self.win: tk.Toplevel | None = None
        self.step_idx = 0
        self.tried_it = False
        self._last_trigger_ts = 0.0

    def show(self) -> None:
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            return

        win = tk.Toplevel(self.root)
        win.title("Welcome to Optikinesis")
        win.geometry("860x540")
        win.resizable(False, False)
        win.configure(bg=BG)
        win.protocol("WM_DELETE_WINDOW", self._close)
        self.win = win

        self.stage = tk.Canvas(win, width=300, height=540, bg=STAGE_BG, highlightthickness=0)
        self.stage.pack(side="left", fill="y")

        right = tk.Frame(win, bg=BG, padx=32, pady=28)
        right.pack(side="right", fill="both", expand=True)

        self.eyebrow = tk.Label(right, text="", bg=BG, fg=ACCENT, font=("Segoe UI", 10, "bold"))
        self.eyebrow.pack(anchor="w")
        self.title_lbl = tk.Label(right, text="", bg=BG, fg=FG, font=("Segoe UI", 20, "bold"), wraplength=480, justify="left")
        self.title_lbl.pack(anchor="w", pady=(6, 12))
        self.body_frame = tk.Frame(right, bg=BG)
        self.body_frame.pack(fill="both", expand=True)

        footer = tk.Frame(right, bg=BG)
        footer.pack(fill="x", pady=(16, 0))
        self.back_btn = tk.Button(footer, text="Back", bg=BG, fg=MUTED, bd=0, cursor="hand2", command=lambda: self._go(-1))
        self.back_btn.pack(side="left")
        self.skip_btn = tk.Button(footer, text="Skip tour", bg=BG, fg=MUTED, bd=0, cursor="hand2", command=self._finish)
        self.skip_btn.pack(side="left", padx=16)
        self.next_btn = tk.Button(
            footer, text="Continue", bg=ACCENT, fg="white", bd=0, padx=18, pady=8,
            font=("Segoe UI", 10, "bold"), cursor="hand2", command=self._next,
        )
        self.next_btn.pack(side="right")

        self._render()
        self._tick()

    def _close(self) -> None:
        self.controller.end_nod_calibration()
        if self.win is not None:
            self.win.destroy()
            self.win = None

    def _go(self, delta: int) -> None:
        self.step_idx = max(0, min(len(self.STEPS) - 1, self.step_idx + delta))
        self._render()

    def _next(self) -> None:
        if self.step_idx >= len(self.STEPS) - 1:
            self._finish()
        else:
            self._go(1)

    def _finish(self) -> None:
        self.controller.end_nod_calibration()
        self.controller.complete_onboarding()
        self._close()

    def _render(self) -> None:
        step = self.STEPS[self.step_idx]
        for w in self.body_frame.winfo_children():
            w.destroy()

        if step == "tryit":
            self.controller.begin_nod_calibration()
        else:
            self.controller.end_nod_calibration()

        self.back_btn.configure(state="normal" if self.step_idx > 0 else "disabled")
        self.next_btn.configure(text="Start Using Optikinesis" if step == "done" else "Continue")

        if step == "welcome":
            self.eyebrow.configure(text="WELCOME")
            self.title_lbl.configure(text="Turn your head to point.\nHands-free on Windows.")
            tk.Label(
                self.body_frame,
                text=(
                    "Optikinesis turns smooth head movement into a responsive pointer across all your displays.\n\n"
                    "• Works with your Webcam (MediaPipe 3D pose) right out of the box\n"
                    "• Also supports AirPods via an OpenTrack UDP bridge on port 4242\n"
                    "• Hover on buttons to click, or nod to click where you were pointing"
                ),
                bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", wraplength=480,
            ).pack(anchor="w", pady=8)

        elif step == "setup":
            self.eyebrow.configure(text="STEP 1 OF 3")
            self.title_lbl.configure(text="Motion source ready")
            src_lbl = (
                "Webcam Head Tracking + OpenTrack UDP (port 4242)"
                if self.controller.webcam.is_available
                else "OpenTrack / AirPods UDP Bridge (port 4242)"
            )
            tk.Label(
                self.body_frame,
                text=f"Active mode: {src_lbl}\n\nMove your head slightly — you should see the live orientation orb on the left mirror your movement.",
                bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", wraplength=480,
            ).pack(anchor="w", pady=8)

        elif step == "tryit":
            self.eyebrow.configure(text="STEP 2 OF 3")
            self.title_lbl.configure(text="Try it once for real")
            tk.Label(
                self.body_frame,
                text="Point at the button below with your head and rest to hover-click, or nod once. We'll tune your nod threshold automatically.",
                bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", wraplength=480,
            ).pack(anchor="w", pady=(8, 18))

            self.target_btn = tk.Button(
                self.body_frame,
                text="Clicked! Great job!" if self.tried_it else "Point here & Hover or Nod",
                bg=GOOD if self.tried_it else ACCENT,
                fg="white",
                bd=0,
                padx=24,
                pady=14,
                font=("Segoe UI", 12, "bold"),
                cursor="hand2",
                command=self._on_try_clicked,
            )
            self.target_btn.pack(anchor="w")

        elif step == "done":
            self.eyebrow.configure(text="STEP 3 OF 3 · ALL SET")
            self.title_lbl.configure(text="Quick cheat sheet")
            rows = [
                ("Turn head", "Move the pointer"),
                ("Rest on button", "Hover click (smart clickable-only)"),
                ("Nod", "Left click at pre-nod spot"),
                ("Shake head", "Pause / resume tracking"),
                ("Stem 1× / 2× / 3×", "Left click / Right click / Scroll mode"),
                ("Ctrl+Alt+T / S / C / D", "Pause / Scroll / Recenter / Drag"),
            ]
            for left, right in rows:
                r = tk.Frame(self.body_frame, bg=CARD_BG, padx=12, pady=6)
                r.pack(fill="x", pady=3)
                tk.Label(r, text=left, bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(side="left")
                tk.Label(r, text=right, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="right")

    def _on_try_clicked(self) -> None:
        self.tried_it = True
        if hasattr(self, "target_btn") and self.target_btn.winfo_exists():
            self.target_btn.configure(text="Clicked! Great job!", bg=GOOD)

    def _tick(self) -> None:
        if self.win is None or not self.win.winfo_exists():
            return

        # Detect nod/dwell during Try It step
        ev = self.controller.last_trigger_event
        if ev is not None and ev.timestamp > self._last_trigger_ts:
            self._last_trigger_ts = ev.timestamp
            if self.STEPS[self.step_idx] == "tryit" and ev.trigger in (Trigger.NOD, Trigger.DWELL):
                self._on_try_clicked()

        # Draw live head orientation orb on the stage canvas
        self.stage.delete("all")
        cx, cy = 150, 250
        lr = self.controller.live
        dx = max(-55.0, min(55.0, -lr.yaw * 1.5)) if lr.has_data else 0.0
        dy = max(-55.0, min(55.0, -lr.pitch * 1.5)) if lr.has_data else 0.0

        self.stage.create_oval(cx - 80, cy - 80, cx + 80, cy + 80, outline="#2D323B", width=2)
        self.stage.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill="#4B5563", outline="")
        ox, oy = cx + dx, cy + dy
        color = GOOD if lr.has_data else "#6B7280"
        self.stage.create_oval(ox - 24, oy - 24, ox + 24, oy + 24, fill=color, outline="")
        status = "Head motion live" if lr.has_data else "Waiting for motion..."
        self.stage.create_text(cx, cy + 120, text=status, fill=MUTED, font=("Segoe UI", 10))

        self.win.after(50, self._tick)
