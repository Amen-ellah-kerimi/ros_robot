"""
PC-side YOLO display test launch (roadmap Phase 4, station half).

Starts the station monitor, which draws `/tracked_people` boxes on
the camera stream (selected `/person_target` in green). Inference
runs on the Pi (`robot_yolo.launch.py` or `robot_all.launch.py`);
this PC only subscribes and displays. Optionally also starts
Foxglove Bridge if installed (`foxglove:=true`).

Verify: http://localhost:8080/state.json shows live `tracks` and
`target` entries while a person is in view, and boxes appear on
http://localhost:8080/stream.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.actions import LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Start the station monitor to display Pi YOLO detections."""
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
                'foxglove': LaunchConfiguration('foxglove'),
                'host': LaunchConfiguration('host'),
                'port': LaunchConfiguration('port'),
            }.items()),
        LogInfo(
            msg='YOLO display test: watch boxes on '
                'http://localhost:8080/stream and tracks/target in '
                'http://localhost:8080/state.json'),
    ])
