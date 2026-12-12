# robot_bringup

Robot-side launch entry points and integration test scenarios.

## Current state

`ros2 launch robot_bringup description.launch.py` starts
`robot_state_publisher` only. Controller-manager startup and motor actuation
remain disabled until the physical MCU protocol, hardware plugin, watchdog,
and safe-stop behavior have been implemented and verified.

## Integration test plan

The staged, hardware-in-the-loop test plan lives in
[`docs/03-testing-roadmap.md`](../../docs/03-testing-roadmap.md). The phases
are deliberately separated so students can prove each layer independently:

1. Camera device and local frame capture.
2. ROS image publication on the Pi.
3. Pi-to-PC DDS transport and live image display.
4. AI inference, detections, tracking, and visualization.
5. Remote velocity command transport with motors disconnected or mocked.
6. Hardware transport and motor-controller integration.
7. Person-follow behavior and safety acceptance.

## Integration test launch files

One family per machine (a single launch file cannot start nodes on two
machines): Pi-side files are prefixed `robot_`, PC-side files
`station_`, all flat in `launch/`. (Flat unique basenames are
required: `ros2 launch <pkg> <file>` resolves launch files by
basename across the share tree, so same-named files in subdirectories
cannot be addressed.) Run a pair together — one launch on the Pi,
one on the PC — after sourcing each machine's DDS helper
(`src/robot_station/config/env_robot.sh` on the Pi,
`env_station.sh` on the PC; both ROS domain 42 + CycloneDDS).

| Test | Pi | PC | Proves |
|---|---|---|---|
| Connectivity | `robot_connectivity.launch.py` (state publisher; `camera:=true` optional) | `station_connectivity.launch.py` (monitor only) | DDS discovery both ways; `curl http://localhost:8080/healthz` → `ok`; PC `ros2 topic list` shows Pi topics |
| Camera | `robot_camera.launch.py` (camera publisher only) | `station_camera.launch.py` (monitor) | `/camera/image_raw` publish/receive rates; live page at `http://localhost:8080/` |
| YOLO | `robot_yolo.launch.py` (perception + camera) | `station_yolo.launch.py` (monitor, optional `foxglove:=true`) | `/tracked_people` + `/person_target`; boxes/target on the stream and in `/state.json` |
| All | `robot_all.launch.py` (state + perception + camera) | `station_all.launch.py` (monitor, optional `foxglove:=true`) | Phases 2–4 together, no control/motor nodes |

```bash
# Raspberry Pi (after sourcing env_robot.sh):
ros2 launch robot_bringup robot_camera.launch.py
ros2 launch robot_bringup robot_yolo.launch.py
ros2 launch robot_bringup robot_connectivity.launch.py
ros2 launch robot_bringup robot_all.launch.py

# PC operator station (after sourcing env_station.sh):
ros2 launch robot_bringup station_connectivity.launch.py
ros2 launch robot_bringup station_camera.launch.py
ros2 launch robot_bringup station_yolo.launch.py
ros2 launch robot_bringup station_all.launch.py
```

Build note: these files live in `robot_bringup`, which now depends on
`robot_station`. On the PC, `./scripts/build.sh station` alone does
not build `robot_bringup`; use `./scripts/build.sh all` or
`colcon build --packages-up-to robot_bringup`. On the Pi,
`./scripts/build.sh robot` covers it.

Station communication audit (2026-12-12): the monitor subscribes to
`/camera/image_raw`, `/tracked_people`, `/person_target`, and
`/cmd_vel`; serves the annotated MJPEG stream, `/state.json`
(including `frames_received`), and HTTP `/healthz`. It publishes no
ROS topics, so there is currently **no ROS availability/heartbeat
topic** — station liveness is the HTTP health check plus
`frames_received` advancing, and Pi liveness is its published topics
(TF/camera/detections). A dedicated heartbeat topic pair is a
possible follow-up if finer availability signalling is wanted.

A test scenario must never enable physical motor output by default.
None of the launches above start `controller_manager`, the follower,
or any hardware node.
