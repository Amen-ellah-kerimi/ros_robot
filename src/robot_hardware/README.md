# robot_hardware

Planned ros2_control SystemInterface: `robot_hardware/RobotSystem`. It is referenced by Xacro but not implemented yet. The intended chain is `robot_control` `/cmd_vel` → standard `diff_drive_controller` → per-wheel ros2_control command interfaces → this hardware plugin → MCU. The hardware plugin should consume wheel joint commands, not subscribe directly to `/cmd_vel`.

Before enabling actuation, define and validate MCU serial framing, wheel command units, encoder feedback, a communication watchdog, timeout behavior, and safe-stop behavior. No MCU transport or hardware actuation is implemented yet.
