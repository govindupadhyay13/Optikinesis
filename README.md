# OptiKinesis (Windows)

Hands-free head-tracking pointer & gesture control for Windows.

🌐 **Website:** [https://govindupadhyay13.github.io/Optikinesis/](https://govindupadhyay13.github.io/Optikinesis/)

## Features
- **120 Hz Smoothed Head Pointer** — Velocity-based relative mapping with deadzone, bounded acceleration, and frame-rate-independent exponential smoothing (`PointerMapper`, `PointerSmoother`).
- **Pre-gesture Cursor Restore** — `CursorHistory` ring buffer restores the pointer to where you were looking *before* a nod or shake nudged it.
- **Smart Hover Click (Dwell)** — Rest on a button, link, tab, menu item, or input field to fill the progress ring and click; uses **Windows UI Automation (`IUIAutomation`)** + pointing-hand cursor detection so resting on plain text never clicks, and pauses while typing.
- **Head Gestures** — Shape-based **Nod** (click), **Shake** (4-swing pause/resume), and **Tilt Left/Right** (configurable).
- **AirPods Stem / Media Key Controls** — Captures `VK_MEDIA_PLAY_PAUSE` (1×), `VK_MEDIA_NEXT_TRACK` (2×), `VK_MEDIA_PREV_TRACK` (3×) via a low-level keyboard hook.
- **Scroll Mode** — Look up/down/left/right to scroll smoothly.
- **Global Hotkeys** — `Ctrl+Alt+T` (pause/resume), `Ctrl+Alt+S` (scroll mode), `Ctrl+Alt+C` (recenter), `Ctrl+Alt+D` (drag lock).
- **Motion Sources** — Built-in **Webcam Head Tracking** (OpenCV + MediaPipe 3D pose) and **OpenTrack / AirPods UDP Bridge** (`UDP :4242` binary 6-DOF or JSON).
- **Native Win32 Overlays & System Tray** — Click-through layered dwell ring, click pulse ripple, bottom HUD toasts, 5-pane Settings UI, and Guided Tour with automatic nod calibration.

## Running
```powershell
cd Optikinesis
python run_optikinesis.py
```

## Running Tests
```powershell
cd Optikinesis
python -m pytest -v
```
