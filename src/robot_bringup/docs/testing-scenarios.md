# Robot bringup integration scenarios

These scenarios define the expected tests for the robot-side bringup package.
They are a test specification; scenarios requiring physical hardware are not
automated yet.

| ID | Scenario | Setup | Expected result |
|---|---|---|---|
| RB-01 | Description starts | No motor power | `robot_state_publisher` starts and publishes valid TF |
| RB-02 | Camera capture | Camera connected, motors disabled | Camera frames captured locally |
| RB-03 | Camera ROS topic | Camera driver enabled | `/camera/image_raw` publishes valid frames |
| RB-04 | Network visibility | PC and Pi on same LAN | PC discovers Pi topics over DDS |
| RB-05 | Perception pipeline | Valid camera topic and ONNX model | Detections, tracks, target, annotated output |
| RB-06 | Remote command reception | MCU disconnected/mock backend | Pi receives bounded `/cmd_vel` values |
| RB-07 | Command timeout | Stop sending commands | Hardware-facing command becomes safe zero |
| RB-08 | MCU transport | Motors disconnected | Valid serial frames and feedback are exchanged |
| RB-09 | Hardware watchdog | Interrupt command stream | MCU independently stops motor outputs |
| RB-10 | Following safety | Controlled test area, E-stop available | Target loss/stale sensors lead to safe behavior |

## Scenario rules

- RB-01 through RB-07 must not activate physical motor outputs.
- RB-08 and RB-09 begin with motor power disconnected or wheels lifted.
- RB-10 requires instructor supervision, physical emergency stop, and a
  documented low-speed acceptance procedure.
- Save evidence for each run: date, robot identifier, software revision,
  environment, commands, result, and relevant logs.
- A scenario is not passed merely because a launch command exits successfully;
  verify the expected topic, message, state transition, or physical behavior.
