cmake_minimum_required(VERSION 3.8)
project(robot_control)

find_package(ament_cmake REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(rclcpp REQUIRED)
find_package(robot_interfaces REQUIRED)
find_package(sensor_msgs REQUIRED)

add_library(robot_control_core STATIC
  src/policy.cpp
  src/safety.cpp
)
target_compile_features(robot_control_core PUBLIC cxx_std_17)
target_include_directories(robot_control_core PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>
)

add_executable(follower
  src/main.cpp
  src/follower.cpp
)
target_compile_features(follower PRIVATE cxx_std_17)
target_include_directories(follower PRIVATE include)
target_link_libraries(follower robot_control_core)
ament_target_dependencies(follower
  geometry_msgs
  rclcpp
  robot_interfaces
  sensor_msgs
)

install(TARGETS robot_control_core
  EXPORT export_robot_control_core
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin
  INCLUDES DESTINATION include
)
install(TARGETS follower
  DESTINATION lib/${PROJECT_NAME}
)
install(DIRECTORY include/
  DESTINATION include
)
install(DIRECTORY config/
  DESTINATION share/${PROJECT_NAME}/config
)

ament_export_targets(export_robot_control_core HAS_LIBRARY_TARGET)
ament_export_include_directories(include)

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)

  ament_add_gtest(test_policy test/test_policy.cpp)
  target_link_libraries(test_policy robot_control_core)

  ament_add_gtest(test_safety test/test_safety.cpp)
  target_link_libraries(test_safety robot_control_core)
endif()

ament_package()
