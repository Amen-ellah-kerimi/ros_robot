# Selected person estimate in header.frame_id; robot_control expects base_link.
# range_m is an estimated horizontal range from base_link to the selected person.
# Monocular box-height estimates are approximate and must be calibrated; this is
# not a collision-safety measurement. bearing_rad follows REP-103: zero is
# forward (+X) and positive angles point left (+Y).
std_msgs/Header header
uint32 track_id
float32 confidence
float32 range_m
float32 bearing_rad
