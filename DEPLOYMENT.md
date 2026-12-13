# Deployment: SD-card cloning, move demo, boot autostart

How to image/clone one working Pi onto other SD cards, prove
Pi→Arduino movement, and start the app automatically at every boot.
Repo state assumed: latest `main`, pulled on the Pi.

## 1. Prepare the "golden" Pi (once)

```bash
cd ~/ros_robot && git pull --ff-only
source .venv/bin/activate   # the Pi's existing venv — skip if already active
./scripts/check_pi_venv.sh                        # all [ OK ]
.venv/bin/python app.py --no-arduino              # smoke: dashboard + camera + tracking work, Ctrl-C after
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
capture a inconsistent state. Cards larger than the golden card:
expand the filesystem once per Pi (`sudo raspi-config` → Advanced
Options → Expand Filesystem, reboot); same-size cards need nothing.
Cloned cards are identical copies — label each card/Pi by hand.

## 3. Simplest Pi → Arduino movement demo (needs v2 firmware)

The camera/person demo (`app.py` without Arduino) is independent.
To prove Pi→Arduino→motors with the least moving parts:

1. Flash `firmware/v2_integrated_robot/` to the Nano
   (Arduino IDE; **Processor → ATmega328P (Old Bootloader)** for
   FTDI clones — see `firmware/README.md`), confirm "Done uploading",
   and sanity-check in the Serial Monitor @9600 (boot lines, then
   `CALIBRATING keep still` — keep the robot still ~4 s).
2. Wheels **up** for the first run; front sonar facing open space
   (the v2 sonar gate refuses forward/pivot at ≤13 cm or no echo).
3. On the Pi (via ethernet/LAN):
   ```bash
   cd ~/ros_robot && git pull --ff-only
   .venv/bin/python scripts/test_arduino_move.py --port /dev/ttyUSB0
   ```
   Fixed sequence: STOP → FORWARD → STOP → LEFT → STOP → RIGHT →
   STOP → BACKWARD → STOP (9600, heartbeat-fed watchdog, final
   STOP always sent). Wrong pivot directions ⇒ swap the IN1/IN2 and
   IN3/IN4 pairs in `drive()` (see top-level README, *bench test*).
4. Only after that: `.venv/bin/python app.py`, dashboard → **Enable AUTO
   follow** — the follower then issues the same `CMD,...` commands
   from live person detections, at any detection distance: the
   visual standoff proxy defaults OFF (`ROBOT_CLOSE_HEIGHT_FRAC=1.0`)
   and the calibrated Arduino ultrasonic gate (≤13 cm) stops the
   approach. First AUTO run: open space, spotter at the motor
   power, slow speeds (see above).

## 4. Run the app automatically at boot (systemd)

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
  as the sudo-ing user — i.e. the usual manual command
  `ROBOT_FORWARD_SPEED=100 ROBOT_TURN_SPEED=90 .venv/bin/python app.py`
  with those two speeds baked into the unit (`Environment=` lines;
  change them there or in `/etc/robot-app.env`). `Restart=on-failure`
  (giving up after 5 failed starts in 60 s — `StartLimitBurst=5` —
  instead of looping forever; `sudo systemctl reset-failed
  robot-app.service` clears that state) and journal logs
  (`sudo journalctl -u robot-app.service -f`) apply.
  App failures are also visible in the dashboard; a restart loop in
  the journal means the interpreter/env is wrong — fix it, don't
  keep rebooting.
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
