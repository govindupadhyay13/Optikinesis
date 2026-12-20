from __future__ import annotations

import subprocess
import sys
import winreg
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class BluetoothAudioDevice:
    name: str
    is_connected: bool
    likely_supports_motion: bool


def _is_airpods_like(name: str) -> bool:
    low = name.lower()
    return any(k in low for k in ("airpods", "beats fit pro"))


def list_paired_audio_devices() -> list[BluetoothAudioDevice]:
    """Queries Windows PnP Bluetooth audio endpoints quickly via PowerShell."""
    cmd = (
        "Get-PnpDevice -Class AudioEndpoint -Status OK -ErrorAction SilentlyContinue | "
        "Select-Object -ExpandProperty FriendlyName"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", cmd],
            text=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        devices: list[BluetoothAudioDevice] = []
        seen: set[str] = set()
        for line in out.splitlines():
            name = line.strip()
            if not name or name in seen:
                continue
            seen.add(name)
            if "airpods" in name.lower() or "beats" in name.lower() or "bluetooth" in name.lower() or "hands-free" in name.lower():
                devices.append(
                    BluetoothAudioDevice(
                        name=name,
                        is_connected=True,
                        likely_supports_motion=_is_airpods_like(name),
                    )
                )
        return devices
    except Exception:
        return []


def open_windows_sound_settings() -> None:
    try:
        subprocess.Popen(["cmd", "/c", "start", "ms-settings:sound"], shell=False)
    except Exception:
        pass


def open_windows_bluetooth_settings() -> None:
    try:
        subprocess.Popen(["cmd", "/c", "start", "ms-settings:bluetooth"], shell=False)
    except Exception:
        pass


def open_windows_camera_privacy() -> None:
    try:
        subprocess.Popen(["cmd", "/c", "start", "ms-settings:privacy-webcam"], shell=False)
    except Exception:
        pass


def is_windows_camera_allowed() -> bool:
    """Checks Windows Camera Privacy ConsentStore for desktop (NonPackaged) apps."""
    paths = [
        r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam",
        r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam\NonPackaged",
    ]
    for p in paths:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, p, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, "Value")
                if str(val).lower() == "deny":
                    return False
        except OSError:
            continue
    return True


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_NAME = "Optikinesis"


def is_launch_at_startup() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, _APP_NAME)
            return True
    except OSError:
        return False


def set_launch_at_startup(enabled: bool, entry_script: str) -> Optional[str]:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                cmd = f'"{sys.executable}" "{entry_script}" --tray'
                winreg.SetValueEx(key, _APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, _APP_NAME)
                except FileNotFoundError:
                    pass
        return None
    except Exception as e:
        return str(e)
