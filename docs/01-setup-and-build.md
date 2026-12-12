# Setup and build

## Supported environment

- ROS 2 Jazzy on Ubuntu 24.04.
- Raspberry Pi: robot runtime profile.
- Linux/WSL2 PC: operator-station profile.
- Build artifacts and Python environments are local to each machine and must
  never be copied between architectures.

## Clone

```bash
mkdir -p ~/ws/ros2_ws
cd ~/ws/ros2_ws
git clone <repository-url> robot_ws
cd robot_ws
```

Use the repository URL supplied by the instructor. A deployed robot does not
need Git metadata to run.

## Raspberry Pi: robot profile

```bash
cd ~/ws/ros2_ws/robot_ws
source /opt/ros/jazzy/setup.bash
./scripts/check_environment.sh robot
./scripts/setup_dependencies.sh robot
./scripts/build.sh robot
./scripts/test.sh robot
source install/setup.bash
```

The robot profile builds the interfaces, description, perception, control,
hardware, and bringup dependency graph. It creates a local `.venv` with
system ROS Python packages visible and installs the perception requirements.

## PC: station profile

```bash
cd ~/ws/ros2_ws/robot_ws
source /opt/ros/jazzy/setup.bash
./scripts/check_environment.sh station
./scripts/setup_dependencies.sh station
./scripts/build.sh station
./scripts/test.sh station
source install/setup.bash
```

The station profile builds `robot_station` and its workspace dependencies,
without building the robot's perception/control/hardware packages.

## Build everything

```bash
./scripts/setup_dependencies.sh all
./scripts/build.sh all
./scripts/test.sh all
```

## Notes

- Setup/build scripts run as a normal user; rosdep may invoke sudo for apt.
- Never copy `build/`, `install/`, `log/`, or `.venv/` between PC and Pi.
- The robot profile includes the hardware scaffold, but the physical MCU
  transport is not implemented yet.
- Raspberry Pi memory is limited: if parallel compilation exhausts memory,
  reduce colcon workers after measuring available RAM.
