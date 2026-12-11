from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    start_camera = LaunchConfiguration('start_camera')
    config_file = PathJoinSubstitution(
        [FindPackageShare('robot_perception'), 'config', 'perception.yaml'])

    return LaunchDescription([
        DeclareLaunchArgument(
            'start_camera',
            default_value='false',
            description='Start the optional OpenCV USB camera publisher.'),
        Node(
            package='robot_perception',
            executable='perception',
            name='perception',
            parameters=[config_file],
            output='screen'),
        Node(
            package='robot_perception',
            executable='camera',
            name='camera',
            parameters=[config_file],
            output='screen',
            condition=IfCondition(start_camera)),
    ])
