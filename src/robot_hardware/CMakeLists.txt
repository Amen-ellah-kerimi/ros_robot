cmake_minimum_required(VERSION 3.8)
project(robot_hardware)
find_package(ament_cmake REQUIRED)
# The RobotSystem SystemInterface is the next implementation step.
# When its C++ class is added, restore here:
#   find_package(hardware_interface REQUIRED)
#   find_package(pluginlib REQUIRED)
#   find_package(rclcpp REQUIRED)
#   find_package(rclcpp_lifecycle REQUIRED)
# and export its plugin description. Until then this package is a
# documentation-only scaffold and must build on minimal ROS installs
# (e.g. ros-base on the Pi) that lack hardware_interface.
install(FILES README.md DESTINATION share/${PROJECT_NAME})
ament_package()
