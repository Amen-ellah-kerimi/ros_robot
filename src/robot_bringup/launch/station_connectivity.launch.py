"""
PC-side connectivity test launch (roadmap Phase 3, station half).

Starts only the station monitor. The monitor publishes no ROS
topics, so availability is checked over HTTP: `curl
http://localhost:8080/healthz` must answer `ok`. Cross-machine DDS
discovery is checked with `ros2 topic list` (look for Pi publishers
such as `/joint_states` from the Pi connectivity launch, or
`/camera/image_raw` when the Pi camera runs).

Source `env_station.sh` first so this PC uses domain 42/CycloneDDS,
matching the Pi.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.actions import LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Start the station monitor for a Pi<->PC connectivity check."""
    station_launch = PathJoinSubstitution([
        FindPackageShare('robot_station'),
        'launch', 'station.launch.py'])

    return LaunchDescription([
        DeclareLaunchArgument(
            'host', default_value='0.0.0.0',
            description='Monitor HTTP bind address.'),
        DeclareLaunchArgument(
            'port', default_value='8080',
            description='Monitor HTTP port.'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(station_launch),
            launch_arguments={
                'monitor': 'true',
                'perception': 'false',
                'foxglove': 'false',
                'host': LaunchConfiguration('host'),
                'port': LaunchConfiguration('port'),
            }.items()),
        LogInfo(
            msg='Connectivity test: curl http://localhost:8080/healthz '
                'expecting "ok", then "ros2 topic list" and look for '
                'Pi-origin topics.'),
    ])
