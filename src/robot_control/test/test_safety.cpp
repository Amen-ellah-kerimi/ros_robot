#include <chrono>
#include <limits>

#include <gtest/gtest.h>

#include "robot_control/safety.hpp"

namespace
{

using robot_control::SensorDirection;
using robot_control::SafetyFilter;

const robot_control::SafetyConfig kConfig{0.5, 0.30, 0.60, 0.25, 0.25};

void add_clear_readings(SafetyFilter & filter, const SafetyFilter::TimePoint time)
{
  for (const auto sensor : {SensorDirection::Front, SensorDirection::Left,
    SensorDirection::Right, SensorDirection::Rear})
  {
    filter.update(sensor, 1.0, 0.05, 4.0, time);
  }
}

TEST(SafetyFilter, MissingFrontReadingBlocksForwardMotion)
{
  SafetyFilter filter(kConfig);
  const auto command = filter.filter({0.2, 0.0});
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
}

TEST(SafetyFilter, CloseFrontReturnStopsForwardMotion)
{
  SafetyFilter filter(kConfig);
  const auto now = SafetyFilter::Clock::now();
  add_clear_readings(filter, now);
  filter.update(SensorDirection::Front, 0.20, 0.05, 4.0, now);

  const auto command = filter.filter({0.2, 0.0}, now);
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
}

TEST(SafetyFilter, FrontWarningZoneScalesForwardSpeed)
{
  SafetyFilter filter(kConfig);
  const auto now = SafetyFilter::Clock::now();
  add_clear_readings(filter, now);
  filter.update(SensorDirection::Front, 0.45, 0.05, 4.0, now);

  const auto command = filter.filter({0.2, 0.0}, now);
  EXPECT_NEAR(command.linear_x_mps, 0.1, 1e-12);
}

TEST(SafetyFilter, StaleFrontReturnBlocksForwardMotion)
{
  SafetyFilter filter(kConfig);
  const auto now = SafetyFilter::Clock::now();
  const auto stale_time = now - std::chrono::seconds(1);
  add_clear_readings(filter, now);
  filter.update(SensorDirection::Front, 1.0, 0.05, 4.0, stale_time);

  const auto command = filter.filter({0.2, 0.0}, now);
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
}

TEST(SafetyFilter, InvalidRangeBlocksMotionTowardSensor)
{
  SafetyFilter filter(kConfig);
  const auto now = SafetyFilter::Clock::now();
  add_clear_readings(filter, now);
  filter.update(
    SensorDirection::Front, std::numeric_limits<double>::quiet_NaN(), 0.05, 4.0, now);

  const auto command = filter.filter({0.2, 0.0}, now);
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
}

TEST(SafetyFilter, LeftObstacleBlocksTurnTowardLeft)
{
  SafetyFilter filter(kConfig);
  const auto now = SafetyFilter::Clock::now();
  add_clear_readings(filter, now);
  filter.update(SensorDirection::Left, 0.20, 0.05, 4.0, now);

  const auto command = filter.filter({0.0, 0.5}, now);
  EXPECT_DOUBLE_EQ(command.angular_z_rps, 0.0);
}

TEST(SafetyFilter, RightObstacleBlocksTurnTowardRight)
{
  SafetyFilter filter(kConfig);
  const auto now = SafetyFilter::Clock::now();
  add_clear_readings(filter, now);
  filter.update(SensorDirection::Right, 0.20, 0.05, 4.0, now);

  const auto command = filter.filter({0.0, -0.5}, now);
  EXPECT_DOUBLE_EQ(command.angular_z_rps, 0.0);
}

TEST(SafetyFilter, RearObstacleBlocksReverseMotion)
{
  SafetyFilter filter(kConfig);
  const auto now = SafetyFilter::Clock::now();
  add_clear_readings(filter, now);
  filter.update(SensorDirection::Rear, 0.20, 0.05, 4.0, now);

  const auto command = filter.filter({-0.2, 0.0}, now);
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
}

}  // namespace
