#!/usr/bin/env python3
"""
main.py - Deadlock Detection, Avoidance and Recovery Toolkit
CSE 323 - Operating System Design

Commands
    python main.py demo                         run everything on all examples
    python main.py analyze examples/X.json      full report for one scenario
    python main.py banker  examples/X.json      Banker's safety check
    python main.py banker  examples/X.json --request P1 1 0 2
    python main.py random --n 5 --m 3 --seed 1  generate + analyze a random one
    python main.py experiment [--quick]         simulations for your report
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

from core import (GREEDY_STRATEGIES, check_safety, coffman_conditions, detect,
                  find_cycle, load_system, random_system, recover_greedy,
                  recover_optimal, request_resources, resource_order_advice,
                  wait_for_edges)

OUT = "output"


def names(s, idxs):
    return "{" + ", ".join(s.processes[i] for i in idxs) + "}" if idxs else "{}"


def table(headers, rows):
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = "  ".join(str(h).ljust(w) for h, w in zip(headers, widths))
    print(line)
    print("-" * len(line))
    for r in rows:
        print("  ".join(str(x).ljust(w) for x, w in zip(r, widths)))


def show_state(s):
    print(f"\nSystem: {s.name}")
    if s.description:
        print(f"        {s.description}")
    print(f"\nResources (total): " + ", ".join(f"{r}={t}" for r, t in zip(s.resources, s.total)))
    print(f"Available        : " + ", ".join(f"{r}={a}" for r, a in zip(s.resources, s.available())))
    print()
    hdr = ["Process"] + [f"Alloc {r}" for r in s.resources] + \
          [f"Req {r}" for r in s.resources] + ["Kill cost"]
    rows = [[s.processes[i]] + s.allocation[i] + s.request[i] + [f"{s.cost[i]:g}"]
            for i in range(s.n)]
    table(hdr, rows)


def section(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def analyze(s, plot=True):
    show_state(s)

    # ---- 1. detection -----------------------------------------------------
    section("1. DETECTION")
    det = detect(s)
    if det.has_deadlock:
        print(f"DEADLOCK DETECTED. Deadlocked processes: {names(s, det.deadlocked)}")
        print(f"Processes that can still finish (in this order): {names(s, det.order)}")
        edges = wait_for_edges(s, det.deadlocked)
        cyc = find_cycle(det.deadlocked, edges)
        if cyc:
            path = " -> ".join(f"{s.processes[a]} (waits for {s.resources[r]})" for a, _b, r in cyc)
            print(f"\nExample circular wait: {path} -> {s.processes[cyc[0][0]]}")
        if all(t == 1 for t in s.total):
            print("(All resources have a single instance, so a cycle = deadlock.)")
        else:
            print("(Multiple instances: a cycle is necessary but not sufficient, so the "
                  "matrix algorithm decides.)")
    else:
        print("No deadlock. Every process can finish, e.g. in this order: "
              + names(s, det.order))

    print("\nCoffman conditions:")
    for k, v in coffman_conditions(s).items():
        print(f"  {k.replace('_', ' '):<18}: {'HOLDS' if v else 'does not hold'}")

    # ---- 2. recovery ------------------------------------------------------
    if det.has_deadlock:
        section("2. RECOVERY: which processes should be terminated?")
        rows = []
        plans = [recover_greedy(s, g) for g in GREEDY_STRATEGIES]
        opt = recover_optimal(s)
        for p in plans + [opt]:
            rows.append([p.strategy, names(s, p.victims), f"{p.cost:g}",
                         "yes" if p.resolved else "NO", f"{p.runtime_ms:.3f} ms"])
        table(["Strategy", "Victims", "Total cost", "Resolves?", "Time"], rows)
        best_greedy = min(p.cost for p in plans)
        print(f"\nRecommended (optimal): terminate {names(s, opt.victims)} "
              f"at total cost {opt.cost:g}.")
        if best_greedy > opt.cost:
            print(f"The best greedy strategy would have cost {best_greedy:g} "
                  f"({100 * (best_greedy - opt.cost) / best_greedy:.0f}% more).")
        after = detect(s, opt.victims)
        print(f"After termination every remaining process can finish: "
              f"{names(s, after.order)}")

    # ---- 3. avoidance / safety -------------------------------------------
    section("3. AVOIDANCE: is the state safe? (Banker's algorithm, using max claims)")
    safe, seq = check_safety(s)
    if safe:
        print(f"SAFE state. Safe sequence: <{', '.join(s.processes[i] for i in seq)}>")
    else:
        print("UNSAFE state: no order exists in which every process can obtain its "
              "maximum claim and finish.")
        if not det.has_deadlock:
            print("(Not deadlocked right now, but deadlock is possible. "
                  "Banker's algorithm would not have allowed this state.)")

    # ---- 4. prevention ---------------------------------------------------
    section("4. PREVENTION ADVICE")
    adv = resource_order_advice(s)
    if adv["possible"]:
        print("A global resource ordering breaks circular wait for this workload:")
        print("   request resources in this order:  " + "  <  ".join(adv["order"]))
        print("   (rule: a process may only request a resource that comes AFTER every "
              "resource it already holds, and it must ask for all units of one type at once)")
    else:
        cyc = "  ".join(f"{a}->{b} ({p})" for a, b, p in adv["cycle"])
        print("No single ordering of resources fits this workload, because the "
              f"processes use them in conflicting orders: {cyc}")
        print("Alternatives: make processes request everything at once (removes hold "
              "and wait) or allow preemption/timeouts.")

    if plot:
        try:
            from viz import draw_scenario
            os.makedirs(OUT, exist_ok=True)
            path = draw_scenario(s, os.path.join(OUT, f"{s.name}.png"))
            print(f"\nGraph saved to {path}")
        except ImportError:
            print("\n(matplotlib not installed, skipping graph: pip install matplotlib)")


def cmd_banker(args):
    s = load_system(args.file)
    show_state(s)
    section("BANKER'S ALGORITHM")
    need = s.need()
    print("Need = Max - Allocation")
    table(["Process"] + [f"Max {r}" for r in s.resources] + [f"Need {r}" for r in s.resources],
          [[s.processes[i]] + s.maximum[i] + need[i] for i in range(s.n)])
    safe, seq = check_safety(s)
    print("\nCurrent state is " + ("SAFE. Safe sequence: <"
          + ", ".join(s.processes[i] for i in seq) + ">" if safe else "UNSAFE."))
    if args.request:
        proc, *nums = args.request
        if proc not in s.processes:
            sys.exit(f"Unknown process '{proc}'. Choose from {s.processes}")
        if len(nums) != s.m:
            sys.exit(f"Give exactly {s.m} numbers (one per resource: {s.resources})")
        req = [int(x) for x in nums]
        ok, msg, seq = request_resources(s, s.processes.index(proc), req)
        print(f"\n{proc} requests {dict(zip(s.resources, req))}")
        print(msg)
        if ok:
            print("Safe sequence afterwards: <" + ", ".join(s.processes[i] for i in seq) + ">")


def cmd_experiment(args):
    from experiments import run_all
    run_all(OUT, quick=args.quick)


def main():
    ap = argparse.ArgumentParser(description="Deadlock Detection, Avoidance and Recovery Toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("demo", help="analyze every example in examples/")
    a = sub.add_parser("analyze", help="full report for one scenario file")
    a.add_argument("file")
    a.add_argument("--no-plot", action="store_true")
    b = sub.add_parser("banker", help="Banker's algorithm")
    b.add_argument("file")
    b.add_argument("--request", nargs="+", metavar=("PROC", "N"),
                   help="e.g. --request P1 1 0 2")
    r = sub.add_parser("random", help="generate a random scenario and analyze it")
    r.add_argument("--n", type=int, default=5)
    r.add_argument("--m", type=int, default=3)
    r.add_argument("--seed", type=int, default=None)
    r.add_argument("--save", help="save the scenario as JSON")
    r.add_argument("--no-plot", action="store_true")
    e = sub.add_parser("experiment", help="run the simulation experiments")
    e.add_argument("--quick", action="store_true", help="fewer trials (about 2 seconds)")

    args = ap.parse_args()
    if args.cmd == "demo":
        for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                               "examples", "*.json"))):
            analyze(load_system(f))
            print("\n\n")
    elif args.cmd == "analyze":
        analyze(load_system(args.file), plot=not args.no_plot)
    elif args.cmd == "banker":
        cmd_banker(args)
    elif args.cmd == "random":
        s = random_system(args.n, args.m, args.seed)
        if args.save:
            d = {"name": s.name, "description": s.description,
                 "resources": dict(zip(s.resources, s.total)),
                 "processes": {s.processes[i]: {
                     "allocation": {s.resources[r]: s.allocation[i][r] for r in range(s.m) if s.allocation[i][r]},
                     "request": {s.resources[r]: s.request[i][r] for r in range(s.m) if s.request[i][r]},
                     "cost": s.cost[i]} for i in range(s.n)}}
            with open(args.save, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=2)
            print(f"Saved scenario to {args.save}")
        analyze(s, plot=not args.no_plot)
    elif args.cmd == "experiment":
        cmd_experiment(args)


if __name__ == "__main__":
    main()
