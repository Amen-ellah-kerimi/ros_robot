import numpy as np
import pytest

from hardware.arduino import ArduinoSerial, format_command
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
