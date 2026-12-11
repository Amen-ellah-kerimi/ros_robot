from pathlib import Path

from ament_index_python.packages import get_package_share_directory
import numpy as np
from robot_perception.detector import OnnxPersonDetector


def test_bundled_onnx_model_loads_and_runs_on_cpu():
    model_path = (
        Path(get_package_share_directory('robot_perception'))
        / 'models'
        / 'yolo11n.onnx'
    )
    detector = OnnxPersonDetector(str(model_path))
    detections = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))

    assert isinstance(detections, list)
    assert all(0.0 <= detection.confidence <= 1.0 for detection in detections)
