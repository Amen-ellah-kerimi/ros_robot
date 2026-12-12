# Deployment: SD-card cloning, per-Pi identity, local AP, move demo

How to turn the one working Pi into several identical workshop robots,
each distinguishable on the network, with no internet needed at demo
time. Repo state assumed: commit `d72af38` or newer, pulled on the Pi.

## 1. Prepare the "golden" Pi (once)

```bash
cd ~/ros2_ws/robot_ws && git pull --ff-only
source .venv/bin/activate   # the Pi's existing venv — skip if already active
./scripts/check_pi_venv.sh                        # all [ OK ]
python3 app.py --no-arduino                       # smoke: dashboard + camera + tracking work, Ctrl-C after
```

Anything else you need baked in (final code pull, venv packages via
`check_pi_venv.sh --install-missing`) — do it now, on this one Pi.

## 2. Image the SD card (on this PC, card in a reader)

**Identify the card device first** (`lsblk` — match size/model; never
guess, `dd` to the wrong device destroys that disk):

```bash
lsblk                                    # find the SD card, e.g. sdc
sudo dd if=/dev/sdX of=robot-golden.img bs=4M status=progress conv=fsync
xz -k -9 -T0 robot-golden.img            # compressed golden image
sha256sum robot-golden.img.xz | tee robot-golden.img.xz.sha256
```

Flash each target card (same size/model cards as the source — a raw
image needs target ≥ source capacity):

```bash
lsblk                                    # confirm the TARGET card device
xz -dc robot-golden.img.xz | sudo dd of=/dev/sdY bs=4M conv=fsync status=progress
```

Or use Balena Etcher / Raspberry Pi Imager (write the `.img.xz` /
clone card-to-card) — same result, GUI validation included.
Keep `robot-golden.img.xz.sha256` with the image; re-flashing from
the verified file is what makes copies reproducible.

Then shut the golden Pi down cleanly (`sudo poweroff`) before
imaging if you have not already — imaging a live filesystem can
capture a inconsistent state.

## 3. First boot on each cloned Pi: unique identity + local AP

Every clone starts with the same hostname (`raspberrypi`), machine-id
and SSH host keys — on a shared workshop LAN they would collide.
Fix that per Pi, once, with the hardware-derived ID (CPU serial):

```bash
cd ~/ros2_ws/robot_ws
bash scripts/pi_first_boot_unique.sh            # dry-run: shows the plan
sudo bash scripts/pi_first_boot_unique.sh --apply
sudo reboot
```

This sets, from the board's own CPU serial (last 6 chars):

| Thing | Value |
|---|---|
| hostname | `robot-<id>` (e.g. `robot-a1b2c3`) |
| machine-id + SSH host keys | regenerated (only when hostname changes) |
| Wi-Fi AP SSID | `Robot-<ID>` (distinct per Pi in the same room) |
| AP password | `robot1234` (override: `ROBOT_AP_PASSWORD=...`; same on all Pis is fine) |
| Dashboard | `http://10.42.0.1:5000` after joining that Pi's AP (or `http://robot-<id>.local:5000`) |

Label the SD card / case with its `<id>` — the SSID is printed by the
script, so the label and the network name always match.

Notes:
- AP mode owns `wlan0`: while the hotspot is up it cannot be a Wi-Fi
  client. Do `git pull` over ethernet, or remove the AP first:
  `nmcli connection delete robot-ap`.
- The AP is a closed demo LAN (NetworkManager shared/NAT,
  `10.42.0.1/24`) — no internet needed to run the robot dashboard.
- Re-running the script is safe: if the hostname already matches this
  Pi's ID, keys are kept and only the AP profile is refreshed.

## 4. Simplest Pi → Arduino movement demo (needs v2 firmware)

The camera/person demo (`app.py` without Arduino) is independent.
To prove Pi→Arduino→motors with the least moving parts:

1. Flash `firmware/v2_integrated_robot/` to the Nano
   (Arduino IDE; **Processor → ATmega328P (Old Bootloader)** for
   FTDI clones — see `firmware/README.md`), confirm "Done uploading",
   and sanity-check in the Serial Monitor @9600 (boot lines, then
   `CALIBRATING keep still` — keep the robot still ~4 s).
2. Wheels **up** for the first run; front sonar facing open space
   (the v2 sonar gate refuses forward/pivot at ≤13 cm or no echo).
3. On the Pi (after joining the robot's AP or via ethernet):
   ```bash
   cd ~/ros2_ws/robot_ws && git pull --ff-only
   python3 scripts/test_arduino_move.py --port /dev/ttyUSB0
   ```
   Fixed sequence: STOP → FORWARD → STOP → LEFT → STOP → RIGHT →
   STOP → BACKWARD → STOP (9600, heartbeat-fed watchdog, final
   STOP always sent). Wrong pivot directions ⇒ swap the IN1/IN2 and
   IN3/IN4 pairs in `drive()` (see top-level README, *bench test*).
4. Only after that: `python3 app.py`, dashboard → **Enable AUTO
   follow** — the follower then issues the same `CMD,...` commands
   from live person detections, at any detection distance: the
   visual standoff proxy defaults OFF (`ROBOT_CLOSE_HEIGHT_FRAC=1.0`)
   and the calibrated Arduino ultrasonic gate (≤13 cm) stops the
   approach. First AUTO run: open space, spotter at the motor
   power, slow speeds (see above).

## What is NOT in yet (handover honesty)

- IMU/camera fusion (v3 roadmap in `firmware/README.md`): gyro-Z is
  streamed as telemetry only; turns are open-loop pivots.
- v2 full AUTO-follow approach test on the real robot (turn →
  approach → ultrasonic stop at ≤13 cm) still to be run; boot,
  telemetry, manual control and the scripted move sequence are
  already verified on hardware at 9600 baud.
