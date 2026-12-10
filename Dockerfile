# MoveIt Task Constructor (ICRA 2019, Goerner/Haschke et al.) -- ros2 branch, built on
# ROS 2 Rolling + MoveIt 2 binaries (the same base image the upstream CI uses).
#
# Build:   docker build --progress=plain -t osrr/ros-planning__moveit_task_constructor:demo .
#
# Run the headless demo (move_group + mock ros2_control for the Panda, no RViz; runs the
# pick-and-place demo with execution plus the Cartesian/modular/alternatives/fallbacks/
# cost demos and prints task trees, solution counts and planning times):
#          docker run --rm --name osrr_mtc -e ROS_DOMAIN_ID=243 osrr/ros-planning__moveit_task_constructor:demo
#          docker run --rm ... osrr/ros-planning__moveit_task_constructor:demo /ws/docker/run_demo.sh pick_place_demo
#          docker run --rm -e EXECUTE=false -e MAX_SOLUTIONS=20 ... /ws/docker/run_demo.sh pick_place_demo
#
# Unit tests (gtest/pytest of the core package):
#          docker run --rm ... osrr/ros-planning__moveit_task_constructor:demo \
#              bash -c 'cd /ws && colcon test --packages-select moveit_task_constructor_core && colcon test-result --verbose'

FROM moveit/moveit2:rolling-release@sha256:48907345c37054ebb3851e6a52cc2eba124cac7187f93c8c427a8cfe6c52e60a

# fastdds.xml lowers the RTPS domainIDGain so that ROS_DOMAIN_ID > 232 (e.g. 243) still maps to valid UDP ports
ENV DEBIAN_FRONTEND=noninteractive MAKEFLAGS=-j3 \
    FASTDDS_DEFAULT_PROFILES_FILE=/ws/docker/fastdds.xml
SHELL ["/bin/bash", "-c"]

RUN apt-get update && apt-get install -y --no-install-recommends git bc procps \
    && rm -rf /var/lib/apt/lists/*

COPY . /ws/src/moveit_task_constructor
# git submodule core/src/scope_guard is not initialised in the checkout: fetch the pinned commit
RUN cd /ws/src/moveit_task_constructor/core/src \
    && if [ ! -f scope_guard/scope_guard.hpp ]; then rm -rf scope_guard \
         && git clone https://github.com/ricab/scope_guard scope_guard \
         && git -C scope_guard checkout 71a04528184db1749dd08ebbbf4daf3b5dca21fd; fi \
    && mv /ws/src/moveit_task_constructor/docker /ws/docker

RUN source /opt/ros/${ROS_DISTRO}/setup.bash \
    && apt-get update \
    && rosdep update --rosdistro ${ROS_DISTRO} \
    && rosdep install -y --from-paths /ws/src --ignore-src --rosdistro ${ROS_DISTRO} \
    && rm -rf /var/lib/apt/lists/*

RUN source /opt/ros/${ROS_DISTRO}/setup.bash && cd /ws \
    && colcon build --parallel-workers 3 --event-handlers console_direct- \
         --cmake-args -DCMAKE_BUILD_TYPE=Release

WORKDIR /ws
CMD ["/ws/docker/run_demo.sh"]
