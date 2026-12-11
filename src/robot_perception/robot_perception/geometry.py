"""Approximate camera-to-base target geometry from monocular person boxes."""

from dataclasses import dataclass
import math

from robot_perception.detector import Detection


@dataclass(frozen=True)
class GeometryConfig:
    horizontal_fov_deg: float = 60.0
    vertical_fov_deg: float = 45.0
    person_height_m: float = 1.70
    camera_forward_offset_m: float = 0.185
    minimum_box_height_px: float = 20.0
    maximum_range_m: float = 8.0


@dataclass(frozen=True)
class TargetEstimate:
    range_m: float
    bearing_rad: float


class TargetGeometry:
    """
    Estimate planar range and REP-103 bearing using assumed person height/FOV.

    This is a monocular apparent-height estimate, not sensor-measured depth. It
    is suitable only as a configurable prototype estimate and must be calibrated
    for the actual camera, mounting, and target population.
    """

    def __init__(self, config: GeometryConfig) -> None:
        if not (0.0 < config.horizontal_fov_deg < 180.0):
            raise ValueError('horizontal_fov_deg must be between 0 and 180')
        if not (0.0 < config.vertical_fov_deg < 180.0):
            raise ValueError('vertical_fov_deg must be between 0 and 180')
        if config.person_height_m <= 0.0 or config.minimum_box_height_px <= 0.0:
            raise ValueError('person height and minimum box height must be positive')
        if config.camera_forward_offset_m < 0.0 or config.maximum_range_m <= 0.0:
            raise ValueError('camera offset must be non-negative and max range positive')
        self._config = config

    def estimate(
        self, detection: Detection, image_width: int, image_height: int
    ) -> TargetEstimate | None:
        if image_width <= 0 or image_height <= 0:
            return None
        if detection.height < self._config.minimum_box_height_px:
            return None

        horizontal_half_fov = math.radians(self._config.horizontal_fov_deg) / 2.0
        vertical_half_fov = math.radians(self._config.vertical_fov_deg) / 2.0
        focal_x = image_width / (2.0 * math.tan(horizontal_half_fov))
        focal_y = image_height / (2.0 * math.tan(vertical_half_fov))
        optical_depth = self._config.person_height_m * focal_y / detection.height

        # Image x grows right; REP-103 positive bearing points left.
        lateral_left = -(
            (detection.center_x - image_width / 2.0) / focal_x) * optical_depth
        forward = optical_depth + self._config.camera_forward_offset_m
        range_m = math.hypot(forward, lateral_left)
        bearing_rad = math.atan2(lateral_left, forward)

        if not math.isfinite(range_m) or range_m <= 0.0 or range_m > self._config.maximum_range_m:
            return None
        return TargetEstimate(range_m=range_m, bearing_rad=bearing_rad)
