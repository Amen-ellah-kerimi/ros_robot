#include "robot_control/safety.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace robot_control
{

SafetyFilter::SafetyFilter(SafetyConfig config)
: config_(config)
{
  const auto finite_positive = [](const double value) {
      return std::isfinite(value) && value > 0.0;
    };
  if (!finite_positive(config_.reading_timeout_s) ||
    !finite_positive(config_.front_stop_distance_m) ||
    !finite_positive(config_.front_slow_distance_m) ||
    config_.front_slow_distance_m <= config_.front_stop_distance_m ||
    !finite_positive(config_.side_stop_distance_m) ||
    !finite_positive(config_.rear_stop_distance_m))
  {
    throw std::invalid_argument("Invalid provisional proximity safety parameters");
  }
}

void SafetyFilter::update(
  const SensorDirection sensor,
  const double range_m,
  const double minimum_range_m,
  const double maximum_range_m,
  const TimePoint received_at)
{
  auto & reading = readings_[static_cast<std::size_t>(sensor)];
  reading.received_at = received_at;
  reading.valid = std::isfinite(range_m) && std::isfinite(minimum_range_m) &&
    std::isfinite(maximum_range_m) && minimum_range_m >= 0.0 &&
    maximum_range_m > minimum_range_m && range_m >= minimum_range_m &&
    range_m <= maximum_range_m;
  reading.range_m = reading.valid ? range_m : 0.0;
}

bool SafetyFilter::is_fresh(const Reading & reading, const TimePoint now) const
{
  return reading.valid && now >= reading.received_at &&
         std::chrono::duration<double>(now - reading.received_at).count() <=
         config_.reading_timeout_s;
}

const SafetyFilter::Reading & SafetyFilter::reading_for(const SensorDirection sensor) const
{
  return readings_[static_cast<std::size_t>(sensor)];
}

TwistCommand SafetyFilter::filter(TwistCommand requested, const TimePoint now) const
{
  if (requested.linear_x_mps > 0.0) {
    const auto & front = reading_for(SensorDirection::Front);
    if (!is_fresh(front, now) || front.range_m <= config_.front_stop_distance_m) {
      requested.linear_x_mps = 0.0;
    } else if (front.range_m < config_.front_slow_distance_m) {
      const double speed_scale = (front.range_m - config_.front_stop_distance_m) /
        (config_.front_slow_distance_m - config_.front_stop_distance_m);
      requested.linear_x_mps *= std::clamp(speed_scale, 0.0, 1.0);
    }
  } else if (requested.linear_x_mps < 0.0) {
    const auto & rear = reading_for(SensorDirection::Rear);
    if (!is_fresh(rear, now) || rear.range_m <= config_.rear_stop_distance_m) {
      requested.linear_x_mps = 0.0;
    }
  }

  if (requested.angular_z_rps > 0.0) {
    const auto & left = reading_for(SensorDirection::Left);
    if (!is_fresh(left, now) || left.range_m <= config_.side_stop_distance_m) {
      requested.angular_z_rps = 0.0;
    }
  } else if (requested.angular_z_rps < 0.0) {
    const auto & right = reading_for(SensorDirection::Right);
    if (!is_fresh(right, now) || right.range_m <= config_.side_stop_distance_m) {
      requested.angular_z_rps = 0.0;
    }
  }

  return requested;
}

}  // namespace robot_control
