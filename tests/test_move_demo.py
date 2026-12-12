"""Unit tests for scripts/test_arduino_move.py with a fake Arduino link."""

import importlib.util
import os

_SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts",
                       "test_arduino_move.py")
_spec = importlib.util.spec_from_file_location("test_arduino_move", _SCRIPT)
move = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(move)


class FakeArduino:
    def __init__(self, ready=True):
        self.ready = ready
        self.calls = []

    def status(self):
        return {"ready": self.ready}

    def send(self, action, speed=0, force=False):
        self.calls.append((action, speed, force))
        return True


def _quiet(*_args, **_kwargs):
    pass


def test_wait_for_ready_true_and_false():
    assert move.wait_for_ready(FakeArduino(True), timeout_s=1.0, log=_quiet) is True
    fake = FakeArduino(False)
    assert move.wait_for_ready(fake, timeout_s=0.05, poll_s=0.01, log=_quiet) is False


def test_sequence_sends_all_directions_and_ends_stopped():
    fake = FakeArduino()
    steps = [
        ("STOP", 0, 0.01),
        ("FORWARD", 120, 0.03),
        ("STOP", 0, 0.01),
        ("LEFT", 110, 0.03),
        ("STOP", 0, 0.01),
        ("RIGHT", 110, 0.03),
        ("STOP", 0, 0.01),
        ("BACKWARD", 120, 0.03),
        ("STOP", 0, 0.0),
    ]
    move.run_sequence(fake, sequence=steps, heartbeat_s=0.01,
                      sleep_fn=lambda _s: None, log=_quiet)
    actions = [a for a, _, _ in fake.calls]
    for expected in ("FORWARD", "LEFT", "RIGHT", "BACKWARD"):
        assert expected in actions
    assert actions[0] == "STOP"
    assert actions[-1] == "STOP"
    # STOP is always a forced send (bypasses duplicate suppression)
    assert all(f for a, _, f in fake.calls if a == "STOP")
    # motion speeds pass through unchanged without an override
    assert ("LEFT", 110, False) in fake.calls


def test_speed_override_replaces_motion_speeds_only():
    fake = FakeArduino()
    steps = [("FORWARD", 120, 0.02), ("STOP", 0, 0.0)]
    move.run_sequence(fake, sequence=steps, speed_override=77,
                      heartbeat_s=0.01, sleep_fn=lambda _s: None, log=_quiet)
    assert ("FORWARD", 77, False) in fake.calls
    assert ("STOP", 0, True) in fake.calls


def test_default_sequence_shape():
    actions = [a for a, _, _ in move.DEFAULT_SEQUENCE]
    assert actions[0] == "STOP" and actions[-1] == "STOP"
    assert all(s == 0 for a, s, _ in move.DEFAULT_SEQUENCE if a == "STOP")
    assert all(0 < s <= 255 for a, s, _ in move.DEFAULT_SEQUENCE if a != "STOP")
