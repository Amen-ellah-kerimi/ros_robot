# robot_bringup

`ros2 launch robot_bringup description.launch.py` starts robot_state_publisher only. Controller-manager startup is deferred until the RobotSystem hardware plugin and MCU safety contract exist.
