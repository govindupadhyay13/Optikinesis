from __future__ import annotations

import json
import math
import socket
import struct
import threading
import time
from typing import Callable, Optional

from ..core.math_utils import AngleMath
from ..core.motion import MotionSample


def parse_opentrack_packet(data: bytes, timestamp: Optional[float] = None) -> Optional[MotionSample]:
    """Parses OpenTrack 48-byte 6-DOF UDP packet (x,y,z,yaw,pitch,roll in degrees) or JSON."""
    ts = timestamp if timestamp is not None else time.perf_counter()
    if len(data) >= 48 and data[0:1] != b"{":
        try:
            _x, _y, _z, yaw_deg, pitch_deg, roll_deg = struct.unpack("<6d", data[:48])
            if all(math.isfinite(v) for v in (yaw_deg, pitch_deg, roll_deg)):
                return MotionSample(
                    timestamp=ts,
                    yaw=AngleMath.radians(yaw_deg),
                    pitch=AngleMath.radians(pitch_deg),
                    roll=AngleMath.radians(roll_deg),
                )
        except Exception:
            return None
    elif data.strip().startswith(b"{"):
        try:
            obj = json.loads(data.decode("utf-8"))
            yaw_deg = float(obj.get("yaw", 0.0))
            pitch_deg = float(obj.get("pitch", 0.0))
            roll_deg = float(obj.get("roll", 0.0))
            return MotionSample(
                timestamp=ts,
                yaw=AngleMath.radians(yaw_deg),
                pitch=AngleMath.radians(pitch_deg),
                roll=AngleMath.radians(roll_deg),
            )
        except Exception:
            return None
    return None


class UdpMotionReceiver:
    """Receives head attitude over UDP from AirPods bridges (e.g. OpenTrack / aap-head-tracker)."""

    def __init__(self, port: int = 4242) -> None:
        self.port = port
        self.on_sample: Optional[Callable[[MotionSample], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        self.is_running: bool = False
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None

    def start(self, port: Optional[int] = None) -> None:
        if port is not None:
            self.port = port
        if self.is_running:
            return
        self.is_running = True
        self._thread = threading.Thread(target=self._run, name="Optikinesis.UdpMotion", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.is_running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def _run(self) -> None:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", self.port))
            sock.settimeout(0.5)
            self._sock = sock
        except Exception as e:
            self.is_running = False
            if self.on_error:
                self.on_error(f"UDP bind failed on port {self.port}: {e}")
            return

        while self.is_running:
            try:
                data, _addr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            sample = parse_opentrack_packet(data)
            if sample is not None and self.on_sample is not None:
                self.on_sample(sample)


class WebcamHeadTracker:
    """Estimates head yaw, pitch, roll at camera FPS using OpenCV Haar + Optical Flow."""

    def __init__(self, camera_index: int = 0) -> None:
        self.camera_index = camera_index
        self.on_sample: Optional[Callable[[MotionSample], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        self.on_status: Optional[Callable[[bool], None]] = None
        self.is_running: bool = False
        self.camera_opened: bool = False
        self.face_detected: bool = False
        self.latest_preview_rgb = None
        self.is_available: bool = self._check_available()
        self._thread: Optional[threading.Thread] = None

    @staticmethod
    def _check_available() -> bool:
        try:
            import cv2  # noqa: F401
            import numpy as np  # noqa: F401
            return True
        except Exception:
            return False

    def start(self, camera_index: Optional[int] = None) -> None:
        if camera_index is not None:
            self.camera_index = camera_index
        if self.is_running or not self.is_available:
            return
        self.is_running = True
        self._thread = threading.Thread(target=self._run, name="Optikinesis.WebcamMotion", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.is_running = False
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None

    def _run(self) -> None:
        from .diagnostics import log
        try:
            self._run_inner(log)
        except Exception as exc:
            log.exception("Fatal error in WebcamHeadTracker")
            self.is_running = False
            if self.on_error:
                self.on_error(f"Webcam tracker crashed: {exc}")

    def _run_inner(self, log) -> None:
        try:
            import os
            import sys
            from pathlib import Path
            import cv2
            import numpy as np
        except Exception as e:
            self.is_running = False
            if self.on_error:
                self.on_error(f"Webcam dependencies missing: {e}")
            return

        cap = None
        for attempt in range(3):
            for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF, None):
                c = cv2.VideoCapture(self.camera_index, backend) if backend is not None else cv2.VideoCapture(self.camera_index)
                if c.isOpened():
                    c.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    c.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    got_frame = False
                    for _ in range(12):
                        ok, _test = c.read()
                        if ok and _test is not None:
                            got_frame = True
                            break
                        time.sleep(0.05)
                    if got_frame:
                        cap = c
                        self.camera_opened = True
                        log.info("Webcam %s opened (backend=%s, attempt=%s)", self.camera_index, backend, attempt + 1)
                        break
                c.release()
            if cap is not None:
                break
            time.sleep(0.25)

        if cap is None or not cap.isOpened():
            self.is_running = False
            log.warning("Could not open camera %s", self.camera_index)
            if self.on_error:
                self.on_error(f"Could not open camera {self.camera_index}")
            return

        xml_name = "haarcascade_frontalface_default.xml"
        cascade_candidates = []
        if hasattr(cv2, "data") and hasattr(cv2.data, "haarcascades"):
            cascade_candidates.append(Path(cv2.data.haarcascades) / xml_name)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cascade_candidates.append(Path(meipass) / "cv2" / "data" / xml_name)
            cascade_candidates.append(Path(meipass) / "assets" / xml_name)
        cascade_candidates.append(Path(cv2.__file__).resolve().parent / "data" / xml_name)

        cascade_path = next((str(p) for p in cascade_candidates if p.exists()), "")
        cascade_cls = getattr(cv2, "CascadeClassifier", None)
        cascade = cascade_cls(cascade_path) if (cascade_cls and cascade_path) else None
        log.info("Cascade path=%s empty=%s", cascade_path, cascade.empty() if cascade else True)
        lk_params = dict(
            winSize=(19, 19),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03),
        )

        prev_gray = None
        prev_pts = None
        face_detected = False
        missed_face_frames = 0
        dark_frames = 0
        yaw = 0.0
        pitch = 0.0
        roll = 0.0

        def _seed_features(gray_img, allow_center_fallback: bool = False):
            h, w = gray_img.shape[:2]
            faces = ()
            if cascade is not None and not cascade.empty():
                eq = cv2.equalizeHist(gray_img)
                faces = cascade.detectMultiScale(
                    eq, scaleFactor=1.15, minNeighbors=3, minSize=(50, 50)
                )
            else:
                allow_center_fallback = True
            mask = np.zeros_like(gray_img)
            if len(faces) > 0:
                fx, fy, fw, fh = max(faces, key=lambda r: r[2] * r[3])
                rx1 = max(0, int(fx + fw * 0.20))
                ry1 = max(0, int(fy + fh * 0.18))
                rx2 = min(w, int(fx + fw * 0.80))
                ry2 = min(h, int(fy + fh * 0.82))
            elif allow_center_fallback:
                rx1, ry1 = int(w * 0.28), int(h * 0.20)
                rx2, ry2 = int(w * 0.72), int(h * 0.80)
            else:
                return None, False
            mask[ry1:ry2, rx1:rx2] = 255
            pts = cv2.goodFeaturesToTrack(
                gray_img, maxCorners=40, qualityLevel=0.02, minDistance=7, mask=mask
            )
            return pts, (len(faces) > 0)

        try:
            while self.is_running:
                try:
                    ok, frame = cap.read()
                    if not ok:
                        time.sleep(0.01)
                        continue

                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    h, w = gray.shape[:2]
                    try:
                        small = cv2.resize(cv2.flip(frame, 1), (200, 150))
                        self.latest_preview_rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                    except Exception:
                        pass

                    g_mean = float(gray.mean())
                    g_std = float(gray.std())
                    if (g_mean < 20.0 and g_std < 6.0) or g_std < 2.0:
                        dark_frames += 1
                        if dark_frames == 15 and self.on_error:
                            self.on_error("Camera image is black — check your physical privacy shutter, Fn camera key, or room lighting.")
                    else:
                        if dark_frames >= 15 and self.on_error:
                            self.on_error("")
                        dark_frames = 0

                    if prev_gray is None or prev_pts is None or len(prev_pts) < 10:
                        missed_face_frames += 1
                        pts, found_face = _seed_features(gray, allow_center_fallback=(missed_face_frames >= 3))
                        if pts is None or len(pts) < 6:
                            if face_detected:
                                face_detected = False
                                self.face_detected = False
                                if self.on_status:
                                    self.on_status(False)
                            prev_gray = gray
                            prev_pts = None
                            continue
                        prev_gray = gray
                        prev_pts = pts
                        if found_face:
                            missed_face_frames = 0
                        if not face_detected:
                            face_detected = True
                            self.face_detected = True
                            log.info("Seeded %d optical flow pts (found_face=%s, mean=%.1f)", len(pts), found_face, float(gray.mean()))
                            if self.on_status:
                                self.on_status(True)
                        continue

                    next_pts, status, _err = cv2.calcOpticalFlowPyrLK(
                        prev_gray, gray, prev_pts, None, **lk_params
                    )
                    if next_pts is None or status is None:
                        prev_pts = None
                        continue

                    good_mask = status.reshape(-1) == 1
                    good_new = next_pts[good_mask].reshape(-1, 2)
                    good_old = prev_pts[good_mask].reshape(-1, 2)

                    if len(good_new) < 6:
                        prev_pts = None
                        continue

                    deltas = good_new - good_old
                    dx = float(np.median(deltas[:, 0]))
                    dy = float(np.median(deltas[:, 1]))

                    # Estimate in-plane roll change if enough points
                    d_roll = 0.0
                    if len(good_new) >= 8:
                        mat, _ = cv2.estimateAffinePartial2D(good_old, good_new, method=cv2.LMEDS)
                        if mat is not None:
                            d_roll = math.atan2(float(mat[1, 0]), float(mat[0, 0]))

                    # Convert pixel displacement to head angular displacement (radians)
                    eff_focal = float(w) * 0.45
                    yaw = math.atan2(math.sin(yaw + dx / eff_focal), math.cos(yaw + dx / eff_focal))
                    pitch = math.atan2(math.sin(pitch - dy / eff_focal), math.cos(pitch - dy / eff_focal))
                    roll = math.atan2(math.sin(roll + d_roll), math.cos(roll + d_roll))

                    prev_gray = gray
                    prev_pts = good_new.reshape(-1, 1, 2)

                    sample = MotionSample(
                        timestamp=time.perf_counter(),
                        yaw=yaw,
                        pitch=pitch,
                        roll=roll,
                    )
                    if self.on_sample is not None:
                        self.on_sample(sample)
                except Exception as exc:
                    if self.on_error:
                        self.on_error(f"Webcam frame error: {exc}")
                    prev_pts = None
                    time.sleep(0.05)
        finally:
            self.camera_opened = False
            self.face_detected = False
            cap.release()
