import numpy as np
import pytest

from robot_perception.detector import decode_yolo_output, letterbox


def test_letterbox_preserves_aspect_ratio_and_reports_padding():
    image = np.zeros((480, 640, 3), dtype=np.uint8)
    padded, scale, pad_left, pad_top = letterbox(image, 320)

    assert padded.shape == (320, 320, 3)
    assert scale == pytest.approx(0.5)
    assert pad_left == 0
    assert pad_top == 40
    assert np.all(padded[0, :, :] == 114)


def test_decode_maps_person_box_back_to_source_pixels():
    output = np.zeros((1, 84, 2100), dtype=np.float32)
    output[0, 0:4, 0] = [160.0, 160.0, 80.0, 120.0]
    output[0, 4, 0] = 0.95

    detections = decode_yolo_output(
        output,
        source_width=640,
        source_height=480,
        scale=0.5,
        pad_left=0,
        pad_top=40,
        confidence_threshold=0.5,
        iou_threshold=0.35,
    )

    assert len(detections) == 1
    assert detections[0].x1 == pytest.approx(240.0)
    assert detections[0].y1 == pytest.approx(120.0)
    assert detections[0].x2 == pytest.approx(400.0)
    assert detections[0].y2 == pytest.approx(360.0)
    assert detections[0].confidence == pytest.approx(0.95)


def test_decode_applies_confidence_filter_and_nms():
    output = np.zeros((1, 84, 2100), dtype=np.float32)
    output[0, 0:4, 0] = [160.0, 160.0, 100.0, 160.0]
    output[0, 4, 0] = 0.95
    output[0, 0:4, 1] = [162.0, 162.0, 100.0, 160.0]
    output[0, 4, 1] = 0.80
    output[0, 0:4, 2] = [20.0, 20.0, 10.0, 10.0]
    output[0, 4, 2] = 0.20

    detections = decode_yolo_output(
        output, 320, 320, 1.0, 0, 0, confidence_threshold=0.5, iou_threshold=0.35)

    assert len(detections) == 1
    assert detections[0].confidence == pytest.approx(0.95)
