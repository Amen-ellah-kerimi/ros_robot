# Source this on the PC (station side, WSL2 mirrored) before launching ROS 2:
#   source ~/ws/ros2_ws/robot_ws/src/robot_station/config/env_station.sh
export ROS_DOMAIN_ID=42
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
_env_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export CYCLONEDDS_URI="file://${_env_dir}/cyclonedds_station.xml"
unset _env_dir
