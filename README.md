# Four-wheel ROS 2 robot

ROS 2 Jazzy workspace for a four-wheel skid-steer platform using differential-drive kinematics.

Packages: robot_description, robot_interfaces, robot_perception, robot_control, robot_hardware, robot_bringup, robot_station.

Current person-follow data path: `robot_perception` detects/tracks people and estimates a selected target's relative range/bearing in `base_link` using configurable monocular geometry; `robot_control/follower` publishes bounded `/cmd_vel`; the standard `diff_drive_controller`, configured in `robot_description`, converts body velocity to wheel commands; the future `robot_hardware/RobotSystem` sends those joint commands to the MCU. The person-follow node is disabled by default. The monocular range is approximate, and `robot_hardware` does not consume `/cmd_vel` directly.

Build (use a project-local venv for ONNX Runtime and motpy):
```bash
cd ~/ws/ros2_ws/robot_ws
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
source /opt/ros/jazzy/setup.bash
python -m pip install -r src/robot_perception/requirements.txt
rosdep install --from-paths src --ignore-src -r -y
python -m colcon build --symlink-install
source install/setup.bash
```

Pi / minimal ROS installs: a `ros-base`-only (or smaller) install may lack
interface-generation and other dev packages that a desktop install includes,
and `rosdep install` must run in a shell where Jazzy is sourced
(`ROS_DISTRO=jazzy`) or it can silently resolve nothing. If the build fails
with "Could not find a package configuration file provided by ..." (seen on
the Pi with `hardware_interface` — no longer required by the scaffold — and
`rosidl_default_generators`), install explicitly and rebuild:
`sudo apt install ros-jazzy-rosidl-default-generators`.

Validate:
```bash
xacro src/robot_description/urdf/robot.urdf.xacro > /tmp/robot.urdf
check_urdf /tmp/robot.urdf
ros2 launch robot_bringup description.launch.py
```

Generic initial dimensions (replace with measured CAD): chassis 0.42 x 0.34 x 0.12 m; wheel radius 0.065 m; wheelbase 0.28 m; track width 0.30 m.

All four wheels expose velocity command and velocity state interfaces. `diff_drive_controller` groups the front/rear wheels on each side. The referenced `robot_hardware/RobotSystem` plugin is a planned MCU bridge and is not implemented yet. The description launch starts only robot_state_publisher, not controller_manager or motor actuation. The robot has one front ultrasonic sensor and three IR distance sensors (left, right, rear); Xacro frames exist, but drivers/topics are not integrated. `robot_control` has a configurable proximity gate with provisional `sensor_msgs/Range` topics and thresholds; it is not calibrated to the actual sensors and blocks directional motion when readings are missing or stale.
