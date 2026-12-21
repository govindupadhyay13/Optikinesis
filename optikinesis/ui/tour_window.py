from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from PIL import Image, ImageTk

from ..app import AppController
from ..core.actions import PointerAction, Trigger
from ..services.bluetooth_audio import open_windows_camera_privacy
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
    """Full-screen maximized 6-step onboarding wizard rendered in the primary Tk root."""

    STEPS = ["welcome", "permissions", "preferences", "rules", "tryit", "done"]

    def __init__(
        self,
        root: tk.Tk,
        controller: AppController,
        on_complete: Optional[Callable[[], None]] = None,
    ) -> None:
        self.root = root
        self.controller = controller
        self.on_complete = on_complete
        self.step_idx = 0
        self.tried_it = False
        self._last_trigger_ts = 0.0
        self._perm_status = ""
        self._perm_ok = controller.permissions_granted
        self._logo_photo: ImageTk.PhotoImage | None = None
        self._active = False
        self._tick_job: str | None = None

    def show(self) -> None:
        self.step_idx = 0
        self.tried_it = False
        self._active = True

        self.root.title("OptiKinesis — Welcome & Setup")
        apply_window_icon(self.root)
        self.root.configure(bg=BG)
        self.root.minsize(1024, 680)
        self.root.protocol("WM_DELETE_WINDOW", self._finish)

        for w in self.root.winfo_children():
            w.destroy()

        self.stage = tk.Canvas(self.root, width=380, bg=STAGE_BG, highlightthickness=0)
        self.stage.pack(side="left", fill="y")
        tk.Frame(self.root, bg=BORDER, width=1).pack(side="left", fill="y")

        right = tk.Frame(self.root, bg=BG, padx=36, pady=22)
        right.pack(side="right", fill="both", expand=True)

        self.eyebrow = tk.Label(right, text="", bg=BG, fg=ACCENT, font=("Segoe UI", 10, "bold"))
        self.eyebrow.pack(anchor="w")
        self.title_lbl = tk.Label(
            right, text="", bg=BG, fg=FG, font=("Segoe UI", 22, "bold"), wraplength=680, justify="left"
        )
        self.title_lbl.pack(anchor="w", pady=(6, 12))
        self.body_frame = tk.Frame(right, bg=BG)
        self.body_frame.pack(fill="both", expand=True)

        footer = tk.Frame(right, bg=BG)
        footer.pack(fill="x", pady=(12, 0))
        self.back_btn = tk.Button(
            footer, text="Back", bg=BG, fg=MUTED, bd=0, font=("Segoe UI", 11), cursor="hand2",
            command=lambda: self._go(-1),
        )
        self.back_btn.pack(side="left")
        self.skip_btn = tk.Button(
            footer, text="Skip setup", bg=BG, fg=MUTED, bd=0, font=("Segoe UI", 11), cursor="hand2",
            command=self._finish,
        )
        self.skip_btn.pack(side="left", padx=20)
        self.next_btn = tk.Button(
            footer, text="Continue", bg=ACCENT, fg="white", bd=0, padx=26, pady=12,
            font=("Segoe UI", 11, "bold"), cursor="hand2", command=self._next,
        )
        self.next_btn.pack(side="right")

        self.root.deiconify()
        try:
            self.root.state("zoomed")
        except Exception:
            self.root.geometry("1280x800")
        self.root.lift()
        self.root.focus_force()

        self._render()
        self._tick()

    def _go(self, delta: int) -> None:
        self.step_idx = max(0, min(len(self.STEPS) - 1, self.step_idx + delta))
        self._render()

    def _next(self) -> None:
        if self.step_idx >= len(self.STEPS) - 1:
            self._finish()
        else:
            self._go(1)

    def _finish(self) -> None:
        self._active = False
        if self._tick_job is not None:
            try:
                self.root.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None
        if not self.controller.permissions_granted:
            self.controller.grant_onboarding_permissions()
        self.controller.end_nod_calibration()
        self.controller.complete_onboarding()
        if self.on_complete is not None:
            self.on_complete()

    def _grant_permissions(self) -> None:
        ok, msg = self.controller.grant_onboarding_permissions()
        self._perm_ok = ok
        self._perm_status = msg
        self._render()

    def _switch_camera(self, idx: int) -> None:
        self.controller.settings.camera_index = idx
        self.controller.save_settings()
        if self._perm_ok:
            self.controller.grant_onboarding_permissions()
        self._render()

    def _render(self) -> None:
        step = self.STEPS[self.step_idx]
        for w in self.body_frame.winfo_children():
            w.destroy()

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
        self.skip_btn.pack(side="left", padx=20) if step != "done" else self.skip_btn.pack_forget()

        if step == "welcome":
            self.eyebrow.configure(text="WELCOME TO OPTIKINESIS")
            self.title_lbl.configure(text="Hands-free head control,\nready in 60 seconds.")
            self.next_btn.configure(text="Get Started", state="normal")

            logo_file = asset_path("icon.png")
            if logo_file is not None:
                try:
                    img = Image.open(logo_file).convert("RGBA").resize((96, 96), Image.Resampling.LANCZOS)
                    self._logo_photo = ImageTk.PhotoImage(img)
                    tk.Label(self.body_frame, image=self._logo_photo, bg=BG).pack(anchor="w", pady=(0, 16))
                except Exception:
                    pass

            tk.Label(
                self.body_frame,
                text=(
                    "Before moving your cursor, we'll walk through three quick steps:\n\n"
                    "1. Review and grant webcam & desktop input control permissions\n"
                    "2. Learn the simple head rules for pointing, clicking, and scrolling\n"
                    "3. Calibrate your natural nod once"
                ),
                bg=BG, fg=MUTED, font=("Segoe UI", 12), justify="left", wraplength=640,
            ).pack(anchor="w", pady=6)

        elif step == "permissions":
            self.eyebrow.configure(text="STEP 1 OF 5 · PERMISSIONS")
            self.title_lbl.configure(text="Allow camera & pointer control")
            self.next_btn.configure(text="Continue", state="normal" if self._perm_ok else "disabled")

            cards = [
                ("Webcam Access (100% Local)", "Reads subtle head movement to steer your cursor. Video never leaves your device or gets recorded."),
                ("Desktop Input Control", "Lets OptiKinesis move the pointer, click buttons, and scroll windows on your behalf."),
            ]
            for title, desc in cards:
                c = tk.Frame(self.body_frame, bg=CARD_BG, padx=18, pady=14, highlightbackground=BORDER, highlightthickness=1)
                c.pack(fill="x", pady=7)
                tk.Label(c, text=title, bg=CARD_BG, fg=FG, font=("Segoe UI", 11, "bold")).pack(anchor="w")
                tk.Label(c, text=desc, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 10), wraplength=620, justify="left").pack(anchor="w", pady=(3, 0))

            btn_row = tk.Frame(self.body_frame, bg=BG)
            btn_row.pack(fill="x", pady=(18, 8))
            self._perm_btn = tk.Button(
                btn_row,
                text="Camera Ready" if self.controller.motion_streaming else ("Starting Camera..." if self._perm_ok else "Allow Webcam & Input Access"),
                bg=GOOD if self.controller.motion_streaming else ACCENT,
                fg="white",
                bd=0,
                padx=20,
                pady=11,
                font=("Segoe UI", 11, "bold"),
                cursor="hand2",
                command=self._grant_permissions,
            )
            self._perm_btn.pack(side="left")

            tk.Button(
                btn_row,
                text="Open Camera Privacy Settings",
                bg=STAGE_BG,
                fg=FG,
                bd=0,
                padx=14,
                pady=11,
                font=("Segoe UI", 10, "bold"),
                cursor="hand2",
                command=open_windows_camera_privacy,
            ).pack(side="left", padx=(12, 0))

            cam_row = tk.Frame(self.body_frame, bg=BG)
            cam_row.pack(fill="x", pady=(6, 0))
            tk.Label(cam_row, text="Camera:", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
            for idx in (0, 1, 2):
                tk.Button(
                    cam_row,
                    text=f"Cam {idx}",
                    bg=ACCENT if self.controller.settings.camera_index == idx else STAGE_BG,
                    fg="white" if self.controller.settings.camera_index == idx else FG,
                    bd=0,
                    padx=10,
                    pady=4,
                    font=("Segoe UI", 9, "bold"),
                    cursor="hand2",
                    command=lambda i=idx: self._switch_camera(i),
                ).pack(side="left", padx=(8, 0))

            self._perm_lbl = tk.Label(
                self.body_frame,
                text=self._perm_status,
                bg=BG,
                fg=GOOD if self.controller.motion_streaming else WARN,
                font=("Segoe UI", 10, "bold"),
                wraplength=620,
                justify="left",
            )
            self._perm_lbl.pack(anchor="w", pady=(8, 0))

        elif step == "preferences":
            self.eyebrow.configure(text="STEP 2 OF 5 · PERSONALIZE")
            self.title_lbl.configure(text="Tell us how you plan to use OptiKinesis")
            self.next_btn.configure(text="Continue", state="normal")

            prof_var = tk.StringVar(value=self.controller.settings.user_profile)
            ctrl_var = tk.StringVar(value=self.controller.settings.control_style)
            spd_var = tk.DoubleVar(value=self.controller.settings.pointer.sensitivity)

            def _apply_prefs() -> None:
                s = self.controller.settings
                s.user_profile = prof_var.get()
                s.control_style = ctrl_var.get()
                s.pointer.sensitivity = float(spd_var.get())
                if s.control_style == "Hover + Nod":
                    s.dwell.enabled = True
                    s.actions[Trigger.NOD] = PointerAction.LEFT_CLICK
                elif s.control_style == "Nod Only":
                    s.dwell.enabled = False
                    s.actions[Trigger.NOD] = PointerAction.LEFT_CLICK
                else:
                    s.dwell.enabled = True
                    s.actions[Trigger.NOD] = PointerAction.NONE
                self.controller.save_settings()

            p_card = tk.Frame(self.body_frame, bg=CARD_BG, padx=16, pady=12, highlightbackground=BORDER, highlightthickness=1)
            p_card.pack(fill="x", pady=5)
            tk.Label(p_card, text="1. What best describes your current stage / goal?", bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
            for opt in (
                "Productivity & Multitasking",
                "Accessibility & Hands-Free Independence",
                "Ergonomic / Strain-Free Work",
                "Clinical, Lab, or Hands-Busy Work",
            ):
                tk.Radiobutton(
                    p_card, text=opt, variable=prof_var, value=opt, bg=CARD_BG, fg=FG, selectcolor="#FFFFFF",
                    activebackground=CARD_BG, font=("Segoe UI", 9), command=_apply_prefs,
                ).pack(anchor="w")

            c_card = tk.Frame(self.body_frame, bg=CARD_BG, padx=16, pady=12, highlightbackground=BORDER, highlightthickness=1)
            c_card.pack(fill="x", pady=5)
            tk.Label(c_card, text="2. How do you want to click?", bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
            for val, label in (
                ("Hover + Nod", "Smart Hover Click + Gentle Nod (Recommended)"),
                ("Nod Only", "Gentle Nod Only (No Hover Click)"),
                ("Hover Only", "Smart Hover Click Only (No Nod)"),
            ):
                tk.Radiobutton(
                    c_card, text=label, variable=ctrl_var, value=val, bg=CARD_BG, fg=FG, selectcolor="#FFFFFF",
                    activebackground=CARD_BG, font=("Segoe UI", 9), command=_apply_prefs,
                ).pack(anchor="w")

            s_card = tk.Frame(self.body_frame, bg=CARD_BG, padx=16, pady=12, highlightbackground=BORDER, highlightthickness=1)
            s_card.pack(fill="x", pady=5)
            tk.Label(s_card, text="3. Preferred pointer speed:", bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
            spd_row = tk.Frame(s_card, bg=CARD_BG)
            spd_row.pack(fill="x")
            for val, label in ((0.7, "Gentle (0.7×)"), (1.0, "Balanced (1.0×)"), (1.5, "Fast (1.5×)")):
                tk.Radiobutton(
                    spd_row, text=label, variable=spd_var, value=val, bg=CARD_BG, fg=FG, selectcolor="#FFFFFF",
                    activebackground=CARD_BG, font=("Segoe UI", 9), command=_apply_prefs,
                ).pack(side="left", padx=(0, 18))

        elif step == "rules":
            self.eyebrow.configure(text="STEP 3 OF 5 · RULES & CONTROLS")
            self.title_lbl.configure(text="How to control your computer")
            self.next_btn.configure(text="Try It Now", state="normal")

            rules = [
                ("Turn your head", "Move the pointer smoothly across all displays"),
                ("Rest on a button", "Smart Hover Click (ignores plain text & pauses while typing)"),
                ("Gentle Nod", "Left click at the exact spot you aimed before nodding"),
                ("Tilt left or right (2s)", "Start or exit Scroll Mode (look up/down to scroll)"),
                ("Move head up-down (4×)", "Show or hide Virtual Keyboard (hover-to-type + word suggestions)"),
                ("Shake head (4×)", "Pause or resume head tracking anytime"),
                ("Ctrl+Alt+T / S / K / C", "Global hotkeys: Pause · Scroll · Keyboard · Recenter"),
            ]
            for left, right in rules:
                r = tk.Frame(self.body_frame, bg=CARD_BG, padx=16, pady=10, highlightbackground=BORDER, highlightthickness=1)
                r.pack(fill="x", pady=4)
                tk.Label(r, text=left, bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(side="left")
                tk.Label(r, text=right, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="right")

        elif step == "tryit":
            self.eyebrow.configure(text="STEP 4 OF 5 · LIVE TEST")
            self.title_lbl.configure(text="Try pointing & clicking once")
            self.next_btn.configure(text="Continue", state="normal")

            tk.Label(
                self.body_frame,
                text="Move your head to aim at the button below. Rest for a hover-click, or give a gentle nod to click and calibrate your nod size.",
                bg=BG, fg=MUTED, font=("Segoe UI", 12), justify="left", wraplength=620,
            ).pack(anchor="w", pady=(6, 22))

            self.target_btn = tk.Button(
                self.body_frame,
                text="Clicked! Great job!" if self.tried_it else "Point here & Hover or Nod",
                bg=GOOD if self.tried_it else ACCENT,
                fg="white",
                bd=0,
                padx=28,
                pady=16,
                font=("Segoe UI", 13, "bold"),
                cursor="hand2",
                command=self._on_try_clicked,
            )
            self.target_btn.pack(anchor="w")

        elif step == "done":
            self.eyebrow.configure(text="STEP 5 OF 5 · ALL SET")
            self.title_lbl.configure(text="OptiKinesis is configured for you")
            self.next_btn.configure(text="Open Dashboard", state="normal")

            s = self.controller.settings
            summary = tk.Frame(self.body_frame, bg=CARD_BG, padx=18, pady=14, highlightbackground=BORDER, highlightthickness=1)
            summary.pack(fill="x", pady=(4, 14))
            for k, v in (
                ("Your Profile", s.user_profile),
                ("Click Style", s.control_style),
                ("Pointer Speed", f"{s.pointer.sensitivity:.1f}×"),
                ("Scroll Mode", "Tilt head left or right for 2 seconds"),
            ):
                row = tk.Frame(summary, bg=CARD_BG)
                row.pack(fill="x", pady=3)
                tk.Label(row, text=k, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="left")
                tk.Label(row, text=v, bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(side="right")

            tk.Label(
                self.body_frame,
                text=(
                    "OptiKinesis stays visible in your Windows Taskbar and System Tray.\n"
                    "• Press Ctrl+Alt+T anytime to pause/resume · Ctrl+Alt+C to recenter."
                ),
                bg=BG, fg=MUTED, font=("Segoe UI", 11), justify="left", wraplength=620,
            ).pack(anchor="w", pady=4)

    def _on_try_clicked(self) -> None:
        self.tried_it = True
        if hasattr(self, "target_btn") and self.target_btn.winfo_exists():
            self.target_btn.configure(text="Clicked! Great job!", bg=GOOD)

    def _tick(self) -> None:
        if not self._active or not self.root.winfo_exists():
            return

        ev = self.controller.last_trigger_event
        if ev is not None and ev.timestamp > self._last_trigger_ts:
            self._last_trigger_ts = ev.timestamp
            if self.STEPS[self.step_idx] == "tryit" and ev.trigger in (Trigger.NOD, Trigger.DWELL):
                self._on_try_clicked()

        if self.STEPS[self.step_idx] == "permissions" and hasattr(self, "_perm_lbl") and self._perm_lbl.winfo_exists():
            err = self.controller.diagnostics.last_motion_error
            if err:
                self._perm_lbl.configure(text=f"Camera error: {err}", fg=WARN)
            elif self.controller.motion_streaming:
                self._perm_lbl.configure(text="Camera active & tracking your head! Click Continue.", fg=GOOD)
                if hasattr(self, "_perm_btn") and self._perm_btn.winfo_exists():
                    self._perm_btn.configure(text="Camera Ready", bg=GOOD)
            elif self.controller.webcam.camera_opened:
                self._perm_lbl.configure(text="Camera opened — detecting your head...", fg=ACCENT)

        self.stage.delete("all")
        w = max(380, self.stage.winfo_width())
        h = max(560, self.stage.winfo_height())
        cx, cy = w // 2, h // 2 - 20

        # Show live camera preview thumbnail when camera is open
        preview = self.controller.webcam.latest_preview_rgb
        if preview is not None:
            try:
                p_img = Image.fromarray(preview)
                self._cam_preview_photo = ImageTk.PhotoImage(p_img)
                self.stage.create_image(cx, 110, image=self._cam_preview_photo)
            except Exception:
                pass

        lr = self.controller.live
        dx = max(-60.0, min(60.0, -lr.yaw * 1.5)) if lr.has_data else 0.0
        dy = max(-60.0, min(60.0, -lr.pitch * 1.5)) if lr.has_data else 0.0

        cy_orb = cy + 60 if preview is not None else cy
        self.stage.create_oval(cx - 95, cy_orb - 95, cx + 95, cy_orb + 95, outline=BORDER, width=2, fill="#FFFFFF")
        self.stage.create_oval(cx - 4, cy_orb - 4, cx + 4, cy_orb + 4, fill="#CBD5E1", outline="")
        ox, oy = cx + dx, cy_orb + dy
        color = ACCENT if lr.has_data else "#94A3B8"
        self.stage.create_oval(ox - 24, oy - 24, ox + 24, oy + 24, fill=color, outline="")

        if self.STEPS[self.step_idx] in ("welcome", "permissions", "rules") and not self.controller.permissions_granted:
            status = "Waiting for camera permission"
        elif lr.has_data:
            status = "Head motion live"
        else:
            status = "Detecting head..."
        self.stage.create_text(cx, cy_orb + 135, text=status, fill=MUTED, font=("Segoe UI", 11, "bold"))

        self._tick_job = self.root.after(50, self._tick)
