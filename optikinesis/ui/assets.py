from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from typing import Optional


def asset_path(filename: str) -> Optional[Path]:
    """Locate bundled asset in PyInstaller _MEIPASS or local docs/assets."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / filename)
    root = Path(__file__).resolve().parent.parent.parent
    candidates.append(root / "docs" / "assets" / filename)
    for p in candidates:
        if p.exists():
            return p
    return None


def apply_window_icon(win: tk.Toplevel | tk.Tk) -> None:
    ico = asset_path("icon.ico")
    if ico is not None:
        try:
            win.iconbitmap(default=str(ico))
        except Exception:
            pass
