# Firmware versions

Step-by-step Arduino sketches for this robot. Each version adds ONE
capability and is bench-tested before the next builds on it. The
friend's original standalone prototype stays untouched as the
reference for wiring/polarity behaviour; finished versions move up
the ladder without changing the wire protocol unless noted.

| Version | Sketch | What it proves / does | Motors? |
|---|---|---|---|
| `prototype.ino` | `prototype.ino` (friend's, unchanged) | Standalone robot: auto-forward, MPU6050 gyro-Z integration, HC-SR04 sonar ISR obstacle stop, I2C bus recovery. **9600 baud**, no Pi. | Yes — drives itself |
| **v1** | `v1_serial_mic_check/v1_serial_mic_check.ino` | **Serial only:** Pi sends `MIC_CHECK`, Nano replies `MIC_CHECK received count=<n>`. No motor, IMU or sonar code — a failure here is baud/port/cable/framing, nothing else. | **No — pins untouched** |
| v2 (boot + telemetry verified @9600 on the Pi; motor-direction check pending) | `v2_integrated_robot/v2_integrated_robot.ino` | Integrated Nano firmware: `CMD,<ACTION>,<speed>` in, `READY`/`OK`/`BLOCKED`/`TEL,...` out @9600 every 100 ms; watchdog + sonar gate on-chip; MPU6050 calibration at boot. Pi side: `hardware/arduino.py`. | Yes, only on `CMD` |
| v3 (planned) | — | IMU-aware tracking: use the gyro stream (see roadmap below) to compensate person bearing for the robot's own rotation between camera frames. | Yes, via v2 protocol |

## v1 — serial mic-check (do this first)

Protocol (9600 baud, newline-terminated, **both ends must match** —
the prototype's baud, and the rate verified on this robot's FTDI
Nano clone: 115200 was tested on the Pi and never decoded cleanly
there, while 9600 gives a clean boot + 10 Hz telemetry stream.
Pi default `ROBOT_ARDUINO_BAUD` is likewise 9600):

```text
Pi -> Nano : MIC_CHECK
Nano -> Pi : READY,MIC_CHECK_V1            (once, right after the reset
                                            that opening the port causes)
Nano -> Pi : MIC_CHECK received count=<n>  (per check; n keeps rising)
```

Typing `mic check` or `PING` in a terminal also gets the reply, and
the Nano blinks its onboard LED (pin 13) on each received check.

### Flash it

Arduino IDE → open `v1_serial_mic_check/v1_serial_mic_check.ino` →
Board: **Arduino Nano**, Processor: **ATmega328P (Old Bootloader)**
for FTDI-chip clones (plain `ATmega328P` if the upload errors) → Upload.
(`arduino-cli` users: the folder is named after the sketch, as it
requires, e.g. `arduino-cli compile -b arduino:avr:nano:cpu=atmega328 v1_serial_mic_check`.)

### Test it without the Pi (1 minute)

Serial Monitor → **9600 baud**, line ending **New Line** → send
`MIC_CHECK` → expect `MIC_CHECK received count=1` and an LED blink.
Wrong baud shows up here as garbage characters.

### Test it from the Pi

```bash
# app.py must NOT be running — it owns the serial port exclusively.
python3 scripts/test_arduino_mic_check.py            # auto-detect port, 3 checks
python3 scripts/test_arduino_mic_check.py --port /dev/ttyACM0 --count 5
```

Expected: it waits for `READY,MIC_CHECK_V1` (opening the port resets
the Nano, so early bytes would be lost), then `PASS` ×3 with rising
counts and exit code 0. The script only ever sends `MIC_CHECK` — it
cannot move the robot even by accident.

### Troubleshooting v1

| Symptom | Likely cause |
|---|---|
| Garbage / no readable lines | Baud mismatch. Sketch, script and Serial Monitor must all be 9600 on this robot (115200 produced only `\x00` bytes on the FTDI clone). A stream of only `\x00` at every baud usually means no sketch is running (failed upload → bootloader only); check the IDE upload result and Processor setting. |
| No `READY`, no reply at all | Wrong `--port` (check `/dev/ttyACM*`/`ttyUSB*`, `lsusb`), or the sketch didn't flash, or cable is charge-only. |
| Port busy / permission denied | `app.py` or Serial Monitor still open; or add your user to `dialout` and re-login. |
| `ERR,unknown_command` | Line reached the Nano but wasn't `MIC_CHECK`/`mic check`/`PING` — check for stray characters or missing newline. |
| First check fails, later ones pass | Bytes sent during the post-open reset (script normally prevents this by waiting for `READY`; raise `--ready-timeout`). |

## v2 — integrated firmware (next, wheels up)

`v2_integrated_robot/v2_integrated_robot.ino` is already written from the
prototype (same wiring: L298N `ENA=9 IN1=8 IN2=7 ENB=10 IN3=6 IN4=5`,
HC-SR04 `TRIG=2 ECHO=3`, MPU6050 `0x68` on A4/A5) but **has not been
flashed or run on the real robot yet**. Bench-test order after v1
passes: flash → keep the robot still ~4 s after every USB connect
(MPU calibration) → dashboard shows `ready` + live distance → hold
Forward/Left/Right/Backward briefly with wheels up (LEFT/RIGHT side
assignment is still assumed — swap IN pairs in `drive()` if pivots
are reversed) → only then enable AUTO follow. Full protocol and
safety notes are in the top-level `README.md` (*Arduino serial*).

## v3 roadmap — IMU-fused tracking (planned, not implemented)

The v2 firmware already integrates gyro-Z into an angle and streams
it as `TEL,...,z=<deg>,...`, but that angle is telemetry-only: turns
are open-loop pivots and the follower ignores the IMU. Planned use,
in order of increasing ambition:

1. **Rotation-compensated bearing:** when a camera frame is captured,
   remember the IMU yaw; when the control decision is made a few
   frames later, rotate the person's bearing by the yaw change since
   capture. Cheap, and directly helps while the robot is turning
   toward/after the person.
2. **Closed-loop turns:** pivot until the integrated yaw reaches the
   target angle instead of timing fixed pivots — needs the yaw to be
   trustworthy over a turn (drift over longer horizons still applies).
3. **Full fusion (EKF):** state = person position relative to robot,
   propagated with gyro yaw-rate between frames and corrected by
   camera bearing/range when a detection lands. That is the version
   that plans motion from *predicted* person motion rather than the
   last frame alone.

Caveat to design around: the MPU6050 gives yaw *rate*; integrated yaw
drifts, so fusion must keep trusting the camera for absolute
direction and use the IMU mainly between frames. Also note the
current `TEL z=` is an integrated angle with no timestamp — v3 will
need either raw gyro-Z + sample time streamed, or a yaw+timestamp
pair, so the Pi can align IMU samples with camera frames.
