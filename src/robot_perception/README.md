# robot_perception

ROS 2 perception pipeline for the four-wheel robot. It consumes camera images, runs the bundled YOLO11n ONNX person detector, tracks people, publishes every observed track, and emits one selected `PersonTarget` for `robot_control`.

## Modules

- **`detector.py`** — ONNX Runtime session, letterbox preprocessing, person filtering, coordinate restoration, and NMS.
- **`tracker.py`** — motpy tracking with explicit IoU matching back to current-frame detections and stable numeric IDs.
- **`geometry.py`** — configurable monocular range/bearing estimate from the person box and camera parameters.
- **`perception_node.py`** — ROS image subscription, one-frame latest-only inference queue, and `TrackedPersonArray` / `PersonTarget` publishers.
- **`camera_node.py`** — optional OpenCV/V4L2 USB camera publisher.

## Data flow

```text
USB camera node or external camera driver
  └─ /camera/image_raw (`sensor_msgs/msg/Image`)
       └─ `perception`
            ├─ ONNX detection + tracking
            ├─ /tracked_people (`robot_interfaces/msg/TrackedPersonArray`)
            └─ /person_target (`robot_interfaces/msg/PersonTarget`)
                 └─ `robot_control/follower`
```

The inference worker keeps a one-frame queue and replaces stale pending frames, avoiding unbounded latency when inference falls behind. Target selection holds the chosen track ID while it remains visible; after its loss timeout, automatic selection chooses the largest current person box.

## Model and range estimate

The default model is the `yolo11n.onnx` asset from the referenced Mini Pupper tracking project. Its verified interface is `images: [1,3,320,320]` and `output0: [1,84,2100]`, using `CPUExecutionProvider`; person class ID is 0 and NMS is performed here. The model metadata identifies the asset as AGPL-3.0; see `models/README.md`. That model license is separate from this package's MIT license.

The model outputs 2D detections, not metric depth. `geometry.py` estimates range from bounding-box height using configurable person height, camera FOV, and camera forward offset. This monocular estimate is approximate, assumes the person box represents the configured person height and the camera points forward, and must be calibrated for the actual USB camera. It is not a collision-safety measurement. The front ultrasonic and IR sensors remain a separate proximity gate in `robot_control`.

## Camera source

- External camera driver: publish `sensor_msgs/msg/Image` on `/camera/image_raw`; leave `start_camera:=false`.
- Optional OpenCV USB publisher: launch with `start_camera:=true`. Default device is `/dev/video0`; device, resolution, frame rate, MJPEG mode, topic, and frame ID are configurable in `config/perception.yaml`.

No `/dev/video*` device is available in the current WSL environment, so live camera-to-ROS capture could not be exercised here. The model itself has been tested by the user with the intended USB camera outside ROS 2; ROS image integration remains to be verified on a host with that device.

## Build and test

ONNX Runtime and motpy are Python dependencies. Use a workspace-local virtual environment with system ROS packages visible:

```bash
cd ~/ws/ros2_ws/robot_ws
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
source /opt/ros/jazzy/setup.bash
python -m pip install -r src/robot_perception/requirements.txt
rosdep install --from-paths src --ignore-src -r -y
python -m colcon build --symlink-install --packages-up-to robot_perception
source install/setup.bash
python -m colcon test --packages-select robot_perception
```

Do not install these packages globally. Building inside the activated environment ensures the generated ROS console scripts use a Python interpreter that can import ONNX Runtime.

## Run

With an external image publisher:

```bash
ros2 launch robot_perception perception.launch.py
```

With the optional USB camera publisher:

```bash
ros2 launch robot_perception perception.launch.py start_camera:=true
```

Set `yolo.model_path` to use another compatible ONNX model. The output decoder targets the bundled YOLO detection layout (four box values followed by per-class scores); a different model/export requires a matching decoder and tests.
