#ifndef ROBOT_CONTROL__POLICY_HPP_
#define ROBOT_CONTROL__POLICY_HPP_

namespace robot_control
{

struct TargetEstimate
{
  double range_m;
  double bearing_rad;
};

struct PolicyConfig
{
  double standoff_distance_m;
  double distance_tolerance_m;
  double bearing_deadband_rad;
  double linear_gain;
  double angular_gain;
  double max_linear_speed_mps;
  double max_angular_speed_rps;
};

struct TwistCommand
{
  double linear_x_mps{0.0};
  double angular_z_rps{0.0};
};

class FollowPolicy
{
public:
  explicit FollowPolicy(PolicyConfig config);
  TwistCommand compute_command(const TargetEstimate & target) const;

private:
  PolicyConfig config_;
};

}  // namespace robot_control

#endif  // ROBOT_CONTROL__POLICY_HPP_
