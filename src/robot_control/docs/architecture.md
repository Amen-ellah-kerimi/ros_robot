# `robot_control` architecture

## Data flow

```text
robot_perception
  └─ /person_target (`robot_interfaces/msg/PersonTarget`)
       └─ `follower` (ROS 2 integration node)
            ├─ `FollowPolicy` (ROS-independent target-follow logic)
            ├─ `SafetyFilter` (ROS-independent range-command gate)
            └─ /cmd_vel (`geometry_msgs/msg/Twist`)
                 └─ standard `diff_drive_controller` configured in `robot_description`
                      └─ wheel command interfaces
                           └─ future `robot_hardware/RobotSystem` and MCU
```

## Modules

- **`FollowPolicy`** maps a relative person estimate (horizontal range and bearing) to a bounded planar velocity request. It has no ROS dependency.
- **`SafetyFilter`** stores validated near-field range samples and filters a planar command. It uses monotonic receive times for freshness and has no ROS dependency.
- **`Follower`** is the ROS node. It validates `PersonTarget`, owns ROS subscriptions/publisher/timer, loads parameters, and composes the policy with the safety filter.
- **`main.cpp`** provides the executable entry point.
- **`robot_control_core`** is the static C++ library containing the two ROS-independent modules. Unit tests link this target rather than compiling implementation sources a second time.

## Safety and configuration

The follower is disabled by default. With range safety enabled, a missing, invalid, or stale sensor reading blocks motion in that sensor's covered direction. The assumed topics and distance thresholds in `config/follower.yaml` are placeholders for build and integration testing—not calibrated sensor specifications. Physical deployment requires actual sensor documentation, topic/frame confirmation, braking-distance validation, and an independent emergency-stop/watchdog path.

The front ultrasonic is treated only as a forward collision constraint. It does not identify the tracked person, so person standoff remains a perception/control estimate rather than an ultrasonic target measurement.

## Extension rules

- Keep ROS-independent algorithms in `robot_control_core`; add ROS I/O in `Follower` or a distinct ROS adapter when warranted.
- Keep wheel kinematics in the standard `diff_drive_controller`; do not duplicate it in this package.
- Add perception-selected target policies or command arbitration as separate, testable modules rather than growing the ROS node into a monolith.
- Add node-level integration tests once sensor and perception publishers are available. Current unit tests cover policy and proximity filtering only.
