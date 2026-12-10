# Like demo/launch/run.launch.py, but lets the caller override demo parameters
# (e.g. execute:=true max_solutions:=10) for the pick_place_demo, and loads OMPL + Pilz pipelines.
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def _setup(context):
    moveit_config = (
        MoveItConfigsBuilder("moveit_resources_panda")
        .planning_pipelines(pipelines=LaunchConfiguration("pipelines").perform(context).split(","))
        .robot_description(file_path="config/panda.urdf.xacro")
        .to_moveit_configs()
    )
    share = get_package_share_directory("moveit_task_constructor_demo")
    overrides = {}
    execute = LaunchConfiguration("execute").perform(context)
    if execute:
        overrides["execute"] = execute.lower() == "true"
    max_solutions = LaunchConfiguration("max_solutions").perform(context)
    if max_solutions:
        overrides["max_solutions"] = int(max_solutions)
    return [
        Node(
            package="moveit_task_constructor_demo",
            executable=LaunchConfiguration("exe").perform(context),
            output="screen",
            parameters=[
                moveit_config.to_dict(),
                os.path.join(share, "config", "panda_config.yaml"),
                overrides,
            ],
        )
    ]


def generate_launch_description():
    return LaunchDescription(
        [
            DeclareLaunchArgument("exe"),
            DeclareLaunchArgument("execute", default_value=""),
            DeclareLaunchArgument("max_solutions", default_value=""),
            # fallbacks_move_to / multi_planner.py also need the Pilz pipeline (upstream run.launch.py loads only OMPL)
            DeclareLaunchArgument("pipelines", default_value="ompl,pilz_industrial_motion_planner"),
            OpaqueFunction(function=_setup),
        ]
    )
