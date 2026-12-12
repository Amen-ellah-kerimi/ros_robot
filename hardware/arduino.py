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

No firmware matching this protocol existed in this repository before
(the old hardware package was an unimplemented stub). See
``../arduino_firmware/robot_arduino.ino`` — flash it only after checking
the board/wiring/pins. Changing ``protocol`` to "legacy_char" talks to
Recepteur-style firmware instead.
"""

import glob
import logging
import threading
import time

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
    def __init__(self, port=None, baud=115200, protocol="csv",
                 enabled=True, heartbeat_s=0.25, serial_factory=None):
        self.port = port or None
        self.baud = baud
        self.protocol = protocol
        self.enabled = enabled
        self.heartbeat_s = heartbeat_s
        self._serial_factory = serial_factory
        self._ser = None
        self._lock = threading.Lock()
        self._connected = False
        self._last_sent = None      # (action, speed)
        self._last_sent_at = 0.0
        self._last_error = ""
        self._sent_count = 0
        self._last_connect_attempt = 0.0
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
        logger.info("Arduino connected on %s @ %d baud (%s protocol)",
                    port, self.baud, self.protocol)
        return True

    def disconnect(self):
        with self._lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:  # noqa: BLE001
                    pass
                self._ser = None
            self._connected = False

    # -- sending ----------------------------------------------------------
    def send(self, action: str, speed: int = 0, force: bool = False) -> bool:
        """Send a movement command. Returns True if bytes were written.

        Duplicates are suppressed until ``heartbeat_s`` has passed (STOP is
        still suppressed only if an identical STOP went out within the
        heartbeat window, unless ``force`` is set).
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
            if self._ser is None and not self._connect_locked():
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
                self._last_sent = None
                return False
            self._last_sent = (action, speed)
            self._last_sent_at = now
            self._sent_count += 1
            return True

    def stop(self, force=True) -> bool:
        return self.send("STOP", 0, force=force)

    def status(self) -> dict:
        with self._lock:
            return {
                "enabled": self.enabled,
                "connected": bool(self._connected and self._ser is not None),
                "port": self.port or "",
                "baud": self.baud,
                "protocol": self.protocol,
                "last_command": ({"action": self._last_sent[0], "speed": self._last_sent[1]}
                                 if self._last_sent else None),
                "sent_count": self._sent_count,
                "error": self._last_error,
            }
