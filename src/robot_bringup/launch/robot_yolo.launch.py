"""
Pi-side YOLO perception test launch (roadmap Phase 4).

Runs the ONNX person detector/tracker on the Pi, including the USB
camera publisher by default. Publishes `/tracked_people` and
`/person_target`. No control or motor output. Set
`start_camera:=false` to use an external image publisher instead.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.actions import LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Launch perception (and optionally the camera) on the Pi."""
    start_camera = LaunchConfiguration('start_camera')
    perception_launch = PathJoinSubstitution([
        FindPackageShare('robot_perception'),
        'launch', 'perception.launch.py'])

    return LaunchDescription([
        DeclareLaunchArgument(
            'start_camera', default_value='true',
            description='Start the USB camera publisher with perception.'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(perception_launch),
            launch_arguments={'start_camera': start_camera}.items()),
        LogInfo(
            msg='YOLO test: verify with "ros2 topic echo '
                '/tracked_people" and "ros2 topic echo /person_target". '
                'Nothing is published until image frames arrive.'),
    ])
