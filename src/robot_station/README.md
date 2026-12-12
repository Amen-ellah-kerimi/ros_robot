# robot_station

PC-side monitoring and teleoperation for the four-wheel robot.

## What it provides now

- **`monitor` node** (`robot_station/monitor_node.py`) — a small HTTP server that
  subscribes to the camera image, tracked people, the selected person target,
  and the latest `/cmd_vel`, and serves:
  - `http://<host>:8080/` — page with the live image and JSON state readouts
  - `http://<host>:8080/stream` — MJPEG stream with inference boxes drawn on
    the image (selected target in green, other tracks in orange)
  - `http://<host>:8080/state.json` — latest tracks/target/cmd_vel as JSON
  - `http://<host>:8080/healthz` — liveness check
- **`station.launch.py`** — starts the monitor; optionally also perception
  (`perception:=true`, `start_camera:=true`) and Foxglove Bridge
  (`foxglove:=true`, only if installed). `teleop:=true` just prints the
  separate-terminal teleop command (launch cannot host keyboard teleop).
- **Keyboard teleoperation** via `teleop_twist_keyboard`, publishing
  `geometry_msgs/msg/Twist` on `/cmd_vel`. It must run **directly in its own
  terminal** (`ros2 run`, see below): child processes of `ros2 launch` get no
  TTY on stdin (`termios` fails), and `emulate_tty` does not forward
  keystrokes — both verified 2026-12-11. Keys (from the node's own help):
  `i` forward, `,` back, `j`/`l` turn, `u`/`o`/`m`/`.` curves, `k` stop,
  `q`/`z`/`w`/`x`/`e`/`c` speed scaling, Ctrl-C to quit.

Foxglove Bridge is the intended rich-visualization path and is now installed
on this machine (`ros-jazzy-foxglove-bridge` 3.6.3, verified serving on port
8765 through `station.launch.py foxglove:=true` on 2026-12-11). To install it
on a fresh machine:

```bash
sudo apt install ros-jazzy-foxglove-bridge
ros2 launch foxglove_bridge foxglove_bridge_launch.xml port:=8765
```

then connect Foxglove Studio to `ws://localhost:8765`. The built-in HTTP
monitor needs no extra packages and works today.

## Run

```bash
cd ~/ws/ros2_ws/robot_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash

# Monitor only (image + inference come from a separately running perception):
ros2 launch robot_station station.launch.py

# End-to-end demo with perception and the USB camera:
ros2 launch robot_station station.launch.py perception:=true start_camera:=true

# Teleop in a second terminal (must be `ros2 run`, not launch — see above):
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args -r cmd_vel:=/cmd_vel
```

Then open `http://localhost:8080/` in a browser (add `port:=` / `host:=` to
the station launch to change the bind address).

The follower (`robot_control/follower`) is disabled by default and publishes
zero velocity. Do **not** enable the follower while teleoperating: both would
publish to `/cmd_vel` with no arbiter between them yet (a `twist_mux` stage is
future work). Teleop is a bench/sim tool until the MCU hardware plugin and its
watchdog/safe-stop exist — see `robot_hardware`.

## Topics

| Direction | Topic | Type |
|---|---|---|
| subscribe | `/camera/image_raw` | `sensor_msgs/msg/Image` |
| subscribe | `/tracked_people` | `robot_interfaces/msg/TrackedPersonArray` |
| subscribe | `/person_target` | `robot_interfaces/msg/PersonTarget` |
| subscribe | `/cmd_vel` | `geometry_msgs/msg/Twist` |
| publish (teleop) | `/cmd_vel` | `geometry_msgs/msg/Twist` |

## Deployment: Raspberry Pi robot and PC station (DDS)

The Pi runs the camera/perception (and later control/hardware); the PC runs
`robot_station` (monitor/Foxglove/teleop). Both devices must be on a LAN that
allows peer-to-peer traffic. The project no longer pins either machine's IP
address or Wi-Fi interface in tracked CycloneDDS XML.

Install CycloneDDS RMW on both machines through the profile dependency setup,
then source the role-specific environment helper:

```bash
# Pi
source /opt/ros/jazzy/setup.bash
source install/setup.bash
source src/robot_station/config/env_robot.sh
ros2 launch robot_perception perception.launch.py start_camera:=true

# PC
source /opt/ros/jazzy/setup.bash
source install/setup.bash
source src/robot_station/config/env_station.sh
ros2 launch robot_station station.launch.py foxglove:=true
```

Both sides use ROS domain 42 and `rmw_cyclonedds_cpp`. CycloneDDS selects an
active interface and uses multicast discovery by default. The station monitor
opens at `http://localhost:8080/`.

Verify from the PC with `ros2 topic list` and
`ros2 topic hz /camera/image_raw`; verify command reception on the Pi with
`ros2 topic echo /cmd_vel`. A successful local ROS graph is not proof of
inter-machine communication. Follow [the networking guide](../../docs/02-networking.md)
and [the integration test roadmap](../../docs/03-testing-roadmap.md).

### WSL2 station notes

Default WSL2 NAT networking can block LAN-to-WSL ROS traffic. Mirrored
networking is the intended setup for the current development PC, but must be
verified on the actual Windows/WSL version and network. Windows Firewall may
also need ROS/DDS rules.

### Wi-Fi limitations

Guest Wi-Fi client isolation or multicast filtering can prevent DDS discovery.
Do not solve this by committing fixed peer IPs or requiring static DHCP leases.
The fallback will be runtime peer configuration or the planned robot onboarding
service; see the networking guide.

## Build and test

```bash
source /opt/ros/jazzy/setup.bash
cd ~/ws/ros2_ws/robot_ws
colcon build --symlink-install --packages-up-to robot_station
colcon test --packages-select robot_station
```
