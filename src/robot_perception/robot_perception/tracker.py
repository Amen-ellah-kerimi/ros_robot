"""Multi-person tracking with stable ROS-friendly numeric IDs."""

from dataclasses import dataclass

from motpy import Detection as MotpyDetection
from motpy import MultiObjectTracker
import numpy as np

from robot_perception.detector import Detection


@dataclass(frozen=True)
class TrackedBox:
    track_id: int
    detection: Detection


def _iou(box_a: np.ndarray, box_b: np.ndarray) -> float:
    left = max(float(box_a[0]), float(box_b[0]))
    top = max(float(box_a[1]), float(box_b[1]))
    right = min(float(box_a[2]), float(box_b[2]))
    bottom = min(float(box_a[3]), float(box_b[3]))
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    width_a = max(0.0, float(box_a[2] - box_a[0]))
    height_a = max(0.0, float(box_a[3] - box_a[1]))
    width_b = max(0.0, float(box_b[2] - box_b[0]))
    height_b = max(0.0, float(box_b[3] - box_b[1]))
    union = width_a * height_a + width_b * height_b - intersection
    return intersection / union if union > 0.0 else 0.0


class PersonTracker:
    """Wrap motpy and match track boxes to detections from the current frame."""

    def __init__(self, frame_rate_hz: float = 20.0, minimum_match_iou: float = 0.1) -> None:
        if frame_rate_hz <= 0.0:
            raise ValueError('frame_rate_hz must be positive')
        if not (0.0 <= minimum_match_iou <= 1.0):
            raise ValueError('minimum_match_iou must be within [0, 1]')

        self._tracker = MultiObjectTracker(dt=1.0 / frame_rate_hz)
        self._minimum_match_iou = minimum_match_iou
        self._numeric_ids: dict[str, int] = {}
        self._next_id = 1

    def update(self, detections: list[Detection]) -> list[TrackedBox]:
        motpy_detections = [
            MotpyDetection(
                box=np.asarray([det.x1, det.y1, det.x2, det.y2], dtype=np.float64),
                score=det.confidence,
            )
            for det in detections
        ]
        tracks = self._tracker.step(detections=motpy_detections)
        active_keys = {str(track.id) for track in tracks}
        self._numeric_ids = {
            key: value for key, value in self._numeric_ids.items() if key in active_keys
        }

        candidates: list[tuple[float, int, int]] = []
        for track_index, track in enumerate(tracks):
            track_box = np.asarray(track.box, dtype=np.float64)
            for detection_index, detection in enumerate(detections):
                detection_box = np.asarray(
                    [detection.x1, detection.y1, detection.x2, detection.y2],
                    dtype=np.float64,
                )
                overlap = _iou(track_box, detection_box)
                if overlap >= self._minimum_match_iou:
                    candidates.append((overlap, track_index, detection_index))

        candidates.sort(reverse=True)
        matched_tracks: set[int] = set()
        matched_detections: set[int] = set()
        output: list[TrackedBox] = []
        for _, track_index, detection_index in candidates:
            if track_index in matched_tracks or detection_index in matched_detections:
                continue
            matched_tracks.add(track_index)
            matched_detections.add(detection_index)

            track_key = str(tracks[track_index].id)
            if track_key not in self._numeric_ids:
                self._numeric_ids[track_key] = self._allocate_id()
            output.append(TrackedBox(self._numeric_ids[track_key], detections[detection_index]))

        return sorted(output, key=lambda item: item.track_id)

    def _allocate_id(self) -> int:
        track_id = self._next_id
        self._next_id = 1 if self._next_id >= 0xFFFFFFFF else self._next_id + 1
        return track_id
