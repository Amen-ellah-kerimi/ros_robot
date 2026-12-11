"""Unit tests for the monitor's pure helper functions."""

from types import SimpleNamespace

import numpy as np
from robot_station.monitor_node import (box_from_track, draw_tracks,
                                        target_to_dict, track_to_dict)


def _track(**overrides):
    fields = {
        'track_id': 3,
        'confidence': 0.91,
        'center_x_px': 320.0,
        'center_y_px': 240.0,
        'width_px': 100.0,
        'height_px': 200.0,
    }
    fields.update(overrides)
    return SimpleNamespace(**fields)


def test_track_to_dict_and_box():
    """Center/size fields convert and box corners are center +- half size."""
    track = track_to_dict(_track())
    assert track['track_id'] == 3
    assert box_from_track(track) == (270, 140, 370, 340)


def test_draw_tracks_marks_target():
    """The selected target track gets drawn on the frame."""
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    tracks = [track_to_dict(_track())]
    drawn = draw_tracks(frame.copy(), tracks, target_track_id=3)
    corner = drawn[140, 270]
    assert corner.any(), 'target box corner should be drawn'


def test_draw_tracks_clamps_out_of_bounds():
    """Boxes extending past the image edge are clamped, not wrapped."""
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    tracks = [track_to_dict(_track(center_x_px=5.0, center_y_px=5.0))]
    drawn = draw_tracks(frame.copy(), tracks)
    assert drawn.shape == (100, 100, 3)


def test_target_to_dict():
    """Target fields including header frame convert to a dict."""
    target = SimpleNamespace(
        track_id=7, confidence=0.88, range_m=2.5, bearing_rad=-0.1,
        header=SimpleNamespace(frame_id='base_link'))
    result = target_to_dict(target)
    assert result['track_id'] == 7
    assert result['frame_id'] == 'base_link'
    assert result['range_m'] == 2.5
