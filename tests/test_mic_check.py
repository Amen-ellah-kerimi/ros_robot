"""Unit tests for scripts/test_arduino_mic_check.py against a fake
firmware that behaves like firmware/v1_serial_mic_check: it announces
READY at boot and answers MIC_CHECK with an increasing count.
"""

import importlib.util
import os
import queue

import pytest

_SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts",
                       "test_arduino_mic_check.py")
_spec = importlib.util.spec_from_file_location("test_arduino_mic_check", _SCRIPT)
mic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mic)


class FakeFirmwareSerial:
    """In-memory stand-in for the v1 Nano sketch over pyserial."""

    def __init__(self, respond=True):
        self.respond = respond
        self.writes = []
        self._lines = queue.Queue()
        self._count = 0
        self._lines.put(b"READY,MIC_CHECK_V1\n")
        self._lines.put(b"v1 mic-check ready: send MIC_CHECK\n")

    def push(self, line: str):
        self._lines.put((line + "\n").encode("utf-8"))

    def write(self, data):
        self.writes.append(data)
        if self.respond and b"MIC_CHECK" in data:
            self._count += 1
            self.push(f"MIC_CHECK received count={self._count}")
        return len(data)

    def flush(self):
        pass

    def readline(self):
        try:
            return self._lines.get(timeout=0.05)
        except queue.Empty:
            return b""

    def close(self):
        pass


def _quiet(*_args, **_kwargs):
    pass


def test_wait_for_ready_consumes_boot_lines():
    fake = FakeFirmwareSerial()
    assert mic.wait_for_ready(fake, timeout_s=2.0, log=_quiet) is True


def test_mic_check_round_trip():
    fake = FakeFirmwareSerial()
    assert mic.wait_for_ready(fake, timeout_s=2.0, log=_quiet) is True
    ok, reply, elapsed = mic.mic_check_once(fake, timeout_s=2.0, log=_quiet)
    assert ok is True
    assert reply == "MIC_CHECK received count=1"
    assert elapsed >= 0
    assert fake.writes == [b"MIC_CHECK\n"]


def test_repeated_checks_get_increasing_counts():
    fake = FakeFirmwareSerial()
    mic.wait_for_ready(fake, timeout_s=2.0, log=_quiet)
    results = mic.run_checks(fake, count=3, timeout_s=2.0, interval_s=0,
                             log=_quiet)
    assert [ok for ok, _, _ in results] == [True, True, True]
    assert [reply for _, reply, _ in results] == [
        "MIC_CHECK received count=1",
        "MIC_CHECK received count=2",
        "MIC_CHECK received count=3",
    ]
    assert fake.writes == [b"MIC_CHECK\n"] * 3


def test_unrelated_lines_before_reply_are_ignored():
    fake = FakeFirmwareSerial()
    mic.wait_for_ready(fake, timeout_s=2.0, log=_quiet)
    fake.push("TEL,dist=42.50,z=0.0,blocked=0,moving=0")  # not an ack
    ok, reply, _ = mic.mic_check_once(fake, timeout_s=2.0, log=_quiet)
    assert ok is True
    assert reply.startswith("MIC_CHECK received")


def test_no_reply_times_out_cleanly():
    fake = FakeFirmwareSerial(respond=False)
    mic.wait_for_ready(fake, timeout_s=2.0, log=_quiet)
    ok, reply, elapsed = mic.mic_check_once(fake, timeout_s=0.3, log=_quiet)
    assert ok is False
    assert reply == ""
    assert elapsed < 2.0
    results = mic.run_checks(fake, count=2, timeout_s=0.3, interval_s=0,
                             log=_quiet)
    assert [ok for ok, _, _ in results] == [False, False]


def test_main_rejects_missing_port(monkeypatch):
    monkeypatch.setattr(mic, "_default_port", lambda: "")
    assert mic.main([]) == 1


def test_main_happy_path_uses_monkeypatched_serial(monkeypatch):
    fake = FakeFirmwareSerial()
    monkeypatch.setattr(mic, "_open_serial", lambda port, baud: fake)
    monkeypatch.setattr(mic, "_default_port", lambda: "/dev/fake")
    assert mic.main(["--count", "2", "--interval", "0"]) == 0
    assert fake.writes == [b"MIC_CHECK\n"] * 2


@pytest.mark.parametrize("line", ["MIC_CHECK received", "MIC_CHECK received count=9"])
def test_expected_prefix(line):
    assert line.startswith(mic.EXPECTED_PREFIX)
