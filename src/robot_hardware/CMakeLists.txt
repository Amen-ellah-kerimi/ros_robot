cmake_minimum_required(VERSION 3.8)
project(robot_hardware)
find_package(ament_cmake REQUIRED)
find_package(hardware_interface REQUIRED)
find_package(pluginlib REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclcpp_lifecycle REQUIRED)
# The RobotSystem SystemInterface is the next implementation step.
# Export its plugin description here when the C++ class is added.
install(FILES README.md DESTINATION share/${PROJECT_NAME})
ament_package()
