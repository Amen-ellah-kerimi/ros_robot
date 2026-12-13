# Standalone robot app (no ROS 2)

Camera → YOLO11n person detection → annotated live web feed → person-following
decisions → Arduino over USB serial. Plain Python + Flask + OpenCV + ONNX
Runtime. **No ROS 2 nodes, topics, services, messages or launch files.**

## Reused tested reference (Windows implementation)

The camera/inference core is the tested Windows project, copied here
**verbatim** and adapted only where Windows ≠ Linux:

| Source (Windows) | Here | Change |
|---|---|---|
| `Documents\MATLAB\IPPR\Road_Segmentation\webots_demo\yolo_usb_demo.py` | `reference_windows/yolo_usb_demo.py` (verbatim) | — |
| same folder, `usb_camera_test.py` | `reference_windows/usb_camera_test.py` (verbatim) | — |
| `preprocess()` / `nms_xywh()` / `infer()` in `yolo_usb_demo.py` | `perception/detector.py` | packaging only; logic unchanged (320×320 letterbox, pad 114, person class 0, conf 0.70, NMS IoU 0.35, CPU EP, warm-up) |
| `usb_camera_test.py` capture setup (MJPG FOURCC first, 640×480, buffer 1) | `perception/camera.py` | DirectShow/PyGrabber exact-name enumeration → `CAP_V4L2` on `/dev/video0` (verified capture node on the Pi, 2026-12-12). No silent fallback to another camera. |
| `yolo11n.onnx` (SHA-256 `de0d6420…93b930`) | `models/yolo11n.onnx` in this repo (see `models/README.md`) | — |

Verified environments for this code path:

- Windows reference venv `ippr-handtracking`: Python 3.14, OpenCV 5.1.0,
  NumPy 2.5.5, ONNX Runtime 1.32.0 (warm-up 21.5 ms there).
- Dev-PC eval venv (closest proxy for the Pi venv): Python 3.12,
  OpenCV 4.6.0, NumPy 1.26.4, ONNX Runtime 1.32.0, Flask 3.1.3, pyserial 3.5.
- Pi: system OpenCV 4.6 works (`/dev/video0` MJPG 640×480@30 capture verified
  2026-12-12 as user `pi` after adding `video`/`dialout` groups). Only
  long-stable OpenCV/NumPy APIs are used, so 4.6 and 5.1 both work.

## Run on the Raspberry Pi

The existing venv is **kept as-is** — never deleted or recreated. On the Pi
it is expected at `~/ws/ros2_ws/robot_ws/.venv` (created earlier for the old
ROS robot profile, `--system-site-packages`). It is git-ignored, so
`git pull` never touches it.

```bash
cd ~/ws/ros2_ws/robot_ws
git pull --ff-only                   # update to this Python project (.venv untouched)
source .venv/bin/activate            # existing venv — do not recreate
./scripts/check_pi_venv.sh           # report only; installs nothing
# only if it reports missing flask/serial:
./scripts/check_pi_venv.sh --install-missing   # pip installs just flask+pyserial
python3 app.py
# open http://<pi-ip>:5000 from another device on the same network
```

Autonomous following is **OFF at startup**. Enable it with the dashboard
"Enable AUTO follow" button, or `ROBOT_AUTOFOLLOW=1 python3 app.py` /
`python3 app.py --autofollow`. Manual buttons are hold-to-move; releasing
(or ~1 s without a re-send) stops.

Headless/no-camera test anywhere:

```bash
python3 app.py --synthetic --no-arduino --port 5055
```

**Students start here: `STUDENT_GUIDE.md`** — ordered test ladder
(camera → serial → sensors → motors → manual → AUTO), run/test command
cheat sheet, camera & serial debugging tables, sensor-connectivity
checks, and what the Python does (and doesn't yet) do with IMU data.

Multi-Pi deployment (SD-card cloning, the simple Pi→Arduino move
demo, and running `app.py` automatically at boot via the
`robot-app.service` systemd unit): see `DEPLOYMENT.md`.

## Configuration (env vars, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `ROBOT_CAMERA` | `/dev/video0` | V4L2 device, or `synthetic` |
| `ROBOT_CAMERA_WIDTH/HEIGHT/FPS` | `640/480/30` | requested capture mode |
| `ROBOT_CAMERA_ROTATE_180` | `0` (off) | rotate frames 180° at capture **only if the camera is mounted upside-down** (the original camera/stand needed this; the replacement camera is upright). Enable: `1` or `--rotate-180`. Verify left/right orientation in the dashboard before AUTO |
| `ROBOT_MODEL_PATH` | auto (see `models/README.md`) | YOLO ONNX weights |
| `ROBOT_CONFIDENCE` | `0.70` | detector threshold (reference value) |
| `ROBOT_MIN_CONFIDENCE` | `0.60` | follower gate (≤ detector threshold) |
| `ROBOT_DEADZONE` | `0.12` | centre dead zone, fraction of width each side |
| `ROBOT_CLOSE_HEIGHT_FRAC` | `1.0` (off) | box height ≥ this × frame height ⇒ STOP; default off — the Arduino ultrasonic gate (≤13 cm) is the stopping authority |
| `ROBOT_FORWARD_SPEED` / `ROBOT_TURN_SPEED` | `140` / `120` | PWM 0–255 |
| `ROBOT_AUTOFOLLOW` | off | enable following at startup |
| `ROBOT_ARDUINO_PORT` | auto-detect | e.g. `/dev/ttyACM0` |
| `ROBOT_ARDUINO_PROTOCOL` | `csv` | `csv` or `legacy_char` (see below) |
| `ROBOT_ARDUINO_BAUD` | `9600` | serial baud (verified on this FTDI Nano clone) |
| `ROBOT_HOST` / `ROBOT_PORT` | `0.0.0.0` / `5000` | dashboard bind (LAN only — do not expose to the internet) |

## Person following (`navigation/person_follower.py`)

Selects the largest person box (area, then confidence), keeps a centre-lock
with a 1 s loss wait (STOP meanwhile), then:

| Situation | Command |
|---|---|
| person left of dead zone | `LEFT` |
| person right of dead zone | `RIGHT` |
| centred | `FORWARD` (at any detection distance, until the ultrasonic gate blocks) |
| box height ≥ close threshold (anywhere) | `STOP` (only if `ROBOT_CLOSE_HEIGHT_FRAC` < 1.0 is set) |
| no / low-confidence / tiny / lost person | `STOP` |

**Person distance is not measured by the camera.** By default there is no
visual standoff stop (`ROBOT_CLOSE_HEIGHT_FRAC=1.0`, off): the follower
keeps approaching/turning at any distance where a person is reliably
detected, and the calibrated front ultrasonic sensor on the Arduino is
the stopping authority — it gates forward/pivot motion at ≤13 cm
(prototype-tested; see *Arduino serial*). Lowering
`ROBOT_CLOSE_HEIGHT_FRAC` re-enables an earlier visual stop, but box
height as a proxy depends on FOV/person/occlusion, is not metres, and is
not a safety sensor.

## Arduino serial (`hardware/arduino.py`)

Newline-terminated, 9600 baud, duplicate-suppressed with a 250 ms
heartbeat refresh for active motion commands; STOP is sent immediately:

```text
CMD,FORWARD,120
CMD,LEFT,100
CMD,RIGHT,100
CMD,STOP,0
```

**Firmware:** `firmware/v2_integrated_robot/v2_integrated_robot.ino` is the integrated Nano
(ATmega328P) sketch, built from the standalone prototype (which ran the
robot with no Pi: auto-forward, MPU6050 gyro-Z integration, HC-SR04 ISR
sonar, I2C bus recovery, 500-sample gyro calibration). The original
prototype is preserved untouched at `firmware/prototype.ino`. Integration
keeps all of that, deletes auto-forward, and adds this protocol + telemetry.
Wiring is the prototype's: L298N `ENA=9 IN1=8 IN2=7 ENB=10 IN3=6 IN4=5`,
HC-SR04 `TRIG=2 ECHO=3`, MPU6050 I2C `A4/A5` @ `0x68`. No Pi config change
is needed: both ends are 9600 baud, `ROBOT_ARDUINO_PROTOCOL=csv` (the
default). `legacy_char` (`z/s/q/d/x`) remains only for the old ESP32
Recepteur sketch found on the dev PC — not this robot.

Firmware → Pi (read by a thread in `hardware/arduino.py`, shown in the
dashboard and `/api/status` under `arduino`):

```text
READY,MPU_OK
OK FORWARD 140
BLOCKED FORWARD dist=10.25
TEL,dist=42.50,z=-12.3,blocked=0,moving=1     (every 100 ms; dist=-1 = no echo)
FAULT,mpu_init                                (motors stopped, sketch halted)
```

Safety split — the Arduino is the authority, the Pi is not:

- Power-on: motors stopped; nothing moves until a `CMD` arrives.
- 600 ms watchdog: no valid `CMD` while moving ⇒ stop. The Pi heartbeat
  (250 ms) keeps it fed; a dead Pi/USB link stops the robot in ~0.6 s.
- Sonar gate (front HC-SR04): invalid echo **or** distance ≤ 13 cm refuses
  any command with a forward-driving side and stops a running
  forward/pivot at once. `BACKWARD` is always allowed (escape). Forward
  needs 3 consecutive clear readings to resume (prototype rule).
- MPU6050: 3 init attempts with bus recovery at boot, then `FAULT` halt
  with motors stopped. Gyro-Z is deadbanded (±0.5 °/s) and integrated;
  the angle is telemetry only for now — turns are still open-loop pivots.

Boot sequencing matters: opening the USB port resets the Nano, which then
spends ~4 s on `delay(1000)` + MPU init + 500-sample calibration — **keep
the robot still during this**. The Pi refuses motion commands until it
sees `READY`/`TEL` (STOP is always sent; callers retry every frame/
heartbeat, so motion starts by itself once the board is ready). The
panel's *Arduino sensors* row shows front distance, integrated Z angle,
obstacle/moving state, and `FAULT`/stale-telemetry warnings.

**Bench test before driving (wheels up):** flash the sketch, start the
app, wait for dashboard `ready` + live distance as you move a hand in
front of the sonar, then hold Forward/Left/Right/Backward briefly.
Forward polarity (IN1/IN3 LOW, IN2/IN4 HIGH) and the sonar gate are from
the verified prototype; the IN1/IN2 = left-side assignment is assumed —
if LEFT/RIGHT pivot the wrong way, swap the two IN pairs in `drive()`.
Optional no-Pi bench mode: set `STANDALONE_DEMO` to `1` in the sketch to
restore the prototype's self-driving forward behaviour (150 PWM).

Step-by-step firmware ladder (`firmware/README.md`): start with
`firmware/v1_serial_mic_check/` (serial-only `MIC_CHECK` ping-pong,
motors untouched) and `scripts/test_arduino_mic_check.py` on the Pi
before flashing the integrated sketch above, which is still
unverified on the real robot.

## Dashboard

`GET /` page · `GET /video_feed` MJPEG annotated stream ·
`GET /api/status` (detections, target/decision, mode, Arduino, FPS, latency) ·
`POST /api/control {"action","speed"}` · `POST /api/stop` ·
`POST /api/mode {"mode":"auto|manual","enabled":bool}` · `GET /healthz`

## Tests

```bash
python3 -m pytest tests -q    # follower logic, protocol formatting, model load on blank frame
```

## Limitations / not yet verified on the Pi

- Built and tested on the dev PC (WSL) with the synthetic camera, fake
  serial and real photos. The Pi was unreachable (ping/SSH timeout) during
  this build, so live Pi camera/Arduino/dashboard-from-another-device runs
  are **not yet verified** — run `scripts/check_pi_venv.sh`, then
  `python3 app.py` on the Pi and confirm `/api/status` shows
  `camera_connected: true` and a sane `inference_ms`.
- The integrated Nano firmware compiles cleanly for
  `arduino:avr:nano:cpu=atmega328` (10,076 B flash / 587 B RAM) and the Pi
  side is unit-tested against fake serial, but the sketch has not been
  flashed/run against the real robot yet — do the wheels-up bench test
  in *Arduino serial* first (left/right assignment is still assumed).
  Note: `arduino-cli compile` wants the sketch folder named after the
  sketch (`v2_integrated_robot/v2_integrated_robot.ino`); opening the `.ino` in the
  Arduino IDE directly is fine.
- Inference numbers quoted are from the dev PC; expect slower on Pi 5.
- Monocular close/far proxy is uncalibrated (see above).
- Flask dev server is fine for a LAN demo; it is not production hosting.
