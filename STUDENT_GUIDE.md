# Student guide: run, test, and debug the robot

Everything here is the order we actually used on the real robot.
Work top to bottom the first time: **safety → Pi setup → firmware →
camera alone → serial alone → sensors → motors → app manual →
AUTO follow → battery deployment**. Each test says what "pass"
looks like, so you know whether to continue or stop and debug.

```text
USB camera ──> Pi app (YOLO tracking + follower decisions, Flask dashboard)
                  │  USB serial, 9600 baud, newline protocol
                  ▼
             Arduino Nano (v2 firmware)
                  ├─ L298N motor driver ── wheels
                  ├─ HC-SR04 ultrasonic ── obstacle gate (stops at ≤13 cm)
                  └─ MPU6050 IMU ── gyro-Z angle streamed back as telemetry
```

## 0. Safety and golden rules

- **First motor tests: wheels up or wheels removed.** Confirm every
  direction spins the expected way before the robot can drive away.
- **Keep the robot still for ~4 s after every USB connect/power-on.**
  The Nano resets when the serial port opens and calibrates its gyro;
  motion commands are (correctly) refused until it reports `READY`.
- **One app instance at a time.** Only one process may open the
  serial port or the camera. If a friend is in an SSH session,
  they watch the dashboard in a browser — they must not run a
  second `app.py`. Two instances split every serial reply between
  their reader threads (this wasted a lot of our time; don't repeat it).
- **First AUTO run:** open space, slow speeds, one person at the
  motor power/battery switch who can cut power instantly.
- Pi 5 needs a real **5 V / 5 A** supply. Weak supplies cause USB
  devices (camera first) to drop off the bus under load.

## 1. Hardware map (as wired on this robot)

| Part | Connection |
|---|---|
| Arduino Nano (ATmega328P, FTDI USB chip) | USB to Pi → usually `/dev/ttyUSB0` |
| L298N driver | `ENA=9 IN1=8 IN2=7` (side A), `ENB=10 IN3=6 IN4=5` (side B) |
| HC-SR04 ultrasonic | `TRIG=2 ECHO=3` (front obstacle sensor) |
| MPU6050 IMU | I2C `A4=SDA A5=SCL`, address `0x68` |
| USB webcam (UVC) | USB to Pi → usually `/dev/video0` |
| Wheels/motors | via L298N; forward polarity IN1/IN3 LOW, IN2/IN4 HIGH (from the prototype) |

Protocol (all current firmware versions): **9600 baud, newline-terminated**.
115200 was tested on this FTDI Nano clone and never decoded cleanly —
if you see a stream of `\x00` bytes at every baud, see §7.

## 2. Pi setup (once per Pi)

```bash
cd ~/robot_ws                      # adjust to wherever you cloned it
git pull --ff-only
source .venv/bin/activate          # the EXISTING Pi venv — never delete/recreate it
./scripts/check_pi_venv.sh         # reports missing modules; installs nothing
python3 -c "import flask, serial, cv2, numpy, onnxruntime; print('imports ok')"
```

- Only `flask`/`pyserial` missing?
  `./scripts/check_pi_venv.sh --install-missing` (installs just those two).
- Full dependency list if you ever need it: `requirements.txt`.
- **Moved the folder and imports broke?** venvs hardcode their absolute
  path (`activate`, script shebangs). After `mv`, the activated shell
  falls back to system Python (no flask). Fix in place at the final path:
  `python3 -m venv --upgrade .venv`, then verify in a *fresh* shell with the
  import check above. Short-term bypass: call `.venv/bin/python app.py` directly.
- Permissions: camera user needs group `video`, serial user needs `dialout`
  (`id -nG | grep -E 'video|dialout'`; fix with `sudo usermod -aG video,dialout $USER`, re-login).

## 3. The three firmwares — which to flash when

Flash from the Arduino IDE: Board **Arduino Nano**, Processor
**ATmega328P (Old Bootloader)** for FTDI-chip clones (plain
`ATmega328P` if that errors), correct COM port, and read the IDE's
bottom message — "Done uploading" or it did not happen.

| Firmware | Folder | Behaviour | Use it to prove |
|---|---|---|---|
| Friend's prototype | `firmware/prototype.ino` (untouched) | Standalone, no Pi: auto-forward, sonar stop, gyro logging @9600 | Original hardware baseline. **Drives by itself — wheels up!** |
| v1 mic-check | `firmware/v1_serial_mic_check/` | Serial only: `MIC_CHECK` → `MIC_CHECK received count=<n>`, LED blink. No motors/sensors code | Pi↔Nano serial link, both directions, nothing else can interfere |
| v2 integrated | `firmware/v2_integrated_robot/` | Real robot: `CMD,<ACTION>,<speed>` in; `READY/OK/BLOCKED` + `TEL,dist,z,blocked,moving` @10 Hz out; watchdog + sonar gate on-chip | Everything: motors, sonar gate, IMU telemetry, app control |

(`legacy_char` protocol mode in the Pi code is only for an old ESP32
sketch — not this robot. Ignore it.)

## 4. Test ladder (do them in order)

### T1 — Camera alone (app stopped!)
```bash
lsusb; ls -l /dev/video0
python3 - <<'PY'
import cv2
cap = cv2.VideoCapture('/dev/video0', cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
print("opened:", cap.isOpened())
for i in range(5):
    ok, f = cap.read(); print(i, ok, None if f is None else f.shape)
cap.release()
PY
```
**Pass:** camera in `lsusb`, `opened: True`, 5 frames of `(480, 640, 3)`.
Failures → §8.

### T2 — Serial alone (v1 flashed)
1. PC Serial Monitor @9600, ending **New Line**: send `MIC_CHECK` →
   `MIC_CHECK received count=1` + LED blink.
2. On the Pi (app.py not running):
   ```bash
   python3 scripts/test_arduino_mic_check.py --port /dev/ttyUSB0 --count 5
   ```
**Pass:** `READY,MIC_CHECK_V1`, then 5× PASS with rising counts, exit 0.
(The script waits for READY first because opening the port resets the Nano.)

### T3 — Sensors live (v2 flashed, wheels up, robot still)
```bash
python3 - <<'PY'
import serial, time
s = serial.Serial('/dev/ttyUSB0', 9600, timeout=0.2)
end = time.time() + 12
while time.time() < end:
    d = s.readline()
    if d: print(d.decode(errors='replace').strip())
PY
```
**Pass:** `BOOT,MPU_INIT` → `READY,MPU_OK` → `TEL,dist=…,z=…,blocked=0,moving=0`
every 100 ms. Sensor checks *during* this stream:
- **Sonar:** wave a hand in front — `dist=` tracks it (~10–400 cm; `-1.00` = no echo).
- **IMU:** slowly rotate the robot (wheels up, by hand) — `z=` angle changes; it also
  drifts over minutes (integrated gyro), which is expected.
- **Gate:** put a hand within 13 cm — `blocked=1`.

### T4 — Motors (v2, wheels up, front facing open space)
```bash
python3 scripts/test_arduino_move.py --port /dev/ttyUSB0
```
**Pass:** sequence STOP→FORWARD→STOP→LEFT→STOP→RIGHT→STOP→BACKWARD→STOP,
motors spin the right way each time, always ends stopped.
(Forward/pivot is refused by the sonar gate if something is within 13 cm
in front — that's the calibrated prototype threshold working, not a fault.
LEFT/RIGHT swapped → swap the IN1/IN2 and IN3/IN4 pairs in `drive()` in the sketch.)

### T5 — App perception only (no Arduino)
```bash
python3 app.py --no-arduino
# open http://<pi-ip>:5000 on a laptop/phone on the same network
```
**Pass:** live annotated feed, boxes + `People: n` update as you walk,
decision text changes. AUTO is off; the robot correctly does nothing.

### T6 — App manual control (v2 flashed)
Run `python3 app.py` (no flags needed at 9600 defaults). Hold dashboard
direction buttons (they re-send while held; release = STOP after ~1 s expiry).
**Pass:** Arduino tile reads `ready on /dev/ttyUSB0 @ 9600`, sensors tile shows
live distance/heading, motors follow the buttons, STOP button always works.

### T7 — AUTO follow (open space, spotter, wheels on)
```bash
ROBOT_FORWARD_SPEED=100 ROBOT_TURN_SPEED=90 python3 app.py
```
Dashboard → **Enable AUTO follow** (don't touch the direction pad after —
any pad press flips back to manual). Person walks in frame at any distance.
**Pass:** robot turns toward the person, approaches, and stops when the
**ultrasonic gate** blocks it at ~13 cm (dashboard sensors show `OBSTACLE`
while Decision still says FORWARD — that's the failsafe working).
There is deliberately no camera-distance stop any more
(`ROBOT_CLOSE_HEIGHT_FRAC=1.0` = off); detection range is the only limit
(box ≥30 px and confident enough).

### T8 — Battery / full-robot soak
Run T6+T7 on battery for a few minutes. Watch for: camera dropping
(`sudo dmesg | grep -i usb | tail`), `vcgencmd get_throttled` ≠ `0x0`
(undervoltage), any cable being tugged by the stand/motion. Secure cables
with strain relief before blaming software (§8).

## 5. Commands cheat sheet

```bash
# Run the robot (defaults: camera auto-follow OFF, Arduino 9600 baud)
python3 app.py
ROBOT_AUTOFOLLOW=1 python3 app.py                 # start in AUTO
python3 app.py --no-arduino                       # perception/dashboard only
python3 app.py --synthetic --no-arduino --port 5055   # headless, no hardware
ROBOT_CAMERA=/dev/video1 python3 app.py           # camera enumerated elsewhere
ROBOT_CAMERA_ROTATE_180=1 python3 app.py          # ONLY if the feed is upside-down (default off for the current camera)
ROBOT_ARDUINO_PORT=/dev/ttyUSB0 python3 app.py    # pin the serial port
ROBOT_FORWARD_SPEED=100 ROBOT_TURN_SPEED=90 python3 app.py   # gentler first AUTO test

# Tests and helpers
python3 -m pytest tests -q                        # unit tests, where pytest is installed (dev PC / venv with pytest)
python3 scripts/test_arduino_mic_check.py --port /dev/ttyUSB0   # v1 serial proof
python3 scripts/test_arduino_move.py --port /dev/ttyUSB0        # v2 motor proof
./scripts/check_pi_venv.sh                        # Pi environment report
bash scripts/install_app_service.sh --dry-run     # preview boot autostart (robot-app.service)
sudo bash scripts/install_app_service.sh          # enable autostart (stop manual app.py first!)
sudo systemctl restart robot-app.service          # after git pull, to load new code
sudo journalctl -u robot-app.service -f           # app logs when run as a service
bash scripts/pi_first_boot_unique.sh              # dry-run deployment identity/AP
```

Dashboard: `/` page · `/video_feed` · `/api/status` (detections, decision,
Arduino telemetry incl. `angle_z_deg`, modes) · `POST /api/control|stop|mode`.

## 6. Serial debugging (symptom → cause → fix)

| Symptom | Likely cause | Fix |
|---|---|---|
| Stream of only `\x00` at every baud | No sketch running (failed upload → bootloader only; TX floats/low) | Reflash; read the IDE bottom message; FTDI clones need **Old Bootloader** processor setting |
| Garbage/random characters | Baud mismatch | Both ends **9600** (sketch, Pi `--baud`/env, Serial Monitor). 115200 never decoded on this clone |
| `ERR,unknown_command` (v1) | Wrong text or missing newline | Send exactly `MIC_CHECK` with **New Line** ending |
| Waiting for READY forever | Board calibrating (keep still ~4 s), wrong port, or another instance already owns the port | `ls -l /dev/ttyUSB*`, `sudo fuser -v /dev/ttyUSB0`, kill duplicates (only ONE app run!) |
| `Permission denied` opening port | User not in `dialout` | `sudo usermod -aG dialout $USER`, re-login |
| Motion refused, BACKWARD works | Sonar gate: front ≤13 cm or no echo | Point the front at open space; watch `dist=` in TEL |
| Robot moves in pulses then stops | Watchdog starved (old code before `ee25f7a`, or inference >600 ms/frame) | `git pull` to latest; heartbeat now decoupled from inference rate |
| LEFT/RIGHT swapped | Side assignment assumed in v2 `drive()` | Swap IN1/IN2 ↔ IN3/IN4 pairs in the sketch (or physically), reflash |
| Telemetry stale / reader died | USB glitch killed the reader thread | Current code auto-reopens on next send (`reader_alive` in `/api/status`); make sure you're on the latest pull |
| `Unable to read latency timer: -32` in dmesg | FTDI USB chatter at attach | Harmless **if** data flows (ours did); if the device also drops, treat as cable/port/power (§8) |

## 7. Camera debugging (symptom → cause → fix)

```bash
lsusb; ls -l /dev/video* /dev/v4l/by-id/; sudo dmesg | grep -i usb | tail -20
vcgencmd get_throttled        # 0x0 = healthy; bit0/16 set = undervoltage happened
```

| Symptom | Likely cause | Fix |
|---|---|---|
| Camera absent from `lsusb` entirely | Unplugged, dead cable, loose mini-USB connector, dead camera | Reseat both ends; different port; swap cable (try the Nano's known-good cable); wiggle-test with `watch -n0.5 lsusb`; PC test decides camera-vs-Pi |
| Present but app says cannot open `/dev/video0` | Enumerated as `/dev/video1` (order shifted) | `ls /dev/video*` (ignore internal `video19+` ISP nodes); run with `ROBOT_CAMERA=/dev/video1` or the `/dev/v4l/by-id/...` path |
| Direct test works, app doesn't | App already running elsewhere (duplicate instance) or app stopped needed first | One instance only; the device is exclusive — stop other runs (`sudo fuser -v /dev/video0`) |
| Works, then dies minutes later | Kernel `USB disconnect` in dmesg: cable tugged by stand/motion, or power sag under motor load | Strain-relieve/secure the cable; correlate with motor runs + `get_throttled`; separate/stronger Pi supply (5 V/5 A), powered hub test |
| Upside-down or wrong-way picture, Camera=connected | Lens covered, mounted facing body, or rotation setting doesn't match the mount | Check mount/lens; rotation defaults **off** for the current (upright) camera — set `ROBOT_CAMERA_ROTATE_180=1` only if the feed is upside-down, then verify a person on the robot's left appears on the **left** of the feed before AUTO (a flipped feed steers the wrong way) |
| `camera read failed` in Camera tile | Device opened but frames stopped (same disconnect family) | dmesg timeline above; replug, then single-instance retest |

## 8. Deploying to several Pis (SD clones + local AP)

Full procedure: **`DEPLOYMENT.md`**. Short version: finish and test one
"golden" Pi (this guide, T1–T7) → bake in automatic first-boot identity
with `sudo bash scripts/install_first_boot_service.sh` → power off →
image its SD card on a PC (`dd` + `xz` + `sha256`, or Etcher) → flash each
target card → just boot each Pi: on first boot a systemd service derives
its unique ID from the CPU serial, sets hostname `robot-<id>`,
regenerates machine-id/SSH keys, brings up its own AP **`Robot-<ID>`**
(password `robot1234`), and reboots once; later boots are a no-op.
Dashboard then lives at `http://10.42.0.1:5000` on that AP, no workshop
network needed. Label each card with its ID. (Never `source` these
scripts — run them with `bash`. wlan0 can't be AP and client at once:
pull code over ethernet, or delete the AP profile with
`nmcli connection delete robot-ap`.)

## 9. Does the Python code use the IMU data?

**Only if you opt in — it defaults OFF, and falls back to exactly the
old behaviour whenever IMU data is unavailable.**

- **On the Nano (v2):** MPU6050 gyro-Z is deadbanded (±0.5 °/s), integrated
  with sample dt into an angle, and streamed as `TEL,...,z=<deg>,...` @10 Hz.
- **On the Pi:** `hardware/arduino.py::parse_telemetry_line` parses `z=` into
  `telemetry["angle_z_deg"]` (dashboard *heading Z*, `/api/status`), and the
  reader keeps a ~30 s timestamped yaw history. With
  `ROBOT_IMU_COMPENSATION=1`, `app.py` asks
  `yaw_change_since(frame_timestamp)` and passes it to the follower, which
  rotates the measured bearing by that Δyaw (capped at ±10°, using an
  assumed 65° horizontal FOV) before applying the dead zone. Because
  inference takes 100s of ms while the robot may be mid-pivot, this stops
  decisions being made on a stale bearing.
- **Optional / safe by construction:** compensation is **off by default**
  (opt in with `ROBOT_IMU_COMPENSATION=1`) and is `None` — i.e. *identical
  to the pre-IMU behaviour* — whenever Arduino is disabled
  (`--no-arduino`), telemetry is missing/stale (>3 s), the history doesn't
  reach back to the frame, or the change is implausible (>45°). Manual mode
  is unaffected (manual commands override the follower).
  `ROBOT_IMU_HFOV_DEG` adjusts the assumed camera FOV. Turns are still
  open-loop pivots — this only sharpens *which* pivot/forward decision is
  made.
- **Caveats:** the angle is integrated yaw *rate*, so it drifts over
  minutes and resets every boot/calibration (fine over a <1 s inference
  window); +z is assumed yaw-left — if your IMU is mounted flipped, set
  `ROBOT_IMU_COMPENSATION=0`. Fuller fusion (closed-loop turns, EKF) is
  the v3 roadmap in `firmware/README.md`. Student experiment: compare
  `offset_frac_compensated` vs raw `offset_frac` in `/api/status` decisions
  while the robot pivots.

## 10. Known limitations (be straight about these)

- Person range/distance is **not measured** (no depth sensor): AUTO relies
  on detection + the 13 cm ultrasonic safety gate, not on knowing metres.
- No wheel encoders: pivots are timed/open-loop; exact trajectories vary.
- IMU fusion is roadmap only (§9); gyro angle drifts.
- Flask dev server is for a LAN demo, not production hosting; don't expose
  the dashboard to the internet.
- Inference speed/frames depend on the Pi model; numbers on the dashboard
  overlay (`fps`, `infer ms`) are the live truth.
