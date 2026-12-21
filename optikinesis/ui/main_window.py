from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from PIL import Image, ImageTk

from ..app import AppController, TrackingMode
from ..core.actions import PointerAction, Trigger
from ..services.bluetooth_audio import (
    is_launch_at_startup,
    open_windows_bluetooth_settings,
    open_windows_sound_settings,
    set_launch_at_startup,
)
from ..services.hotkeys import ALL_HOTKEYS
from .assets import apply_window_icon, asset_path

BG = "#F7FAFF"
SIDEBAR_BG = "#FFFFFF"
CARD_BG = "#FFFFFF"
BORDER = "#DCE7FA"
FG = "#0A192F"
MUTED = "#526480"
ACCENT = "#0A66FF"
ACCENT_SOFT = "#EAF2FF"
GOOD = "#16A34A"
WARN = "#D97706"


class MainWindow:
    """Full-screen maximized OptiKinesis desktop dashboard rendered in the primary Tk root."""

    def __init__(self, root: tk.Tk, controller: AppController, on_quit: Callable[[], None]) -> None:
        self.root = root
        self.controller = controller
        self.on_quit = on_quit
        self.current_pane = "setup" if not controller.settings.has_completed_onboarding else "pointer"
        self._live_labels: dict[str, tk.Label] = {}
        self._diag_text: tk.Text | None = None
        self._built = False
        self._refresh_job: str | None = None
        self._logo_photo: ImageTk.PhotoImage | None = None

    def show(self, pane: str | None = None) -> None:
        if pane:
            self.current_pane = pane

        self.root.title("OptiKinesis — Head-Tracking Control Center")
        apply_window_icon(self.root)
        self.root.configure(bg=BG)
        self.root.minsize(1024, 680)
        self.root.protocol("WM_DELETE_WINDOW", self._minimize_to_tray)

        if not self._built:
            for w in self.root.winfo_children():
                w.destroy()
            style = ttk.Style(self.root)
            try:
                style.theme_use("clam")
            except Exception:
                pass
            style.configure("TCombobox", fieldbackground="#FFFFFF", background="#FFFFFF", foreground=FG)
            self._build_layout()
            self._built = True

        self.root.deiconify()
        try:
            self.root.state("zoomed")
        except Exception:
            self.root.geometry("1280x800")
        self.root.lift()
        self.root.focus_force()
        self._render_pane()
        self._schedule_refresh()

    def _minimize_to_tray(self) -> None:
        self.root.iconify()

    def _build_layout(self) -> None:
        self.sidebar = tk.Frame(self.root, bg=SIDEBAR_BG, width=270, highlightbackground=BORDER, highlightthickness=1)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Brand Header
        brand_box = tk.Frame(self.sidebar, bg=SIDEBAR_BG, padx=20, pady=20)
        brand_box.pack(fill="x")
        icon_file = asset_path("icon.png")
        if icon_file is not None:
            try:
                img = Image.open(icon_file).convert("RGBA").resize((38, 38), Image.Resampling.LANCZOS)
                self._logo_photo = ImageTk.PhotoImage(img)
                tk.Label(brand_box, image=self._logo_photo, bg=SIDEBAR_BG).pack(side="left", padx=(0, 10))
            except Exception:
                pass
        title_col = tk.Frame(brand_box, bg=SIDEBAR_BG)
        title_col.pack(side="left", fill="x")
        tk.Label(title_col, text="OptiKinesis", bg=SIDEBAR_BG, fg=FG, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.status_lbl = tk.Label(title_col, text=self.controller.status_text, bg=SIDEBAR_BG, fg=ACCENT, font=("Segoe UI", 9, "bold"))
        self.status_lbl.pack(anchor="w")

        tk.Frame(self.sidebar, bg=BORDER, height=1).pack(fill="x", padx=16, pady=(0, 12))

        self._nav_buttons: dict[str, tk.Button] = {}
        panes = [
            ("setup", "Overview & Setup"),
            ("devices", "Devices & Input"),
            ("pointer", "Pointer & Speed"),
            ("gestures", "Clicks & Gestures"),
            ("shortcuts", "Shortcuts & Diagnostics"),
        ]
        for key, label in panes:
            btn = tk.Button(
                self.sidebar,
                text=label,
                anchor="w",
                bd=0,
                padx=18,
                pady=11,
                font=("Segoe UI", 10, "bold"),
                cursor="hand2",
                command=lambda k=key: self._select_pane(k),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self._nav_buttons[key] = btn

        tk.Frame(self.sidebar, bg=SIDEBAR_BG).pack(fill="both", expand=True)

        # Quick Mode & Tracking Controls at bottom of sidebar
        ctrl_box = tk.Frame(self.sidebar, bg=BG, padx=16, pady=16, highlightbackground=BORDER, highlightthickness=1)
        ctrl_box.pack(fill="x", padx=14, pady=(0, 14))

        self.track_btn = tk.Button(
            ctrl_box,
            text="Pause Tracking",
            bg=ACCENT,
            fg="white",
            bd=0,
            pady=10,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
            command=self.controller.toggle_tracking,
        )
        self.track_btn.pack(fill="x", pady=(0, 8))

        self.mode_btn = tk.Button(
            ctrl_box,
            text="Switch to Scroll Mode",
            bg="#FFFFFF",
            fg=FG,
            bd=0,
            pady=8,
            font=("Segoe UI", 9, "bold"),
            highlightbackground=BORDER,
            highlightthickness=1,
            cursor="hand2",
            command=lambda: self.controller.set_mode(
                TrackingMode.SCROLL if self.controller.mode == TrackingMode.POINTER else TrackingMode.POINTER
            ),
        )
        self.mode_btn.pack(fill="x", pady=(0, 8))

        tk.Button(
            ctrl_box,
            text="Quit OptiKinesis",
            bg="#FFFFFF",
            fg="#DC2626",
            bd=0,
            pady=7,
            font=("Segoe UI", 9, "bold"),
            highlightbackground="#FECACA",
            highlightthickness=1,
            cursor="hand2",
            command=self.on_quit,
        ).pack(fill="x")

        # Scrollable main dashboard canvas
        container = tk.Frame(self.root, bg=BG)
        container.pack(side="right", fill="both", expand=True)

        self.canvas = tk.Canvas(container, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.content = tk.Frame(self.canvas, bg=BG, padx=32, pady=24)
        self.content.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._canvas_win = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._canvas_win, width=e.width))
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _select_pane(self, key: str) -> None:
        self.current_pane = key
        self._render_pane()

    def _render_pane(self) -> None:
        for k, b in self._nav_buttons.items():
            active = k == self.current_pane
            b.configure(
                bg=ACCENT_SOFT if active else SIDEBAR_BG,
                fg=ACCENT if active else MUTED,
            )

        for w in self.content.winfo_children():
            w.destroy()
        self._live_labels.clear()
        self._diag_text = None

        builders = {
            "setup": self._build_setup,
            "devices": self._build_devices,
            "pointer": self._build_pointer,
            "gestures": self._build_gestures,
            "shortcuts": self._build_shortcuts,
        }
        builders.get(self.current_pane, self._build_setup)()

    def _page_header(self, title: str, subtitle: str) -> None:
        tk.Label(self.content, text=title, bg=BG, fg=FG, font=("Segoe UI", 22, "bold")).pack(anchor="w")
        tk.Label(self.content, text=subtitle, bg=BG, fg=MUTED, font=("Segoe UI", 11)).pack(anchor="w", pady=(4, 18))

    def _card(self, title: str) -> tk.Frame:
        outer = tk.Frame(self.content, bg=BG)
        outer.pack(fill="x", pady=(0, 18))
        tk.Label(outer, text=title, bg=BG, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 6))
        card = tk.Frame(outer, bg=CARD_BG, padx=22, pady=18, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x")
        return card

    def _build_setup(self) -> None:
        self._page_header("Dashboard & Overview", "Real-time head-tracking status, your active profile, and quick controls.")

        # 4-Column KPI Row
        kpi_row = tk.Frame(self.content, bg=BG)
        kpi_row.pack(fill="x", pady=(0, 18))
        s = self.controller.settings
        kpis = [
            ("TRACKING STATUS", self.controller.status_text, GOOD if self.controller.tracking_enabled else WARN),
            ("CLICK STYLE", s.control_style, ACCENT),
            ("POINTER SPEED", f"{s.pointer.sensitivity:.2f}×", FG),
            ("ACTIVE PROFILE", s.user_profile.split("&")[0].strip(), FG),
        ]
        for idx, (label, value, color) in enumerate(kpis):
            tile = tk.Frame(kpi_row, bg=CARD_BG, padx=18, pady=14, highlightbackground=BORDER, highlightthickness=1)
            tile.pack(side="left", fill="both", expand=True, padx=(0, 12 if idx < 3 else 0))
            tk.Label(tile, text=label, bg=CARD_BG, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
            lbl = tk.Label(tile, text=value, bg=CARD_BG, fg=color, font=("Segoe UI", 14, "bold"))
            lbl.pack(anchor="w", pady=(4, 0))
            if idx == 0:
                self._live_labels["dash_status"] = lbl

        c = self._card("QUICK CONTROLS & ONBOARDING")
        tk.Label(c, text="Hands-free head pointer for Windows", bg=CARD_BG, fg=FG, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        tk.Label(
            c,
            text="Turn your head to move the cursor. Rest on a button for Smart Hover Click, nod to click at your pre-nod aim, or tilt left/right for 2 seconds to toggle Scroll Mode.",
            bg=CARD_BG, fg=MUTED, font=("Segoe UI", 10), wraplength=820, justify="left",
        ).pack(anchor="w", pady=(6, 14))
        btn_row = tk.Frame(c, bg=CARD_BG)
        btn_row.pack(anchor="w")
        tk.Button(
            btn_row, text="Recenter Cursor (Ctrl+Alt+C)", bg=ACCENT, fg="white", bd=0, padx=16, pady=9,
            font=("Segoe UI", 10, "bold"), cursor="hand2",
            command=self.controller.recenter_now,
        ).pack(side="left", padx=(0, 10))
        tk.Button(
            btn_row, text="Virtual Keyboard (Ctrl+Alt+K)", bg=ACCENT_SOFT, fg=ACCENT, bd=0, padx=16, pady=9,
            font=("Segoe UI", 10, "bold"), cursor="hand2",
            command=lambda: self.controller.on_toggle_keyboard and self.controller.on_toggle_keyboard(),
        ).pack(side="left", padx=(0, 10))
        tk.Button(
            btn_row, text="Replay Guided Setup", bg=ACCENT_SOFT, fg=ACCENT, bd=0, padx=16, pady=9,
            font=("Segoe UI", 10, "bold"), cursor="hand2",
            command=lambda: self.controller.on_open_tour and self.controller.on_open_tour(),
        ).pack(side="left")

        c2 = self._card("SYSTEM READINESS & TELEMETRY")
        rows = [
            ("Permissions & Input Injection", "Granted & Ready" if self.controller.permissions_granted else "Pending setup", self.controller.permissions_granted),
            ("Webcam Head Tracking", "Active" if self.controller.webcam.is_running else ("Available" if self.controller.webcam.is_available else "Unavailable"), self.controller.webcam.is_available),
            ("Wireless Sensor UDP Bridge", f"Listening on port {self.controller.settings.udp_port}" if self.controller.udp.is_running else "Off", self.controller.udp.is_running),
            ("Live Head Motion Stream", "Receiving samples" if self.controller.motion_streaming else "Waiting for head motion", self.controller.motion_streaming),
        ]
        for label, val, ok in rows:
            row = tk.Frame(c2, bg=CARD_BG)
            row.pack(fill="x", pady=6)
            tk.Label(row, text=label, bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(side="left")
            tk.Label(row, text=val, bg=CARD_BG, fg=GOOD if ok else WARN, font=("Segoe UI", 10, "bold")).pack(side="right")

    def _build_devices(self) -> None:
        self._page_header("Devices & Input", "Choose your head-tracking input source and Bluetooth audio settings.")

        c = self._card("MOTION INPUT SOURCE")
        src_var = tk.StringVar(value=self.controller.settings.motion_source)
        modes = [
            ("auto", "Auto (Webcam + Wireless Head-Tracking UDP Bridge)"),
            ("webcam", "Webcam Head Tracking only"),
            ("udp", "Wireless Head-Tracking UDP Bridge only (port 4242)"),
        ]
        for val, text in modes:
            tk.Radiobutton(
                c, text=text, variable=src_var, value=val, bg=CARD_BG, fg=FG, selectcolor="#FFFFFF",
                activebackground=CARD_BG, activeforeground=FG, font=("Segoe UI", 10),
                command=lambda: self._set_motion_source(src_var.get()),
            ).pack(anchor="w", pady=3)

        row = tk.Frame(c, bg=CARD_BG)
        row.pack(fill="x", pady=(12, 0))
        tk.Label(row, text="UDP Port:", bg=CARD_BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="left")
        port_var = tk.IntVar(value=self.controller.settings.udp_port)
        tk.Entry(row, textvariable=port_var, width=8, bg=BG, fg=FG, relief="solid", bd=1).pack(side="left", padx=8)
        tk.Button(
            row, text="Apply", bg=ACCENT, fg="white", bd=0, padx=14, pady=5, font=("Segoe UI", 9, "bold"),
            cursor="hand2", command=lambda: self._set_udp_port(port_var.get()),
        ).pack(side="left")

        c2 = self._card("BLUETOOTH HEADPHONES & AUDIO")
        if self.controller.paired_headphones:
            for d in self.controller.paired_headphones:
                r = tk.Frame(c2, bg=CARD_BG)
                r.pack(fill="x", pady=4)
                tk.Label(r, text=d.name, bg=CARD_BG, fg=FG, font=("Segoe UI", 10, "bold")).pack(side="left")
                tk.Label(r, text="Connected", bg=CARD_BG, fg=GOOD, font=("Segoe UI", 9, "bold")).pack(side="right")
        else:
            tk.Label(c2, text="No Bluetooth headphones detected.", bg=CARD_BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w")

        btns = tk.Frame(c2, bg=CARD_BG)
        btns.pack(fill="x", pady=(12, 0))
        tk.Button(btns, text="Refresh Devices", bg=ACCENT_SOFT, fg=ACCENT, bd=0, padx=14, pady=7, font=("Segoe UI", 9, "bold"), cursor="hand2", command=self.controller.refresh_devices_async).pack(side="left", padx=(0, 8))
        tk.Button(btns, text="Windows Bluetooth", bg=BG, fg=FG, bd=0, padx=14, pady=7, font=("Segoe UI", 9, "bold"), cursor="hand2", command=open_windows_bluetooth_settings).pack(side="left", padx=(0, 8))
        tk.Button(btns, text="Windows Sound", bg=BG, fg=FG, bd=0, padx=14, pady=7, font=("Segoe UI", 9, "bold"), cursor="hand2", command=open_windows_sound_settings).pack(side="left")

    def _build_pointer(self) -> None:
        self._page_header("Pointer & Speed", "Fine-tune cursor sensitivity, acceleration, smoothing, and scroll feel.")
        p = self.controller.settings.pointer

        c = self._card("POINTER RESPONSE")
        self._slider(c, "Sensitivity", 0.2, 4.0, 0.05, p.sensitivity, lambda v: setattr(p, "sensitivity", v), fmt="{:.2f}x")
        self._slider(c, "Up / Down sensitivity boost", 0.5, 3.0, 0.05, p.vertical_sensitivity, lambda v: setattr(p, "vertical_sensitivity", v), fmt="{:.2f}x")
        self._slider(c, "Acceleration", 0.0, 2.0, 0.05, p.acceleration, lambda v: setattr(p, "acceleration", v), fmt="{:.2f}")
        self._slider(c, "Deadzone (deg/s)", 0.0, 15.0, 0.5, p.deadzone, lambda v: setattr(p, "deadzone", v), fmt="{:.1f}")
        self._slider(c, "Smoothing", 0.0, 0.92, 0.02, p.smoothing, lambda v: setattr(p, "smoothing", v), fmt="{:.2f}")
        self._checkbox(c, "Invert horizontal movement", p.invert_horizontal, lambda v: setattr(p, "invert_horizontal", v))
        self._checkbox(c, "Invert vertical movement", p.invert_vertical, lambda v: setattr(p, "invert_vertical", v))

        c2 = self._card("SCROLL MODE")
        self._slider(c2, "Scroll speed", 0.2, 3.0, 0.05, p.scroll_speed, lambda v: setattr(p, "scroll_speed", v), fmt="{:.2f}x")
        self._checkbox(c2, "Invert scroll direction", p.invert_scroll, lambda v: setattr(p, "invert_scroll", v))

        c3 = self._card("LIVE SENSOR TELEMETRY")
        lbl = tk.Label(c3, text="Waiting for head motion data...", bg=CARD_BG, fg=FG, font=("Consolas", 10), justify="left")
        lbl.pack(anchor="w")
        self._live_labels["sensor"] = lbl

    def _build_gestures(self) -> None:
        self._page_header("Clicks & Gestures", "Configure Smart Hover Click, head gestures, and trigger mappings.")
        d = self.controller.settings.dwell

        c = self._card("SMART HOVER CLICK (DWELL)")
        self._checkbox(c, "Enable hover click", d.enabled, lambda v: setattr(d, "enabled", v))
        self._checkbox(c, "Smart hover click (only clickable buttons, links & fields)", d.smart, lambda v: setattr(d, "smart", v))
        self._slider(c, "Rest duration (s)", 0.2, 2.5, 0.05, d.duration, lambda v: setattr(d, "duration", v), fmt="{:.2f}s")
        self._slider(c, "Rest radius (px)", 4.0, 40.0, 1.0, d.radius, lambda v: setattr(d, "radius", v), fmt="{:.0f} px")

        c2 = self._card("TRIGGER BINDINGS")
        action_names = [a.display_name for a in PointerAction]
        name_to_action = {a.display_name: a for a in PointerAction}
        for trig in Trigger:
            row = tk.Frame(c2, bg=CARD_BG)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=trig.display_name, bg=CARD_BG, fg=FG, font=("Segoe UI", 10)).pack(side="left")
            var = tk.StringVar(value=self.controller.settings.actions[trig].display_name)
            cb = ttk.Combobox(row, textvariable=var, values=action_names, state="readonly", width=32)
            cb.pack(side="right")
            cb.bind("<<ComboboxSelected>>", lambda e, t=trig, v=var: self._set_binding(t, name_to_action[v.get()]))

        g = self.controller.settings.gestures
        c3 = self._card("GESTURE SENSITIVITY")
        self._slider(c3, "Nod size needed (deg)", 3.0, 20.0, 0.5, g.nod_amplitude, lambda v: setattr(g, "nod_amplitude", v), fmt="{:.1f}°")
        nod_lbl = tk.Label(c3, text="", bg=CARD_BG, fg=MUTED, font=("Segoe UI", 9))
        nod_lbl.pack(anchor="w", pady=(0, 6))
        self._live_labels["nod"] = nod_lbl
        self._slider(c3, "Shake swing needed (deg)", 5.0, 30.0, 0.5, g.shake_amplitude, lambda v: setattr(g, "shake_amplitude", v), fmt="{:.1f}°")
        self._slider(c3, "Tilt angle (deg)", 10.0, 45.0, 1.0, g.tilt_angle, lambda v: setattr(g, "tilt_angle", v), fmt="{:.0f}°")
        self._slider(c3, "Tilt hold duration (s)", 0.1, 3.0, 0.1, g.tilt_hold, lambda v: setattr(g, "tilt_hold", v), fmt="{:.1f}s")
        self._checkbox(c3, "Swap tilt left / right", g.swap_tilt_direction, lambda v: setattr(g, "swap_tilt_direction", v))
        self._slider(c3, "Gesture cooldown (s)", 0.1, 1.5, 0.05, g.cooldown, lambda v: setattr(g, "cooldown", v), fmt="{:.2f}s")

    def _build_shortcuts(self) -> None:
        self._page_header("Shortcuts & Diagnostics", "Global keyboard shortcuts, startup options, and system diagnostics.")

        c = self._card("GLOBAL HOTKEYS")
        for hk in ALL_HOTKEYS:
            r = tk.Frame(c, bg=CARD_BG)
            r.pack(fill="x", pady=4)
            tk.Label(r, text=hk.description, bg=CARD_BG, fg=FG, font=("Segoe UI", 10)).pack(side="left")
            tk.Label(r, text=hk.display, bg=ACCENT_SOFT, fg=ACCENT, padx=10, pady=3, font=("Consolas", 9, "bold")).pack(side="right")

        c2 = self._card("GENERAL & STARTUP")
        s = self.controller.settings
        self._checkbox(c2, "Listen for headphone stem / media key presses", s.stem_controls_enabled, lambda v: setattr(s, "stem_controls_enabled", v))
        self._checkbox(c2, "Consume media keys while tracking (prevent play/pause)", s.consume_stem_media_keys, lambda v: setattr(s, "consume_stem_media_keys", v))
        self._checkbox(c2, "Show on-screen HUD status toasts", s.show_hud, lambda v: setattr(s, "show_hud", v))
        self._checkbox(c2, "Show click pulse ripple", s.show_click_pulse, lambda v: setattr(s, "show_click_pulse", v))
        self._checkbox(
            c2,
            "Launch at Windows startup (minimized to tray)",
            is_launch_at_startup(),
            lambda v: set_launch_at_startup(v, self.controller.entry_script),
            save=False,
        )
        tk.Button(
            c2, text="Reset all settings to defaults", bg="#FEE2E2", fg="#DC2626", bd=0, padx=14, pady=7,
            font=("Segoe UI", 9, "bold"), cursor="hand2", command=self._reset_settings,
        ).pack(anchor="w", pady=(12, 0))

        c3 = self._card("DIAGNOSTICS")
        txt = tk.Text(c3, height=11, bg=BG, fg=FG, relief="solid", bd=1, font=("Consolas", 9))
        txt.pack(fill="x")
        txt.insert("1.0", self.controller.diagnostics.text)
        txt.configure(state="disabled")
        self._diag_text = txt
        tk.Button(
            c3, text="Copy Diagnostics", bg=ACCENT, fg="white", bd=0, padx=14, pady=7,
            font=("Segoe UI", 9, "bold"), cursor="hand2", command=self._copy_diagnostics,
        ).pack(anchor="w", pady=(10, 0))

    def _slider(self, parent: tk.Frame, label: str, lo: float, hi: float, step: float, initial: float, setter: Callable[[float], None], fmt: str) -> None:
        row = tk.Frame(parent, bg=CARD_BG)
        row.pack(fill="x", pady=4)
        tk.Label(row, text=label, bg=CARD_BG, fg=FG, font=("Segoe UI", 10)).pack(side="left")
        val_lbl = tk.Label(row, text=fmt.format(initial), bg=CARD_BG, fg=ACCENT, font=("Consolas", 9, "bold"))
        val_lbl.pack(side="right")

        def _on_move(val_str: str) -> None:
            v = float(val_str)
            val_lbl.configure(text=fmt.format(v))
            setter(v)
            self.controller.save_settings()

        sc = tk.Scale(
            parent, from_=lo, to=hi, resolution=step, orient="horizontal", showvalue=False,
            bg=CARD_BG, fg=FG, troughcolor=ACCENT_SOFT, highlightthickness=0, bd=0,
            activebackground=ACCENT, command=_on_move,
        )
        sc.set(initial)
        sc.pack(fill="x", pady=(0, 6))

    def _checkbox(self, parent: tk.Frame, label: str, initial: bool, setter: Callable[[bool], None], save: bool = True) -> None:
        var = tk.BooleanVar(value=initial)

        def _toggle() -> None:
            setter(bool(var.get()))
            if save:
                self.controller.save_settings()

        tk.Checkbutton(
            parent, text=label, variable=var, bg=CARD_BG, fg=FG, selectcolor="#FFFFFF",
            activebackground=CARD_BG, activeforeground=FG, font=("Segoe UI", 10),
            command=_toggle,
        ).pack(anchor="w", pady=3)

    def _set_motion_source(self, src: str) -> None:
        self.controller.settings.motion_source = src
        self.controller.save_settings()

    def _set_udp_port(self, port: int) -> None:
        if 1024 <= port <= 65535:
            self.controller.settings.udp_port = port
            self.controller.save_settings()

    def _set_binding(self, trigger: Trigger, action: PointerAction) -> None:
        self.controller.settings.actions[trigger] = action
        self.controller.save_settings()

    def _reset_settings(self) -> None:
        self.controller.reset_settings()
        self._render_pane()

    def _copy_diagnostics(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.controller.diagnostics.text)
        self.controller.toast("Diagnostics copied")

    def _schedule_refresh(self) -> None:
        if self._refresh_job is not None:
            try:
                self.root.after_cancel(self._refresh_job)
            except Exception:
                pass
        self._refresh_loop()

    def _refresh_loop(self) -> None:
        if not self._built or not self.root.winfo_exists():
            return
        self.status_lbl.configure(text=self.controller.status_text)
        self.track_btn.configure(
            text="Pause Tracking" if self.controller.tracking_enabled else "Resume Tracking",
            bg="#475569" if self.controller.tracking_enabled else ACCENT,
        )
        self.mode_btn.configure(
            text="Switch to Pointer Mode" if self.controller.mode == TrackingMode.SCROLL else "Switch to Scroll Mode"
        )
        if "dash_status" in self._live_labels:
            self._live_labels["dash_status"].configure(
                text=self.controller.status_text,
                fg=GOOD if self.controller.tracking_enabled else WARN,
            )
        if "sensor" in self._live_labels:
            lr = self.controller.live
            if lr.has_data:
                self._live_labels["sensor"].configure(
                    text=(
                        f"Yaw:   {lr.yaw:+6.1f}°  ({lr.yaw_rate:+6.1f}°/s)\n"
                        f"Pitch: {lr.pitch:+6.1f}°  ({lr.pitch_rate:+6.1f}°/s)\n"
                        f"Roll:  {lr.roll:+6.1f}°  (rel {lr.relative_roll:+5.1f}°)"
                    )
                )
            else:
                self._live_labels["sensor"].configure(text="Waiting for head motion samples...")
        if "nod" in self._live_labels:
            nd = self.controller.last_nod_depth
            self._live_labels["nod"].configure(
                text=f"Last nod depth: {nd:.1f}°" if nd is not None else "Last nod depth: —"
            )
        if self._diag_text is not None:
            self._diag_text.configure(state="normal")
            self._diag_text.delete("1.0", "end")
            self._diag_text.insert("1.0", self.controller.diagnostics.text)
            self._diag_text.configure(state="disabled")

        self._refresh_job = self.root.after(200, self._refresh_loop)
