"""
Pi-side connectivity test launch (roadmap Phase 3, Pi half).

Starts `robot_state_publisher` (publishes `/joint_states` and TF) so
the PC can prove DDS discovery of this Pi without a camera or any
motor output. Optionally also starts the camera publisher
(`camera:=true`) to prove image-topic discovery in the same test.

Both machines must source their CycloneDDS helpers first
(`env_robot.sh` here, domain 42) and be on the same LAN.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Publish discoverable Pi state for a PC-side connectivity check."""
    description_launch = PathJoinSubstitution([
        FindPackageShare('robot_bringup'),
        'launch', 'description.launch.py'])
    camera_launch = PathJoinSubstitution([
        FindPackageShare('robot_bringup'),
        'launch', 'robot_camera.launch.py'])
    include_camera = LaunchConfiguration('camera')

    return LaunchDescription([
        DeclareLaunchArgument(
            'camera', default_value='false',
            description='Also start the USB camera publisher.'),
        LogInfo(
            msg='Connectivity test: on the PC run "ros2 topic list" and '
                'look for /joint_states and /tf from this Pi.'),
        _include(description_launch, None, None),
        _include(camera_launch, 'camera', include_camera),
    ])


def _include(launch_path, argument_name, argument_value):
    """Include a launch file, optionally conditioned on a flag."""
    from launch.actions import IncludeLaunchDescription

    kwargs = {}
    if argument_name is not None:
        kwargs['launch_arguments'] = {argument_name: argument_value}.items()
        kwargs['condition'] = IfCondition(argument_value)
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(launch_path), **kwargs)
