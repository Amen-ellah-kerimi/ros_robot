#!/usr/bin/env python3
"""Simplest possible Pi -> Arduino movement demo (needs v2 firmware).

Flash firmware/v2_integrated_robot/v2_integrated_robot.ino first
(Nano, Processor -> ATmega328P (Old Bootloader) for FTDI clones),
then run this on the Pi. It waits for the firmware's READY line
(boot + MPU calibration, keep the robot still), then runs one fixed,
deterministic sequence so a human can verify every direction:

    STOP -> FORWARD 1.5 s -> STOP -> LEFT 1 s -> STOP ->
    RIGHT 1 s -> STOP -> BACKWARD 1 s -> STOP

Motion commands go through hardware.arduino.ArduinoSerial, so the
v2 firmware watchdog (600 ms) is fed by the normal heartbeat and a
final STOP is always sent, even on error. The person-following
behaviour itself lives in app.py (AUTO mode); this script exists
to prove the command path in isolation, in under a minute.

Safety: wheels UP for the first run. The v2 sonar gate refuses
forward/pivot motion when the front sensor sees <=13 cm (or no
echo), so point the front at open space; BACKWARD is always allowed.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# (action, speed, seconds) — speed is replaced by --speed for motion steps.
DEFAULT_SEQUENCE = [
    ("STOP", 0, 0.3),
    ("FORWARD", 120, 1.5),
    ("STOP", 0, 0.4),
    ("LEFT", 120, 1.0),
    ("STOP", 0, 0.4),
    ("RIGHT", 120, 1.0),
    ("STOP", 0, 0.4),
    ("BACKWARD", 120, 1.0),
    ("STOP", 0, 0.0),
]


def wait_for_ready(arduino, timeout_s: float = 20.0, poll_s: float = 0.2,
                   sleep_fn=time.sleep, log=print) -> bool:
    """Poll status()['ready'] until the v2 firmware reports READY/TEL."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if arduino.status().get("ready"):
            log("Arduino ready (READY/TEL seen).")
            return True
        sleep_fn(poll_s)
    log(f"WARN: Arduino not ready after {timeout_s:.0f} s "
        "(v2 flashed? Nano kept still for calibration? correct port?)")
    return False


def run_step(arduino, action: str, speed: int, duration_s: float,
             heartbeat_s: float = 0.25, sleep_fn=time.sleep, log=print) -> None:
    if duration_s <= 0:
        arduino.send(action, speed, force=True)
        log(f"-> {action}")
        return
    log(f"-> {action} {speed} for {duration_s:.1f} s")
    if action == "STOP":
        arduino.send("STOP", 0, force=True)
        sleep_fn(duration_s)
        return
    deadline = time.monotonic() + duration_s
    while time.monotonic() < deadline:
        arduino.send(action, speed)  # ArduinoSerial suppresses <heartbeat dupes
        sleep_fn(heartbeat_s)


def run_sequence(arduino, sequence=DEFAULT_SEQUENCE, speed_override=None,
                 heartbeat_s: float = 0.25, sleep_fn=time.sleep, log=print) -> None:
    for action, speed, duration_s in sequence:
        if action != "STOP" and speed_override is not None:
            speed = speed_override
        run_step(arduino, action, speed, duration_s,
                 heartbeat_s=heartbeat_s, sleep_fn=sleep_fn, log=log)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", default="",
                        help="serial port (default: auto-detect, usually /dev/ttyUSB0)")
    parser.add_argument("--baud", type=int,
                        default=int(os.environ.get("ROBOT_ARDUINO_BAUD", "9600")),
                        help="baud rate; v2 firmware is 9600 (verified on this FTDI clone)")
    parser.add_argument("--speed", type=int, default=None,
                        help="override all motion speeds, PWM 0-255 (default 120)")
    parser.add_argument("--ready-timeout", type=float, default=20.0,
                        help="seconds to wait for READY (default 20)")
    args = parser.parse_args(argv)
    if args.speed is not None and not (0 <= args.speed <= 255):
        parser.error("--speed must be 0-255")

    from hardware.arduino import ArduinoSerial  # pyserial imported lazily there

    arduino = ArduinoSerial(port=args.port or None, baud=args.baud, protocol="csv")
    if not arduino.status()["connected"]:
        print("FAIL: could not open the Arduino serial port "
              f"({arduino.status()['error']}). Is the Nano plugged in "
              "and app.py stopped?")
        return 1
    print(f"Connected on {arduino.status()['port']} @ {args.baud} baud. "
          "Keep the robot STILL while it calibrates...")
    try:
        if not wait_for_ready(arduino, timeout_s=args.ready_timeout):
            print("FAIL: v2 firmware never became ready. Flash "
                  "firmware/v2_integrated_robot/ (Old Bootloader for "
                  "FTDI clones) and retry.")
            return 1
        run_sequence(arduino, speed_override=args.speed)
    finally:
        arduino.stop()  # always leave the robot stopped
        arduino.disconnect()
    print("DONE: sequence finished, robot stopped. "
          "If directions were wrong, see firmware/README.md (swap IN pairs).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
