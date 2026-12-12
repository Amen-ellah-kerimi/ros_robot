# Student workshop guide

This is the intended student journey. Network onboarding is a design target;
do not treat it as implemented until its acceptance tests pass.

## A. Prepare the PC

Use the instructor-supported Ubuntu 24.04 / ROS 2 Jazzy environment, or the
published Windows + WSL2 setup if the instructor has validated it. Obtain the
repository from GitHub or the workshop flash drive.

1. Source ROS 2 Jazzy.
2. Run ./scripts/setup_dependencies.sh station.
3. Run ./scripts/build.sh station.
4. Run ./scripts/test.sh station.

## B. Connect to a robot

The intended process is:

1. Power on the Raspberry Pi.
2. If it has not been provisioned, find its unique Wi-Fi network, for example
   UGV-Setup-a7k29f.
3. Connect from a phone or laptop and open the printed local URL or QR code.
4. Enter the lab Wi-Fi SSID/password and the assigned team/pairing code.
5. Wait for the robot to connect and display its unique hostname and current IP.
6. On the PC, discover and select the robot with the project helper.
7. The helper configures the PC's ROS domain and DDS environment.

Students should not edit CycloneDDS XML or type IP addresses in source files.
The IP is displayed for diagnostics and manual troubleshooting only.

This onboarding workflow is not implemented yet. Until it is released, the
instructor must provide the verified manual network and domain-ID procedure.

## C. Start the station

After both devices are on the same reachable network and the paired ROS
domain has been configured:

1. Source ROS 2 Jazzy.
2. Source the workspace install/setup.bash.
3. Source src/robot_station/config/env_station.sh.
4. Launch robot_station with station.launch.py.

Open http://localhost:8080/.

## D. Learn in stages

Follow the [integration testing roadmap](03-testing-roadmap.md). Do not enable
motor output or person following until the instructor confirms that hardware
and safety phases have passed.

## E. Troubleshooting

- No camera image: check the Pi camera device and local publisher first.
- Pi topics missing on PC: check LAN reachability, matching domain ID, RMW,
  DDS multicast, and Wi-Fi client isolation.
- Wrong robot appears: compare the physical robot ID with its advertised
  hostname and setup SSID.
- Station page opens but no image: HTTP monitor is running, but its ROS image
  subscription may not be receiving frames.
- No detections: check camera topic, model file, Python environment, and
  inference logs before investigating DDS.
- Robot does not move: do not bypass watchdog/safety checks; ask the instructor
  to inspect motor-controller and hardware-interface status.
