from __future__ import annotations

import ctypes
import subprocess
import threading
import tkinter as tk
from typing import Callable, Optional

from ..core.predictor import WordPredictor
from ..services.event_synthesizer import VK_BACK, VK_RETURN, VK_TAB, EventSynthesizer

user32 = ctypes.windll.user32
user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.SetWindowPos.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint
]
user32.SetWindowPos.restype = ctypes.c_int

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

BG = "#0B0E14"
KEY_BG = "#161B24"
KEY_SPECIAL = "#1E2633"
KEY_HOVER = "#0A66FF"
KEY_CLOSE = "#7F1D1D"
KEY_CLOSE_HOVER = "#DC2626"
KEY_ACCENT = "#0A66FF"
BORDER = "#2A3446"
FG = "#F8FAFC"
MUTED = "#94A3B8"
SUGGEST_BG = "#131922"


class VirtualKeyboardWindow:
    """High-contrast, non-activating on-screen keyboard with word prediction and hover-to-click."""

    def __init__(
        self,
        root: tk.Tk,
        synth: EventSynthesizer,
        on_close: Optional[Callable[[], None]] = None,
    ) -> None:
        self.root = root
        self.synth = synth
        self.on_close = on_close
        self.predictor = WordPredictor()

        self.win: tk.Toplevel | None = None
        self.is_visible: bool = False
        self._shift: bool = False
        self._symbols: bool = False
        self._current_word: str = ""
        self._prev_word: str = ""
        self._line_buffer: str = ""
        self._suggest_offset: int = 0
        self._drag_ox: int = 0
        self._drag_oy: int = 0

        self._suggest_btns: list[tk.Button] = []
        self._key_buttons: list[tuple[tk.Button, str, str]] = []
        self._preview_lbl: tk.Label | None = None
        self._keys_frame: tk.Frame | None = None

    def toggle(self) -> None:
        if self.is_visible:
            self.hide()
        else:
            self.show()

    def show(self) -> None:
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self._apply_noactivate()
            self.is_visible = True
            return

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.configure(bg=BG, highlightbackground=BORDER, highlightthickness=2)
        win.attributes("-topmost", True)

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        kw = min(1160, max(780, int(sw * 0.84)))
        kh = min(410, max(340, int(sh * 0.38)))
        kx = (sw - kw) // 2
        ky = sh - kh - 56
        win.geometry(f"{kw}x{kh}+{kx}+{ky}")

        self.win = win
        self.is_visible = True
        self._build_ui()
        win.update_idletasks()
        self._apply_noactivate()
        self._refresh_suggestions()

    def hide(self) -> None:
        self.is_visible = False
        if self.win is not None and self.win.winfo_exists():
            self.win.withdraw()
        if self.on_close is not None:
            self.on_close()

    def _start_drag(self, event) -> None:
        if self.win is None:
            return
        self._drag_ox = event.x_root - self.win.winfo_x()
        self._drag_oy = event.y_root - self.win.winfo_y()

    def _on_drag(self, event) -> None:
        if self.win is None:
            return
        nx = event.x_root - self._drag_ox
        ny = event.y_root - self._drag_oy
        self.win.geometry(f"+{nx}+{ny}")

    def _apply_noactivate(self) -> None:
        if self.win is None:
            return
        try:
            hwnd = int(self.win.frame(), 16) if self.win.frame() else self.win.winfo_id()
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex |= WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
        except Exception:
            pass

    def _make_btn(
        self,
        parent: tk.Frame,
        text: str,
        command: Callable[[], None],
        bg: str = KEY_BG,
        hover_bg: str = KEY_HOVER,
        fg: str = FG,
        font_size: int = 14,
        bold: bool = False,
        width: int = 0,
    ) -> tk.Button:
        btn = tk.Button(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground="white",
            bd=0,
            relief="flat",
            font=("Segoe UI", font_size, "bold" if bold else "normal"),
            cursor="hand2",
            takefocus=0,
            command=command,
        )
        if width:
            btn.configure(width=width)
        btn.bind("<Enter>", lambda _e, b=btn, hb=hover_bg: b.configure(bg=hb))
        btn.bind("<Leave>", lambda _e, b=btn, ob=bg: b.configure(bg=ob))
        return btn

    def _build_ui(self) -> None:
        assert self.win is not None
        outer = tk.Frame(self.win, bg=BG, padx=8, pady=8)
        outer.pack(fill="both", expand=True)

        # Row 1: 4 word prediction chips with prev/next arrows
        pred_row = tk.Frame(outer, bg=BG)
        pred_row.pack(fill="x", pady=(0, 5))
        for i in range(6):
            pred_row.grid_columnconfigure(i, weight=1 if 1 <= i <= 4 else 0)

        prev_b = self._make_btn(pred_row, "◀", self._prev_suggestions, bg=KEY_SPECIAL, font_size=13, bold=True, width=4)
        prev_b.grid(row=0, column=0, sticky="nsew", padx=2, ipady=8)

        self._suggest_btns.clear()
        for idx in range(4):
            sb = self._make_btn(
                pred_row,
                "",
                lambda i=idx: self._pick_suggestion(i),
                bg=SUGGEST_BG,
                font_size=13,
                bold=True,
            )
            sb.grid(row=0, column=idx + 1, sticky="nsew", padx=2, ipady=8)
            self._suggest_btns.append(sb)

        next_b = self._make_btn(pred_row, "▶", self._next_suggestions, bg=KEY_SPECIAL, font_size=13, bold=True, width=4)
        next_b.grid(row=0, column=5, sticky="nsew", padx=2, ipady=8)

        # Row 2: Action & Live Preview Bar (Move Handle, Clear, Live Buffer, Speak, Hide/Close)
        bar_row = tk.Frame(outer, bg=BG)
        bar_row.pack(fill="x", pady=(0, 6))
        bar_row.grid_columnconfigure(2, weight=1)

        move_lbl = tk.Label(
            bar_row,
            text="⠿ Move",
            bg=KEY_SPECIAL,
            fg=FG,
            padx=10,
            font=("Segoe UI", 11, "bold"),
            cursor="fleur",
        )
        move_lbl.grid(row=0, column=0, sticky="nsew", padx=2, ipady=6)
        move_lbl.bind("<ButtonPress-1>", self._start_drag)
        move_lbl.bind("<B1-Motion>", self._on_drag)

        clr_b = self._make_btn(bar_row, "Clear", self._clear_buffer, bg=KEY_SPECIAL, font_size=11, bold=True, width=7)
        clr_b.grid(row=0, column=1, sticky="nsew", padx=2, ipady=6)

        self._preview_lbl = tk.Label(
            bar_row,
            text="Hover any key to type into active window...",
            bg="#0F141D",
            fg="#60A5FA",
            anchor="w",
            padx=12,
            font=("Segoe UI", 12),
            cursor="fleur",
        )
        self._preview_lbl.grid(row=0, column=2, sticky="nsew", padx=2, ipady=6)
        self._preview_lbl.bind("<ButtonPress-1>", self._start_drag)
        self._preview_lbl.bind("<B1-Motion>", self._on_drag)

        spk_b = self._make_btn(bar_row, "Speak", self._speak_buffer, bg=KEY_SPECIAL, font_size=11, bold=True, width=8)
        spk_b.grid(row=0, column=3, sticky="nsew", padx=2, ipady=6)

        cls_b = self._make_btn(
            bar_row, "✕ Close", self.hide, bg=KEY_CLOSE, hover_bg=KEY_CLOSE_HOVER, font_size=11, bold=True, width=9
        )
        cls_b.grid(row=0, column=4, sticky="nsew", padx=2, ipady=6)

        self._keys_frame = tk.Frame(outer, bg=BG)
        self._keys_frame.pack(fill="both", expand=True)
        self._render_keys()

    def _render_keys(self) -> None:
        assert self._keys_frame is not None
        for w in self._keys_frame.winfo_children():
            w.destroy()
        self._key_buttons.clear()

        if self._symbols:
            rows = [
                [("1", 1), ("2", 1), ("3", 1), ("4", 1), ("5", 1), ("6", 1), ("7", 1), ("8", 1), ("9", 1), ("0", 1)],
                [("@", 1), ("#", 1), ("$", 1), ("%", 1), ("&", 1), ("-", 1), ("+", 1), ("(", 1), (")", 1), ("/", 1)],
                [("*", 1), ('"', 1), ("'", 1), (":", 1), (";", 1), ("!", 1), ("?", 1), ("⌫", 1.5), ("⌫ Word", 1.5)],
                [("ABC", 1.5), (",", 1), ("Space", 4.0), (".", 1), ("↵ Enter", 1.5), ("Hide", 1.0)],
            ]
        else:
            r1 = list("QWERTYUIOP") if self._shift else list("qwertyuiop")
            r2 = list("ASDFGHJKL") if self._shift else list("asdfghjkl")
            r3 = list("ZXCVBNM") if self._shift else list("zxcvbnm")
            rows = [
                [(ch, 1) for ch in r1],
                [("Tab", 1.2)] + [(ch, 1) for ch in r2] + [("'", 1)],
                [("⇧ Shift", 1.5)] + [(ch, 1) for ch in r3] + [("⌫", 1.2), ("⌫ Word", 1.3)],
                [("123", 1.3), (",", 1), ("Space", 4.2), (".", 1), ("↵ Enter", 1.5), ("Hide", 1.0)],
            ]

        for r_idx, row in enumerate(rows):
            rf = tk.Frame(self._keys_frame, bg=BG)
            rf.pack(fill="both", expand=True, pady=2)
            col = 0
            for label, weight in row:
                w_int = max(1, int(round(weight * 10)))
                rf.grid_columnconfigure(col, weight=w_int, uniform=f"r{r_idx}")
                bg = KEY_SPECIAL
                hover = KEY_HOVER
                if len(label) == 1 and label.isalpha():
                    bg = KEY_BG
                elif label == "⇧ Shift" and self._shift:
                    bg = KEY_ACCENT
                elif label == "Hide":
                    bg = KEY_CLOSE
                    hover = KEY_CLOSE_HOVER

                btn = self._make_btn(
                    rf,
                    label,
                    lambda lbl=label: self._on_key(lbl),
                    bg=bg,
                    hover_bg=hover,
                    font_size=15 if len(label) == 1 else 12,
                    bold=(len(label) > 1 or self._shift),
                )
                btn.grid(row=0, column=col, sticky="nsew", padx=2)
                col += 1

    def _on_key(self, label: str) -> None:
        if label == "Hide":
            self.hide()
            return
        if label == "⇧ Shift":
            self._shift = not self._shift
            self._render_keys()
            return
        if label in ("123", "ABC"):
            self._symbols = not self._symbols
            self._render_keys()
            return
        if label == "Space":
            self.synth.send_unicode_text(" ")
            if self._current_word:
                self.predictor.learn(self._current_word, self._prev_word)
                self._prev_word = self._current_word
                self._current_word = ""
            self._line_buffer += " "
            self._suggest_offset = 0
            self._refresh_suggestions()
            return
        if label == "↵ Enter":
            self.synth.send_vk(VK_RETURN)
            if self._current_word:
                self.predictor.learn(self._current_word, self._prev_word)
            self._prev_word = ""
            self._current_word = ""
            self._line_buffer = ""
            self._suggest_offset = 0
            self._refresh_suggestions()
            return
        if label == "Tab":
            self.synth.send_vk(VK_TAB)
            return
        if label == "⌫":
            self.synth.send_vk(VK_BACK)
            if self._current_word:
                self._current_word = self._current_word[:-1]
            if self._line_buffer:
                self._line_buffer = self._line_buffer[:-1]
            self._suggest_offset = 0
            self._refresh_suggestions()
            return
        if label == "⌫ Word":
            count = len(self._current_word) if self._current_word else 1
            for _ in range(count):
                self.synth.send_vk(VK_BACK)
            if self._current_word:
                self._line_buffer = self._line_buffer[: -len(self._current_word)]
                self._current_word = ""
            elif self._line_buffer:
                self._line_buffer = self._line_buffer[:-1]
            self._suggest_offset = 0
            self._refresh_suggestions()
            return

        # Printable character
        self.synth.send_unicode_text(label)
        self._line_buffer += label
        if label.isalpha() or label == "'":
            self._current_word += label
        else:
            if self._current_word:
                self.predictor.learn(self._current_word, self._prev_word)
                self._prev_word = self._current_word
                self._current_word = ""
        if self._shift:
            self._shift = False
            self._render_keys()
        self._suggest_offset = 0
        self._refresh_suggestions()

    def _pick_suggestion(self, idx: int) -> None:
        if idx >= len(self._suggest_btns):
            return
        word = self._suggest_btns[idx].cget("text").strip()
        if not word:
            return
        # Replace any partial word already typed with the full suggested word + trailing space
        for _ in range(len(self._current_word)):
            self.synth.send_vk(VK_BACK)
        self.synth.send_unicode_text(word + " ")

        if self._current_word:
            self._line_buffer = self._line_buffer[: -len(self._current_word)]
        self._line_buffer += word + " "
        self.predictor.learn(word, self._prev_word)
        self._prev_word = word
        self._current_word = ""
        self._suggest_offset = 0
        self._refresh_suggestions()

    def _prev_suggestions(self) -> None:
        self._suggest_offset = max(0, self._suggest_offset - 1)
        self._refresh_suggestions()

    def _next_suggestions(self) -> None:
        self._suggest_offset += 1
        self._refresh_suggestions()

    def _refresh_suggestions(self) -> None:
        suggestions = self.predictor.suggest(
            self._current_word, self._prev_word, limit=4 + self._suggest_offset
        )
        sliced = suggestions[self._suggest_offset : self._suggest_offset + 4]
        for idx, btn in enumerate(self._suggest_btns):
            btn.configure(text=sliced[idx] if idx < len(sliced) else "")

        if self._preview_lbl is not None:
            txt = self._line_buffer[-56:] if self._line_buffer else "Hover any key to type into active window..."
            self._preview_lbl.configure(text=txt, fg=FG if self._line_buffer else MUTED)

    def _clear_buffer(self) -> None:
        self._current_word = ""
        self._prev_word = ""
        self._line_buffer = ""
        self._refresh_suggestions()

    def _speak_buffer(self) -> None:
        text = self._line_buffer.strip()
        if not text:
            return
        safe = text.replace('"', "")
        threading.Thread(
            target=lambda: subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f'Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak("{safe}")',
                ],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=10,
            ),
            daemon=True,
        ).start()
