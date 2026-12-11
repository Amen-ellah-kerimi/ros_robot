#include "robot_control/policy.hpp"

#include <algorithm>
#include <cmath>

namespace robot_control
{

FollowPolicy::FollowPolicy(PolicyConfig config)
: config_(config)
{
}

TwistCommand FollowPolicy::compute_command(const TargetEstimate & target) const
{
  // Stop instead of reversing toward an uncertain person estimate.
  if (target.range_m < config_.standoff_distance_m - config_.distance_tolerance_m) {
    return {};
  }

  if (std::abs(target.bearing_rad) > config_.bearing_deadband_rad) {
    const double angular = std::clamp(
      config_.angular_gain * target.bearing_rad,
      -config_.max_angular_speed_rps,
      config_.max_angular_speed_rps);
    return {0.0, angular};
  }

  if (target.range_m > config_.standoff_distance_m + config_.distance_tolerance_m) {
    const double linear = std::clamp(
      config_.linear_gain * (target.range_m - config_.standoff_distance_m),
      0.0,
      config_.max_linear_speed_mps);
    return {linear, 0.0};
  }

  return {};
}

}  // namespace robot_control
