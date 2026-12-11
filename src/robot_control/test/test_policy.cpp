#include <gtest/gtest.h>

#include "robot_control/policy.hpp"

namespace
{

const robot_control::PolicyConfig kConfig{
  1.5,   // standoff distance (m)
  0.15,  // distance tolerance (m)
  0.08,  // bearing deadband (rad)
  0.4,   // linear gain
  1.2,   // angular gain
  0.25,  // maximum linear speed (m/s)
  0.8    // maximum angular speed (rad/s)
};
const robot_control::FollowPolicy kPolicy{kConfig};

TEST(Policy, ApproachesOnlyWhenAlignedAndOutsideStandoffBand)
{
  const auto command = kPolicy.compute_command({3.0, 0.02});
  EXPECT_GT(command.linear_x_mps, 0.0);
  EXPECT_LE(command.linear_x_mps, kConfig.max_linear_speed_mps);
  EXPECT_DOUBLE_EQ(command.angular_z_rps, 0.0);
}

TEST(Policy, TurnsInPlaceWhenTargetIsOffAxis)
{
  const auto command = kPolicy.compute_command({3.0, 0.5});
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
  EXPECT_GT(command.angular_z_rps, 0.0);
  EXPECT_LE(command.angular_z_rps, kConfig.max_angular_speed_rps);
}

TEST(Policy, StopsInsteadOfReversingWhenTargetIsTooClose)
{
  const auto command = kPolicy.compute_command({1.0, 0.0});
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
  EXPECT_DOUBLE_EQ(command.angular_z_rps, 0.0);
}

TEST(Policy, StopsInsideStandoffTolerance)
{
  const auto command = kPolicy.compute_command({1.5, 0.0});
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
  EXPECT_DOUBLE_EQ(command.angular_z_rps, 0.0);
}

TEST(Policy, ClampsForwardSpeed)
{
  const auto command = kPolicy.compute_command({20.0, 0.0});
  EXPECT_DOUBLE_EQ(command.linear_x_mps, kConfig.max_linear_speed_mps);
  EXPECT_DOUBLE_EQ(command.angular_z_rps, 0.0);
}

TEST(Policy, ClampsTurnRate)
{
  const auto command = kPolicy.compute_command({3.0, 2.0});
  EXPECT_DOUBLE_EQ(command.linear_x_mps, 0.0);
  EXPECT_DOUBLE_EQ(command.angular_z_rps, kConfig.max_angular_speed_rps);
}

}  // namespace
