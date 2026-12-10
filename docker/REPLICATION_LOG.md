---
venue: ICRA
year: 2019
repo: ros-planning__moveit_task_constructor
url: https://github.com/ros-planning/moveit_task_constructor
commit: 8762fae
paper: MoveIt! Task Constructor for Task-Level Motion Planning
languages: C++, Python
ros: ROS 2 Rolling (ros2 branch, MoveIt 2.15.3, Ubuntu 26.04)
upstream_docker: none
replication_files: CLAUDE.md, Dockerfile, docker/run_demo.sh, docker/mtc_monitor.py, docker/demo_headless.launch.py, docker/run_headless.launch.py, docker/gripper_moveit_controllers.yaml, docker/fastdds.xml
base_image: moveit/moveit2:rolling-release@sha256:48907345c37054ebb3851e6a52cc2eba124cac7187f93c8c427a8cfe6c52e60a
gpu_required: "no"
data: none
demo: headless move_group + mock ros2_control Panda; runs 11 upstream MTC demos (C++ pick_place_demo with execution, cartesian, modular, alternative_path_costs, ik_clearance_cost, fallbacks_move_to, 5 Python scripts) and prints the task tree, solution counts, costs and planning times from the introspection topics
run_command: docker build --progress=plain -t osrr/ros-planning__moveit_task_constructor:demo . && docker run --rm --name osrr_mtc -e ROS_DOMAIN_ID=243 osrr/ros-planning__moveit_task_constructor:demo
result: success
result_detail: "Panda pick-and-place: 25-stage task, 10/10 solutions in 2.6 s compute (costs 31.2-55.6), best solution executed on mock controllers (SUCCEEDED); 10 other demos all solved (Cartesian 1, modular 1, path-cost alternatives 5, fallbacks 3, clearance IK 90, ...); colcon test 158 tests, 0 failures"
fixes: init scope_guard submodule (clone pinned commit in Dockerfile); FastDDS profile with domainIDGain=100 because ROS_DOMAIN_ID 243 > 232 overflows RTPS ports; spawner needs --param-file (ros2_control no longer reads controller params from controller_manager file); gripper controller type GripperCommand -> ParallelGripperCommand to match moveit_resources ros2_controllers.yaml; load Pilz pipeline for fallbacks_move_to/multi_planner.py; headless launch without RViz + introspection monitor instead of RViz panel
image_size: 4.31 GB
build_minutes: 7
work_minutes: 35
date: "2026-12-06"
---

## Summary

MoveIt Task Constructor (MTC) builds and runs on ROS 2 Rolling with current MoveIt 2 binaries. The checkout is the `ros2` branch, the only branch present. The image is based on the same `moveit/moveit2:rolling-release` image the upstream CI uses. The 6 colcon packages build in about 6-7 min with 3 workers.

The headless demo does the following:
- It starts move_group with the `ExecuteTaskSolutionCapability` and ros2_control mock hardware for the Panda.
- It runs all upstream C++ demos and 5 Python demo scripts, one after the other.
- A small monitor node replaces the RViz MTC panel. It reads the introspection topics and the `get_solution` service and prints the stage tree, the per-stage solved/failed counts, compute times and solution costs.

Pick-and-place results:
- The 25-stage task found the requested 10 complete solutions in 2.6 s of total compute time, CPU only, with host load average about 11-13.
- The solutions are cost-ranked from 31.2 to 55.6.
- The best solution was executed through move_group with `Completed trajectory execution with status SUCCEEDED`.

All other demos found solutions. The upstream unit tests pass: 158 tests, 0 failures, 3 skipped.

## Repository

- Packages: `msgs`, `core` (the C++ library plus pybind11 bindings), `capabilities` (the move_group ExecuteTaskSolution plugin), `visualization` (RViz2 plugins), `rviz_marker_tools` and `demo`.
- The `core/src/scope_guard` git submodule was not initialised in the checkout.
- C++ demos: `pick_place_demo`, `cartesian`, `modular`, `alternative_path_costs`, `ik_clearance_cost` and `fallbacks_move_to`. Python scripts: `cartesian.py`, `alternatives.py`, `fallbacks.py`, `merger.py`, `multi_planner.py` and others. `pickplace.py` still imports the ROS 1 `moveit_commander`, so it cannot run on ROS 2.
- Every demo blocks forever after planning (it spins or sleeps) so that RViz can inspect the result.
- The paper's multi-robot examples have only ROS 1-era counterparts in `core/test`: `pick_pr2.cpp` (the bimanual PR2 robot), `pick_ur5.cpp` and `pick_pa10.cpp`. They are built as test executables but not registered as tests, and they need PR2/UR5 MoveIt configs that do not exist for ROS 2 Rolling, so they were not run.

## Steps

1. Read the README, the CI workflow and the demo sources and launch files. The CI uses `moveit/moveit2:rolling-release`, so the `ros2` branch goes with ROS 2 Rolling. I pulled that image: Ubuntu 26.04, MoveIt 2.15.3, 4.1 GB.
2. Wrote the `Dockerfile`:
   - It clones `ricab/scope_guard` at the submodule commit `71a0452`.
   - It runs `rosdep install`, then `colcon build --parallel-workers 3` (MAKEFLAGS=-j3, Release).
   - The first build passed: 6 packages in 5 min 53 s, host load about 9.
3. Wrote a headless launch, `docker/demo_headless.launch.py`: `demo.launch.py` without RViz.
4. Wrote `docker/run_headless.launch.py`: `run.launch.py` plus `execute:=` and `max_solutions:=` overrides.
5. Wrote `docker/mtc_monitor.py`. It discovers the `TaskDescription`, `TaskStatistics` and `Solution` topics (transient-local) and prints the tree once the statistics have been quiet for 6 s.
6. Wrote `docker/run_demo.sh`, which drives everything.
7. Fixed the following problems:
   - `AMENT_TRACE_SETUP_FILES: unbound variable`: the script used `set -u` while sourcing the ROS setup. I removed it.
   - `RTPS Error: Calculated port number is too high. Probably the domainId is over 232`: all nodes died with ROS_DOMAIN_ID=243. I added `docker/fastdds.xml`, which sets `domainIDGain=100` so domain 243 maps to ports around 31700. `FASTDDS_DEFAULT_PROFILES_FILE` points to it.
   - Only 1 of 3 controllers came up, with `Length of parameter 'joints' is '0'`. Current ros2_control spawners need `--param-file ros2_controllers.yaml`; upstream `demo.launch.py` has rotted here. I fixed this in the headless launch.
   - `fallbacks_move_to` aborted with `Planning plugin name is empty or not defined in namespace 'pilz_industrial_motion_planner'`. Upstream `run.launch.py` loads only OMPL, so my run launch loads OMPL and Pilz.
   - Execution of pick-and-place failed with error code 99999 and `Action client not connected to action server: panda_hand_controller/gripper_cmd`. The Panda `ros2_controllers.yaml` in moveit_resources now uses `parallel_gripper_action_controller` (action type `ParallelGripperCommand`), while `gripper_moveit_controllers.yaml` still declares `GripperCommand`. I added a fixed copy, `docker/gripper_moveit_controllers.yaml`, with `type: ParallelGripperCommand`. After that, execution succeeded.
   - The Python demos exit after 1 s and re-publish an empty description on destruction. The monitor now keeps the last non-empty message.
   - Added a `get_solution` service query so the monitor can print the costs of all complete solutions.
   - Made the PASS criterion require a successful execution, not only the `Execution complete` log line, which upstream prints even after a failure.
8. Ran `colcon test` for core and capabilities inside the image: 158 tests, 0 errors, 0 failures, 3 skipped, about 30 s.
9. Rebuilt the image with the scripts baked in (7 min 18 s, load 11-13), then ran the default `docker run`. The result was PASS.

## Result

Default `docker run` (host load average 13.3, 11.9, 10.4 at start, 16 cores, CPU only):

```
[demo] move_group + mock controllers up: 3 controllers active
[demo] ===== pick_place_demo =====
[monitor] task '...' structure (25 stages):
  stage                                                solved  failed   time[s]
  pick_place_task                                          10       0     2.558
    applicability test                                      1       0     0.013
      current state                                         1       0     0.013
    open hand                                               1       0     0.017
    move to pick                                           11       0     0.357
    pick object                                            12       0     0.914
      approach object                                      12       2     0.070
      grasp pose IK                                        59      18     0.550
        generate grasp pose                                25       0     0.000
      allow collision (hand,object)                        14       0     0.001
      close hand                                           14       0     0.272
      attach object                                        14       0     0.002
      allow collision (object,support)                     14       0     0.001
      lift object                                          14       0     0.018
      forbid collision (object,surface)                    14       0     0.001
    move to place                                          10       0     0.230
    place object                                           11       0     0.807
      lower object                                         12       0     0.113
      place pose IK                                        18       8     0.235
        generate place pose                               120       0     0.001
      open hand                                            13       0     0.309
      forbid collision (hand,object)                       13       0     0.001
      detach object                                        13       0     0.001
      retreat after place                                  11       4     0.146
    move home                                              11       0     0.220
[monitor] SUMMARY {"demo": "pick_place_demo", "stages": 25, "solutions": 10, "compute_time_s": 2.558,
   "solution_costs": [31.225, 31.225, 31.42, 31.743, 31.743, 45.355, 47.624, 49.232, 51.775, 55.648]}
[log] ... Planning succeded
[log] ... Execution complete          (move_group: Completed trajectory execution with status SUCCEEDED)

[demo] cartesian: 1 solution (8 stages, 0.007 s, cost 7.623)
[demo] modular: 1 solution (27 stages, 5 re-used SerialContainers, 0.205 s, cost 37.837)
[demo] alternative_path_costs: 5 solutions (Alternatives with 5 cost terms, 0.097 s, costs 0.256 .. 3.141)
[demo] ik_clearance_cost: 90 solutions (ComputeIK with clearance cost, 1.0 s timeout)
[demo] fallbacks_move_to: 3 solutions (Fallbacks Cartesian -> Pilz PTP -> RRT, 0.090 s; costs 1.571/2.356/3.144)
[demo] cartesian.py: 1 | alternatives.py: 1 (goal 2 infeasible, 2 failures) | fallbacks.py: 1 | merger.py: 1 | multi_planner.py: 2
[demo] demos without solutions: 0 / 11
[demo] RESULT: PASS
```

Planning times vary between runs. Across 4 runs at load 8-13, pick-and-place total compute was 2.2-3.3 s for 10 solutions. The best cost was 31.2-31.8 and the number of intermediate stage solutions varied, because OMPL and IK sampling are random.

Unit tests: `Summary: 158 tests, 0 errors, 0 failures, 3 skipped`. These include the launch-based `test_move_to` and `test_move_relative`, the Python `test_mtc` (32 tests) and the capabilities `test_execution`.

Comparison with the paper:
- The paper's core claims are shown on the Panda pick-and-place example:
  - A hierarchical task with generator, propagator and connector stages and Serial/Parallel containers.
  - Solutions propagate bidirectionally from the grasp and place generators. The pick/place sub-containers are solved first, and the `Connect` stages ("move to pick", "move to place") bridge them.
  - Multiple complete solutions are enumerated and ranked by cost, and the best one can be executed.
- Alternatives, Fallbacks and Merger parallel containers and per-stage cost terms also work as described.
- I could not fetch the paper PDF: pub.uni-bielefeld.de is behind a bot challenge. As far as I know, the paper does not report a planning-time benchmark table, so no numeric comparison was possible.
- The paper's PR2 bimanual and alternative-arm grasp examples exist only as ROS 1-era test programs (`core/test/pick_pr2.cpp`) that need PR2 MoveIt configs. They are not available on ROS 2 and were not replicated. Of the same idea, only the Panda `Alternatives`/`Fallbacks` demos were run.

## How to reproduce

```bash
git clone --recurse-submodules -b osrr-replication https://github.com/OpenSourceRoboticsRepos/ros-planning__moveit_task_constructor.git
cd ros-planning__moveit_task_constructor
docker build --progress=plain -t osrr/ros-planning__moveit_task_constructor:demo .
docker run --rm --name osrr_mtc -e ROS_DOMAIN_ID=243 osrr/ros-planning__moveit_task_constructor:demo
# only pick-and-place, more solutions, no execution:
docker run --rm --name osrr_mtc -e ROS_DOMAIN_ID=243 -e EXECUTE=false -e MAX_SOLUTIONS=20 \
    osrr/ros-planning__moveit_task_constructor:demo /ws/docker/run_demo.sh pick_place_demo
# keep per-demo logs (move_group.log, <demo>.log, <demo>.monitor):
docker run --rm ... -e OUT=/out -v $PWD/out:/out osrr/ros-planning__moveit_task_constructor:demo
# unit tests
docker run --rm -e ROS_DOMAIN_ID=243 osrr/ros-planning__moveit_task_constructor:demo bash -c \
  'cd /ws && colcon test --packages-select moveit_task_constructor_core moveit_task_constructor_capabilities && colcon test-result --all'
```

Build and run logs are in `/data/ecervera/replication_scratch/ros-planning__moveit_task_constructor/` (`build2.log`, `final.log`, `tests.log`).

## Limitations / notes

- The `ros2` branch tracks Rolling, which moves. The base image is pinned by digest, but `rosdep update` and the scope_guard clone still need network access at build time.
- The demo is headless: there is no RViz. `mtc_monitor.py` reproduces what the RViz MTC panel shows (tree, counts, times, costs).
- The per-stage "time" is MTC's `total_compute_time` from `TaskStatistics`. The wall time printed by the script includes ROS launch start-up and a 6 s quiet window.
- During execution the mock hardware logs `Command of at least one joint is out of limits ... panda_finger_joint1` (throttled). This is a cosmetic moveit_resources config issue, and execution still succeeds. move_group segfaults while shutting down after SIGINT, with no effect on results.
- The Python `pickplace.py` (uses ROS 1 `moveit_commander`) was not run. The PR2, UR5 and PA10 pick programs from the paper era need robot configs that do not exist for ROS 2.
- The GPU was unavailable and not needed: everything runs on CPU.

## Comparison with Reproducibility of Robotics Research Papers With ROS 2 (2026)

The paper (Table II) lists MoveIt Task Constructor as compiling and executing without errors (scores B 4, D 4, E 4, V 4, C 1). The documentation lives on external pages, not in the repository. The ROS2Rep Dockerfile uses `osrf/ros:jazzy-desktop-full`, builds `moveit2_tutorials` and its `.repos` dependencies with `colcon build --mixin release`, switches to CycloneDDS, and starts a `demo.launch.py` (X11 via rocker). The paper scores container support only 1 for the upstream repository.

- **Agrees:** the code builds from source and runs the demo with only dependency installation, as reported. This replication used a newer base (`moveit/moveit2:rolling-release`, MoveIt 2.15.3, Ubuntu 26.04).
- **Newly broken by ROS drift (fixed here):** the `scope_guard` submodule is not initialised, a ROS_DOMAIN_ID above 232 overflows RTPS ports under Fast DDS (needs `domainIDGain`), spawners need `--param-file`, the gripper controller type changed to `ParallelGripperCommand`, and the Pilz pipeline had to be loaded for two demos.
- **Beyond a visual demo:** it is headless (mock `ros2_control` Panda, no RViz) and runs 11 upstream demos with printed results: the 25-stage pick-and-place gives 10/10 solutions in 2.6 s and the best one executes (SUCCEEDED), the other 10 demos solve, and `colcon test` passes 158 tests. The paper's own results (planning performance claims) were not re-measured.
