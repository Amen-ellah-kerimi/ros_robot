"""Person-following decision logic (pure, no hardware, no ROS).

Strategy (documented, deliberately simple):
- Candidates: person detections at/above ``min_confidence`` whose box height
  is at least ``min_box_height_px`` (tiny/far boxes are unreliable).
- Selection: keep a lock on the previously selected person while a candidate
  centre stays within ``lock_gate_frac`` of the image width; after
  ``target_loss_timeout_s`` without the locked person, select the largest
  remaining person box (area, then confidence) — the same rule the ROS
  perception node used. Until re-selection, decisions are STOP.
- Direction: horizontal offset of the box centre from the image centre,
  with a dead zone of ``deadzone_frac`` of the width on each side.
- Distance: NOT measured by the camera. An optional visual standoff exists
  (height_frac >= ``close_box_height_frac`` -> STOP), but it DEFAULTS TO
  OFF (1.0: only a frame-filling box stops): the stopping authority is the
  Arduino ultrasonic gate (<=13 cm, calibrated/tested on the prototype),
  which blocks forward/pivot motion hardware-side regardless of what the
  follower requests. The follower therefore keeps approaching/turning at
  any detection distance until that gate stops it. Lower
  ``ROBOT_CLOSE_HEIGHT_FRAC`` only for an earlier visual stop; the proxy
  depends on camera FOV/person/occlusion and is not metres.

    person left of dead zone  -> LEFT
    person right of dead zone -> RIGHT
    centred                   -> FORWARD (until the ultrasonic gate blocks)
    box height >= close thres.-> STOP (only if a threshold < 1.0 is set)
    no/unreliable/lost person -> STOP
"""

import time
from dataclasses import dataclass
from typing import Optional, Sequence

ACTIONS = ("FORWARD", "BACKWARD", "LEFT", "RIGHT", "STOP")


@dataclass(frozen=True)
class MovementCommand:
    action: str
    speed: int
    reason: str
    target: Optional[dict] = None

    def to_dict(self):
        return {"action": self.action, "speed": int(self.speed),
                "reason": self.reason, "target": self.target}


class PersonFollower:
    def __init__(self, min_confidence=0.60, min_box_height_px=30.0,
                 deadzone_frac=0.12, close_box_height_frac=1.0,
                 lock_gate_frac=0.25, target_loss_timeout_s=1.0,
                 forward_speed=140, backward_speed=120, turn_speed=120):
        if not (0.0 <= deadzone_frac < 0.5):
            raise ValueError("deadzone_frac must be in [0, 0.5)")
        if not (0.0 < close_box_height_frac <= 1.0):
            raise ValueError("close_box_height_frac must be in (0, 1]")
        self.min_confidence = min_confidence
        self.min_box_height_px = min_box_height_px
        self.deadzone_frac = deadzone_frac
        self.close_box_height_frac = close_box_height_frac
        self.lock_gate_frac = lock_gate_frac
        self.target_loss_timeout_s = target_loss_timeout_s
        self.forward_speed = forward_speed
        self.backward_speed = backward_speed
        self.turn_speed = turn_speed
        self._locked_center = None  # (x, y) or None
        self._locked_at = 0.0

    def reset(self):
        self._locked_center = None
        self._locked_at = 0.0

    def _select(self, candidates, frame_width, now):
        """Return (selected_detection_or_None, waiting_for_locked bool)."""
        if self._locked_center is not None:
            gate = self.lock_gate_frac * frame_width
            nearest, nearest_dist = None, None
            for det in candidates:
                dist = abs(det.center_x - self._locked_center[0])
                if nearest_dist is None or dist < nearest_dist:
                    nearest, nearest_dist = det, dist
            if nearest is not None and nearest_dist <= gate:
                self._locked_center = (nearest.center_x, nearest.center_y)
                self._locked_at = now
                return nearest, False
            if now - self._locked_at < self.target_loss_timeout_s:
                return None, True  # locked person briefly lost -> STOP, keep waiting
            self.reset()  # timeout expired: fall through and re-select
        if not candidates:
            return None, False
        selected = max(candidates, key=lambda d: (d.area, d.confidence))
        self._locked_center = (selected.center_x, selected.center_y)
        self._locked_at = now
        return selected, False

    def decide(self, detections: Sequence, frame_width: int, frame_height: int,
               now: Optional[float] = None, yaw_delta_deg: Optional[float] = None,
               hfov_deg: float = 65.0) -> MovementCommand:
        if now is None:
            now = time.monotonic()
        if frame_width <= 0 or frame_height <= 0:
            return MovementCommand("STOP", 0, "invalid_frame_size")
        candidates = [d for d in detections
                      if d.confidence >= self.min_confidence
                      and d.height >= self.min_box_height_px]
        selected, waiting = self._select(candidates, frame_width, now)
        if selected is None:
            reason = "target_lost_waiting" if waiting else "no_person_detected"
            return MovementCommand("STOP", 0, reason)
        target = selected.to_dict()
        height_frac = selected.height / float(frame_height)
        target["height_frac"] = float(height_frac)
        target["offset_frac"] = float((selected.center_x - frame_width / 2.0) / frame_width)
        if height_frac >= self.close_box_height_frac:
            return MovementCommand("STOP", 0, "person_close_standoff_proxy", target)
        # Optional IMU bearing compensation: rotate the measured offset by
        # the yaw change since the frame was captured (robot may have turned
        # during inference). Capped at ±10° so it can only nudge decisions
        # near the dead-zone edge; None (no/stale IMU) leaves behaviour
        # exactly as without it. Sign: +z = yaw left (CCW), which shifts a
        # fixed person rightward in the image.
        offset_frac = target["offset_frac"]
        if yaw_delta_deg is not None and hfov_deg and hfov_deg > 0:
            clamped = max(-10.0, min(10.0, float(yaw_delta_deg)))
            offset_frac += clamped / float(hfov_deg)
            target["offset_frac_compensated"] = float(offset_frac)
        if offset_frac < -self.deadzone_frac:
            return MovementCommand("LEFT", self.turn_speed, "person_left_of_deadzone", target)
        if offset_frac > self.deadzone_frac:
            return MovementCommand("RIGHT", self.turn_speed, "person_right_of_deadzone", target)
        return MovementCommand("FORWARD", self.forward_speed, "person_centred_far_enough", target)
