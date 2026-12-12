"""
Pi-side combined software test launch (roadmap Phases 2-4 together).

Starts `robot_state_publisher` plus perception with the USB camera:
`/camera/image_raw`, `/tracked_people`, and `/person_target` all come
from this Pi. Deliberately does NOT start controller_manager, the
follower, or any hardware/motor node. The matching PC-side file is
`launch/station_all.launch.py`; run both, one per machine.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Launch Pi state publication plus camera and YOLO perception."""
    description_launch = PathJoinSubstitution([
        FindPackageShare('robot_bringup'),
        'launch', 'description.launch.py'])
    yolo_launch = PathJoinSubstitution([
        FindPackageShare('robot_bringup'),
        'launch', 'robot_yolo.launch.py'])
    start_camera = LaunchConfiguration('start_camera')

    return LaunchDescription([
        DeclareLaunchArgument(
            'start_camera', default_value='true',
            description='Start the USB camera publisher with perception.'),
        LogInfo(
            msg='Pi combined test running: state publisher + camera + '
                'YOLO. No controller, follower, or motor output started.'),
        _include(description_launch, None, None),
        _include(yolo_launch, 'start_camera', start_camera),
    ])


def _include(launch_path, argument_name, argument_value):
    """Include a launch file, forwarding one launch argument if given."""
    from launch.actions import IncludeLaunchDescription

    kwargs = {}
    if argument_name is not None:
        kwargs['launch_arguments'] = {argument_name: argument_value}.items()
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(launch_path), **kwargs)
