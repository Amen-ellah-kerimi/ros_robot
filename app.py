#!/usr/bin/env python3
"""Standalone Raspberry Pi robot app: USB camera -> YOLO -> browser + Arduino.

No ROS 2 anywhere. Camera/inference logic is the tested Windows reference
(``reference_windows/yolo_usb_demo.py`` + ``usb_camera_test.py``) adapted
only for Linux/V4L2. Run with the existing Pi venv activated:

    python3 app.py
    # then open http://<pi-ip>:5000 from another device on the same network

Autonomous following is OFF at startup (``ROBOT_AUTOFOLLOW=1`` or the
dashboard AUTO button enables it). Manual dashboard commands expire after
~1 s unless re-sent (hold-to-move buttons do this).
"""

import argparse
import logging
import sys
import threading
import time

import cv2

from config import Config, default_model_candidates
from hardware.arduino import ArduinoSerial
from navigation.person_follower import PersonFollower
from perception.camera import LatestFrameCamera
from perception.detector import OnnxPersonDetector, annotate_frame, make_placeholder_frame
try:
    from web.routes import create_app
except ImportError as error:  # Flask missing from the active venv
    print(f"Missing dependency ({error}). Install ONLY the missing packages into the "
          "EXISTING venv, e.g.:\n  pip install flask pyserial\n"
          "Check first with: python3 -c \"import flask, serial, cv2, numpy, onnxruntime\"",
          file=sys.stderr)
    raise SystemExit(2)
from web.state import RobotState

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")


class InferenceWorker(threading.Thread):
    """Latest-frame -> YOLO -> follower/manual arbitration -> Arduino -> JPEG."""

    def __init__(self, cfg, camera, detector, follower, arduino, state):
        super().__init__(name="inference", daemon=True)
        self.cfg = cfg
        self.camera = camera
        self.detector = detector
        self.follower = follower
        self.arduino = arduino
        self.state = state
        self._stop_event = threading.Event()
        self._last_seq = -1
        self._last_placeholder_at = 0.0
        self._fps_ema = None
        self._last_frame_at = None
        self._last_decision = {"action": "STOP", "speed": 0,
                               "reason": "not_started", "target": None}
        self._last_arbitrate_at = 0.0

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            frame, seq, _ts = self.camera.get_latest()
            now = time.monotonic()
            if frame is None:
                self.state.camera_connected = False
                self.state.camera_error = self.camera.error or "no frame yet"
                if now - self._last_placeholder_at >= 0.5:
                    self._last_placeholder_at = now
                    self._publish_placeholder(
                        f"No camera frame ({self.camera.error or 'starting...'})")
                    # No camera -> no trusted person -> ensure STOP once via arbitration.
                    self._arbitrate({"action": "STOP", "speed": 0, "reason": "no_camera", "target": None})
                self._stop_event.wait(0.05)
                continue
            if seq == self._last_seq:
                # No new frame (slow inference on the Pi): still re-arbitrate
                # the last decision a few times a second. AUTO motion commands
                # must keep feeding the Arduino watchdog (~600 ms) even when
                # a single inference takes longer than that.
                if now - self._last_arbitrate_at >= 0.2:
                    self._last_arbitrate_at = now
                    self._arbitrate(self._last_decision)
                self._stop_event.wait(0.005)
                continue
            self._last_seq = seq
            self.state.camera_connected = True
            self.state.camera_error = ""

            if self._last_frame_at is not None:
                gap = now - self._last_frame_at
                if gap > 0:
                    inst = 1.0 / gap
                    self._fps_ema = inst if self._fps_ema is None else 0.9 * self._fps_ema + 0.1 * inst
                    self.state.loop_fps = self._fps_ema or 0.0
            self._last_frame_at = now

            started = time.perf_counter()
            detections = []
            inference_ms = None
            if self.detector is not None:
                try:
                    detections = self.detector.detect(frame)
                except Exception as error:  # noqa: BLE001 - keep feed alive, surface in status
                    logger.warning("Inference failed on a frame: %s", error)
                    detections = []
                inference_ms = (time.perf_counter() - started) * 1000.0

            # Optional IMU: yaw change since this frame was captured.
            # None whenever Arduino/telemetry is unavailable or stale, in
            # which case the follower behaves exactly as before.
            yaw_delta = None
            if self.cfg.imu_bearing_compensation and _ts:
                yaw_delta = self.arduino.yaw_change_since(_ts)
            decision = self.follower.decide(
                detections, frame.shape[1], frame.shape[0],
                yaw_delta_deg=yaw_delta, hfov_deg=self.cfg.imu_hfov_deg).to_dict()
            self._last_decision = decision
            self._last_arbitrate_at = now
            self._arbitrate(decision)

            selected = None
            if decision.get("target"):
                for det in detections:
                    if (abs(det.center_x - decision["target"]["center_x"]) < 1.0
                            and abs(det.center_y - decision["target"]["center_y"]) < 1.0):
                        selected = det
                        break
            action, speed, source = self.state.effective_command["action"], \
                self.state.effective_command["speed"], self.state.effective_command["source"]
            lines = [
                f"YOLO11n | inference {inference_ms:.0f} ms | loop {self.state.loop_fps:.1f} FPS"
                if inference_ms is not None else "YOLO11n | detector unavailable",
                f"People: {len(detections)} | cmd {action} ({source})",
                f"decision: {decision['reason']}",
            ]
            annotated = annotate_frame(frame, detections, selected,
                                       deadzone_frac=self.cfg.deadzone_frac, lines=lines)
            ok, buffer = cv2.imencode(".jpg", annotated,
                                      [cv2.IMWRITE_JPEG_QUALITY, self.cfg.jpeg_quality])
            if not ok:
                logger.warning("Failed to JPEG-encode annotated frame")
                continue
            ts = time.monotonic()
            self.state.publish_frame(buffer.tobytes(),
                                     [d.to_dict() for d in detections],
                                     decision, inference_ms)
            _ = ts

    def _publish_placeholder(self, message):
        frame = make_placeholder_frame(self.cfg.camera_width, self.cfg.camera_height, message)
        ok, buffer = cv2.imencode(".jpg", frame,
                                  [cv2.IMWRITE_JPEG_QUALITY, self.cfg.jpeg_quality])
        if ok:
            self.state.publish_frame(
                buffer.tobytes(), [],
                {"action": "STOP", "speed": 0, "reason": "no_camera", "target": None}, None)

    def _arbitrate(self, decision_dict):
        action, speed, source = self.state.effective(decision_dict)
        self.state.set_effective(action, speed, source)
        # Routes may already have sent manual/STOP immediately; dedup inside
        # ArduinoSerial (with heartbeat refresh) prevents repeats.
        self.arduino.send(action, speed)


def build_detector(cfg, state):
    model_path = cfg.resolved_model_path()
    state.model_path = model_path or ""
    if not model_path:
        tried = "\n".join("  - " + p for p in default_model_candidates() if p)
        state.model_error = f"YOLO model not found. Tried:\n{tried}"
        logger.error("YOLO model not found. Tried:\n%s", tried)
        return None
    try:
        detector = OnnxPersonDetector(
            model_path, image_size=cfg.image_size,
            confidence_threshold=cfg.confidence_threshold,
            iou_threshold=cfg.iou_threshold,
            intra_op_threads=cfg.intra_op_threads)
        state.warmup_ms = detector.warmup_ms
        logger.info("Loaded %s (input %dx%d, warm-up %.1f ms)",
                    model_path, cfg.image_size, cfg.image_size, detector.warmup_ms or -1)
        return detector
    except Exception as error:  # noqa: BLE001 - dashboard must still come up
        state.model_error = str(error)
        logger.error("Failed to load YOLO model %s: %s", model_path, error)
        return None


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Standalone YOLO robot (no ROS 2)")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--camera", default=None, help="/dev/video0 or 'synthetic'")
    parser.add_argument("--model", default=None)
    parser.add_argument("--confidence", type=float, default=None)
    parser.add_argument("--autofollow", action="store_true", help="enable following at startup")
    parser.add_argument("--arduino-port", default=None)
    parser.add_argument("--arduino-protocol", default=None, choices=["csv", "legacy_char"])
    parser.add_argument("--no-arduino", action="store_true")
    parser.add_argument("--synthetic", action="store_true", help="test pattern camera (no USB cam)")
    parser.add_argument("--rotate-180", action=argparse.BooleanOptionalAction, default=None,
                        help="rotate frames 180 degrees at capture (default: off; enable only for upside-down mounts)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    cfg = Config.from_env()
    if args.host: cfg.host = args.host
    if args.port: cfg.port = args.port
    if args.camera: cfg.camera_device = args.camera
    if args.model: cfg.model_path = args.model
    if args.confidence is not None: cfg.confidence_threshold = args.confidence
    if args.autofollow: cfg.autofollow_enabled = True
    if args.arduino_port: cfg.arduino_port = args.arduino_port
    if args.arduino_protocol: cfg.arduino_protocol = args.arduino_protocol
    if args.no_arduino: cfg.arduino_enabled = False
    if args.synthetic: cfg.synthetic = True; cfg.camera_device = "synthetic"
    if args.rotate_180 is not None: cfg.camera_rotate_180 = args.rotate_180
    cfg.validate()

    state = RobotState(autofollow_enabled=cfg.autofollow_enabled,
                       manual_ttl_s=cfg.manual_ttl_s)
    detector = build_detector(cfg, state)

    follower = PersonFollower(
        min_confidence=cfg.min_confidence, min_box_height_px=cfg.min_box_height_px,
        deadzone_frac=cfg.deadzone_frac, close_box_height_frac=cfg.close_box_height_frac,
        lock_gate_frac=cfg.lock_gate_frac, target_loss_timeout_s=cfg.target_loss_timeout_s,
        forward_speed=cfg.forward_speed, backward_speed=cfg.backward_speed,
        turn_speed=cfg.turn_speed)

    arduino = ArduinoSerial(port=cfg.arduino_port or None, baud=cfg.arduino_baud,
                            protocol=cfg.arduino_protocol, enabled=cfg.arduino_enabled,
                            heartbeat_s=cfg.heartbeat_s)

    camera = LatestFrameCamera(device=cfg.camera_device, width=cfg.camera_width,
                               height=cfg.camera_height, fps=cfg.camera_fps,
                               synthetic=cfg.synthetic,
                               rotate_180=cfg.camera_rotate_180).start()
    worker = InferenceWorker(cfg, camera, detector, follower, arduino, state)
    worker.start()

    config_summary = {
        "camera_device": cfg.camera_device, "synthetic": cfg.synthetic,
        "camera_rotate_180": cfg.camera_rotate_180,
        "confidence_threshold": cfg.confidence_threshold,
        "deadzone_frac": cfg.deadzone_frac,
        "close_box_height_frac": cfg.close_box_height_frac,
        "autofollow_at_start": cfg.autofollow_enabled,
        "arduino_protocol": cfg.arduino_protocol,
        "imu_bearing_compensation": cfg.imu_bearing_compensation,
        "imu_hfov_deg": cfg.imu_hfov_deg,
    }
    app = create_app(state, arduino, config_summary)

    logger.info("Dashboard on http://%s:%d (autofollow %s, arduino %s)",
                cfg.host, cfg.port,
                "ON" if cfg.autofollow_enabled else "OFF",
                arduino.status()["port"] or "not found")
    try:
        app.run(host=cfg.host, port=cfg.port, debug=False,
                use_reloader=False, threaded=True)
    except KeyboardInterrupt:
        pass
    finally:
        logger.info("Stopping: sending STOP, closing camera/serial")
        try:
            arduino.stop(force=True)
        finally:
            worker.stop()
            camera.stop()
            arduino.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
