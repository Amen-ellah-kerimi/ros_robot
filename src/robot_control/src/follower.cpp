#include "robot_control/follower.hpp"

#include <cmath>
#include <stdexcept>

namespace
{
constexpr double kPi = 3.14159265358979323846;
}

namespace robot_control
{

Follower::Follower()
: Node("follower")
{
  const bool enabled = declare_parameter<bool>("enabled", false);
  const auto target_topic = declare_parameter<std::string>("target_topic", "/person_target");
  const auto cmd_vel_topic = declare_parameter<std::string>("cmd_vel_topic", "/cmd_vel");
  target_frame_ = declare_parameter<std::string>("target_frame", "base_link");
  const double control_rate_hz = declare_parameter<double>("control_rate_hz", 20.0);
  target_timeout_s_ = declare_parameter<double>("target_timeout_s", 0.5);
  minimum_confidence_ = declare_parameter<double>("minimum_confidence", 0.6);
  maximum_target_range_m_ = declare_parameter<double>("maximum_target_range_m", 8.0);

  policy_config_.standoff_distance_m = declare_parameter<double>("standoff_distance_m", 1.5);
  policy_config_.distance_tolerance_m = declare_parameter<double>("distance_tolerance_m", 0.15);
  policy_config_.bearing_deadband_rad = declare_parameter<double>("bearing_deadband_rad", 0.08);
  policy_config_.linear_gain = declare_parameter<double>("linear_gain", 0.4);
  policy_config_.angular_gain = declare_parameter<double>("angular_gain", 1.2);
  policy_config_.max_linear_speed_mps = declare_parameter<double>("maximum_linear_speed_mps", 0.25);
  policy_config_.max_angular_speed_rps = declare_parameter<double>("maximum_angular_speed_rps", 0.8);

  safety_enabled_ = declare_parameter<bool>("range_safety.enabled", true);
  safety_config_.reading_timeout_s = declare_parameter<double>("range_safety.timeout_s", 0.5);
  front_range_topic_ = declare_parameter<std::string>(
    "range_safety.front_topic", "/sensors/ultrasonic_front/range");
  left_range_topic_ = declare_parameter<std::string>(
    "range_safety.left_topic", "/sensors/ir_left/range");
  right_range_topic_ = declare_parameter<std::string>(
    "range_safety.right_topic", "/sensors/ir_right/range");
  rear_range_topic_ = declare_parameter<std::string>(
    "range_safety.rear_topic", "/sensors/ir_rear/range");
  safety_config_.front_stop_distance_m = declare_parameter<double>(
    "range_safety.front_stop_distance_m", 0.30);
  safety_config_.front_slow_distance_m = declare_parameter<double>(
    "range_safety.front_slow_distance_m", 0.60);
  safety_config_.side_stop_distance_m = declare_parameter<double>(
    "range_safety.side_stop_distance_m", 0.25);
  safety_config_.rear_stop_distance_m = declare_parameter<double>(
    "range_safety.rear_stop_distance_m", 0.25);

  validate_parameters(control_rate_hz);
  policy_ = std::make_unique<FollowPolicy>(policy_config_);
  safety_filter_ = std::make_unique<SafetyFilter>(safety_config_);

  cmd_vel_publisher_ = create_publisher<geometry_msgs::msg::Twist>(cmd_vel_topic, 10);
  target_subscription_ = create_subscription<robot_interfaces::msg::PersonTarget>(
    target_topic, rclcpp::QoS(10),
    [this](robot_interfaces::msg::PersonTarget::ConstSharedPtr message) {
      on_target(message);
    });

  if (safety_enabled_) {
    front_range_subscription_ = create_subscription<sensor_msgs::msg::Range>(
      front_range_topic_, rclcpp::SensorDataQoS(),
      [this](sensor_msgs::msg::Range::ConstSharedPtr message) {
        on_range(SensorDirection::Front, message);
      });
    left_range_subscription_ = create_subscription<sensor_msgs::msg::Range>(
      left_range_topic_, rclcpp::SensorDataQoS(),
      [this](sensor_msgs::msg::Range::ConstSharedPtr message) {
        on_range(SensorDirection::Left, message);
      });
    right_range_subscription_ = create_subscription<sensor_msgs::msg::Range>(
      right_range_topic_, rclcpp::SensorDataQoS(),
      [this](sensor_msgs::msg::Range::ConstSharedPtr message) {
        on_range(SensorDirection::Right, message);
      });
    rear_range_subscription_ = create_subscription<sensor_msgs::msg::Range>(
      rear_range_topic_, rclcpp::SensorDataQoS(),
      [this](sensor_msgs::msg::Range::ConstSharedPtr message) {
        on_range(SensorDirection::Rear, message);
      });
  }

  const auto control_period = std::chrono::duration_cast<std::chrono::nanoseconds>(
    std::chrono::duration<double>(1.0 / control_rate_hz));
  control_timer_ = create_wall_timer(control_period, [this]() {publish_command();});

  RCLCPP_INFO(
    get_logger(), "Follower ready (disabled=%s); target=%s, cmd_vel=%s",
    enabled ? "false" : "true", target_topic.c_str(), cmd_vel_topic.c_str());
  if (safety_enabled_) {
    RCLCPP_INFO(
      get_logger(), "Provisional range inputs: front=%s left=%s right=%s rear=%s",
      front_range_topic_.c_str(), left_range_topic_.c_str(),
      right_range_topic_.c_str(), rear_range_topic_.c_str());
  } else {
    RCLCPP_WARN(get_logger(), "Range safety disabled; not for physical operation");
  }
}

void Follower::validate_parameters(const double control_rate_hz) const
{
  const auto finite_positive = [](const double value) {
      return std::isfinite(value) && value > 0.0;
    };
  if (!finite_positive(control_rate_hz) || !finite_positive(target_timeout_s_) ||
    !finite_positive(policy_config_.standoff_distance_m) ||
    !finite_positive(maximum_target_range_m_) ||
    maximum_target_range_m_ <= policy_config_.standoff_distance_m ||
    !finite_positive(policy_config_.max_linear_speed_mps) ||
    !finite_positive(policy_config_.max_angular_speed_rps) ||
    !finite_positive(policy_config_.linear_gain) || !finite_positive(policy_config_.angular_gain) ||
    !std::isfinite(policy_config_.distance_tolerance_m) ||
    policy_config_.distance_tolerance_m < 0.0 ||
    policy_config_.distance_tolerance_m >= policy_config_.standoff_distance_m ||
    !std::isfinite(policy_config_.bearing_deadband_rad) ||
    policy_config_.bearing_deadband_rad < 0.0 || policy_config_.bearing_deadband_rad >= kPi ||
    !std::isfinite(minimum_confidence_) || minimum_confidence_ < 0.0 ||
    minimum_confidence_ > 1.0 || target_frame_.empty())
  {
    throw std::invalid_argument("Invalid follower parameter value");
  }

  if (safety_enabled_ &&
    (front_range_topic_.empty() || left_range_topic_.empty() ||
    right_range_topic_.empty() || rear_range_topic_.empty()))
  {
    throw std::invalid_argument("Range sensor topic parameters must not be empty");
  }
}

void Follower::on_target(const robot_interfaces::msg::PersonTarget::ConstSharedPtr & message)
{
  const bool valid = message->header.frame_id == target_frame_ &&
    std::isfinite(message->confidence) && message->confidence >= minimum_confidence_ &&
    message->confidence <= 1.0F && std::isfinite(message->range_m) &&
    message->range_m > 0.0F && message->range_m <= maximum_target_range_m_ &&
    std::isfinite(message->bearing_rad) && std::abs(message->bearing_rad) <= kPi;

  if (!valid) {
    have_target_ = false;
    RCLCPP_WARN_THROTTLE(
      get_logger(), *get_clock(), 5000,
      "Rejecting person target: check frame, confidence, range, and bearing");
    return;
  }

  target_ = {message->range_m, message->bearing_rad};
  target_stamp_ = rclcpp::Time(message->header.stamp, get_clock()->get_clock_type());
  target_received_at_ = std::chrono::steady_clock::now();
  have_target_ = true;
}

void Follower::on_range(
  const SensorDirection sensor, const sensor_msgs::msg::Range::ConstSharedPtr & message)
{
  safety_filter_->update(sensor, message->range, message->min_range, message->max_range);
}

void Follower::publish_command()
{
  geometry_msgs::msg::Twist twist;
  const auto ros_now = get_clock()->now();

  if (!get_parameter("enabled").as_bool() || !have_target_) {
    cmd_vel_publisher_->publish(twist);
    return;
  }

  const auto source_age = ros_now - target_stamp_;
  const double receive_age_s = std::chrono::duration<double>(
    std::chrono::steady_clock::now() - target_received_at_).count();
  if (source_age.nanoseconds() < 0 || source_age.seconds() > target_timeout_s_ ||
    receive_age_s > target_timeout_s_)
  {
    have_target_ = false;
    cmd_vel_publisher_->publish(twist);
    return;
  }

  TwistCommand command = policy_->compute_command(target_);
  if (safety_enabled_) {
    command = safety_filter_->filter(command);
  }

  twist.linear.x = command.linear_x_mps;
  twist.angular.z = command.angular_z_rps;
  cmd_vel_publisher_->publish(twist);
}

}  // namespace robot_control
