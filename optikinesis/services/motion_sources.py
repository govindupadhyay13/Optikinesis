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
    """Estimates 3D head yaw, pitch, roll at camera FPS using OpenCV + MediaPipe FaceMesh."""

    # 3D generic head model points (mm) for solvePnP
    _MODEL_POINTS_IDX = (1, 152, 33, 263, 61, 291)

    def __init__(self, camera_index: int = 0) -> None:
        self.camera_index = camera_index
        self.on_sample: Optional[Callable[[MotionSample], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        self.on_status: Optional[Callable[[bool], None]] = None
        self.is_running: bool = False
        self.is_available: bool = self._check_available()
        self._thread: Optional[threading.Thread] = None

    @staticmethod
    def _check_available() -> bool:
        try:
            import cv2  # noqa: F401
            import mediapipe as mp  # noqa: F401
            return hasattr(mp, "solutions")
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
        try:
            import cv2
            import mediapipe as mp
            import numpy as np
        except Exception as e:
            self.is_running = False
            if self.on_error:
                self.on_error(f"Webcam dependencies missing: {e}")
            return

        cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(self.camera_index)
        if not cap.isOpened():
            self.is_running = False
            if self.on_error:
                self.on_error(f"Could not open camera {self.camera_index}")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 60)

        face_mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

        model_points = np.array(
            [
                (0.0, 0.0, 0.0),          # Nose tip (1)
                (0.0, -330.0, -65.0),     # Chin (152)
                (-225.0, 170.0, -135.0),  # Left eye outer (33)
                (225.0, 170.0, -135.0),   # Right eye outer (263)
                (-150.0, -150.0, -125.0), # Left mouth (61)
                (150.0, -150.0, -125.0),  # Right mouth (291)
            ],
            dtype=np.float64,
        )
        dist_coeffs = np.zeros((4, 1), dtype=np.float64)
        face_detected = False

        try:
            while self.is_running:
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.01)
                    continue

                h, w = frame.shape[:2]
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res = face_mesh.process(rgb)
                if not res.multi_face_landmarks:
                    if face_detected:
                        face_detected = False
                        if self.on_status:
                            self.on_status(False)
                    continue

                if not face_detected:
                    face_detected = True
                    if self.on_status:
                        self.on_status(True)

                lm = res.multi_face_landmarks[0].landmark
                image_points = np.array(
                    [(lm[idx].x * w, lm[idx].y * h) for idx in self._MODEL_POINTS_IDX],
                    dtype=np.float64,
                )

                focal = float(w)
                cam_matrix = np.array(
                    [[focal, 0.0, w / 2.0], [0.0, focal, h / 2.0], [0.0, 0.0, 1.0]],
                    dtype=np.float64,
                )
                success, rvec, _tvec = cv2.solvePnP(
                    model_points, image_points, cam_matrix, dist_coeffs, flags=cv2.SOLVEPNP_ITERATIVE
                )
                if not success:
                    continue

                rmat, _ = cv2.Rodrigues(rvec)
                angles, *_ = cv2.RQDecomp3x3(rmat)
                # RQDecomp3x3 returns (pitch, yaw, roll) in degrees.
                # Adjust signs so:
                #   Turn head left -> +yaw (cursor moves left)
                #   Look up        -> +pitch (cursor moves up)
                #   Tilt head right-> +roll
                pitch_deg = float(angles[0])
                yaw_deg = float(angles[1])
                roll_deg = float(angles[2])

                sample = MotionSample(
                    timestamp=time.perf_counter(),
                    yaw=AngleMath.radians(yaw_deg),
                    pitch=AngleMath.radians(pitch_deg),
                    roll=AngleMath.radians(roll_deg),
                )
                if self.on_sample is not None:
                    self.on_sample(sample)
        finally:
            face_mesh.close()
            cap.release()
