# Four-wheel ROS 2 robot

ROS 2 Jazzy workspace for a four-wheel skid-steer platform using differential-drive kinematics.

Packages: robot_description, robot_interfaces, robot_perception, robot_control, robot_hardware, robot_bringup, robot_station.

Current person-follow data path: robot_perception detects/tracks people and estimates a selected target's relative range/bearing in base_link using configurable monocular geometry; robot_control/follower publishes bounded /cmd_vel; the standard diff_drive_controller, configured in robot_description, converts body velocity to wheel commands; the future robot_hardware/RobotSystem sends those joint commands to the MCU. The person-follow node is disabled by default. Monocular range is approximate, and robot_hardware does not consume /cmd_vel directly.

## Build profiles

The repository has one package graph and separate build profiles. Run these from the workspace root after installing ROS 2 Jazzy:

```bash
# Raspberry Pi: robot runtime
./scripts/check_environment.sh robot
./scripts/setup_dependencies.sh robot
./scripts/build.sh robot
./scripts/test.sh robot

# PC: operator station
./scripts/check_environment.sh station
./scripts/setup_dependencies.sh station
./scripts/build.sh station
./scripts/test.sh station
```

The robot profile includes interfaces, description, perception, control,
hardware, and bringup. The station profile includes the PC monitor and its
dependencies. Use the all profile for a development machine that needs every
package:

```bash
./scripts/setup_dependencies.sh all
./scripts/build.sh all
./scripts/test.sh all
```

See [docs/README.md](docs/README.md) for student setup, network onboarding,
staged integration tests, and SD-card release/cloning guidance.

## Manual validation

```bash
source /opt/ros/jazzy/setup.bash
source install/setup.bash
xacro src/robot_description/urdf/robot.urdf.xacro > /tmp/robot.urdf
check_urdf /tmp/robot.urdf
ros2 launch robot_bringup description.launch.py
```

## Current implementation boundaries

Generic initial dimensions (replace with measured CAD): chassis 0.42 x 0.34 x 0.12 m; wheel radius 0.065 m; wheelbase 0.28 m; track width 0.30 m.

All four wheels expose velocity command and velocity state interfaces. diff_drive_controller groups the front/rear wheels on each side. The referenced robot_hardware/RobotSystem plugin is a planned MCU bridge and is not implemented yet. The description launch starts only robot_state_publisher, not controller_manager or motor actuation. The robot has one front ultrasonic sensor and three IR distance sensors (left, right, rear); Xacro frames exist, but drivers/topics are not integrated. robot_control has a configurable proximity gate with provisional sensor_msgs/Range topics and thresholds; it is not calibrated to the actual sensors and blocks directional motion when readings are missing or stale.

Do not copy build/, install/, log/, or .venv/ between the PC and Raspberry Pi. Each machine must build locally for its own architecture.
