import queue
import threading
import time

import numpy as np
import pytest

from hardware.arduino import ArduinoSerial, format_command, parse_telemetry_line
from perception.camera import rotate_frame
from perception.detector import IMAGE_SIZE, OnnxPersonDetector, preprocess


class FakeSerial:
    def __init__(self):
        self.writes = []
        self.flushed = 0

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def flush(self):
        self.flushed += 1

    def close(self):
        pass


class FakeSerialWithLines(FakeSerial):
    """Fake serial with a readline() the reader thread can drain."""

    def __init__(self):
        super().__init__()
        self._lines = queue.Queue()

    def push(self, line: str):
        self._lines.put((line + "\n").encode("utf-8"))

    def readline(self):
        try:
            return self._lines.get(timeout=0.05)
        except queue.Empty:
            return b""

    def reset_input_buffer(self):
        pass


class ReadyThenCrashSerial(FakeSerialWithLines):
    """Fake serial: yields one READY line, then its reader dies (USB glitch)."""

    def __init__(self):
        super().__init__()
        self._crashed = False
        self.closed = False

    def readline(self):
        if not self._crashed:
            self._crashed = True
            return b"READY,MPU_OK\n"
        raise OSError("device gone")

    def close(self):
        self.closed = True


def test_rotate_frame_180():
    frame = np.arange(6, dtype=np.uint8).reshape(2, 3, 1).repeat(3, axis=2)
    rotated = rotate_frame(frame, True)
    assert rotated.shape == frame.shape
    assert (rotated == frame[::-1, ::-1]).all()
    assert rotate_frame(frame, False) is frame


def test_format_csv():
    assert format_command("FORWARD", 120) == "CMD,FORWARD,120\n"
    assert format_command("LEFT", 100) == "CMD,LEFT,100\n"
    assert format_command("STOP", 200) == "CMD,STOP,0\n"  # STOP speed forced to 0
    assert format_command("RIGHT", 999) == "CMD,RIGHT,255\n"  # clamped


def test_format_legacy_char():
    assert format_command("FORWARD", 120, "legacy_char") == "z"
    assert format_command("BACKWARD", 120, "legacy_char") == "s"
    assert format_command("LEFT", 120, "legacy_char") == "q"
    assert format_command("RIGHT", 120, "legacy_char") == "d"
    assert format_command("STOP", 0, "legacy_char") == "x"


def test_unknown_action_rejected():
    with pytest.raises(ValueError):
        format_command("JUMP", 10)


def test_preprocess_shape_and_padding():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    tensor, (scale, pad_left, pad_top) = preprocess(frame)
    assert tensor.shape == (1, 3, IMAGE_SIZE, IMAGE_SIZE)
    assert tensor.dtype == np.float32
    assert scale == IMAGE_SIZE / 640
    assert pad_top == (IMAGE_SIZE - 240) // 2  # 480 scaled to 240 tall, centred


def test_arduino_dedup_and_stop():
    fake = FakeSerial()
    arduino = ArduinoSerial(port="/dev/fake", enabled=True, heartbeat_s=60.0,
                            serial_factory=lambda port, baud: fake)
    assert arduino.send("FORWARD", 120) is True
    assert arduino.send("FORWARD", 120) is False  # duplicate suppressed
    assert arduino.send("FORWARD", 120, force=True) is True
    assert arduino.send("STOP", 0, force=True) is True
    assert fake.writes == [b"CMD,FORWARD,120\n", b"CMD,FORWARD,120\n", b"CMD,STOP,0\n"]
    status = arduino.status()
    assert status["connected"] and status["port"] == "/dev/fake"
    assert status["last_command"] == {"action": "STOP", "speed": 0}


def test_arduino_disabled_sends_nothing():
    arduino = ArduinoSerial(enabled=False)
    assert arduino.send("FORWARD", 120) is False
    assert arduino.status()["connected"] is False


def test_parse_telemetry_line():
    assert parse_telemetry_line("TEL,dist=42.50,z=-12.3,blocked=0,moving=1") == {
        "distance_cm": 42.5, "angle_z_deg": -12.3,
        "obstacle_blocked": False, "moving": True}
    assert parse_telemetry_line("TEL,dist=-1.00,z=0.0,blocked=1,moving=0")["distance_cm"] == -1.0
    assert parse_telemetry_line("READY,MPU_OK") is None
    assert parse_telemetry_line("TEL,dist=abc,blocked=9") == {"obstacle_blocked": False}
    assert parse_telemetry_line("") is None


def test_arduino_waits_for_ready_then_moves():
    fake = FakeSerialWithLines()
    arduino = ArduinoSerial(port="/dev/fake", enabled=True, heartbeat_s=60.0,
                            serial_factory=lambda port, baud: fake)
    try:
        # No READY/TEL yet (board still calibrating): motion refused, STOP allowed.
        assert arduino.status()["connected"] is True
        assert arduino.status()["ready"] is False
        assert arduino.send("FORWARD", 120) is False
        assert fake.writes == []
        assert arduino.send("STOP", 0, force=True) is True
        assert fake.writes == [b"CMD,STOP,0\n"]
        fake.push("READY,MPU_OK")
        for _ in range(100):
            if arduino.status()["ready"]:
                break
            threading.Event().wait(0.01)
        assert arduino.status()["ready"] is True
        assert arduino.send("FORWARD", 120, force=True) is True
        assert fake.writes[-1] == b"CMD,FORWARD,120\n"
    finally:
        arduino.disconnect()


def test_arduino_telemetry_reaches_status():
    fake = FakeSerialWithLines()
    arduino = ArduinoSerial(port="/dev/fake", enabled=True,
                            serial_factory=lambda port, baud: fake)
    try:
        fake.push("TEL,dist=25.00,z=90.5,blocked=0,moving=1")
        fake.push("BLOCKED FORWARD dist=10.00")
        for _ in range(100):
            if arduino.status()["telemetry"]:
                break
            threading.Event().wait(0.01)
        status = arduino.status()
        assert status["ready"] is True  # TEL alone proves the loop is running
        assert status["telemetry"] == {"distance_cm": 25.0, "angle_z_deg": 90.5,
                                       "obstacle_blocked": False, "moving": True}
        assert status["telemetry_age_s"] is not None
        assert "BLOCKED" in status["last_ack"]
        fake.push("FAULT,mpu_init")
        for _ in range(100):
            if arduino.status()["fault"]:
                break
            threading.Event().wait(0.01)
        assert arduino.status()["fault"] == "FAULT,mpu_init"
        assert arduino.status()["ready"] is False
        assert arduino.send("FORWARD", 120, force=True) is False
    finally:
        arduino.disconnect()


def test_arduino_reader_death_does_not_block_proven_ready_link():
    # A transient FTDI read error kills the reader thread: telemetry goes
    # stale, but a link that already proved READY must keep accepting
    # motion writes on the same handle (no reopen/reset/recalibration).
    created = []

    def factory(port, baud):
        ser = ReadyThenCrashSerial()
        created.append(ser)
        return ser

    arduino = ArduinoSerial(port="/dev/fake", enabled=True,
                            serial_factory=factory)
    try:
        for _ in range(100):
            if arduino.status()["ready"]:
                break
            threading.Event().wait(0.01)
        assert arduino.status()["ready"] is True
        for _ in range(100):
            if not arduino.status()["reader_alive"]:
                break
            threading.Event().wait(0.01)
        assert arduino.status()["reader_alive"] is False
        assert arduino.status()["ready"] is True  # not revoked by reader death
        assert arduino.send("FORWARD", 120, force=True) is True
        assert len(created) == 1 and created[0].closed is False
        assert created[0].writes == [b"CMD,FORWARD,120\n"]
    finally:
        arduino.disconnect()


def test_yaw_change_since_optional_imu():
    arduino = ArduinoSerial(enabled=False)  # no port: IMU simply unavailable
    assert arduino.yaw_change_since(time.monotonic()) is None
    t0 = time.monotonic()
    arduino._handle_firmware_line("TEL,dist=50.0,z=10.0,blocked=0,moving=0",
                                  monotonic_ts=t0)
    arduino._handle_firmware_line("TEL,dist=50.0,z=16.5,blocked=0,moving=0",
                                  monotonic_ts=t0 + 0.2)
    assert arduino.yaw_change_since(t0) == 6.5
    assert arduino.yaw_change_since(t0 - 1.0) is None  # before buffered history
    arduino._last_telemetry_at = t0 - 10.0  # stale telemetry -> no compensation
    assert arduino.yaw_change_since(t0) is None


def test_imu_compensation_default_off_with_env_override(monkeypatch):
    from config import Config

    monkeypatch.delenv("ROBOT_IMU_COMPENSATION", raising=False)
    assert Config.from_env().imu_bearing_compensation is False
    monkeypatch.setenv("ROBOT_IMU_COMPENSATION", "1")
    assert Config.from_env().imu_bearing_compensation is True


def test_camera_rotate_default_off_with_env_override(monkeypatch):
    from config import Config

    monkeypatch.delenv("ROBOT_CAMERA_ROTATE_180", raising=False)
    assert Config.from_env().camera_rotate_180 is False
    monkeypatch.setenv("ROBOT_CAMERA_ROTATE_180", "1")
    assert Config.from_env().camera_rotate_180 is True
    monkeypatch.setenv("ROBOT_CAMERA_ROTATE_180", "0")
    assert Config.from_env().camera_rotate_180 is False


def test_real_model_loads_and_detects_on_blank():
    detector = OnnxPersonDetector(resolve_model())
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    detections = detector.detect(frame)  # must not raise; blank -> no people
    assert detections == []
    assert detector.warmup_ms is not None


def resolve_model():
    from config import resolve_model_path
    path = resolve_model_path()
    if not path:
        pytest.skip("yolo11n.onnx not found (see models/README.md)")
    return path
