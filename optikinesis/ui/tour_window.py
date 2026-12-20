from __future__ import annotations

import tkinter as tk
from PIL import Image, ImageTk

from ..app import AppController
from ..core.actions import Trigger
from .assets import apply_window_icon, asset_path

BG = "#FFFFFF"
STAGE_BG = "#F4F8FF"
CARD_BG = "#F4F8FF"
BORDER = "#DCE7FA"
FG = "#0A192F"
MUTED = "#526480"
ACCENT = "#0A66FF"
GOOD = "#16A34A"
WARN = "#D97706"


class TourWindow:
    """5-step onboarding wizard: Welcome -> Permissions -> Rules -> Try It -> Ready."""

    STEPS = ["welcome", "permissions", "rules", "tryit", "done"]

    def __init__(self, root: tk.Tk, controller: AppController) -> None:
        self.root = root
        self.controller = controller
        self.win: tk.Toplevel | None = None
        self.step_idx = 0
        self.tried_it = False
        self._last_trigger_ts = 0.0
        self._perm_status = ""
        self._perm_ok = controller.permissions_granted
        self._logo_photo: ImageTk.PhotoImage | None = None

    def show(self) -> None:
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            return

        win = tk.Toplevel(self.root)
        win.title("Welcome to OptiKinesis")
        apply_window_icon(win)
        win.geometry("920x590")
        win.resizable(False, False)
        win.configure(bg=BG)
        win.protocol("WM_DELETE_WINDOW", self._close)
        self.win = win

        self.stage = tk.Canvas(win, width=300, height=590, bg=STAGE_BG, highlightthickness=0)
        self.stage.pack(side="left", fill="y")

        right = tk.Frame(win, bg=BG, padx=36, pady=28)
        right.pack(side="right", fill="both", expand=True)

        self.eyebrow = tk.Label(right, text="", bg=BG, fg=ACCENT, font=("Segoe UI", 10, "bold"))
        self.eyebrow.pack(anchor="w")
        self.title_lbl = tk.Label(
            right, text="", bg=BG, fg=FG, font=("Segoe UI", 20, "bold"), wraplength=520, justify="left"
        )
        self.title_lbl.pack(anchor="w", pady=(6, 12))
        self.body_frame = tk.Frame(right, bg=BG)
        self.body_frame.pack(fill="both", expand=True)

        footer = tk.Frame(right, bg=BG)
        footer.pack(fill="x", pady=(16, 0))
        self.back_btn = tk.Button(
            footer, text="Back", bg=BG, fg=MUTED, bd=0, font=("Segoe UI", 10), cursor="hand2",
            command=lambda: self._go(-1),
        )
        self.back_btn.pack(side="left")
        self.skip_btn = tk.Button(
            footer, text="Skip setup", bg=BG, fg=MUTED, bd=0, font=("Segoe UI", 10), cursor="hand2",
            command=self._finish,
        )
        self.skip_btn.pack(side="left", padx=16)
        self.next_btn = tk.Button(
            footer, text="Continue", bg=ACCENT, fg="white", bd=0, padx=20, pady=9,
            font=("Segoe UI", 10, "bold"), cursor="hand2", command=self._next,
        )
        self.next_btn.pack(side="right")

        win.lift()
        win.focus_force()
        win.attributes("-topmost", True)
        win.after(150, lambda: win.winfo_exists() and win.attributes("-topmost", False))

        self._render()
        self._tick()

    def _close(self) -> None:
        self.controller.end_nod_calibration()
        if self.win is not None:
            self.win.destroy()
            self.win = None

    def _go(self, delta: int) -> None:
        self.step_idx = max(0, min(len(self.STEPS) - 1, self.step_idx + delta))
        win.lift()
        win.focus_force()
        win.attributes("-topmost", True)
        win.after(150, lambda: win.winfo_exists() and win.attributes("-topmost", False))

        self._render()

    def _next(self) -> None:
        if self.step_idx >= len(self.STEPS) - 1:
            self._finish()
        else:
            self._go(1)

    def _finish(self) -> None:
        if not self.controller.permissions_granted:
            self.controller.grant_onboarding_permissions()
        self.controller.end_nod_calibration()
        self.controller.complete_onboarding()
        self._close()

    def _grant_permissions(self) -> None:
        ok, msg = self.controller.grant_onboarding_permissions()
        self._perm_ok = ok
        self._perm_status = msg
        win.lift()
        win.focus_force()
        win.attributes("-topmost", True)
        win.after(150, lambda: win.winfo_exists() and win.attributes("-topmost", False))

        self._render()

    def _render(self) -> None:
        step = self.STEPS[self.step_idx]
        for w in self.body_frame.winfo_children():
            w.destroy()

        # Keep cursor control OFF until the user reaches "Try It" (and has granted permissions)
        if step == "tryit":
            if not self.controller.permissions_granted:
                self.controller.grant_onboarding_permissions()
            self.controller.begin_nod_calibration()
            self.controller.set_tracking(True, announce=False)
        else:
            self.controller.end_nod_calibration()
            if not self.controller.settings.has_completed_onboarding:
                self.controller.set_tracking(False, announce=False)

        self.back_btn.configure(state="normal" if self.step_idx > 0 else "disabled")
        self.skip_btn.pack(side="left", padx=16) if step != "done" else self.skip_btn.pack_forget()

        if step == "welcome":
            self.eyebrow.configure(text="WELCOME TO OPTIKINESIS")
            self.title_lbl.configure(text="Hands-free head control,\nready in 60 seconds.")
            self.next_btn.configure(text="Get Started", state="normal")

            logo_file = asset_path("icon.png")
            if logo_file is not None:
                try:
                    img = Image.open(logo_file).convert("RGBA").resize((84, 84), Image.Resampling.LANCZOS)
                    self._logo_photo = ImageTk.PhotoImage(img)
                    tk.Label(self.body_frame, image=self._logo_photo, bg=BG).pack(anchor="w", pady=(0, 12))
                except Exception:
                    pass

            tk.Label(
                self.body_frame,
                text=(
                    "Before moving your cursor, we'll walk through two quick steps:\n\n"
                    "1. Review and grant webcam & input control permissions\n"
                    "2. Learn the simple head rules for pointing, clicking, and scrolling\n"
                    "3. Calibrate your natural nod once"
                ),
                bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", wraplength=520,
            ).pack(anchor="w", pady=4)

        elif step == "permissions":
            self.eyebrow.configure(text="STEP 1 OF 4 · PERMISSIONS")
            self.title_lbl.configure(text="Allow camera & pointer control")
            self.next_btn.configure(
                text="Continue",
                state="normal" if self._perm_ok else "disabled",
            )

            cards = [
                ("Webcam Access (Local Only)", "Reads subtle head movement to steer your cursor. Video never leaves your device or gets recorded."),
                ("Desktop Input Control", "Lets OptiKinesis move the pointer, click buttons, and scroll windows on your behalf."),
            ]
            for title, desc in cards:
                c = tk.Frame(self.body_frame, bg=CARD_BG, padx=14, pady=10, highlightbackground=BORDER, highlightthickness=1)
                c.pack(fill="x", pady=5)
                tk.Label(c, text=title, bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(anchor="w")
                tk.Label(c, text=desc, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 9), wraplength=480, justify="left").pack(anchor="w", pady=(2, 0))

            btn_row = tk.Frame(self.body_frame, bg=BG)
            btn_row.pack(fill="x", pady=(14, 6))
            tk.Button(
                btn_row,
                text="Granted & Camera Ready" if self._perm_ok else "Allow Webcam & Input Access",
                bg=GOOD if self._perm_ok else ACCENT,
                fg="white",
                bd=0,
                padx=16,
                pady=9,
                font=("Segoe UI", 10, "bold"),
                cursor="hand2",
                command=self._grant_permissions,
            ).pack(side="left")

            if self._perm_status:
                tk.Label(
                    self.body_frame,
                    text=self._perm_status,
                    bg=BG,
                    fg=GOOD if self._perm_ok else WARN,
                    font=("Segoe UI", 9, "bold"),
                    wraplength=500,
                    justify="left",
                ).pack(anchor="w", pady=(4, 0))

        elif step == "rules":
            self.eyebrow.configure(text="STEP 2 OF 4 · RULES & CONTROLS")
            self.title_lbl.configure(text="How to control your computer")
            self.next_btn.configure(text="Try It Now", state="normal")

            rules = [
                ("Turn your head", "Move the pointer smoothly across all displays"),
                ("Rest on a button", "Smart Hover Click (ignores plain text & pauses while typing)"),
                ("Gentle Nod", "Left click at the exact spot you aimed before nodding"),
                ("Tilt left or right (2s)", "Start or exit Scroll Mode (look up/down to scroll)"),
                ("Shake head (4×)", "Pause or resume head tracking anytime"),
                ("Ctrl+Alt+T / S / C / D", "Global hotkeys: Pause · Scroll · Recenter · Drag"),
            ]
            for left, right in rules:
                r = tk.Frame(self.body_frame, bg=CARD_BG, padx=12, pady=7, highlightbackground=BORDER, highlightthickness=1)
                r.pack(fill="x", pady=3)
                tk.Label(r, text=left, bg=CARD_BG, fg=FG, font=("Segoe UI", 9, "bold")).pack(side="left")
                tk.Label(r, text=right, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="right")

        elif step == "tryit":
            self.eyebrow.configure(text="STEP 3 OF 4 · LIVE TEST")
            self.title_lbl.configure(text="Try pointing & clicking once")
            self.next_btn.configure(text="Continue", state="normal")

            tk.Label(
                self.body_frame,
                text="Move your head to aim at the button below. Rest for a hover-click, or give a gentle nod to click and calibrate your nod size.",
                bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", wraplength=500,
            ).pack(anchor="w", pady=(6, 18))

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
            self.eyebrow.configure(text="STEP 4 OF 4 · ALL SET")
            self.title_lbl.configure(text="OptiKinesis is ready")
            self.next_btn.configure(text="Start Using OptiKinesis", state="normal")

            tk.Label(
                self.body_frame,
                text=(
                    "OptiKinesis runs quietly in your Windows System Tray (bottom-right).\n\n"
                    "• Click the tray icon anytime to pause, switch modes, or open Settings\n"
                    "• Press Ctrl+Alt+T anytime to toggle head tracking on or off\n"
                    "• Press Ctrl+Alt+C to recenter the cursor on your active display"
                ),
                bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", wraplength=500,
            ).pack(anchor="w", pady=8)

    def _on_try_clicked(self) -> None:
        self.tried_it = True
        if hasattr(self, "target_btn") and self.target_btn.winfo_exists():
            self.target_btn.configure(text="Clicked! Great job!", bg=GOOD)

    def _tick(self) -> None:
        if self.win is None or not self.win.winfo_exists():
            return

        ev = self.controller.last_trigger_event
        if ev is not None and ev.timestamp > self._last_trigger_ts:
            self._last_trigger_ts = ev.timestamp
            if self.STEPS[self.step_idx] == "tryit" and ev.trigger in (Trigger.NOD, Trigger.DWELL):
                self._on_try_clicked()

        self.stage.delete("all")
        cx, cy = 150, 260
        lr = self.controller.live
        dx = max(-55.0, min(55.0, -lr.yaw * 1.5)) if lr.has_data else 0.0
        dy = max(-55.0, min(55.0, -lr.pitch * 1.5)) if lr.has_data else 0.0

        self.stage.create_oval(cx - 82, cy - 82, cx + 82, cy + 82, outline=BORDER, width=2, fill="#FFFFFF")
        self.stage.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill="#CBD5E1", outline="")
        ox, oy = cx + dx, cy + dy
        color = ACCENT if lr.has_data else "#94A3B8"
        self.stage.create_oval(ox - 22, oy - 22, ox + 22, oy + 22, fill=color, outline="")

        if self.STEPS[self.step_idx] in ("welcome", "permissions", "rules") and not self.controller.permissions_granted:
            status = "Waiting for camera permission"
        elif lr.has_data:
            status = "Head motion live"
        else:
            status = "Detecting head..."
        self.stage.create_text(cx, cy + 122, text=status, fill=MUTED, font=("Segoe UI", 10, "bold"))

        self.win.after(50, self._tick)
