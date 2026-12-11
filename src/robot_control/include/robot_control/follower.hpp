#ifndef ROBOT_CONTROL__FOLLOWER_HPP_
#define ROBOT_CONTROL__FOLLOWER_HPP_

#include <chrono>
#include <memory>
#include <string>

#include "geometry_msgs/msg/twist.hpp"
#include "rclcpp/rclcpp.hpp"
#include "robot_control/policy.hpp"
#include "robot_control/safety.hpp"
#include "robot_interfaces/msg/person_target.hpp"
#include "sensor_msgs/msg/range.hpp"

namespace robot_control
{

class Follower final : public rclcpp::Node
{
public:
  Follower();

private:
  void validate_parameters(double control_rate_hz) const;
  void on_target(const robot_interfaces::msg::PersonTarget::ConstSharedPtr & message);
  void on_range(SensorDirection sensor, const sensor_msgs::msg::Range::ConstSharedPtr & message);
  void publish_command();

  bool safety_enabled_{true};
  std::string target_frame_;
  double target_timeout_s_{0.5};
  double minimum_confidence_{0.6};
  double maximum_target_range_m_{8.0};
  PolicyConfig policy_config_{};
  SafetyConfig safety_config_{};
  std::string front_range_topic_;
  std::string left_range_topic_;
  std::string right_range_topic_;
  std::string rear_range_topic_;

  bool have_target_{false};
  TargetEstimate target_{};
  rclcpp::Time target_stamp_{0, 0, RCL_ROS_TIME};
  std::chrono::steady_clock::time_point target_received_at_{};

  std::unique_ptr<FollowPolicy> policy_;
  std::unique_ptr<SafetyFilter> safety_filter_;

  rclcpp::Publisher<geometry_msgs::msg::Twist>::SharedPtr cmd_vel_publisher_;
  rclcpp::Subscription<robot_interfaces::msg::PersonTarget>::SharedPtr target_subscription_;
  rclcpp::Subscription<sensor_msgs::msg::Range>::SharedPtr front_range_subscription_;
  rclcpp::Subscription<sensor_msgs::msg::Range>::SharedPtr left_range_subscription_;
  rclcpp::Subscription<sensor_msgs::msg::Range>::SharedPtr right_range_subscription_;
  rclcpp::Subscription<sensor_msgs::msg::Range>::SharedPtr rear_range_subscription_;
  rclcpp::TimerBase::SharedPtr control_timer_;
};

}  // namespace robot_control

#endif  // ROBOT_CONTROL__FOLLOWER_HPP_
