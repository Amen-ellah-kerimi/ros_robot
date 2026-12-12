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

## Configuration (env vars, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `ROBOT_CAMERA` | `/dev/video0` | V4L2 device, or `synthetic` |
| `ROBOT_CAMERA_WIDTH/HEIGHT/FPS` | `640/480/30` | requested capture mode |
| `ROBOT_CAMERA_ROTATE_180` | `1` (on) | rotate frames 180° at capture — our stand holds the camera upside down; applied before inference/streaming. Disable: `0` or `--no-rotate-180` |
| `ROBOT_MODEL_PATH` | auto (see `models/README.md`) | YOLO ONNX weights |
| `ROBOT_CONFIDENCE` | `0.70` | detector threshold (reference value) |
| `ROBOT_MIN_CONFIDENCE` | `0.60` | follower gate (≤ detector threshold) |
| `ROBOT_DEADZONE` | `0.12` | centre dead zone, fraction of width each side |
| `ROBOT_CLOSE_HEIGHT_FRAC` | `0.55` | box height ≥ this × frame height ⇒ STOP (see Limitations) |
| `ROBOT_FORWARD_SPEED` / `ROBOT_TURN_SPEED` | `140` / `120` | PWM 0–255 |
| `ROBOT_AUTOFOLLOW` | off | enable following at startup |
| `ROBOT_ARDUINO_PORT` | auto-detect | e.g. `/dev/ttyACM0` |
| `ROBOT_ARDUINO_PROTOCOL` | `csv` | `csv` or `legacy_char` (see below) |
| `ROBOT_ARDUINO_BAUD` | `115200` | serial baud |
| `ROBOT_HOST` / `ROBOT_PORT` | `0.0.0.0` / `5000` | dashboard bind (LAN only — do not expose to the internet) |

## Person following (`navigation/person_follower.py`)

Selects the largest person box (area, then confidence), keeps a centre-lock
with a 1 s loss wait (STOP meanwhile), then:

| Situation | Command |
|---|---|
| person left of dead zone | `LEFT` |
| person right of dead zone | `RIGHT` |
| centred, box height < close threshold | `FORWARD` |
| box height ≥ close threshold (anywhere) | `STOP` |
| no / low-confidence / tiny / lost person | `STOP` |

**Distance is not measured.** Box height is an uncalibrated standoff proxy
(depends on FOV, true person height, occlusion). Tune
`ROBOT_CLOSE_HEIGHT_FRAC` on the real robot; it is not metres and not a
safety sensor. There are no obstacle sensors in this app.

## Arduino serial (`hardware/arduino.py`)

Newline-terminated, 115200 baud, duplicate-suppressed with a 250 ms
heartbeat refresh for active motion commands; STOP is sent immediately:

```text
CMD,FORWARD,120
CMD,LEFT,100
CMD,RIGHT,100
CMD,STOP,0
```

**Firmware reality check:** this repo previously contained no MCU firmware
(the old hardware package was an unimplemented stub), and the Pi had no
serial device when inspected. The only motor sketch found on the dev PC was an
ESP32/MQTT sketch speaking single chars `z/s/q/d/x` (115200) — use
`ROBOT_ARDUINO_PROTOCOL=legacy_char` for that firmware (speed ignored).
For the `CMD,…` protocol, `arduino_firmware/robot_arduino.ino` is a new,
separate sketch (Uno/Nano + L298N pin constants at the top — **edit for
your wiring before flashing**) with a 600 ms watchdog: no valid command ⇒
motors stop. The Arduino firmware owns safety (limits, watchdog,
stop-on-disconnect); the Pi is not the safety authority.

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
- Inference numbers quoted are from the dev PC; expect slower on Pi 5.
- Monocular close/far proxy is uncalibrated (see above).
- Flask dev server is fine for a LAN demo; it is not production hosting.
