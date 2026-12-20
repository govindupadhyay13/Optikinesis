from __future__ import annotations

import logging
import os
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

log = logging.getLogger("Optikinesis")
if not log.handlers:
    try:
        appdata = os.environ.get("APPDATA") or str(Path.home())
        log_dir = Path(appdata) / "Optikinesis"
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_dir / "optikinesis.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        log.addHandler(fh)
    except Exception:
        pass
    import sys
    if sys.stderr is not None:
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        log.addHandler(sh)
    log.setLevel(logging.INFO)


def system_summary() -> str:
    return f"Windows {platform.release()} ({platform.version()}) · {platform.machine()}"


@dataclass
class DiagnosticsSnapshot:
    input_injection: bool = True
    motion_source: str = "auto"
    webcam_available: bool = False
    udp_active: bool = False
    udp_port: int = 4242
    motion_active: bool = False
    samples_received: int = 0
    seconds_since_last_sample: Optional[float] = None
    stem_controls: bool = False
    tracking_enabled: bool = False
    connected_headphones: Optional[str] = None
    system: str = ""
    last_motion_error: Optional[str] = None

    def rows(self) -> list[tuple[str, str, bool]]:
        fresh = self.samples_received > 0 and (self.seconds_since_last_sample or 99.0) < 2.0
        last = f" (last {self.seconds_since_last_sample:.1f}s ago)" if self.seconds_since_last_sample is not None else ""
        out = [
            ("Pointer control (Win32 SendInput)", "ready" if self.input_injection else "unavailable", self.input_injection),
            ("Motion source mode", self.motion_source, True),
            ("Webcam head tracking (MediaPipe)", "available" if self.webcam_available else "unavailable", self.webcam_available),
            ("OpenTrack / AirPods UDP listener", f"port {self.udp_port}" if self.udp_active else "off", self.udp_active),
            ("Motion updates running", "yes" if self.motion_active else "no", self.motion_active),
            ("Motion samples received", f"{self.samples_received}{last}", fresh),
            ("Stem / media key controls", "listening" if self.stem_controls else "off", self.stem_controls),
            ("Head tracking", "on" if self.tracking_enabled else "off", self.tracking_enabled),
            ("Connected Bluetooth audio", self.connected_headphones or "none detected", self.connected_headphones is not None),
            ("System", self.system or system_summary(), True),
        ]
        if self.last_motion_error:
            out.append(("Last motion error", self.last_motion_error, False))
        return out

    @property
    def text(self) -> str:
        return "\n".join(f"{label}: {val}" for label, val, _ in self.rows())
