"""Central configuration for the standalone robot app.

Every value can be overridden with an environment variable (prefix ``ROBOT_``)
or from the command line in ``app.py``. Defaults reproduce the verified
Windows reference pipeline: MJPG 640x480 @ 30 fps USB camera, the bundled
YOLO11n ONNX model at 320x320, person class 0, confidence 0.70, IoU 0.35
(see ``reference_windows/yolo_usb_demo.py``).
"""

from dataclasses import dataclass, field
import os


def _env(name, default):
    value = os.environ.get(name)
    return default if value is None or value == "" else value


def _env_int(name, default):
    return int(_env(name, default))


def _env_float(name, default):
    return float(_env(name, default))


def _env_bool(name, default):
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


_HERE = os.path.dirname(os.path.abspath(__file__))


def default_model_candidates():
    """Model locations tried in order."""
    return [
        _env("ROBOT_MODEL_PATH", ""),
        os.path.join(_HERE, "models", "yolo11n.onnx"),
        os.path.join(os.getcwd(), "yolo11n.onnx"),
    ]


def resolve_model_path():
    for candidate in default_model_candidates():
        if candidate and os.path.isfile(candidate):
            return os.path.normpath(candidate)
    return None


@dataclass
class Config:
    # Camera
    camera_device: str = "/dev/video0"  # or "synthetic" for headless tests
    camera_width: int = 640
    camera_height: int = 480
    camera_fps: int = 30
    # Frames are NOT rotated by default: the current (replacement) camera is
    # mounted upright. The original camera sat upside-down on its stand and
    # needed a 180-degree rotation at capture (before inference/following);
    # enable that only for an inverted mount with ROBOT_CAMERA_ROTATE_180=1
    # or --rotate-180. Always verify in the dashboard that a person on the
    # robot's left appears on the left of the feed before AUTO follow.
    camera_rotate_180: bool = False
    synthetic: bool = False

    # YOLO (must match the bundled ONNX model interface)
    model_path: str = ""  # resolved at startup if empty
    image_size: int = 320
    confidence_threshold: float = 0.70
    iou_threshold: float = 0.35
    person_class_id: int = 0
    intra_op_threads: int = 2

    # Person following (see navigation/person_follower.py for semantics)
    autofollow_enabled: bool = False  # safety: off until operator enables it
    min_confidence: float = 0.60
    min_box_height_px: float = 30.0
    deadzone_frac: float = 0.12  # fraction of image width each side of centre
    # 1.0 = visual standoff OFF (only a frame-filling box stops the follower).
    # Stopping distance is governed by the Arduino ultrasonic gate (<=13 cm,
    # calibrated on the prototype), not by this camera proxy. Lower it only
    # if an earlier visual stop is wanted.
    close_box_height_frac: float = 1.0  # box height >= this * frame height -> STOP
    lock_gate_frac: float = 0.25
    target_loss_timeout_s: float = 1.0
    forward_speed: int = 140
    backward_speed: int = 120
    turn_speed: int = 120
    # Optional IMU bearing compensation (STUDENT_GUIDE §9): gyro-Z telemetry
    # only corrects the person's bearing for rotation during inference.
    # DEFAULT OFF (opt-in with ROBOT_IMU_COMPENSATION=1) so the proven demo
    # path never depends on it; also auto-disabled whenever telemetry is
    # unavailable/stale.
    imu_bearing_compensation: bool = False
    imu_hfov_deg: float = 65.0  # assumed horizontal FOV used for the correction

    # Arduino serial
    arduino_port: str = ""  # empty = auto-detect ttyACM*/ttyUSB*
    arduino_baud: int = 9600  # FTDI Nano clone in this robot: 9600 verified, 115200 never decoded
    arduino_protocol: str = "csv"  # "csv" (CMD,FWD,spd) or "legacy_char" (z/s/q/d/x)
    arduino_enabled: bool = True
    heartbeat_s: float = 0.25  # min interval between repeat (non-STOP) sends

    # Web dashboard
    host: str = "0.0.0.0"
    port: int = 5000
    stream_fps: int = 20
    jpeg_quality: int = 75

    # Manual control sent from the dashboard expires after this long unless
    # the button is still held (the UI re-sends while held).
    manual_ttl_s: float = 1.0

    model_path_resolved: str = field(default="", repr=False)

    def resolved_model_path(self):
        if self.model_path:
            return self.model_path
        if self.model_path_resolved:
            return self.model_path_resolved
        found = resolve_model_path()
        self.model_path_resolved = found or ""
        return found

    @classmethod
    def from_env(cls):
        cfg = cls()
        cfg.camera_device = _env("ROBOT_CAMERA", cfg.camera_device)
        cfg.synthetic = cfg.camera_device == "synthetic" or _env_bool("ROBOT_SYNTHETIC", cfg.synthetic)
        cfg.camera_width = _env_int("ROBOT_CAMERA_WIDTH", cfg.camera_width)
        cfg.camera_height = _env_int("ROBOT_CAMERA_HEIGHT", cfg.camera_height)
        cfg.camera_fps = _env_int("ROBOT_CAMERA_FPS", cfg.camera_fps)
        cfg.camera_rotate_180 = _env_bool("ROBOT_CAMERA_ROTATE_180", cfg.camera_rotate_180)
        cfg.model_path = _env("ROBOT_MODEL_PATH", cfg.model_path)
        cfg.image_size = _env_int("ROBOT_IMAGE_SIZE", cfg.image_size)
        cfg.confidence_threshold = _env_float("ROBOT_CONFIDENCE", cfg.confidence_threshold)
        cfg.iou_threshold = _env_float("ROBOT_IOU", cfg.iou_threshold)
        cfg.intra_op_threads = _env_int("ROBOT_INFERENCE_THREADS", cfg.intra_op_threads)
        cfg.autofollow_enabled = _env_bool("ROBOT_AUTOFOLLOW", cfg.autofollow_enabled)
        cfg.min_confidence = _env_float("ROBOT_MIN_CONFIDENCE", cfg.min_confidence)
        cfg.deadzone_frac = _env_float("ROBOT_DEADZONE", cfg.deadzone_frac)
        cfg.close_box_height_frac = _env_float("ROBOT_CLOSE_HEIGHT_FRAC", cfg.close_box_height_frac)
        cfg.forward_speed = _env_int("ROBOT_FORWARD_SPEED", cfg.forward_speed)
        cfg.turn_speed = _env_int("ROBOT_TURN_SPEED", cfg.turn_speed)
        cfg.imu_bearing_compensation = _env_bool(
            "ROBOT_IMU_COMPENSATION", cfg.imu_bearing_compensation)
        cfg.imu_hfov_deg = _env_float("ROBOT_IMU_HFOV_DEG", cfg.imu_hfov_deg)
        cfg.arduino_port = _env("ROBOT_ARDUINO_PORT", cfg.arduino_port)
        cfg.arduino_baud = _env_int("ROBOT_ARDUINO_BAUD", cfg.arduino_baud)
        cfg.arduino_protocol = _env("ROBOT_ARDUINO_PROTOCOL", cfg.arduino_protocol)
        cfg.arduino_enabled = _env_bool("ROBOT_ARDUINO", cfg.arduino_enabled)
        cfg.host = _env("ROBOT_HOST", cfg.host)
        cfg.port = _env_int("ROBOT_PORT", cfg.port)
        return cfg

    def validate(self):
        if self.camera_width <= 0 or self.camera_height <= 0 or self.camera_fps <= 0:
            raise ValueError("camera width/height/fps must be positive")
        if not (0.0 < self.confidence_threshold <= 1.0):
            raise ValueError("confidence_threshold must be in (0, 1]")
        if not (0.0 <= self.iou_threshold <= 1.0):
            raise ValueError("iou_threshold must be in [0, 1]")
        if not (0.0 <= self.deadzone_frac < 0.5):
            raise ValueError("deadzone_frac must be in [0, 0.5)")
        if not (0.0 < self.close_box_height_frac <= 1.0):
            raise ValueError("close_box_height_frac must be in (0, 1]")
        if not (10.0 <= self.imu_hfov_deg <= 360.0):
            raise ValueError("imu_hfov_deg must be in [10, 360]")
        for name in ("forward_speed", "backward_speed", "turn_speed"):
            if not (0 <= getattr(self, name) <= 255):
                raise ValueError(f"{name} must be a PWM value in [0, 255]")
        if self.arduino_protocol not in ("csv", "legacy_char"):
            raise ValueError("arduino_protocol must be 'csv' or 'legacy_char'")
        return self
