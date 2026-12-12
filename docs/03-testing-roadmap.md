# Integration testing roadmap

Run phases in order. Record command output, environment, FPS/latency, and
pass/fail evidence. Do not skip directly to physical autonomy.

## Phase 0 — Preflight

Check ROS 2 Jazzy, colcon, rosdep, Python, dependencies, disk space, and
network interfaces. Build and test the target profile.

**Pass:** clean profile build/tests with no unresolved dependency errors.

## Phase 1 — Camera hardware and local capture (Pi)

Identify camera/device/driver; inspect supported formats and resolutions;
capture locally using V4L2/OpenCV; measure resolution, FPS, dropped frames,
and stability.

**Pass:** stable local frames at the selected resolution and frame rate.

## Phase 2 — ROS camera publisher (Pi)

Start only the camera publisher. Inspect `/camera/image_raw`, message type,
encoding, dimensions, timestamp progression, and frame rate using
`ros2 topic hz` and metadata-only inspection.

**Pass:** continuous valid ROS images on the Pi.

## Phase 3 — Pi-to-PC transport and station display

Connect both devices to the same test LAN, source matching ROS/DDS profiles,
confirm cross-machine discovery, start the station monitor, and verify live
frames at the PC. Compare receive FPS with Pi publish FPS.

**Pass:** stable PC camera display without manual IP edits in tracked config.

## Phase 4 — AI inference and tracking

Load the bundled ONNX model independently; run perception with the verified
camera; inspect detections, track IDs, selected target, and annotated image.
Measure inference time, end-to-end latency, CPU/memory use, and FPS. Test
no-person, one/multiple-person, occlusion, and target-loss cases.

**Pass:** valid detections and stable tracking under agreed conditions; PC
shows annotated frames and target state.

## Phase 5 — Remote control without motor output

Keep the MCU disconnected or use mock hardware. Publish bounded velocity
commands from the PC; verify Pi reception, command age, zero command, timeout,
disconnect, and emergency stop. Ensure teleop and follower cannot command the
same actuator path concurrently.

**Pass:** command transport and failsafes verified without physical movement.

## Phase 6 — MCU transport and motor integration

Identify MCU, motor driver, firmware, connector, voltage levels, and serial
device. Define a versioned protocol with validation and sequence IDs. Bench
test USB serial/UART with motors disabled; verify limits, watchdog, safe stop,
feedback, and reconnect. Integrate the ROS hardware interface.

**Pass:** deterministic command/feedback exchange and independent MCU watchdog.

## Phase 7 — Person following and workshop acceptance

Validate target geometry and follower policy with wheels disabled; test
obstacle sensors and stale/missing sensor behavior; lift wheels for low-speed
tests; conduct controlled floor tests with physical E-stop and spotter. Test
target loss, Wi-Fi loss, PC shutdown, Pi restart, and MCU disconnect.

**Pass:** documented safety acceptance for each robot before public use.

## Safety rules

- Early phases must not start motor controllers.
- Immobilize the robot or disconnect motor power during software-only tests.
- Monocular estimated range is not a safety-rated distance measurement.
- MCU must stop motors when command packets expire, independently of ROS.
- PC/Wi-Fi failure must not leave the robot moving.
- Test one integration boundary at a time.
