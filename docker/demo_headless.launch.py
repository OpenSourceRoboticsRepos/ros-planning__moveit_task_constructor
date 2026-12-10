# Headless variant of demo/launch/demo.launch.py (no RViz): move_group with the
# ExecuteTaskSolutionCapability + ros2_control mock hardware for the Panda (OMPL + Pilz pipelines).
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    moveit_config = (
        MoveItConfigsBuilder("moveit_resources_panda")
        .planning_pipelines(pipelines=["ompl", "pilz_industrial_motion_planner"])
        .robot_description(file_path="config/panda.urdf.xacro")
        # fixed copy (ParallelGripperCommand), see docker/gripper_moveit_controllers.yaml
        .trajectory_execution(
            file_path=os.path.join(os.path.dirname(os.path.realpath(__file__)), "gripper_moveit_controllers.yaml")
        )
        .to_moveit_configs()
    )
    move_group = Node(
        package="moveit_ros_move_group",
        executable="move_group",
        output="screen",
        parameters=[
            moveit_config.to_dict(),
            {"capabilities": "move_group/ExecuteTaskSolutionCapability"},
        ],
    )
    static_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        output="log",
        arguments=["--frame-id", "world", "--child-frame-id", "panda_link0"],
    )
    rsp = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        output="log",
        parameters=[moveit_config.robot_description],
    )
    ros2_controllers_path = os.path.join(
        get_package_share_directory("moveit_resources_panda_moveit_config"),
        "config",
        "ros2_controllers.yaml",
    )
    control = Node(
        package="controller_manager",
        executable="ros2_control_node",
        parameters=[moveit_config.robot_description, ros2_controllers_path],
        output="log",
    )
    spawners = [
        ExecuteProcess(
            # current ros2_control no longer passes controller parameters from the controller_manager
            # params file: the spawner needs --param-file (otherwise "Length of parameter 'joints' is 0")
            cmd=["ros2 run controller_manager spawner {} --param-file {}".format(c, ros2_controllers_path)],
            shell=True,
            output="screen",
        )
        for c in ["panda_arm_controller", "panda_hand_controller", "joint_state_broadcaster"]
    ]
    return LaunchDescription([static_tf, rsp, move_group, control] + spawners)
