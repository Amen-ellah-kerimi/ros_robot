#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:-}"
ROS_SETUP="${ROS_SETUP:-/opt/ros/jazzy/setup.bash}"
usage() { echo "Usage: $0 {robot|station|all}"; }
[[ -n "$PROFILE" ]] || { usage >&2; exit 2; }
case "$PROFILE" in robot|station|all) ;; *) usage >&2; exit 2 ;; esac
[[ -f "$ROS_SETUP" ]] || { echo "ROS setup not found: $ROS_SETUP" >&2; exit 1; }
set +u
# shellcheck disable=SC1090
source "$ROS_SETUP"
set -u
[[ "${ROS_DISTRO:-}" == jazzy ]] || { echo "Expected ROS 2 Jazzy." >&2; exit 1; }
command -v rosdep >/dev/null 2>&1 || { echo "rosdep is missing; install the ROS 2 rosdep package first." >&2; exit 1; }
cd "$ROOT"
case "$PROFILE" in
  robot) PACKAGE_PATHS=(src/robot_interfaces src/robot_description src/robot_perception src/robot_control src/robot_hardware src/robot_bringup) ;;
  station) PACKAGE_PATHS=(src/robot_interfaces src/robot_station) ;;
  all) PACKAGE_PATHS=(src) ;;
esac
rosdep install --from-paths "${PACKAGE_PATHS[@]}" --ignore-src -r -y --rosdistro jazzy
if [[ "$PROFILE" == robot || "$PROFILE" == all ]]; then
  python3 -m venv --system-site-packages .venv
  set +u
  # shellcheck disable=SC1091
  source .venv/bin/activate
  set -u
  python -m pip install --upgrade pip
  python -m pip install -r src/robot_perception/requirements.txt
  python -m pip check
fi
echo "Dependencies prepared for profile: $PROFILE"
