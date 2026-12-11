from robot_perception.detector import Detection
from robot_perception.tracker import PersonTracker


def test_tracker_keeps_ids_for_overlapping_boxes():
    tracker = PersonTracker(frame_rate_hz=20.0, minimum_match_iou=0.1)
    first_frame = [
        Detection(20.0, 20.0, 120.0, 220.0, 0.9),
        Detection(300.0, 30.0, 400.0, 230.0, 0.85),
    ]
    second_frame = [
        Detection(24.0, 22.0, 124.0, 222.0, 0.92),
        Detection(296.0, 32.0, 396.0, 232.0, 0.88),
    ]

    first_tracks = tracker.update(first_frame)
    second_tracks = tracker.update(second_frame)

    assert len(first_tracks) == 2
    assert len(second_tracks) == 2
    assert {track.track_id for track in first_tracks} == {
        track.track_id for track in second_tracks
    }


def test_tracker_returns_no_observed_tracks_for_empty_frame():
    tracker = PersonTracker(frame_rate_hz=20.0)
    assert tracker.update([]) == []
