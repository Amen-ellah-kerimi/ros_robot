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

## Deployment: robot on Raspberry Pi, station on PC (DDS)

Intended split: the Pi runs the camera/perception (and later control/hardware);
this PC runs `robot_station` (monitor/Foxglove/teleop). Topics then cross the
LAN via DDS. Setup on **both** machines:

1. Install CycloneDDS RMW (same choice both sides — mismatched RMWs cannot
   talk to each other): `sudo apt install ros-jazzy-rmw-cyclonedds-cpp`
   (use your Pi distro's ROS 2 package name).
2. Export the same domain/RMW and the per-machine CycloneDDS config —
   see `config/dds.env.example`. Edit the `<Peer address>` in
   `config/cyclonedds_robot.xml` (Pi file) to the PC's LAN IP and in
   `config/cyclonedds_station.xml` (PC file) to the Pi's LAN IP. Give the Pi
   a static IP or DHCP reservation so the peer address stays valid.
3. **WSL2 networking (required):** default WSL2 NAT mode makes this PC's ROS
   unreachable from the LAN. Create `C:\Users\DELL\.wslconfig`:
   ```ini
   [wsl2]
   networkingMode=mirrored
   ```
   Run `wsl --shutdown` from Windows (restarts all WSL sessions), reopen WSL,
   and confirm `hostname -I` shows your LAN address. Allow the ROS/Foxglove
   processes through Windows Firewall if prompted.

Shortcut: `source config/env_robot.sh` on the Pi and
`source config/env_station.sh` on the PC sets all three variables.

Run perception on the Pi, station here:

```bash
# Pi:
source /opt/ros/jazzy/setup.bash   # adjust to the Pi's ROS install
export ROS_DOMAIN_ID=42 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///absolute/path/to/cyclonedds_robot.xml
ros2 launch robot_perception perception.launch.py start_camera:=true

# PC (WSL, mirrored):
source /opt/ros/jazzy/setup.bash && source install/setup.bash
export ROS_DOMAIN_ID=42 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///absolute/path/to/cyclonedds_station.xml
ros2 launch robot_station station.launch.py foxglove:=true
# teleop in a second PC terminal:
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args -r cmd_vel:=/cmd_vel
```

Verify cross-machine visibility (from the PC): `ros2 topic list` shows
`/camera/image_raw`, `ros2 topic hz /camera/image_raw` reports frames, and
`ros2 topic echo /cmd_vel` on the Pi shows teleop commands from the PC.

Troubleshooting: no cross-machine topics → check same `ROS_DOMAIN_ID`, same
RMW, correct peer IPs, WSL mirrored mode active, and AP/client isolation on
Wi-Fi (the unicast `<Peer>` entries handle blocked multicast). Bandwidth:
raw 640×480@30 is ~27 MB/s; drop the camera `frame_rate_hz` for Wi-Fi tests
until a compressed-image path exists.

Plan B if DDS-to-WSL proves flaky: run `foxglove_bridge` and the monitor on
the Pi itself and point Foxglove Studio / the browser at the Pi's IP
(`ws://<pi-ip>:8765`, `http://<pi-ip>:8080`) — monitoring then needs no DDS
crossing at all; only teleop commands would still need a path back.

## Build and test

```bash
source /opt/ros/jazzy/setup.bash
cd ~/ws/ros2_ws/robot_ws
colcon build --symlink-install --packages-up-to robot_station
colcon test --packages-select robot_station
```
