#include <exception>
#include <memory>

#include "rclcpp/rclcpp.hpp"
#include "robot_control/follower.hpp"

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  try {
    rclcpp::spin(std::make_shared<robot_control::Follower>());
  } catch (const std::exception & exception) {
    RCLCPP_FATAL(rclcpp::get_logger("follower"), "%s", exception.what());
    rclcpp::shutdown();
    return 1;
  }
  rclcpp::shutdown();
  return 0;
}
