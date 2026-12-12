"""Arduino USB-serial interface (pyserial). No ROS.

Protocol (newline-terminated). Default "csv" mode sends exactly:

    CMD,FORWARD,120
    CMD,LEFT,100
    CMD,RIGHT,100
    CMD,STOP,0

Speed is a PWM value 0-255 (STOP always 0). "legacy_char" mode sends the
single characters z/s/q/d/x (forward/back/left/right/stop) used by the
ESP32 sketch found on the dev PC (Downloads/motion robot.zip ->
Recepteur.ino, 115200 baud); speed is ignored in that mode.

Safety boundary: the Arduino firmware must enforce speed limits, command
timeout/watchdog and stop-on-disconnect. The Pi repeats an active motion
command at most every ``heartbeat_s`` so a watchdog-based firmware stays
fed, suppresses duplicate sends, and STOP is always sent immediately.

Firmware replies are read on a daemon thread (it never blocks writes):
``READY,MPU_OK`` / ``TEL,dist=..,z=..,blocked=..,moving=..`` every 100 ms,
plus ``OK``/``BLOCKED``/``ERR``/``FAULT`` lines. In csv mode a motion
command is refused (returns False) until the firmware proves it has
finished boot/MPU calibration by sending READY or TEL — opening the USB
port resets the Nano, so commands sent during its ~4 s calibration would
otherwise sit in a stale RX buffer. STOP is always attempted. The latest
telemetry/ack/fault is exposed in ``status()["telemetry"]`` etc.

See ``../firmware/v2_integrated_robot/v2_integrated_robot.ino`` for the matching Nano
firmware (MPU6050 + HC-SR04 + L298N, based on the standalone prototype).
Changing ``protocol`` to "legacy_char" talks to Recepteur-style firmware
instead (the reader still drains lines if the port provides them, but
gating there is not expected to be used).
"""

import glob
import logging
import threading
import time
from collections import deque

logger = logging.getLogger("arduino")

LEGACY_CHARS = {
    "FORWARD": "z", "BACKWARD": "s", "LEFT": "q", "RIGHT": "d", "STOP": "x",
}


def format_command(action: str, speed: int, protocol: str = "csv") -> str:
    action = action.upper()
    if action not in LEGACY_CHARS:
        raise ValueError(f"unknown action {action!r}; expected one of {sorted(LEGACY_CHARS)}")
    speed = 0 if action == "STOP" else max(0, min(255, int(speed)))
    if protocol == "legacy_char":
        return LEGACY_CHARS[action]
    if protocol == "csv":
        return f"CMD,{action},{speed}\n"
    raise ValueError(f"unknown protocol {protocol!r}")


def parse_telemetry_line(text: str):
    """Parse ``TEL,dist=<cm>,z=<deg>,blocked=<0|1>,moving=<0|1>``.

    Returns a dict with distance_cm/angle_z_deg/obstacle_blocked/moving,
    or None for any other line. dist=-1 means no valid echo. Malformed
    fields are skipped rather than raising (serial lines are untrusted).
    """
    text = (text or "").strip()
    if not text.startswith("TEL,"):
        return None
    out = {}
    for part in text[4:].split(","):
        if "=" not in part:
            continue
        key, val = part.split("=", 1)
        key, val = key.strip(), val.strip()
        try:
            if key == "dist":
                out["distance_cm"] = float(val)
            elif key == "z":
                out["angle_z_deg"] = float(val)
            elif key == "blocked":
                out["obstacle_blocked"] = val == "1"
            elif key == "moving":
                out["moving"] = val == "1"
        except ValueError:
            continue
    return out or None


def auto_detect_port():
    """Prefer a by-id Arduino/CH340/CP210x device, else first ttyACM/ttyUSB."""
    try:
        from serial.tools import list_ports
        ports = list(list_ports.comports())
    except Exception:  # noqa: BLE001 - fall back to glob below
        ports = []
    hints = ("arduino", "ch340", "ch341", "cp210", "usb serial", "ttyusb", "ttyacm")
    for port in ports:
        haystack = " ".join(str(getattr(port, a, "") or "") for a in
                             ("device", "description", "manufacturer", "product")).lower()
        if any(h in haystack for h in hints):
            return port.device
    candidates = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))
    return candidates[0] if candidates else None


class ArduinoSerial:
    def __init__(self, port=None, baud=9600, protocol="csv",
                 enabled=True, heartbeat_s=0.25, require_ready=True,
                 serial_factory=None):
        self.port = port or None
        self.baud = baud
        self.protocol = protocol
        self.enabled = enabled
        self.heartbeat_s = heartbeat_s
        self.require_ready = require_ready
        self._serial_factory = serial_factory
        self._ser = None
        self._lock = threading.Lock()
        self._connected = False
        self._last_sent = None      # (action, speed)
        self._last_sent_at = 0.0
        self._last_error = ""
        self._sent_count = 0
        self._last_connect_attempt = 0.0
        # Firmware -> Pi state (filled by the reader thread).
        self._state_lock = threading.Lock()
        self._ready = False
        self._expects_lines = False
        self._telemetry = {}
        self._last_telemetry_at = None
        self._yaw_history = deque(maxlen=300)  # (monotonic_ts, angle_z_deg), ~30 s @10 Hz
        self._last_firmware_line = ""
        self._last_ack = ""
        self._fault = ""
        self._reader_thread = None
        self._reader_stop = None
        if self.enabled:
            self.connect()

    # -- connection -----------------------------------------------------
    def _open(self, port):
        if self._serial_factory is not None:
            return self._serial_factory(port, self.baud)
        import serial  # pyserial, imported lazily so --help works without it
        return serial.Serial(port, self.baud, timeout=0.2, write_timeout=0.5)

    def connect(self) -> bool:
        with self._lock:
            return self._connect_locked()

    def _connect_locked(self) -> bool:
        if self._ser is not None:
            return True
        now = time.monotonic()
        if now - self._last_connect_attempt < 2.0:
            return False  # throttle reconnect/log spam when no board is present
        self._last_connect_attempt = now
        port = self.port or auto_detect_port()
        if not port:
            self._last_error = "no serial port found (no ttyACM*/ttyUSB*)"
            logger.warning("Arduino: %s", self._last_error)
            return False
        try:
            self._ser = self._open(port)
        except Exception as error:  # noqa: BLE001 - reported via status/logs
            self._last_error = f"cannot open {port}: {error}"
            logger.warning("Arduino: %s", self._last_error)
            self._ser = None
            return False
        self.port = port
        self._connected = True
        self._last_error = ""
        self._last_sent = None
        self._last_sent_at = 0.0
        logger.info("Arduino connected on %s @ %d baud (%s protocol)",
                    port, self.baud, self.protocol)
        self._start_reader_locked()
        return True

    # -- firmware -> Pi reader (daemon thread, never blocks writes) -----
    def _start_reader_locked(self):
        """Reset firmware state and, if the port can read lines, start the
        reader. Opening a real Nano port resets the board: it will send
        READY/TEL only after MPU calibration, so ``_ready`` starts False.
        Ports without readline (test fakes) are treated as ready at once.
        """
        ser = self._ser
        self._expects_lines = callable(getattr(ser, "readline", None))
        with self._state_lock:
            self._ready = not self._expects_lines
            self._telemetry = {}
            self._last_telemetry_at = None
            self._yaw_history.clear()
            self._last_firmware_line = ""
            self._last_ack = ""
            self._fault = ""
        reset = getattr(ser, "reset_input_buffer", None)
        if callable(reset):
            try:
                reset()  # drop garbage/partial boot output
            except Exception:  # noqa: BLE001 - non-fatal
                pass
        if not self._expects_lines:
            return
        stop = threading.Event()
        self._reader_stop = stop
        thread = threading.Thread(target=self._read_loop, args=(ser, stop),
                                  name="arduino-reader", daemon=True)
        self._reader_thread = thread
        thread.start()

    def _is_ready(self) -> bool:
        with self._state_lock:
            return bool(self._ready)

    def _reader_dead_locked(self) -> bool:
        """True if a line-reading port's reader thread has died (USB drop).

        Caller must hold ``_lock``. A dead reader means telemetry has
        stopped and writes may go nowhere, so ``send`` drops the port
        and reopens it instead of trusting the stale handle.
        """
        return (self._ser is not None and self._expects_lines
                and self._reader_thread is not None
                and not self._reader_thread.is_alive()
                and not (self._reader_stop is not None
                         and self._reader_stop.is_set()))

    def _read_loop(self, ser, stop):
        while not stop.is_set():
            try:
                line = ser.readline()
            except Exception:  # noqa: BLE001 - port closed/dropped
                with self._state_lock:
                    self._ready = False
                break
            if not line:
                continue  # pyserial read timeout: just re-check stop
            if isinstance(line, bytes):
                text = line.decode("utf-8", errors="replace")
            else:
                text = str(line)
            self._handle_firmware_line(text)

    def _handle_firmware_line(self, text: str, monotonic_ts=None):
        text = (text or "").strip()
        if not text:
            return
        logger.debug("Arduino <- %s", text)
        with self._state_lock:
            self._last_firmware_line = text[:120]
            if text.startswith("READY"):
                self._ready = True
            elif text.startswith("FAULT"):
                self._fault = text[:120]
                self._ready = False
            elif text.startswith("TEL,"):
                parsed = parse_telemetry_line(text)
                if parsed is not None:
                    ts = time.monotonic() if monotonic_ts is None else monotonic_ts
                    self._telemetry.update(parsed)
                    self._last_telemetry_at = ts
                    if "angle_z_deg" in parsed:
                        self._yaw_history.append((ts, float(parsed["angle_z_deg"])))
                    self._ready = True
            elif text.startswith(("OK ", "BLOCKED", "ERR")):
                self._last_ack = text[:120]

    def yaw_change_since(self, ts: float):
        """Gyro-Z angle change (deg) since monotonic time ``ts``, or None.

        Latest buffered angle minus the last sample at/before ``ts``.
        Returns None (caller must fall back to no compensation) when
        telemetry is unavailable, stale (>3 s), does not reach back to
        ``ts``, or the change is implausibly large (>45 deg). This is
        the optional IMU input for bearing compensation only; nothing
        else in the app depends on it.
        """
        with self._state_lock:
            samples = list(self._yaw_history)
            last_at = self._last_telemetry_at
        if not samples or last_at is None:
            return None
        if time.monotonic() - last_at > 3.0:
            return None
        before = None
        for sample_ts, angle in samples:
            if sample_ts <= ts:
                before = angle
            else:
                break
        if before is None:
            return None
        delta = samples[-1][1] - before
        return delta if abs(delta) <= 45.0 else None

    def _stop_reader(self):
        stop = self._reader_stop
        thread = self._reader_thread
        self._reader_stop = None
        self._reader_thread = None
        if stop is not None:
            stop.set()
        return thread

    def disconnect(self):
        with self._lock:
            ser = self._ser
            self._ser = None
            self._connected = False
            self._expects_lines = False
            self._last_sent = None
            thread = self._stop_reader()
            with self._state_lock:
                self._ready = False
        if ser is not None:
            try:
                ser.close()
            except Exception:  # noqa: BLE001
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    # -- sending ----------------------------------------------------------
    def send(self, action: str, speed: int = 0, force: bool = False) -> bool:
        """Send a movement command. Returns True if bytes were written.

        Duplicates are suppressed until ``heartbeat_s`` has passed (STOP is
        still suppressed only if an identical STOP went out within the
        heartbeat window, unless ``force`` is set).

        Until the firmware has reported READY/TEL (boot + MPU calibration
        done), motion commands are refused without writing — callers retry
        on the next frame/heartbeat, so motion starts as soon as the board
        is ready. STOP is always attempted. ``require_ready=False``
        disables the gate (e.g. legacy_char firmware with no replies).
        """
        if not self.enabled:
            return False
        action = action.upper()
        speed = 0 if action == "STOP" else max(0, min(255, int(speed)))
        line = format_command(action, speed, self.protocol)
        now = time.monotonic()
        with self._lock:
            if (not force and self._last_sent == (action, speed)
                    and now - self._last_sent_at < self.heartbeat_s):
                return False
            if self._reader_dead_locked():
                logger.warning("Arduino reader thread died; reopening port")
                try:
                    self._ser.close()
                except Exception:  # noqa: BLE001 - already gone
                    pass
                self._ser = None
                self._connected = False
                self._expects_lines = False
                self._last_sent = None
                self._last_connect_attempt = 0.0  # reopen now, don't wait out the throttle
                self._stop_reader()
                with self._state_lock:
                    self._ready = False
            if self._ser is None and not self._connect_locked():
                return False
            if self.require_ready and self._expects_lines and action != "STOP" \
                    and not self._is_ready():
                self._last_error = ("waiting for Arduino READY/TEL "
                                    "(boot/calibration, or FAULT — see fault field)")
                return False
            try:
                self._ser.write(line.encode("utf-8"))
                flush = getattr(self._ser, "flush", None)
                if callable(flush):
                    flush()
            except Exception as error:  # noqa: BLE001 - link dropped mid-write
                self._last_error = f"write failed on {self.port}: {error}"
                logger.warning("Arduino: %s", self._last_error)
                try:
                    self._ser.close()
                except Exception:  # noqa: BLE001
                    pass
                self._ser = None
                self._connected = False
                self._expects_lines = False
                self._last_sent = None
                self._stop_reader()
                with self._state_lock:
                    self._ready = False
                return False
            self._last_sent = (action, speed)
            self._last_sent_at = now
            self._sent_count += 1
            return True

    def stop(self, force=True) -> bool:
        return self.send("STOP", 0, force=force)

    def status(self) -> dict:
        with self._lock:
            connected = bool(self._connected and self._ser is not None)
            last_command = ({"action": self._last_sent[0], "speed": self._last_sent[1]}
                            if self._last_sent else None)
            sent_count = self._sent_count
            last_error = self._last_error
            expects_lines = self._expects_lines
            reader_alive = bool(self._reader_thread is not None
                                and self._reader_thread.is_alive())
        with self._state_lock:
            telemetry = dict(self._telemetry)
            telemetry_age = (None if self._last_telemetry_at is None else
                             round(time.monotonic() - self._last_telemetry_at, 3))
            ready = bool(self._ready)
            last_line = self._last_firmware_line
            last_ack = self._last_ack
            fault = self._fault
        return {
            "enabled": self.enabled,
            "connected": connected,
            "port": self.port or "",
            "baud": self.baud,
            "protocol": self.protocol,
            "ready": ready,
            "reader_alive": reader_alive,
            "expects_firmware_lines": expects_lines,
            "telemetry": telemetry,
            "telemetry_age_s": telemetry_age,
            "last_firmware_line": last_line,
            "last_ack": last_ack,
            "fault": fault,
            "last_command": last_command,
            "sent_count": sent_count,
            "error": last_error,
        }
