"""USB camera capture (OpenCV/V4L2) with a one-slot latest-frame buffer.

No queue is allowed to grow: the capture thread always overwrites the
previous frame, so inference/visualisation can never fall behind on stale
frames. Settings reproduce the verified Windows reference
(``../reference_windows/usb_camera_test.py``): FOURCC MJPG set first, then
640x480 @ 30 fps, buffer size 1 — with the Windows-only DirectShow/PyGrabber
device enumeration replaced by the V4L2 device path (``/dev/video0``,
verified on the Pi) and ``CAP_DSHOW`` replaced by ``CAP_V4L2``. As in the
reference script, there is no silent fallback to another camera.
"""

import logging
import threading
import time
from typing import Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger("camera")

# Synthetic source: used only for headless tests where no camera exists.
# Generates a moving pattern at roughly the configured frame rate.


def rotate_frame(frame, rotate_180: bool):
    """Rotate a frame 180 degrees (camera mounted upside down on its stand).

    Applied at capture, before inference/annotation/following, so every
    downstream consumer sees the same upright image.
    """
    if not rotate_180 or frame is None:
        return frame
    return cv2.rotate(frame, cv2.ROTATE_180)


class LatestFrameCamera:
    def __init__(
        self,
        device="/dev/video0",
        width=640,
        height=480,
        fps=30,
        synthetic=False,
        rotate_180=False,
    ):
        self.device = device
        self.width = width
        self.height = height
        self.fps = max(1, fps)
        self.synthetic = synthetic
        self.rotate_180 = rotate_180
        self._cond = threading.Condition()
        self._frame: Optional[np.ndarray] = None
        self._seq = 0
        self._timestamp = 0.0
        self._connected = False
        self._error = ""
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="camera", daemon=True)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def get_latest(self) -> Tuple[Optional[np.ndarray], int, float]:
        """Return (frame copy or None, sequence number, monotonic timestamp)."""
        with self._cond:
            frame = None if self._frame is None else self._frame.copy()
            return frame, self._seq, self._timestamp

    @property
    def connected(self) -> bool:
        with self._cond:
            return self._connected

    @property
    def error(self) -> str:
        with self._cond:
            return self._error

    def _set(self, frame, connected, error=""):
        with self._cond:
            self._frame = frame
            if frame is not None:
                self._seq += 1
                self._timestamp = time.monotonic()
            self._connected = connected
            self._error = error
            self._cond.notify_all()

    def _loop(self):
        if self.synthetic:
            self._synthetic_loop()
        else:
            self._real_loop()

    def _synthetic_loop(self):
        self._set(None, connected=True, error="synthetic camera")
        frame_no = 0
        while not self._stop.is_set():
            started = time.monotonic()
            frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
            frame[:] = (40, 90, 40)
            x = int((frame_no * 7) % max(1, self.width - 120))
            cv2.rectangle(frame, (x, 120), (x + 80, 320), (0, 200, 255), 3)
            cv2.putText(
                frame,
                f"SYNTHETIC frame {frame_no}",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
            )
            self._set(
                rotate_frame(frame, self.rotate_180),
                connected=True,
                error="synthetic camera",
            )
            frame_no += 1
            remaining = 1.0 / self.fps - (time.monotonic() - started)
            if remaining > 0:
                self._stop.wait(remaining)

    def _open(self):
        cap = cv2.VideoCapture(self.device, cv2.CAP_V4L2)
        if not cap.isOpened():
            return None
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _real_loop(self):
        cap = None
        failures = 0
        while not self._stop.is_set():
            if cap is None:
                cap = self._open()
                if cap is None:
                    self._set(
                        None,
                        connected=False,
                        error=f"cannot open camera device {self.device!r}",
                    )
                    logger.warning(
                        "Cannot open camera %s; retrying in 1 s", self.device
                    )
                    self._stop.wait(1.0)
                    continue
                logger.info(
                    "Opened camera %s -> %dx%d @ %.0f fps",
                    self.device,
                    int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                    int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                    cap.get(cv2.CAP_PROP_FPS),
                )
                failures = 0
            ok, frame = cap.read()
            if not ok or frame is None:
                failures += 1
                self._set(None, connected=False, error="camera read failed")
                logger.warning("Camera read failed (%d consecutive)", failures)
                if failures >= 5:
                    cap.release()
                    cap = None
                    failures = 0
                self._stop.wait(0.1)
                continue
            failures = 0
            self._set(rotate_frame(frame, self.rotate_180), connected=True)
        if cap is not None:
            cap.release()
