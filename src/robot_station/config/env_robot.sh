# Source on the Raspberry Pi before starting ROS 2:
#   source src/robot_station/config/env_robot.sh
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-42}"
export RMW_IMPLEMENTATION="${RMW_IMPLEMENTATION:-rmw_cyclonedds_cpp}"
_env_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export CYCLONEDDS_URI="file://${_env_dir}/cyclonedds_robot.xml"
unset _env_dir
