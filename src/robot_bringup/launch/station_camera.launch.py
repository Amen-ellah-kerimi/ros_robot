"""
PC-side camera feed test launch (roadmap Phase 3, station half).

Starts the station monitor, which renders the Pi's
`/camera/image_raw` as a live web page. Requires the Pi camera
publisher (Pi `robot_camera.launch.py`, or `robot_all.launch.py`)
running under the matching DDS environment. Perception is not
started here: inference belongs on the Pi (see `station_yolo.launch.py`).

Verify: open http://localhost:8080/ and check `/state.json`
`frames_received` keeps increasing at the Pi publish rate.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.actions import LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Start the station monitor to display the Pi camera feed."""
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
            msg='Camera test: open http://localhost:8080/ , and in '
                'another terminal check '
                '"ros2 topic hz /camera/image_raw" on this PC.'),
    ])
