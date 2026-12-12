"""
Pi-side camera-only test launch (roadmap Phase 2).

Starts only the `robot_perception` USB camera publisher. No perception,
no control, and no motor output. Verify with `ros2 topic hz
/camera/image_raw` and `ros2 topic info /camera/image_raw` on the Pi.
Defaults match the verified camera mode: MJPG 640x480 @ 30 fps.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Launch only the USB camera publisher on the Pi."""
    config_file = PathJoinSubstitution([
        FindPackageShare('robot_perception'), 'config', 'perception.yaml'])

    return LaunchDescription([
        DeclareLaunchArgument(
            'device', default_value='/dev/video0',
            description='V4L2 device of the USB camera (Pi).'),
        DeclareLaunchArgument(
            'image_topic', default_value='/camera/image_raw',
            description='Topic the camera publishes images on.'),
        DeclareLaunchArgument(
            'frame_id', default_value='camera_optical_frame',
            description='Frame ID stamped on published images.'),
        DeclareLaunchArgument(
            'width', default_value='640',
            description='Requested image width in pixels.'),
        DeclareLaunchArgument(
            'height', default_value='480',
            description='Requested image height in pixels.'),
        DeclareLaunchArgument(
            'frame_rate_hz', default_value='30.0',
            description='Requested camera frame rate.'),
        DeclareLaunchArgument(
            'use_mjpeg', default_value='true',
            description='Request MJPG pixel format from the camera.'),
        Node(
            package='robot_perception',
            executable='camera',
            name='camera',
            output='screen',
            parameters=[config_file, {
                'camera.device': LaunchConfiguration('device'),
                'camera.image_topic': LaunchConfiguration('image_topic'),
                'camera.frame_id': LaunchConfiguration('frame_id'),
                'camera.width': ParameterValue(
                    LaunchConfiguration('width'), value_type=int),
                'camera.height': ParameterValue(
                    LaunchConfiguration('height'), value_type=int),
                'camera.frame_rate_hz': ParameterValue(
                    LaunchConfiguration('frame_rate_hz'), value_type=float),
                'camera.use_mjpeg': ParameterValue(
                    LaunchConfiguration('use_mjpeg'), value_type=bool),
            }]),
        LogInfo(
            msg='Camera test: check frames with '
                '"ros2 topic hz /camera/image_raw" in another terminal.'),
    ])
