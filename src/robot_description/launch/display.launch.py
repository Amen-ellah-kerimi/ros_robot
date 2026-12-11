from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import Command, FindExecutable, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare

def generate_launch_description():
    xacro_file = PathJoinSubstitution([FindPackageShare('robot_description'), 'urdf', 'robot.urdf.xacro'])
    description = {'robot_description': Command([FindExecutable(name='xacro'), ' ', xacro_file])}
    return LaunchDescription([
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        Node(package='robot_state_publisher', executable='robot_state_publisher',
             output='screen', parameters=[description, {'use_sim_time': LaunchConfiguration('use_sim_time')}])
    ])
