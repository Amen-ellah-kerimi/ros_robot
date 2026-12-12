"""Thread-safe shared robot state between inference worker, web UI and API."""

import threading
import time


class RobotState:
    def __init__(self, autofollow_enabled=False, manual_ttl_s=1.0):
        self._lock = threading.Lock()
        self._frame_cond = threading.Condition(self._lock)
        self.mode = "manual"  # "manual" | "auto"
        self.autofollow_enabled = bool(autofollow_enabled)
        self.manual_ttl_s = manual_ttl_s
        self.manual_action = "STOP"
        self.manual_speed = 0
        self.manual_expires_at = 0.0
        self.detections = []
        self.decision = {"action": "STOP", "speed": 0, "reason": "not_started", "target": None}
        self.effective_command = {"action": "STOP", "speed": 0}
        self.inference_ms = None
        self.warmup_ms = None
        self.loop_fps = 0.0
        self.camera_connected = False
        self.camera_error = ""
        self.model_error = ""
        self.model_path = ""
        self.jpeg = None
        self.frame_seq = 0
        self.frames_processed = 0
        self.started_at = time.monotonic()

    # -- frames -----------------------------------------------------------
    def publish_frame(self, jpeg: bytes, detections, decision_dict, inference_ms):
        with self._frame_cond:
            self.jpeg = jpeg
            self.frame_seq += 1
            self.frames_processed += 1
            self.detections = detections
            self.decision = decision_dict
            self.inference_ms = inference_ms
            self._frame_cond.notify_all()
            return self.frame_seq

    def wait_for_jpeg(self, since_seq, timeout=2.0):
        """Return (jpeg, seq) for the newest frame after ``since_seq``."""
        deadline = time.monotonic() + timeout
        with self._frame_cond:
            while self.jpeg is None or self.frame_seq == since_seq:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._frame_cond.wait(timeout=min(remaining, 0.5))
            return self.jpeg, self.frame_seq

    def snapshot(self):
        with self._lock:
            return {
                "jpeg": self.jpeg, "frame_seq": self.frame_seq,
                "detections": list(self.detections), "decision": dict(self.decision),
                "inference_ms": self.inference_ms, "loop_fps": self.loop_fps,
            }

    # -- control ------------------------------------------------------------
    def set_manual(self, action, speed):
        with self._lock:
            self.mode = "manual"
            self.manual_action = action
            self.manual_speed = int(speed)
            self.manual_expires_at = time.monotonic() + self.manual_ttl_s

    def set_mode(self, mode, autofollow_enabled=None):
        with self._lock:
            self.mode = mode
            if autofollow_enabled is not None:
                self.autofollow_enabled = bool(autofollow_enabled)
            if mode == "manual":
                self.manual_action = "STOP"
                self.manual_speed = 0
                self.manual_expires_at = time.monotonic() + self.manual_ttl_s

    def stop_manual(self):
        with self._lock:
            self.manual_action = "STOP"
            self.manual_speed = 0
            self.manual_expires_at = time.monotonic() + self.manual_ttl_s

    def effective(self, follower_decision):
        """Decide the command to send now. Returns (action, speed, source).

        Manual commands expire (dead-man's switch): an expired manual
        command becomes STOP. Auto commands come from the follower only
        when autofollow is enabled; otherwise STOP.
        """
        now = time.monotonic()
        with self._lock:
            mode, enabled = self.mode, self.autofollow_enabled
            manual = (self.manual_action, self.manual_speed,
                      now < self.manual_expires_at)
            if mode == "manual":
                if manual[2]:
                    return manual[0], manual[1], "manual"
                return "STOP", 0, "manual_expired"
            if enabled:
                return follower_decision["action"], int(follower_decision["speed"]), "auto"
            return "STOP", 0, "auto_disabled"

    def set_effective(self, action, speed, source):
        with self._lock:
            self.effective_command = {"action": action, "speed": int(speed), "source": source}

    # -- status ---------------------------------------------------------------
    def status(self, arduino_status, config_summary=None):
        with self._lock:
            return {
                "mode": self.mode,
                "autofollow_enabled": self.autofollow_enabled,
                "manual": {"action": self.manual_action, "speed": self.manual_speed},
                "effective_command": dict(self.effective_command),
                "detections": list(self.detections),
                "person_count": len(self.detections),
                "decision": dict(self.decision),
                "inference_ms": (None if self.inference_ms is None
                                 else round(float(self.inference_ms), 1)),
                "warmup_ms": (None if self.warmup_ms is None else round(float(self.warmup_ms), 1)),
                "loop_fps": round(float(self.loop_fps), 1),
                "frames_processed": self.frames_processed,
                "camera_connected": self.camera_connected,
                "camera_error": self.camera_error,
                "model_error": self.model_error,
                "model_path": self.model_path,
                "arduino": arduino_status,
                "uptime_s": round(time.monotonic() - self.started_at, 1),
                "config": config_summary or {},
            }
