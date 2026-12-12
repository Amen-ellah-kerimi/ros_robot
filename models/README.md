# Models

`yolo11n.onnx` lives here in the repo (11 MB). At startup the app looks for
it in this order (`config.default_model_candidates()`):

1. `$ROBOT_MODEL_PATH` / `--model`
2. `models/yolo11n.onnx` (this folder)
3. `./yolo11n.onnx` in the working directory

SHA-256: `de0d64204907b70476384bfa988bfa1344ba0a9fdc9946effd205c6a3f93b930`
(Ultralytics YOLO11n, 320x320 ONNX, COCO classes, person = 0; AGPL-3.0
model licence). This is the same file the Windows reference loads
(`reference_windows/yolo_usb_demo.py`).
