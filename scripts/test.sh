#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:-}"
ROS_SETUP="${ROS_SETUP:-/opt/ros/jazzy/setup.bash}"
[[ -n "$PROFILE" ]] || { echo "Usage: $0 {robot|station|all}" >&2; exit 2; }
case "$PROFILE" in robot|station|all) ;; *) echo "Usage: $0 {robot|station|all}" >&2; exit 2 ;; esac
if [[ -z "${ROS_DISTRO:-}" ]]; then
  [[ -f "$ROS_SETUP" ]] || { echo "ROS setup not found: $ROS_SETUP" >&2; exit 1; }
  set +u
  # shellcheck disable=SC1090
  source "$ROS_SETUP"
  set -u
fi
[[ "${ROS_DISTRO:-}" == jazzy ]] || { echo "Expected ROS 2 Jazzy." >&2; exit 1; }
cd "$ROOT"
[[ -f install/setup.bash ]] || { echo "Workspace is not built. Run ./scripts/build.sh $PROFILE first." >&2; exit 1; }
set +u
# shellcheck disable=SC1091
source install/setup.bash
if [[ -f .venv/bin/activate ]]; then source .venv/bin/activate; fi
set -u
case "$PROFILE" in
  robot) colcon test --packages-up-to robot_bringup robot_perception robot_control robot_hardware ;;
  station) colcon test --packages-up-to robot_station ;;
  all) colcon test ;;
esac
colcon test-result --verbose
