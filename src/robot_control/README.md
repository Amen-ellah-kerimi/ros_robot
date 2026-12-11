# robot_control

`robot_control` contains high-level person-follow command generation and proximity safety. The `follower` ROS 2 node converts a selected person-relative target into bounded `geometry_msgs/msg/Twist` commands on `/cmd_vel`. Its ROS-independent `FollowPolicy` and `SafetyFilter` are built as the `robot_control_core` C++ library. The standard ROS 2 `diff_drive_controller` remains responsible for wheel kinematics; its configuration lives in `robot_description/config/controllers.yaml`.

## Data flow

```text
robot_perception
  └─ /person_target: robot_interfaces/msg/PersonTarget
       └─ robot_control/follower
            └─ /cmd_vel: geometry_msgs/msg/Twist
                 └─ standard diff_drive_controller
                      └─ ros2_control wheel command interfaces
                           └─ future robot_hardware MCU bridge
```

`robot_perception` selects one track and publishes a relative range/bearing estimate in `base_link`. The current range comes from monocular bounding-box height and is approximate; camera FOV, mounting offset, and assumed person height require calibration. Pixel boxes alone do not provide measured depth. Bearing follows REP-103: zero is forward (+X), positive is left (+Y). Target timestamps must be valid and fresh.

The standard `diff_drive_controller` converts body velocity into left/right wheel commands. Its configuration groups the front and rear wheel joints on each side. When controller-manager bringup is added, remap its command input to `/cmd_vel` (or configure `follower` to publish to the controller's namespaced input). The future hardware plugin consumes per-joint commands through ros2_control; it does not subscribe directly to `/cmd_vel`.

## Safety behavior

- Person following is disabled by default; enable only during controlled tests.
- The node publishes zero unless enabled and receiving a fresh, valid, sufficiently confident target in `base_link`.
- Invalid frames, low confidence, non-finite/out-of-range measurements, stale/future timestamps, and non-refreshed targets are rejected.
- The policy turns in place to align, then approaches only outside the standoff band. It never commands reverse to recover distance if the target is too close.
- The robot has one front ultrasonic sensor plus IR sensors on the left, right, and rear. The `SafetyFilter` consumes assumed `sensor_msgs/msg/Range` topics and gates forward, turning, and reverse commands; absent, invalid, or stale readings block motion in the corresponding direction.
- Provisional person-follow limits are 0.25 m/s linear and 0.8 rad/s angular. Provisional range topics and thresholds are in `config/follower.yaml`; these are build/test assumptions, not calibrated sensor specifications.

The sensor guard does not provide complete obstacle coverage, guarantee a physical separation distance, arbitrate with teleoperation, or replace a hardware emergency stop/watchdog. Sensor drivers/topics are not yet integrated. Replace the assumed topics and calibrate sensor validity, freshness, blind spots, stopping distance, and MCU communication-loss handling before enabling physical motion. `range_safety.enabled: false` is only a software-test bypass, not a physical operating mode.

## Build and test

```bash
source /opt/ros/jazzy/setup.bash
cd ~/ws/ros2_ws/robot_ws
colcon build --symlink-install --packages-up-to robot_control
colcon test --packages-select robot_control
```

## Run (simulation or controlled bench only)

```bash
source install/setup.bash
ros2 run robot_control follower \
  --ros-args --params-file "$(ros2 pkg prefix robot_control)/share/robot_control/config/follower.yaml"
```

The node remains disabled until `enabled` is explicitly set true. In a controlled test, enable it with `ros2 param set /follower enabled true` only after a valid target source and independent stop path are ready. It expects one selected target on `/person_target`; target selection and metric perception belong in `robot_perception`.
