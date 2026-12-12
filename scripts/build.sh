#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:-}"
ROS_SETUP="${ROS_SETUP:-/opt/ros/jazzy/setup.bash}"
usage() { echo "Usage: $0 {robot|station|all}"; }
[[ -n "$PROFILE" ]] || { usage >&2; exit 2; }
case "$PROFILE" in robot|station|all) ;; *) usage >&2; exit 2 ;; esac
if [[ -z "${ROS_DISTRO:-}" ]]; then
  [[ -f "$ROS_SETUP" ]] || { echo "ROS setup not found: $ROS_SETUP" >&2; exit 1; }
  # ROS setup scripts may reference unset tracing variables.
  set +u
  # shellcheck disable=SC1090
  source "$ROS_SETUP"
  set -u
fi
[[ "${ROS_DISTRO:-}" == jazzy ]] || { echo "Expected ROS 2 Jazzy; detected '${ROS_DISTRO:-unset}'." >&2; exit 1; }
cd "$ROOT"
if [[ -f .venv/bin/activate ]]; then
  set +u
  # shellcheck disable=SC1091
  source .venv/bin/activate
  set -u
fi
command -v colcon >/dev/null 2>&1 || { echo "colcon not found; install ROS 2 Jazzy development tools." >&2; exit 1; }
case "$PROFILE" in
  robot) colcon build --symlink-install --packages-up-to robot_bringup robot_perception robot_control robot_hardware ;;
  station) colcon build --symlink-install --packages-up-to robot_station ;;
  all) colcon build --symlink-install ;;
esac
echo "Build completed for profile: $PROFILE"
