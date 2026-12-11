#ifndef ROBOT_CONTROL__SAFETY_HPP_
#define ROBOT_CONTROL__SAFETY_HPP_

#include <array>
#include <chrono>
#include <cstddef>

#include "robot_control/policy.hpp"

namespace robot_control
{

enum class SensorDirection : std::size_t
{
  Front = 0,
  Left = 1,
  Right = 2,
  Rear = 3
};

struct SafetyConfig
{
  double reading_timeout_s;
  double front_stop_distance_m;
  double front_slow_distance_m;
  double side_stop_distance_m;
  double rear_stop_distance_m;
};

class SafetyFilter
{
public:
  using Clock = std::chrono::steady_clock;
  using TimePoint = Clock::time_point;

  explicit SafetyFilter(SafetyConfig config);

  void update(
    SensorDirection sensor, double range_m, double minimum_range_m, double maximum_range_m,
    TimePoint received_at = Clock::now());

  TwistCommand filter(TwistCommand requested, TimePoint now = Clock::now()) const;

private:
  struct Reading
  {
    double range_m{0.0};
    TimePoint received_at{};
    bool valid{false};
  };

  bool is_fresh(const Reading & reading, TimePoint now) const;
  const Reading & reading_for(SensorDirection sensor) const;

  SafetyConfig config_;
  std::array<Reading, 4> readings_{};
};

}  // namespace robot_control

#endif  // ROBOT_CONTROL__SAFETY_HPP_
