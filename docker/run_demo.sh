#!/bin/bash
# Headless MTC demo: starts move_group + mock ros2_control for the Panda, then runs the
# upstream demo tasks one after the other while mtc_monitor.py records the task
# structure, solution counts and planning times from the introspection topics.
# Usage: run_demo.sh [demo ...]   (default: all of DEMOS below)
set +u
source /opt/ros/${ROS_DISTRO}/setup.bash
source /ws/install/setup.bash
export FASTDDS_DEFAULT_PROFILES_FILE=${FASTDDS_DEFAULT_PROFILES_FILE:-/ws/docker/fastdds.xml}
D=/ws/docker
OUT=${OUT:-/tmp/mtc_demo}
mkdir -p "$OUT"
MAX_SOLUTIONS=${MAX_SOLUTIONS:-10}
EXECUTE=${EXECUTE:-true}
DEMOS=("$@")
[ ${#DEMOS[@]} -eq 0 ] && DEMOS=(pick_place_demo cartesian modular alternative_path_costs ik_clearance_cost fallbacks_move_to cartesian.py alternatives.py fallbacks.py merger.py multi_planner.py)
echo "[demo] ROS_DISTRO=$ROS_DISTRO ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-0} nproc=$(nproc) load: $(cut -d' ' -f1-3 /proc/loadavg)"

ros2 launch $D/demo_headless.launch.py > $OUT/move_group.log 2>&1 &
MG=$!
cleanup() { kill -INT $MG 2>/dev/null; sleep 2; pkill -9 -f "ros2|move_group|ros2_control_node|robot_state_publisher|static_transform" 2>/dev/null; }
trap cleanup EXIT
for i in $(seq 1 90); do
  grep -q "You can start planning now" $OUT/move_group.log && break; sleep 1
done
grep -q "You can start planning now" $OUT/move_group.log || { echo "[demo] move_group did not come up"; tail -30 $OUT/move_group.log; echo "[demo] RESULT: FAIL"; exit 1; }
# wait for controllers
for i in $(seq 1 30); do
  [ $(grep -c "Configured and activated" $OUT/move_group.log) -ge 3 ] && break; sleep 1
done
echo "[demo] move_group + mock controllers up: $(grep -c 'Configured and activated' $OUT/move_group.log) controllers active"

declare -A RES
for demo in "${DEMOS[@]}"; do
  log=$OUT/$demo.log; done_f=$OUT/$demo.done; rm -f $done_f
  echo; echo "[demo] ===== $demo ====="
  python3 $D/mtc_monitor.py --label "$demo" --done-file $done_f --timeout 240 > $OUT/$demo.monitor 2>&1 &
  MON=$!
  sleep 1
  args=(exe:=$demo)
  [ "$demo" = pick_place_demo ] && args+=(execute:=$EXECUTE max_solutions:=$MAX_SOLUTIONS)
  t0=$(date +%s.%N)
  ros2 launch $D/run_headless.launch.py "${args[@]}" > $log 2>&1 &
  RUN=$!
  # wait until the monitor finishes (stats quiet) or the demo process ends by itself
  while kill -0 $MON 2>/dev/null; do
    kill -0 $RUN 2>/dev/null || touch $done_f
    sleep 0.5
  done
  if [ "$demo" = pick_place_demo ] && [ "$EXECUTE" = true ]; then
    for i in $(seq 1 120); do grep -qE "Execution complete|Planning failed" $log && break; sleep 1; done
  fi
  t1=$(date +%s.%N)
  kill -INT $RUN 2>/dev/null; sleep 1; kill -9 $RUN 2>/dev/null; pkill -9 -f "lib/moveit_task_constructor_demo" 2>/dev/null
  wait $RUN 2>/dev/null
  cat $OUT/$demo.monitor
  grep -E "Planning succeded|Planning failed|Execution complete|Execution disabled|execution failed|Initialization failed|InitStageException|Traceback|Error" $log | sed 's/^/[log] /' | head -8
  echo "[demo] $demo wall time (launch->done, incl. ~6 s quiet wait): $(echo "$t1 - $t0" | bc) s"
  RES[$demo]=$(grep -o '"solutions": [0-9]*' $OUT/$demo.monitor | head -1 | grep -o '[0-9]*$')
done

echo; echo "[demo] ===== summary ====="
fail=0
for demo in "${DEMOS[@]}"; do
  n=${RES[$demo]:-0}
  echo "[demo] $demo: ${n} solution(s)"
done
# PASS criteria: pick-and-place finds solutions and (if enabled) executes; every demo yields >=1 solution
pp=${RES[pick_place_demo]:-}
if [[ " ${DEMOS[*]} " == *" pick_place_demo "* ]]; then
  [ "${pp:-0}" -ge 1 ] || fail=1
  if [ "$EXECUTE" = true ]; then { grep -q "Execution complete" $OUT/pick_place_demo.log && ! grep -q "Task execution failed" $OUT/pick_place_demo.log; } || fail=1; fi
fi
nzero=0; for demo in "${DEMOS[@]}"; do [ "${RES[$demo]:-0}" -ge 1 ] || nzero=$((nzero+1)); done
echo "[demo] demos without solutions: $nzero / ${#DEMOS[@]}"
if [ $fail -eq 0 ] && [ $nzero -eq 0 ]; then echo "[demo] RESULT: PASS"; exit 0
elif [ $fail -eq 0 ]; then echo "[demo] RESULT: PARTIAL"; exit 0
else echo "[demo] RESULT: FAIL"; exit 1; fi
