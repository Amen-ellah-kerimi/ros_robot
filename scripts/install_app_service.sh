#!/usr/bin/env bash
# install_app_service.sh — run app.py automatically at every boot.
#
# Run ON THE PI, from the repo checkout you actually run:
#
#   bash scripts/install_app_service.sh --dry-run   # preview: resolved
#                                                   # user/python + unit
#   sudo bash scripts/install_app_service.sh        # verifies imports,
#                                                   # installs + ENABLES
#                                                   # robot-app.service
#   sudo systemctl start robot-app.service          # start now (optional;
#                                                   # stop any manual
#                                                   # app.py first!)
#   sudo reboot                                     # the real test
#
# The service runs app.py as the sudo-ing user (override with
# ROBOT_USER=..., or ROBOT_PYTHON=/path/to/python if your venv is not
# $REPO/.venv) with WorkingDirectory = this checkout and the usual
# manual-run speeds baked in (ROBOT_FORWARD_SPEED=100,
# ROBOT_TURN_SPEED=90 — the everyday command is
# `ROBOT_FORWARD_SPEED=100 ROBOT_TURN_SPEED=90 .venv/bin/python
# app.py`). It deliberately does NOT pin a serial port: app.py
# auto-detects ttyUSB*/ttyACM*, which stays correct on cloned SDs
# paired with a different Nano. Optional env overrides
# (ROBOT_ARDUINO_PORT, ROBOT_AUTOFOLLOW, other ROBOT_* vars) can be
# put in /etc/robot-app.env (created by hand only if needed).
#
# Safety: AUTO follow stays OFF at boot (app default) — enable it from
# the dashboard, or set ROBOT_AUTOFOLLOW=1 in /etc/robot-app.env only
# when the robot is in a safe, attended space. On stop, SIGINT lets
# app.py send STOP and close cleanly; the Arduino watchdog (600 ms)
# is the backstop if the Pi dies outright.
#
# Manage it with:
#   sudo systemctl status robot-app.service
#   sudo journalctl -u robot-app.service -f
#   sudo systemctl restart|stop robot-app.service
#   sudo systemctl disable --now robot-app.service   # remove autostart
#
# Only ONE app instance may run: never start the service while a
# manual `python3 app.py` is running (they split the serial replies).

if [[ "${BASH_SOURCE[0]:-}" != "${0:-}" ]]; then
  echo "ERROR: don't source this script; run it: sudo bash ${BASH_SOURCE[0]}" >&2
  return 1 2>/dev/null || exit 1
fi

set -u

DRY=0
case "${1:-}" in
  --dry-run) DRY=1 ;;
  "") DRY=0 ;;
  *) echo "usage: $0 [--dry-run]" >&2; exit 2 ;;
esac

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_DIR="$SRC_DIR"
UNIT_PATH="/etc/systemd/system/robot-app.service"
ENV_PATH="/etc/robot-app.env"
FWD_SPEED="${ROBOT_FORWARD_SPEED:-100}"    # usual manual-run speeds
TURN_SPEED="${ROBOT_TURN_SPEED:-90}"

[ -f "$REPO_DIR/app.py" ] || { echo "ERROR: $REPO_DIR/app.py not found (run from the repo checkout)" >&2; exit 1; }

TARGET_USER="${ROBOT_USER:-${SUDO_USER:-${USER:-}}}"
if [ -z "$TARGET_USER" ] || ! id "$TARGET_USER" >/dev/null 2>&1; then
  echo "ERROR: cannot resolve target user (ROBOT_USER=${TARGET_USER:-unset}); re-run with sudo from the robot user, or set ROBOT_USER=<user>" >&2
  exit 1
fi
USER_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
[ -n "$USER_HOME" ] || USER_HOME="$(eval echo "~$TARGET_USER")"

if [ -n "${ROBOT_PYTHON:-}" ]; then
  PYTHON_BIN="$ROBOT_PYTHON"
elif [ -x "$REPO_DIR/.venv/bin/python" ]; then
  PYTHON_BIN="$REPO_DIR/.venv/bin/python"
elif PYTHON_BIN="$(command -v python3)"; then
  :
else
  echo "ERROR: no python3 found (set ROBOT_PYTHON=/path/to/python)" >&2
  exit 1
fi

# Verify the interpreter can import everything app.py needs. On the Pi
# this is the venv python (cv2/numpy/onnxruntime may be system packages
# via --system-site-packages); failures here mean the service would
# only restart-loop, so apply mode refuses (dry-run just reports).
IMPORT_ERR=""
if ! IMPORT_ERR="$("$PYTHON_BIN" -c "import cv2, numpy, onnxruntime, flask, serial" 2>&1)"; then
  IMPORT_STATUS="FAIL: $IMPORT_ERR"
else
  IMPORT_STATUS="ok"
fi

unit_text() {
  cat <<EOF
[Unit]
Description=Robot person-follow app (app.py, dashboard on :5000)
After=network.target
StartLimitIntervalSec=60
StartLimitBurst=5

[Service]
Type=simple
User=$TARGET_USER
WorkingDirectory=$REPO_DIR
Environment=PYTHONUNBUFFERED=1
Environment=ROBOT_FORWARD_SPEED=$FWD_SPEED
Environment=ROBOT_TURN_SPEED=$TURN_SPEED
EnvironmentFile=-$ENV_PATH
ExecStart=$PYTHON_BIN $REPO_DIR/app.py
KillSignal=SIGINT
TimeoutStopSec=10
Restart=on-failure
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
}

if [ "$DRY" -eq 1 ]; then
  echo "DRY-RUN: would install:"
  echo "  user:            $TARGET_USER (home $USER_HOME)"
  echo "  repo:            $REPO_DIR"
  echo "  python:          $PYTHON_BIN"
  echo "  import check:    $IMPORT_STATUS"
  echo "  speeds:          ROBOT_FORWARD_SPEED=$FWD_SPEED ROBOT_TURN_SPEED=$TURN_SPEED"
  echo "  serial port:     auto-detect (no ROBOT_ARDUINO_PORT baked in)"
  echo "  $UNIT_PATH with contents:"
  unit_text | sed 's/^/    /'
  echo "  systemctl daemon-reload && systemctl enable robot-app.service"
  echo "Nothing changed. Re-run as root without --dry-run to install."
  [ "$IMPORT_STATUS" = "ok" ] || echo "NOTE: imports failing above — fix the venv first (./scripts/check_pi_venv.sh), or point ROBOT_PYTHON at the right interpreter."
  exit 0
fi

[ "$(id -u)" -eq 0 ] || { echo "ERROR: needs root (sudo bash $0)" >&2; exit 1; }

if [ "$IMPORT_STATUS" != "ok" ]; then
  echo "ERROR: $PYTHON_BIN cannot import app dependencies: $IMPORT_ERR" >&2
  echo "Fix the existing venv (never recreate it): ./scripts/check_pi_venv.sh" >&2
  echo "or ./scripts/check_pi_venv.sh --install-missing, or set ROBOT_PYTHON=<venv python>." >&2
  exit 1
fi

if pgrep -f "app\.py" >/dev/null 2>&1; then
  echo "WARN: an app.py process is already running (pids: $(pgrep -f 'app\.py' | tr '\n' ' '))." >&2
  echo "      Enabling is harmless, but do NOT start the service until that manual instance is stopped (Ctrl-C) — two instances split serial replies." >&2
fi

unit_text > "$UNIT_PATH"
systemctl daemon-reload
systemctl enable robot-app.service

echo "Installed and enabled robot-app.service."
echo "  Runs at boot: ROBOT_FORWARD_SPEED=$FWD_SPEED ROBOT_TURN_SPEED=$TURN_SPEED $PYTHON_BIN $REPO_DIR/app.py (as $TARGET_USER)"
echo "  Dashboard:    http://<pi-ip>:5000  (AUTO follow OFF until enabled in the dashboard)"
echo "Start it now (manual app stopped first):  sudo systemctl start robot-app.service"
echo "Logs:                                     sudo journalctl -u robot-app.service -f"
echo "Optional env overrides:                   $ENV_PATH (create only if needed)"
echo "Remove autostart:                         sudo systemctl disable --now robot-app.service"
