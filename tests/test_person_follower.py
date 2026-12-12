from navigation.person_follower import PersonFollower
from perception.detector import Detection


def det(cx, cy=240.0, w=100.0, h=200.0, conf=0.9):
    return Detection(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, conf)


def follower():
    return PersonFollower(min_confidence=0.6, min_box_height_px=30.0,
                          deadzone_frac=0.12, close_box_height_frac=0.55)


W, H = 640, 480


def test_no_person_stops():
    cmd = follower().decide([], W, H, now=0.0)
    assert cmd.action == "STOP" and cmd.reason == "no_person_detected"


def test_low_confidence_stops():
    cmd = follower().decide([det(320, conf=0.5)], W, H, now=0.0)
    assert cmd.action == "STOP"


def test_person_left_turns_left():
    # centre x=160 -> offset -0.25 (outside 0.12 dead zone), height 200/480=0.42 < close
    cmd = follower().decide([det(160)], W, H, now=0.0)
    assert cmd.action == "LEFT" and cmd.speed == 120


def test_person_right_turns_right():
    cmd = follower().decide([det(480)], W, H, now=0.0)
    assert cmd.action == "RIGHT"


def test_person_centred_moves_forward():
    cmd = follower().decide([det(320)], W, H, now=0.0)
    assert cmd.action == "FORWARD" and cmd.speed == 140


def test_person_in_dead_zone_moves_forward():
    cmd = follower().decide([det(320 + 40)], W, H, now=0.0)  # offset 0.0625 < 0.12
    assert cmd.action == "FORWARD"


def test_close_person_stops_even_off_centre():
    # height 300/480 = 0.625 >= 0.55 close threshold
    cmd = follower().decide([det(100, h=300)], W, H, now=0.0)
    assert cmd.action == "STOP" and cmd.reason == "person_close_standoff_proxy"


def test_default_follower_has_no_visual_standoff():
    # Default close threshold is 1.0 (off): a large box (80% of frame
    # height) still drives FORWARD/turns — the Arduino ultrasonic gate
    # (<=13 cm) is the stopping authority, not the camera proxy.
    f = PersonFollower()
    cmd = f.decide([det(320, h=384)], W, H, now=0.0)  # height_frac = 0.8, centred
    assert cmd.action == "FORWARD"
    cmd = f.decide([det(480, h=384)], W, H, now=0.1)  # same size, off-centre: still turns
    assert cmd.action == "RIGHT"


def test_imu_yaw_compensation_is_optional_and_capped():
    f = PersonFollower()
    # centre x=384 -> raw offset +0.10 (inside the 0.12 dead zone): FORWARD
    near_right = det(384)
    assert f.decide([near_right], W, H, now=0.0).action == "FORWARD"
    assert f.decide([near_right], W, H, now=0.0, yaw_delta_deg=None).action == "FORWARD"
    # Robot yawed left (+z) during inference: person is now further right.
    # +13° is capped to +10° -> +10/65 = +0.154 -> offset 0.254 -> RIGHT.
    cmd = f.decide([det(384)], W, H, now=0.1, yaw_delta_deg=13.0, hfov_deg=65.0)
    assert cmd.action == "RIGHT"
    assert abs(cmd.target["offset_frac_compensated"] - 0.254) < 0.01
    # Mirror image on the left.
    cmd = f.decide([det(256)], W, H, now=0.2, yaw_delta_deg=-13.0, hfov_deg=65.0)
    assert cmd.action == "LEFT"


def test_largest_person_selected():
    f = follower()
    small_right = det(500, w=60, h=120)
    big_left = det(150, w=140, h=220)
    cmd = f.decide([small_right, big_left], W, H, now=0.0)
    assert cmd.target["center_x"] == 150.0


def test_lock_waits_then_reselects_after_timeout():
    f = follower()  # target_loss_timeout_s=1.0
    assert f.decide([det(320)], W, H, now=0.0).action == "FORWARD"
    # locked person vanishes at t=0.2: STOP while waiting, no jump to other person
    cmd = f.decide([det(520)], W, H, now=0.2)
    assert cmd.action == "STOP" and cmd.reason == "target_lost_waiting"
    # after timeout the remaining person can be selected
    cmd = f.decide([det(520)], W, H, now=1.2)
    assert cmd.action == "RIGHT"


def test_tiny_box_ignored():
    cmd = follower().decide([det(320, h=20)], W, H, now=0.0)
    assert cmd.action == "STOP"
