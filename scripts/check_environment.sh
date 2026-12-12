#!/usr/bin/env bash
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:-all}"
ROS_SETUP="${ROS_SETUP:-/opt/ros/jazzy/setup.bash}"
fail=0
check() { local label="$1"; shift; if "$@" >/dev/null 2>&1; then printf '[ OK ] %s\n' "$label"; else printf '[MISS] %s\n' "$label"; fail=1; fi; }
case "$PROFILE" in robot|station|all) ;; *) echo "Usage: $0 {robot|station|all}" >&2; exit 2 ;; esac
if [[ -f "$ROS_SETUP" ]]; then
  # shellcheck disable=SC1090
  set +u
  source "$ROS_SETUP"
  set -u
  printf '[INFO] ROS_DISTRO=%s\n' "${ROS_DISTRO:-unset}"
else
  echo "[MISS] ROS setup: $ROS_SETUP"; fail=1
fi
[[ "${ROS_DISTRO:-}" == jazzy ]] || { echo "[MISS] ROS 2 Jazzy not sourced"; fail=1; }
check "colcon" command -v colcon
check "rosdep" command -v rosdep
check "python3" command -v python3
check "git" command -v git
check "iproute2 (ip)" command -v ip
check "hostname" command -v hostname
cd "$ROOT"
if [[ "$PROFILE" == robot || "$PROFILE" == all ]]; then
  check "Python venv support" python3 -c 'import venv'
  if [[ -d .venv ]]; then check "Perception Python dependencies" .venv/bin/python -c 'import cv2, numpy, onnxruntime, motpy'; else echo "[INFO] .venv absent; run ./scripts/setup_dependencies.sh robot"; fi
fi
if [[ "$PROFILE" == station || "$PROFILE" == all ]]; then
  check "Station package installed" test -d install/robot_station
fi
if command -v ip >/dev/null 2>&1; then echo; echo "Network interfaces:"; ip -brief address || true; fi
exit "$fail"
