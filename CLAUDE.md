# CLAUDE.md

## What this is

MoveIt Task Constructor (MTC; Görner, Haschke, Ritter, Zhang, "MoveIt! Task Constructor for Task-Level Motion Planning",
ICRA 2019), `ros2` branch (the only branch in this checkout): a C++ library (with pybind11 Python bindings) for
describing manipulation tasks as a hierarchy of stages - generators, propagators and connectors inside Serial and
Parallel (Alternatives / Fallbacks / Merger) containers - that is solved by propagating partial solutions in both
directions and enumerating complete solutions ranked by cost. Built on ROS 2 Rolling + MoveIt 2.

## Layout (colcon packages)

- `msgs/` - `moveit_task_constructor_msgs`: `TaskDescription`, `TaskStatistics`, `Solution`, `GetSolution`,
  `ExecuteTaskSolution` action.
- `core/` - the library: stages (`CurrentState`, `Connect`, `MoveTo`, `MoveRelative`, `ComputeIK`,
  `GenerateGraspPose`, `ModifyPlanningScene`, ...), containers, solvers (pipeline, Cartesian, joint
  interpolation), cost terms, introspection; `python/` bindings; `test/` gtest/pytest (also the ROS 1-era
  `pick_pr2.cpp`, `pick_ur5.cpp`, `pick_pa10.cpp`, built but not registered as tests).
  `core/src/scope_guard` is a git submodule (`ricab/scope_guard`), not initialised in the checkout.
- `capabilities/` - move_group `ExecuteTaskSolutionCapability` plugin.
- `visualization/` - RViz2 MTC panel and solution display; `rviz_marker_tools/` - marker helpers.
- `demo/` - C++ demos (`src/pick_place_demo.cpp` + `pick_place_task.cpp`, `cartesian`, `modular`,
  `alternative_path_costs`, `ik_clearance_cost`, `fallbacks_move_to`), Python scripts in `demo/scripts/`
  (`cartesian.py`, `alternatives.py`, `fallbacks.py`, `merger.py`, `multi_planner.py`, ...; `pickplace.py` still
  uses ROS 1 `moveit_commander`), launch files `demo.launch.py` (move_group + RViz + mock ros2_control Panda)
  and `run.launch.py` (`exe:=<demo>`). Every demo blocks after planning so RViz can inspect the result.

## Build / run (upstream)

```bash
rosdep install --from-paths src --ignore-src
colcon build
ros2 launch moveit_task_constructor_demo demo.launch.py
ros2 launch moveit_task_constructor_demo run.launch.py exe:=pick_place_demo
```
Upstream CI uses `moveit/moveit2:rolling-release`.

## Docker (replication)

- `Dockerfile` (`moveit/moveit2:rolling-release` pinned by digest: Ubuntu 26.04, MoveIt 2.15.3): clones
  `scope_guard` at the submodule commit `71a0452` if missing, moves `docker/` to `/ws/docker`, `rosdep install`,
  `colcon build --parallel-workers 3` Release (~6-7 min). CPU only, no GPU, no data.
- `docker/demo_headless.launch.py` - `demo.launch.py` without RViz: move_group with
  `ExecuteTaskSolutionCapability`, OMPL + Pilz pipelines, mock ros2_control Panda; spawners get
  `--param-file ros2_controllers.yaml` (current ros2_control needs it).
- `docker/gripper_moveit_controllers.yaml` - fixed copy declaring the gripper as `ParallelGripperCommand`
  (moveit_resources' `ros2_controllers.yaml` now uses `parallel_gripper_action_controller`; with
  `GripperCommand` execution fails with error 99999).
- `docker/run_headless.launch.py` - `run.launch.py` with `execute:=`, `max_solutions:=` overrides and OMPL + Pilz
  (`fallbacks_move_to`, `multi_planner.py` need Pilz).
- `docker/mtc_monitor.py` - headless replacement for the RViz MTC panel: subscribes to the transient-local
  introspection topics and the `get_solution` service, prints the stage tree with solved/failed counts and compute
  times, solution costs and a `[monitor] SUMMARY {json}` line once statistics are quiet for 6 s.
- `docker/fastdds.xml` - `domainIDGain=100` so `ROS_DOMAIN_ID` > 232 (e.g. 243) still maps to valid RTPS ports
  (set via `FASTDDS_DEFAULT_PROFILES_FILE`).
- `docker/run_demo.sh` (default CMD): `run_demo.sh [demo ...]`; starts move_group, waits for 3 active
  controllers, runs `pick_place_demo cartesian modular alternative_path_costs ik_clearance_cost fallbacks_move_to
  cartesian.py alternatives.py fallbacks.py merger.py multi_planner.py` one after the other (env `EXECUTE=true`,
  `MAX_SOLUTIONS=10`, `OUT=/tmp/mtc_demo` for per-demo logs), then `[demo] RESULT: PASS|PARTIAL|FAIL`
  (PASS = pick-and-place solved and executed without `Task execution failed`, and every demo has >= 1 solution).

```bash
docker build --progress=plain -t osrr/ros-planning__moveit_task_constructor:demo .
docker run --rm --name osrr_mtc -e ROS_DOMAIN_ID=243 osrr/ros-planning__moveit_task_constructor:demo
# only pick-and-place, no execution, more solutions; keep logs
docker run --rm --name osrr_mtc -e ROS_DOMAIN_ID=243 -e EXECUTE=false -e MAX_SOLUTIONS=20 -e OUT=/out -v $PWD/out:/out \
    osrr/ros-planning__moveit_task_constructor:demo /ws/docker/run_demo.sh pick_place_demo
# unit tests (158 tests, 0 failures, 3 skipped)
docker run --rm -e ROS_DOMAIN_ID=243 osrr/ros-planning__moveit_task_constructor:demo bash -c \
    'cd /ws && colcon test --packages-select moveit_task_constructor_core moveit_task_constructor_capabilities && colcon test-result --all'
```

Replication result (2026-12-06): Panda pick-and-place, 25 stages, 10/10 solutions in 2.6 s compute (costs
31.2-55.6), best solution executed on mock controllers (SUCCEEDED); the other 10 demos all found solutions;
`[demo] RESULT: PASS`. Planning times and stage counts vary between runs (random OMPL/IK sampling).

Known issues: Rolling moves - base image pinned by digest, but `rosdep update` and the scope_guard clone need
network at build time. Mock hardware logs `Command of at least one joint is out of limits ... panda_finger_joint1`
(cosmetic); move_group segfaults on shutdown after SIGINT (no effect). Upstream prints `Execution complete` even
after a failed execution, so the script also checks for `Task execution failed`. `pickplace.py` (ROS 1) and the
paper's PR2/UR5/PA10 examples (no ROS 2 robot configs) were not run.

<!-- osrr-prebuilt-image -->
- Prebuilt image (instead of building): the fork's GitHub Actions workflow (`.github/workflows/osrr-docker.yml`)
  builds this Dockerfile on every push to `osrr-replication` and publishes it as a public package (linux/amd64):
  `docker pull ghcr.io/opensourceroboticsrepos/ros-planning__moveit_task_constructor:demo`
  `docker tag ghcr.io/opensourceroboticsrepos/ros-planning__moveit_task_constructor:demo osrr/ros-planning__moveit_task_constructor:demo`
  then use the same `docker run` command as above. The demo itself still runs locally (data/GPU as noted above).
