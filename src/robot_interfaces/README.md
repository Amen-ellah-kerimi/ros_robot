# robot_interfaces

Shared ROS 2 message definitions for perception-to-control data.

- `PersonDetection`: one detector output in image pixel coordinates.
- `TrackedPerson`: one tracked image-space person.
- `TrackedPersonArray`: tracked people in an image, with image dimensions and header.
- `PersonTarget`: one selected person with confidence, horizontal range, and bearing relative to `base_link`, for consumption by `robot_control`.

For `PersonTarget`, `header.stamp` is the measurement time and `header.frame_id` must be `base_link`. `range_m` is an estimated horizontal range from the `base_link` origin to the selected person; monocular bounding-box estimates are approximate and must be calibrated. `bearing_rad` uses REP-103: zero is forward and positive is left. The message describes a relative target estimate, not a motion command or a safety guarantee.
