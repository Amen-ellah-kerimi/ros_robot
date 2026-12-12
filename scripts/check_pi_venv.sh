#!/usr/bin/env bash
# Check the EXISTING Pi venv against this app's imports. Never creates,
# deletes or replaces the venv. Usage (on the Pi, venv activated):
#   ./scripts/check_pi_venv.sh              # report only
#   ./scripts/check_pi_venv.sh --install-missing
set -u
cd "$(dirname "$0")/.."

if [ -z "${VIRTUAL_ENV:-}" ]; then
  echo "[WARN] No venv activated (\$VIRTUAL_ENV empty). Activate the existing one first, e.g.:"
  echo "  source ~/ws/ros2_ws/robot_ws/.venv/bin/activate"
  echo "Continuing with the current python3 anyway (read-only check)."
fi
echo "python: $(command -v python3)"; python3 --version

missing=""
for mod in cv2 numpy onnxruntime flask serial; do
  if python3 -c "import $mod" >/dev/null 2>&1; then
    ver=$(python3 -c "import $mod; print(getattr($mod, '__version__', getattr($mod, 'VERSION', '?')))" 2>/dev/null)
    echo "[ OK ] $mod $ver"
  else
    echo "[MISSING] $mod"; missing="$missing $mod"
  fi
done

[ -e /dev/video0 ] && echo "[ OK ] /dev/video0 present" || echo "[WARN] /dev/video0 absent (USB camera unplugged?)"
id -nG | tr ' ' '\n' | grep -qx video && echo "[ OK ] user in video group" || echo "[WARN] user NOT in video group: sudo usermod -aG video \$USER (then re-login)"
id -nG | tr ' ' '\n' | grep -qx dialout && echo "[ OK ] user in dialout group" || echo "[WARN] user NOT in dialout group: sudo usermod -aG dialout \$USER (then re-login)"
ls /dev/ttyACM* /dev/ttyUSB* >/dev/null 2>&1 && echo "[ OK ] a serial device is present" || echo "[WARN] no /dev/ttyACM* or /dev/ttyUSB* (Arduino unplugged?)"

if [ -n "$missing" ]; then
  echo "Missing modules:$missing"
  case ",$*, " in *--install-missing*) pip install flask pyserial && echo "Installed flask+pyserial into the active venv. If cv2/numpy/onnxruntime are missing, install the robot-profile requirements instead (see ../README.md)." ;; esac
fi
