import pytest

from robot_perception.detector import Detection
from robot_perception.geometry import GeometryConfig, TargetGeometry


def test_centered_person_has_zero_bearing():
    geometry = TargetGeometry(GeometryConfig(camera_forward_offset_m=0.0))
    detection = Detection(270.0, 100.0, 370.0, 300.0, 0.9)

    estimate = geometry.estimate(detection, image_width=640, image_height=480)

    assert estimate is not None
    assert estimate.bearing_rad == pytest.approx(0.0)
    assert estimate.range_m > 0.0


def test_person_left_of_image_center_has_positive_rep103_bearing():
    geometry = TargetGeometry(GeometryConfig(camera_forward_offset_m=0.0))
    detection = Detection(100.0, 100.0, 200.0, 300.0, 0.9)

    estimate = geometry.estimate(detection, image_width=640, image_height=480)

    assert estimate is not None
    assert estimate.bearing_rad > 0.0


def test_taller_box_produces_shorter_approximate_range():
    geometry = TargetGeometry(
        GeometryConfig(camera_forward_offset_m=0.0, maximum_range_m=20.0))
    farther = Detection(270.0, 100.0, 370.0, 200.0, 0.9)
    closer = Detection(270.0, 100.0, 370.0, 300.0, 0.9)

    far_estimate = geometry.estimate(farther, image_width=640, image_height=480)
    close_estimate = geometry.estimate(closer, image_width=640, image_height=480)

    assert far_estimate is not None
    assert close_estimate is not None
    assert close_estimate.range_m < far_estimate.range_m
