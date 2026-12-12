"""
PC-side combined station test launch (roadmap Phases 3-4 together).

Starts the station monitor (live annotated camera stream + state)
and optionally Foxglove Bridge. The matching Pi file is
`launch/robot_all.launch.py`: run both, one per machine, each after
sourcing its own DDS helper (`env_station.sh` / `env_robot.sh`).

Keyboard teleop is intentionally NOT started here: it needs a real
TTY and must run via `ros2 run teleop_twist_keyboard ...` in its own
terminal. Never enable the follower while teleoperating, and no
motor output is produced by this launch.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.actions import LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Start the full station display stack for Pi-fed live data."""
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
        DeclareLaunchArgument(
            'foxglove', default_value='false',
            description='Also start foxglove_bridge if installed.'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(station_launch),
            launch_arguments={
                'monitor': 'true',
                'perception': 'false',
                'teleop': 'false',
                'foxglove': LaunchConfiguration('foxglove'),
                'host': LaunchConfiguration('host'),
                'port': LaunchConfiguration('port'),
            }.items()),
        LogInfo(
            msg='Station combined test: http://localhost:8080/ shows '
                'the annotated Pi feed. Teleop, if needed, runs '
                'separately with: ros2 run teleop_twist_keyboard '
                'teleop_twist_keyboard --ros-args -r cmd_vel:=/cmd_vel'),
    ])
