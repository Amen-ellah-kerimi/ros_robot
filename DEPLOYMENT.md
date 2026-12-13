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

## 3. Automatic first boot on each cloned Pi: unique identity + local AP

Every clone starts with the golden Pi's hostname, machine-id and SSH
host keys — on a shared workshop LAN they would collide. So the
golden image carries a first-boot systemd service that fixes this
**automatically on each card's first boot in its new Pi**, with no
manual step per card.

**One-time golden prep (before imaging, after the final pull):**

```bash
cd ~/robot_ws
bash scripts/install_first_boot_service.sh --dry-run   # preview: unit + actions
sudo bash scripts/install_first_boot_service.sh        # installs + ENABLES (does not apply now)
```

That copies `pi_first_boot_unique.sh` to `/usr/local/lib/` and enables
`robot-first-boot.service` (oneshot, runs at every boot *before*
ssh/avahi). If you previously test-applied the identity script on the
golden Pi, also delete its AP profile before imaging, or clones will
briefly broadcast the golden SSID until their first boot completes:

```bash
sudo nmcli connection delete robot-ap    # only if a test-apply created it
sudo poweroff                            # then image per §2
```

**What happens on a clone's first boot** — nothing for you to do:

1. Service starts, compares hostname with *this* board's CPU-serial-derived
   ID (`robot-<last6>`). Mismatch (always true on a clone) →
   sets hostname, regenerates machine-id + SSH host keys, creates the
   `Robot-<ID>` hotspot, then **reboots once automatically**.
2. Second boot: hostname matches → service is a quick no-op forever
   (it only ensures the AP profile with the right SSID is up).

| Thing | Value |
|---|---|
| hostname | `robot-<id>` (e.g. `robot-a1b2c3`) |
| machine-id + SSH host keys | regenerated on first boot only |
| Wi-Fi AP SSID | `Robot-<ID>` (distinct per Pi in the same room) |
| AP password | `robot1234` (override baked at install time via `ROBOT_AP_PASSWORD=...`; same on all Pis is fine) |
| Dashboard | `http://10.42.0.1:5000` after joining that Pi's AP (or `http://robot-<id>.local:5000`) |

Verify a booted clone (optional, 20 s): `hostname` prints its own
`robot-<id>`, and its `Robot-<ID>` appears in your phone/laptop Wi-Fi
list. Label the SD card / case with its `<id>` — matching the SSID.

Notes:
- **Never `source` these scripts** (`source scripts/...` runs `exit` in
  your login shell and closes SSH — learned the hard way). Always
  `bash scripts/...` as shown.
- The manual equivalent still works any time:
  `sudo bash scripts/pi_first_boot_unique.sh --apply` (idempotent).
- AP mode owns `wlan0`: while the hotspot is up it cannot be a Wi-Fi
  client. Do `git pull` over ethernet, or remove the AP first:
  `nmcli connection delete robot-ap`.
- The AP is a closed demo LAN (NetworkManager shared/NAT,
  `10.42.0.1/24`) — no internet needed to run the robot dashboard.
- Power clones one at a time for their first boot if possible, so
  their (seconds-long) pre-identity window can't collide with a
  sibling clone on a shared LAN.
- Cards larger than the golden card: expand the filesystem once per
  Pi (`sudo raspi-config` → Advanced Options → Expand Filesystem,
  reboot). Same-size cards need nothing.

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

## 5. Run the app automatically at boot (systemd)

`scripts/install_app_service.sh` installs `robot-app.service`, so the
dashboard/app starts on every Pi boot with no login or terminal:

```bash
cd ~/ros_robot                       # the checkout you actually run
git pull --ff-only
# stop any manually started app.py first (Ctrl-C), then verify no rival:
ps aux | grep "[a]pp.py"; sudo fuser -v /dev/ttyUSB0 /dev/video0
bash scripts/install_app_service.sh --dry-run   # resolved user/python/unit;
                                                # import check must say ok
sudo bash scripts/install_app_service.sh        # installs + ENABLES (does not start)
sudo systemctl start robot-app.service          # or just reboot (the real test)
curl -s localhost:5000/healthz                  # dashboard responding
sudo reboot                                     # then: dashboard at http://<pi-ip>:5000
```

Notes:

- The unit runs the checkout's `.venv/bin/python` when present
  (override: `ROBOT_PYTHON=/path/to/python`, `ROBOT_USER=<user>`),
  as the sudo-ing user, with `Restart=on-failure` and journal logs
  (`sudo journalctl -u robot-app.service -f`). App failures are also
  visible in the dashboard; a restart loop in the journal means the
  interpreter/env is wrong — fix it, don't keep rebooting.
- The serial port is **not** pinned in the unit: `app.py` auto-detects
  `ttyUSB*`/`ttyACM*`, which stays correct when a cloned card is
  paired with a different Nano. Optional overrides go in
  `/etc/robot-app.env` (create only if needed), e.g.
  `ROBOT_ARDUINO_PORT=/dev/ttyUSB0`. Setting `ROBOT_AUTOFOLLOW=1`
  there makes the robot follow at boot — only in a safe, attended
  space; by default AUTO stays off until the dashboard button.
- **One instance only:** never start the service while a manual
  `python3 app.py` runs — two instances split the serial replies
  (the 2026-12-12 incident). Conversely, stop the service
  (`sudo systemctl stop robot-app.service`) before manual runs/tests.
- After `git pull`, restart to pick up new code:
  `sudo systemctl restart robot-app.service`.
- Remove autostart: `sudo systemctl disable --now robot-app.service`
  (optionally delete `/etc/systemd/system/robot-app.service` and
  `sudo systemctl daemon-reload`).
- On stop, the service sends SIGINT so `app.py` sends STOP and closes
  cleanly; the 600 ms Arduino watchdog remains the backstop.

## What is NOT in yet (handover honesty)

- IMU/camera fusion (v3 roadmap in `firmware/README.md`): gyro-Z is
  streamed as telemetry only; turns are open-loop pivots.
- v2 full AUTO-follow approach test on the real robot (turn →
  approach → ultrasonic stop at ≤13 cm) still to be run; boot,
  telemetry, manual control and the scripted move sequence are
  already verified on hardware at 9600 baud.
