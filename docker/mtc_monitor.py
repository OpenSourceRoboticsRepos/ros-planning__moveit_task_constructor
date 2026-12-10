#!/usr/bin/env python3
"""Headless replacement for the MTC RViz panel.

Discovers MoveIt Task Constructor introspection topics (TaskDescription /
TaskStatistics / Solution, all transient-local), and once the statistics have
been quiet for --quiet seconds (or --timeout expires) prints the task tree with
per-stage solved/failed counts and compute times, the cost of the published
solution, and a machine-readable SUMMARY line.
"""
import argparse
import json
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
from moveit_task_constructor_msgs.msg import TaskDescription, TaskStatistics, Solution
from moveit_task_constructor_msgs.srv import GetSolution

TYPES = {
    "moveit_task_constructor_msgs/msg/TaskDescription": TaskDescription,
    "moveit_task_constructor_msgs/msg/TaskStatistics": TaskStatistics,
    "moveit_task_constructor_msgs/msg/Solution": Solution,
}


class Monitor(Node):
    def __init__(self):
        super().__init__("mtc_monitor")
        self.subs = {}
        self.desc = {}  # task_id -> TaskDescription
        self.stats = {}  # task_id -> TaskStatistics
        self.solution = {}  # task_id -> Solution
        self.first_stats = None
        self.last_stats = None
        self.create_timer(0.2, self.discover)

    def discover(self):
        qos = QoSProfile(depth=10, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                         reliability=ReliabilityPolicy.RELIABLE)
        for name, types in self.get_topic_names_and_types():
            for t in types:
                if t in TYPES and name not in self.subs:
                    self.subs[name] = self.create_subscription(
                        TYPES[t], name, lambda m, t=t: self.cb(t, m), qos)

    def cb(self, t, msg):
        # a task being destroyed/reset re-publishes an empty description/statistics: keep the
        # last non-empty message
        if t.endswith("TaskDescription"):
            if msg.stages or msg.task_id not in self.desc:
                self.desc[msg.task_id] = msg
        elif t.endswith("TaskStatistics"):
            if msg.stages or msg.task_id not in self.stats:
                self.stats[msg.task_id] = msg
            now = time.monotonic()
            self.first_stats = self.first_stats or now
            self.last_stats = now
        else:
            self.solution[msg.task_id] = msg


def sol_cost(sol, root_id):
    costs = [s.info.cost for s in sol.sub_solution if s.info.stage_id == root_id]
    return costs[0] if costs else sum(t.info.cost for t in sol.sub_trajectory)


def query_costs(mon, max_n=20):
    """Ask the task's get_solution service for the cost of every complete solution."""
    result = {}
    services = [n for n, ts in mon.get_service_names_and_types()
                if "moveit_task_constructor_msgs/srv/GetSolution" in ts]
    for task_id, d in mon.desc.items():
        if task_id not in mon.stats or not d.stages:
            continue
        ids = {s.id for s in d.stages}
        root = next(s for s in d.stages if s.parent_id not in ids)
        st = {x.id: x for x in mon.stats[task_id].stages}.get(root.id)
        if st is None:
            continue
        for srv in services:
            cli = mon.create_client(GetSolution, srv)
            if not cli.wait_for_service(timeout_sec=1.0):
                continue
            costs = []
            for sid in list(st.solved)[:max_n]:
                fut = cli.call_async(GetSolution.Request(solution_id=sid))
                rclpy.spin_until_future_complete(mon, fut, timeout_sec=2.0)
                r = fut.result()
                if r is not None and r.solution.task_id == task_id and (r.solution.sub_trajectory or r.solution.sub_solution):
                    costs.append(round(sol_cost(r.solution, root.id), 3))
            if costs:
                result[task_id] = sorted(costs)
                break
    return result


def report(mon, label, costs=None):
    costs = costs or {}
    out = []
    for task_id, d in mon.desc.items():
        st = {s.id: s for s in mon.stats[task_id].stages} if task_id in mon.stats else {}
        children = {}
        for s in d.stages:
            children.setdefault(s.parent_id, []).append(s)
        ids = {s.id for s in d.stages}
        roots = [s for s in d.stages if s.parent_id not in ids]
        print(f"[monitor] task '{task_id}' structure ({len(d.stages)} stages):")
        print(f"  {'stage':<52}{'solved':>7}{'failed':>8}{'time[s]':>10}")

        def walk(s, depth):
            x = st.get(s.id)
            solved = len(x.solved) if x else 0
            failed = (len(x.failed) + x.num_failed) if x else 0
            t = x.total_compute_time if x else 0.0
            print(f"  {('  ' * depth + s.name)[:52]:<52}{solved:>7}{failed:>8}{t:>10.3f}")
            for c in children.get(s.id, []):
                walk(c, depth + 1)

        for r in roots:
            walk(r, 0)
        root = st.get(roots[0].id) if roots else None
        sol = mon.solution.get(task_id)
        cost = None
        n_traj = 0
        if sol is not None and roots:
            n_traj = len(sol.sub_trajectory)
            cost = sol_cost(sol, roots[0].id)
        rec = dict(
            demo=label,
            task=task_id,
            stages=len(d.stages),
            solutions=len(root.solved) if root else 0,
            failures=(len(root.failed) + root.num_failed) if root else 0,
            compute_time_s=round(root.total_compute_time, 3) if root else None,
            published_solution_cost=round(cost, 3) if cost is not None else None,
            published_solution_subtrajectories=n_traj,
            solution_costs=costs.get(task_id),
        )
        print("[monitor] SUMMARY " + json.dumps(rec))
        out.append(rec)
    if not out:
        print("[monitor] SUMMARY " + json.dumps(dict(demo=label, task=None, solutions=0)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="demo")
    ap.add_argument("--quiet", type=float, default=6.0)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--done-file", default="")
    a = ap.parse_args()
    rclpy.init()
    mon = Monitor()
    t0 = time.monotonic()
    import os
    while rclpy.ok():
        rclpy.spin_once(mon, timeout_sec=0.1)
        now = time.monotonic()
        if now - t0 > a.timeout:
            print("[monitor] timeout")
            break
        if a.done_file and os.path.exists(a.done_file):
            # demo process exited: drain a little more and stop
            end = time.monotonic() + 1.0
            while time.monotonic() < end:
                rclpy.spin_once(mon, timeout_sec=0.1)
            break
        if mon.last_stats and mon.desc and now - mon.last_stats > a.quiet:
            break
    costs = {}
    if not (a.done_file and os.path.exists(a.done_file)):
        try:
            costs = query_costs(mon)
        except Exception as e:  # noqa: BLE001  (costs are optional)
            print(f"[monitor] could not query solution costs: {e}")
    report(mon, a.label, costs)
    mon.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
