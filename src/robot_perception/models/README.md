# Model asset

`yolo11n.onnx` was copied from the referenced local Mini Pupper ROS 2 project:

`/home/amen/projects/person-following-candidates/mini-pupper-tracking/mini_pupper_tracking/models/yolo11n.onnx`

The ONNX metadata reports Ultralytics YOLO11n, 320×320 input, COCO classes, and an AGPL-3.0 license. SHA-256: `de0d64204907b70476384bfa988bfa1344ba0a9fdc9946effd205c6a3f93b930`. The robot package code remains MIT; the model has its own license and provenance. Review the model license before redistributing this package.

The model performs object detection only. The perception node estimates range from person bounding-box height using configurable camera FOV and reference person height; that monocular estimate is approximate and must be calibrated for the USB camera.
