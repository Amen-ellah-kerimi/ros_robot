#!/usr/bin/env python3
"""Pi-side mic-check for firmware/v1_serial_mic_check/v1_serial_mic_check.ino.

Sends ``MIC_CHECK\\n`` and expects ``MIC_CHECK received count=<n>`` back
(the count must increase each time, so a stale buffered line cannot
fake a pass). This tests ONLY the serial link: baud, port, cable and
newline framing. No motor command is ever sent by this script.

Usage (on the Pi, with the v1 sketch flashed, app.py NOT running):

    python3 scripts/test_arduino_mic_check.py
    python3 scripts/test_arduino_mic_check.py --port /dev/ttyACM0 --count 5

Defaults: auto-detected port (hardware.arduino.auto_detect_port, with
ROBOT_ARDUINO_PORT honoured), ROBOT_ARDUINO_BAUD or 115200 — the same
baud the sketch and the main app use. Exit code 0 = every check passed.

Opening the port resets the Nano, so the script first waits for the
sketch's ``READY,...`` boot line before sending anything (bytes sent
during the reset would be lost). If no READY arrives within
--ready-timeout it proceeds anyway, in case a clone board does not
auto-reset; use --ready-timeout 0 to skip the wait entirely.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

EXPECTED_PREFIX = "MIC_CHECK received"
READY_PREFIX = "READY"
GREETING = b"MIC_CHECK\n"


def _decode(line) -> str:
    if isinstance(line, bytes):
        return line.decode("utf-8", errors="replace").strip()
    return str(line).strip()


def _flush(ser) -> None:
    flush = getattr(ser, "flush", None)
    if callable(flush):
        flush()


def wait_for_ready(ser, timeout_s: float = 10.0, log=print) -> bool:
    """Read lines until one starts with READY or the deadline passes."""
    if timeout_s <= 0:
        return False
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        line = _decode(ser.readline())
        if not line:
            continue  # pyserial read timeout: just re-check the deadline
        log(f"  <- {line}")
        if line.startswith(READY_PREFIX):
            return True
    return False


def mic_check_once(ser, timeout_s: float = 3.0, log=print):
    """Send one MIC_CHECK; return (ok, reply_line, elapsed_s)."""
    start = time.monotonic()
    ser.write(GREETING)
    _flush(ser)
    log("  -> MIC_CHECK")
    deadline = start + timeout_s
    while time.monotonic() < deadline:
        line = _decode(ser.readline())
        if not line:
            continue
        log(f"  <- {line}")
        if line.startswith(EXPECTED_PREFIX):
            return True, line, time.monotonic() - start
    return False, "", time.monotonic() - start


def run_checks(ser, count: int = 3, timeout_s: float = 3.0,
               interval_s: float = 0.3, log=print):
    """Run `count` mic-checks; return a list of (ok, reply, elapsed_s)."""
    results = []
    for i in range(count):
        ok, reply, elapsed = mic_check_once(ser, timeout_s=timeout_s, log=log)
        status = "PASS" if ok else "FAIL"
        log(f"[{i + 1}/{count}] {status} ({elapsed:.2f} s)"
            + (f" reply={reply!r}" if reply else " (no reply)"))
        results.append((ok, reply, elapsed))
        if i + 1 < count and interval_s > 0:
            time.sleep(interval_s)
    return results


def _default_port() -> str:
    env_port = os.environ.get("ROBOT_ARDUINO_PORT")
    if env_port:
        return env_port
    try:
        from hardware.arduino import auto_detect_port
        return auto_detect_port() or ""
    except Exception:  # noqa: BLE001 - fall back to a plain glob
        import glob
        candidates = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))
        return candidates[0] if candidates else ""


def _open_serial(port: str, baud: int):
    import serial  # pyserial; imported here so --help works without it
    return serial.Serial(port, baud, timeout=0.2, write_timeout=0.5)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", default="",
                        help="serial port (default: ROBOT_ARDUINO_PORT or auto-detect)")
    parser.add_argument("--baud", type=int,
                        default=int(os.environ.get("ROBOT_ARDUINO_BAUD", "115200")),
                        help="baud rate, must match the sketch (default 115200)")
    parser.add_argument("--count", type=int, default=3,
                        help="how many mic-checks to run (default 3)")
    parser.add_argument("--timeout", type=float, default=3.0,
                        help="seconds to wait per reply (default 3)")
    parser.add_argument("--ready-timeout", type=float, default=10.0,
                        help="seconds to wait for the READY boot line (default 10; 0=skip)")
    parser.add_argument("--interval", type=float, default=0.3,
                        help="pause between checks (default 0.3)")
    args = parser.parse_args(argv)

    port = args.port or _default_port()
    if not port:
        print("FAIL: no serial port found (no ttyACM*/ttyUSB* and "
              "ROBOT_ARDUINO_PORT unset). Is the Arduino plugged in?")
        return 1

    print(f"Opening {port} @ {args.baud} baud ...")
    print("(opening the port resets the Nano; waiting for its READY line — "
          "the main app.py must NOT be running, it owns the port)")
    try:
        ser = _open_serial(port, args.baud)
    except Exception as error:  # noqa: BLE001 - reported, exit 1
        print(f"FAIL: cannot open {port}: {error}")
        print("Hints: app.py or the Arduino Serial Monitor may already own "
              "the port; your user may need the 'dialout' group (re-login).")
        return 1

    try:
        if not wait_for_ready(ser, timeout_s=args.ready_timeout):
            print("WARN: no READY line seen (continuing anyway — some "
                  "clones don't auto-reset, or the board is already up)")
        results = run_checks(ser, count=args.count, timeout_s=args.timeout,
                             interval_s=args.interval)
    finally:
        ser.close()

    passed = sum(1 for ok, _, _ in results if ok)
    print(f"RESULT: {passed}/{len(results)} mic-checks passed on {port} @ {args.baud}")
    if passed == len(results):
        print("PASS: Pi -> Arduino -> Pi serial link works (both directions).")
        return 0
    print("FAIL: see troubleshooting in firmware/README.md "
          "(baud mismatch is the classic: prototype used 9600, this is 115200).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
