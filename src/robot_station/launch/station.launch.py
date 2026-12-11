"""
Launch the PC-side station: web monitor, optional teleop/Foxglove.

Defaults bring up only the HTTP monitor. Keyboard teleop cannot run
under launch (no TTY stdin is forwarded to child processes, verified
2026-12-11), so ``teleop:=true`` only prints the command to run in a
separate terminal. Foxglove is opt-in and skipped with a
warning if ``foxglove_bridge`` is not installed yet, and perception
can be included with ``perception:=true`` for an end-to-end demo.
"""

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, IncludeLaunchDescription,
                            LogInfo)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare
from launch_xml.launch_description_sources import XMLLaunchDescriptionSource


def generate_launch_description():
    monitor = LaunchConfiguration('monitor')
    teleop = LaunchConfiguration('teleop')
    foxglove = LaunchConfiguration('foxglove')
    perception = LaunchConfiguration('perception')
    start_camera = LaunchConfiguration('start_camera')
    cmd_vel_topic = LaunchConfiguration('cmd_vel_topic')

    actions = [
        DeclareLaunchArgument('monitor', default_value='true',
                              description='Start the HTTP image/state monitor.'),
        DeclareLaunchArgument('teleop', default_value='false',
                              description='Print the separate-terminal teleop '
                                          'command (launch cannot host it).'),
        DeclareLaunchArgument('foxglove', default_value='false',
                              description='Start foxglove_bridge if installed.'),
        DeclareLaunchArgument('perception', default_value='false',
                              description='Also launch robot_perception.'),
        DeclareLaunchArgument('start_camera', default_value='false',
                              description='Passed to robot_perception.'),
        DeclareLaunchArgument('cmd_vel_topic', default_value='/cmd_vel'),
        DeclareLaunchArgument('host', default_value='0.0.0.0'),
        DeclareLaunchArgument('port', default_value='8080'),
    ]

    actions.append(Node(
        package='robot_station',
        executable='monitor',
        name='monitor',
        parameters=[{
            'host': LaunchConfiguration('host'),
            'port': ParameterValue(
                LaunchConfiguration('port'), value_type=int),
            'cmd_vel_topic': cmd_vel_topic,
        }],
        condition=IfCondition(monitor),
        output='screen'))

    # Keyboard teleop needs a real TTY on stdin. Children of
    # `ros2 launch` do not get one (termios fails), and emulate_tty
    # does not forward keystrokes, so teleop must run via `ros2 run`
    # in its own terminal. Keep this arg as a pointer to that command.
    actions.append(LogInfo(
        msg='Teleop: in a separate terminal run: '
            'ros2 run teleop_twist_keyboard teleop_twist_keyboard '
            '--ros-args -r cmd_vel:=/cmd_vel',
        condition=IfCondition(teleop)))

    # Foxglove is optional: include its launch only when the package
    # is present, otherwise warn and keep the station running.
    try:
        get_package_share_directory('foxglove_bridge')
        foxglove_launch = PathJoinSubstitution([
            FindPackageShare('foxglove_bridge'),
            'launch', 'foxglove_bridge_launch.xml'])
        actions.append(IncludeLaunchDescription(
            XMLLaunchDescriptionSource(foxglove_launch),
            launch_arguments={'port': '8765'}.items(),
            condition=IfCondition(foxglove)))
    except Exception:  # noqa: BLE001 - optional package, warn and skip
        actions.append(LogInfo(
            msg='foxglove_bridge not installed; skipping Foxglove. '
                'Install with: sudo apt install ros-jazzy-foxglove-bridge',
            condition=IfCondition(foxglove)))

    perception_launch = PathJoinSubstitution([
        FindPackageShare('robot_perception'),
        'launch', 'perception.launch.py'])
    actions.append(IncludeLaunchDescription(
        PythonLaunchDescriptionSource(perception_launch),
        launch_arguments={'start_camera': start_camera}.items(),
        condition=IfCondition(perception)))

    return LaunchDescription(actions)
