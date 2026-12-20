# OptiKinesis

**Hands-free head-tracking pointer & gesture control for Windows and macOS.**

🌐 **Website & Direct Downloads:** [https://govindupadhyay13.github.io/Optikinesis/](https://govindupadhyay13.github.io/Optikinesis/)

---

## Features

### Precision Head Pointer
- **120 Hz Smoothed Cursor Pipeline** — Relative angular-velocity mapping (`PointerMapper`) with deadzone tremor filtering, bounded acceleration, and frame-rate-independent exponential smoothing (`PointerSmoother`).
- **Seamless Mouse / Trackpad Handoff** — Move a physical mouse or trackpad anytime; OptiKinesis adopts the new cursor position automatically without fighting you.
- **Multi-Monitor Support** — Moves smoothly across shared display edges while clamping cleanly to active monitors.
- **Pre-Gesture Target Restore** — A 360-frame `CursorHistory` ring buffer restores the pointer to where you were aiming right before a nod or shake nudged it.

### Smart Hover Click (Dwell)
- **Context-Aware Clickable Detection** — Uses **Windows UI Automation** (`IUIAutomation`) and pointing-hand cursor detection so resting on buttons, links, tabs, menus, or input fields fills the circular progress ring and clicks—while resting on plain readable text never clicks.
- **Typing Protection** — Automatically pauses hover-clicking while you are typing on the keyboard.
- **Click-Through Visual Overlays** — Native layered progress ring, click pulse ripple, and translucent bottom HUD status toasts.

### Head Gestures & Scroll Mode
| Gesture / Input | Default Action | Notes |
|---|---|---|
| **Turn your head** | Move pointer | Smooth, accelerated, multi-monitor aware |
| **Rest on a clickable element** | Hover click | Smart UI Automation detection with progress ring |
| **Gentle nod** | Left click | Lands at your pre-nod aim; auto-calibrated during setup |
| **Tilt left or right (hold 2s)** | Toggle Scroll Mode | Look up/down/left/right to scroll; tilt 2s again to exit |
| **Shake head (4 swings)** | Pause / resume tracking | Disabled during Scroll Mode to prevent accidental pauses |
| **Media / Stem 1× · 2× · 3×** | Left click · Right click · Scroll mode | Captures Bluetooth headphone media keys (`Play/Pause`, `Next`, `Previous`) |

*All triggers are remappable in **Settings › Clicks & Gestures** (Left/Right/Double/Middle click, Drag lock, Scroll mode, Pause/Resume, Recenter, Back/Forward, Task View, Virtual Desktop switching, Screenshot).*

### Global Keyboard Shortcuts
- **`Ctrl+Alt+T`** — Pause / resume head tracking
- **`Ctrl+Alt+S`** — Toggle Scroll Mode
- **`Ctrl+Alt+C`** — Recenter cursor on the active display
- **`Ctrl+Alt+D`** — Start / drop drag lock

### Onboarding, Dashboard & System Tray
- **6-Step Guided Setup Wizard** — *Welcome → Permissions & Privacy (camera check & Windows Camera Privacy shortcut) → Personalize (stage, click style, speed) → Rules & Controls → Live Test & Auto Nod Calibration → Summary*.
- **Full-Screen Control Center Dashboard** — Live 4-tile KPI overview, 5 configuration panes (*Overview & Setup*, *Devices & Input*, *Pointer & Speed*, *Clicks & Gestures*, *Shortcuts & Diagnostics*), live sensor telemetry, and 1-click diagnostic export.
- **Windows Taskbar & System Tray** — Always visible in the Windows Taskbar with quick tray controls and optional Windows startup launch (`--tray`).

### Input Sources
- **Built-in Webcam Head Tracking** — Real-time OpenCV Haar + Lucas-Kanade optical flow head tracker with automatic center-region fallback and camera index switching (`Cam 0 / 1 / 2`).
- **OpenTrack / Wireless Sensor UDP Bridge** — Listens on `UDP :4242` for 6-DOF binary OpenTrack or JSON head-attitude packets.
- **macOS Companion (`Optikinesis.mac/`)** — Native Swift macOS implementation with CoreMotion headphone tracking support.

---

## Download & Run

### Standalone App (No IDE Required)
- **Windows (`OptiKinesis.exe`):** Download from [https://govindupadhyay13.github.io/Optikinesis/](https://govindupadhyay13.github.io/Optikinesis/) and launch directly.
- **macOS (`OptiKinesis.dmg`):** Download from [https://govindupadhyay13.github.io/Optikinesis/](https://govindupadhyay13.github.io/Optikinesis/), open, and drag **OptiKinesis.app** to Applications.

### Run From Source (Windows)
```powershell
git clone https://github.com/govindupadhyay13/Optikinesis.git
cd Optikinesis
pip install -r requirements.txt
python run_optikinesis.py
```
Or double-click **`Start OptiKinesis.bat`** to auto-create `.venv`, install dependencies, and launch.

### Run Unit Tests
```powershell
cd Optikinesis
python -m pytest -v
```
