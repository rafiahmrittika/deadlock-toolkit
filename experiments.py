"""
experiments.py - Monte-Carlo experiments for the report (CO2 "analyze the data").

Experiment 1: How often does deadlock happen under three resource policies?
    none     : grant any request that fits in the free resources (no control)
    banker   : Banker's avoidance (grant only if the new state stays safe)
    ordering : prevention - every process requests resources in increasing order
Experiment 2: When deadlock DOES happen, which recovery strategy is cheapest?
    greedy (3 variants) vs OPTIMAL (branch & bound) vs brute force (timing only)

Usage:  python main.py experiment [--quick]
"""
from __future__ import annotations

import csv
import os
import random
import statistics

from core import (GREEDY_STRATEGIES, System, is_safe, recover_bruteforce,
                  recover_greedy, recover_optimal)

POLICIES = ["none", "banker", "ordering"]
POLICY_LABEL = {"none": "No control", "banker": "Banker's avoidance",
                "ordering": "Resource ordering (prevention)"}


# ----------------------------------------------------------------------------
# Workload simulation
# ----------------------------------------------------------------------------
def make_workload(n, m, rng):
    totals = [rng.randint(2, 4) for _ in range(m)]
    claims = []
    for _ in range(n):
        row = [rng.randint(0, totals[r]) for r in range(m)]
        if sum(row) == 0:
            row[rng.randrange(m)] = 1
        claims.append(row)
    works = [rng.randint(1, 3) for _ in range(n)]      # rounds of work after acquiring
    return totals, claims, works


def simulate(n, m, policy, seed, max_rounds=2000):
    """
    Each process acquires its resource units ONE AT A TIME, works for a few
    rounds, then releases everything. Returns a dict with the outcome; if the
    run stalls forever, the stalled state is returned as a System.
    """
    rng = random.Random(seed)
    totals, claims, works = make_workload(n, m, rng)
    seqs = []                              # list of (resource type, amount) requests
    for i in range(n):
        if policy == "ordering":
            # prevention: ask for ALL units of a type at once, types in ascending order
            seqs.append([(r, claims[i][r]) for r in range(m) if claims[i][r] > 0])
        else:
            units = [(r, 1) for r in range(m) for _ in range(claims[i][r])]
            rng.shuffle(units)             # one unit at a time, random order
            seqs.append(units)

    avail = list(totals)
    alloc = [[0] * m for _ in range(n)]
    idx = [0] * n
    work_left = [None] * n                 # None = still acquiring
    done = [False] * n
    blocked = 0
    safety_checks = 0

    for rnd in range(1, max_rounds + 1):
        progress = False
        order = list(range(n))
        rng.shuffle(order)
        for i in order:
            if done[i]:
                continue
            if work_left[i] is not None:               # working
                work_left[i] -= 1
                progress = True
                if work_left[i] <= 0:                  # finished: release all
                    for r in range(m):
                        avail[r] += alloc[i][r]
                        alloc[i][r] = 0
                    done[i] = True
                continue
            if idx[i] == len(seqs[i]):                 # nothing (more) to acquire
                work_left[i] = works[i]
                progress = True
                continue
            r, amt = seqs[i][idx[i]]
            ok = avail[r] >= amt
            if ok and policy == "banker":
                safety_checks += 1
                avail2 = list(avail)
                avail2[r] -= amt
                alloc2 = [row[:] for row in alloc]
                alloc2[i][r] += amt
                need2 = [[claims[k][q] - alloc2[k][q] for q in range(m)] for k in range(n)]
                ok = is_safe(avail2, alloc2, need2)[0]
            if ok:
                avail[r] -= amt
                alloc[i][r] += amt
                idx[i] += 1
                progress = True
                if idx[i] == len(seqs[i]):
                    work_left[i] = works[i]
            else:
                blocked += 1
        if all(done):
            return {"deadlock": False, "rounds": rnd, "blocked": blocked,
                    "checks": safety_checks, "state": None}
        if not progress:                                # nobody can ever move again
            live = [i for i in range(n) if not done[i]]
            req = [[0] * m for _ in live]
            for k, i in enumerate(live):
                r_, amt_ = seqs[i][idx[i]]
                req[k][r_] = amt_
            state = System(f"stalled_seed{seed}", [f"P{i + 1}" for i in live],
                           [f"R{r + 1}" for r in range(m)], totals,
                           [alloc[i][:] for i in live], req,
                           [claims[i][:] for i in live],
                           [float(rng.randint(1, 10)) for _ in live],
                           "State captured from a stalled simulation")
            return {"deadlock": True, "rounds": rnd, "blocked": blocked,
                    "checks": safety_checks, "state": state}
    return {"deadlock": True, "rounds": max_rounds, "blocked": blocked,
            "checks": safety_checks, "state": None}


# ----------------------------------------------------------------------------
# Experiment 1
# ----------------------------------------------------------------------------
def experiment_policies(outdir, trials, n_values, m=3):
    rows, captured = [], []
    for n in n_values:
        for pol in POLICIES:
            dl, rounds, blocked = 0, [], []
            for t in range(trials):
                res = simulate(n, m, pol, seed=n * 100000 + t)
                if res["deadlock"]:
                    dl += 1
                    if pol == "none" and res["state"] is not None and n >= 3:
                        captured.append(res["state"])
                else:
                    rounds.append(res["rounds"])
                    blocked.append(res["blocked"])
            rows.append({
                "processes": n, "policy": pol, "trials": trials,
                "deadlock_pct": 100.0 * dl / trials,
                "avg_rounds": statistics.mean(rounds) if rounds else float("nan"),
                "avg_blocked_attempts": statistics.mean(blocked) if blocked else float("nan"),
            })
            print(f"  n={n:2d}  {pol:9s}  deadlock {100.0 * dl / trials:5.1f}%  "
                  f"avg completion {rows[-1]['avg_rounds']:.1f} rounds")
    path = os.path.join(outdir, "exp1_policies.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows, captured


# ----------------------------------------------------------------------------
# Experiment 2
# ----------------------------------------------------------------------------
def experiment_recovery(outdir, states, brute_limit=10):
    rows = []
    verified = 0
    for st in states:
        opt = recover_optimal(st)
        row = {"processes": st.n, "optimal_cost": opt.cost,
               "optimal_kills": len(opt.victims)}
        for g in GREEDY_STRATEGIES:
            p = recover_greedy(st, g)
            row[g + "_cost"] = p.cost
            row[g + "_kills"] = len(p.victims)
        rows.append(row)
        if sum(1 for i in range(st.n) if any(st.allocation[i])) <= brute_limit:
            bf = recover_bruteforce(st)            # correctness check
            assert abs(bf.cost - opt.cost) < 1e-9, "B&B must match brute force!"
            verified += 1
    path = os.path.join(outdir, "exp2_recovery.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    names = GREEDY_STRATEGIES + ["optimal"]
    summary = {}
    for nm in names:
        costs = [r[nm + "_cost"] for r in rows]
        kills = [r[nm + "_kills"] for r in rows]
        is_opt = [abs(r[nm + "_cost"] - r["optimal_cost"]) < 1e-9 for r in rows]
        summary[nm] = {"avg_cost": statistics.mean(costs),
                       "avg_kills": statistics.mean(kills),
                       "pct_optimal": 100.0 * sum(is_opt) / len(rows)}
    return summary, verified


def experiment_scalability(outdir, sizes, per_size, brute_limit=13, m=8):
    """Branch & bound vs brute force on LARGER deadlocks (many candidates)."""
    rows = []
    for n in sizes:
        got, seed = 0, 0
        while got < per_size and seed < 4000:
            seed += 1
            res = simulate(n, m, "none", seed=900000 + n * 5000 + seed)
            st = res["state"]
            if st is None:
                continue
            cands = sum(1 for i in range(st.n) if any(st.allocation[i]))
            if cands < n - 2:                   # want big deadlocked sets
                continue
            opt = recover_optimal(st)
            row = {"candidates": cands, "bb_ms": opt.runtime_ms,
                   "bb_nodes": opt.explored, "cost": opt.cost,
                   "bf_ms": float("nan"), "bf_nodes": float("nan")}
            if cands <= brute_limit:
                bf = recover_bruteforce(st)
                assert abs(bf.cost - opt.cost) < 1e-9
                row["bf_ms"], row["bf_nodes"] = bf.runtime_ms, bf.explored
            rows.append(row)
            got += 1
    path = os.path.join(outdir, "exp3_scalability.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows


# ----------------------------------------------------------------------------
# Plots
# ----------------------------------------------------------------------------
def make_plots(outdir, rows, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ns = sorted({r["processes"] for r in rows})
    style = {"none": ("#d62728", "o"), "banker": ("#1f77b4", "s"), "ordering": ("#2ca02c", "^")}

    plt.figure(figsize=(7.5, 4.8))
    for pol in POLICIES:
        ys = [next(r["deadlock_pct"] for r in rows if r["processes"] == n and r["policy"] == pol)
              for n in ns]
        plt.plot(ns, ys, marker=style[pol][1], color=style[pol][0], label=POLICY_LABEL[pol])
    plt.xlabel("Number of processes")
    plt.ylabel("Runs that ended in deadlock (%)")
    plt.title("Deadlock frequency by resource-allocation policy")
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, "exp1_deadlock_rate.png"), dpi=150)
    plt.close()

    plt.figure(figsize=(7.5, 4.8))
    for pol in ["banker", "ordering", "none"]:
        ys = [next(r["avg_rounds"] for r in rows if r["processes"] == n and r["policy"] == pol)
              for n in ns]
        plt.plot(ns, ys, marker=style[pol][1], color=style[pol][0], label=POLICY_LABEL[pol])
    plt.xlabel("Number of processes")
    plt.ylabel("Average completion time (rounds), non-deadlocked runs")
    plt.title("Cost of safety: time to finish all processes")
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, "exp1_completion_time.png"), dpi=150)
    plt.close()

    names = list(summary.keys())
    labels = {"lowest_cost": "Greedy:\nlowest cost", "most_resources": "Greedy:\nmost resources",
              "cost_benefit": "Greedy:\ncost/benefit", "optimal": "OPTIMAL\n(branch & bound)"}
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.6))
    colors = ["#9ecae1", "#9ecae1", "#9ecae1", "#2ca02c"]
    ax[0].bar([labels[n] for n in names], [summary[n]["avg_cost"] for n in names], color=colors)
    ax[0].set_ylabel("Average total cost of killed processes")
    ax[0].set_title("Recovery cost (lower is better)")
    for k, n in enumerate(names):
        ax[0].text(k, summary[n]["avg_cost"], f"{summary[n]['avg_cost']:.2f}",
                   ha="center", va="bottom", fontsize=9)
    ax[1].bar([labels[n] for n in names], [summary[n]["pct_optimal"] for n in names], color=colors)
    ax[1].set_ylabel("% of deadlocks where cost = optimal")
    ax[1].set_title("How often each strategy finds the optimum")
    ax[1].set_ylim(0, 105)
    for k, n in enumerate(names):
        ax[1].text(k, summary[n]["pct_optimal"], f"{summary[n]['pct_optimal']:.0f}%",
                   ha="center", va="bottom", fontsize=9)
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, "exp2_recovery_cost.png"), dpi=150)
    plt.close()


def plot_scalability(outdir, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ks = sorted({r["candidates"] for r in rows})

    def avg(key, k):
        v = [r[key] for r in rows if r["candidates"] == k and r[key] == r[key]]
        return statistics.mean(v) if v else None

    plt.figure(figsize=(7.5, 4.8))
    bb = [(k, avg("bb_ms", k)) for k in ks if avg("bb_ms", k) is not None]
    bf = [(k, avg("bf_ms", k)) for k in ks if avg("bf_ms", k) is not None]
    plt.plot(*zip(*bf), marker="o", color="#d62728", label="Brute force (all subsets)")
    plt.plot(*zip(*bb), marker="s", color="#2ca02c", label="Branch & bound (optimal)")
    plt.yscale("log")
    plt.xlabel("Deadlocked processes that hold resources (candidate victims)")
    plt.ylabel("Time to find the optimal victim set (ms, log scale)")
    plt.title("Optimal recovery: branch & bound vs brute force")
    plt.grid(alpha=0.3, which="both")
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, "exp3_scalability.png"), dpi=150)
    plt.close()


def run_all(outdir="output", quick=False):
    os.makedirs(outdir, exist_ok=True)
    trials = 60 if quick else 300
    n_values = [3, 4, 5, 6, 7, 8] if quick else [2, 3, 4, 5, 6, 7, 8, 9, 10]
    print(f"\n=== Experiment 1: allocation policies ({trials} random workloads per point) ===")
    rows, captured = experiment_policies(outdir, trials, n_values)
    print(f"\n=== Experiment 2: recovery strategies on {len(captured)} captured deadlocks ===")
    summary, verified = experiment_recovery(outdir, captured)
    print(f"{'strategy':<16}{'avg cost':>10}{'avg kills':>11}{'% optimal':>11}")
    for nm, v in summary.items():
        print(f"{nm:<16}{v['avg_cost']:>10.2f}{v['avg_kills']:>11.2f}{v['pct_optimal']:>10.0f}%")
    print(f"(optimal answer cross-checked against brute force on {verified} deadlocks: all equal)")

    print("\n=== Experiment 3: branch & bound vs brute force on bigger deadlocks ===")
    sizes = [4, 6, 8, 10, 12] if quick else [4, 6, 8, 10, 11, 12, 13]
    srows = experiment_scalability(outdir, sizes, per_size=3 if quick else 6)
    print(f"{'candidates':>10}{'brute ms':>11}{'B&B ms':>10}{'speed-up':>10}{'brute subsets':>15}{'B&B nodes':>11}")
    for k in sorted({r["candidates"] for r in srows}):
        grp = [r for r in srows if r["candidates"] == k]
        bbm = statistics.mean(r["bb_ms"] for r in grp)
        bbn = statistics.mean(r["bb_nodes"] for r in grp)
        bf = [r for r in grp if r["bf_ms"] == r["bf_ms"]]
        if bf:
            bfm = statistics.mean(r["bf_ms"] for r in bf)
            bfn = statistics.mean(r["bf_nodes"] for r in bf)
            print(f"{k:>10}{bfm:>11.2f}{bbm:>10.2f}{bfm / bbm:>9.1f}x{bfn:>15.0f}{bbn:>11.0f}")
        else:
            print(f"{k:>10}{'(skipped)':>11}{bbm:>10.2f}{'':>10}{'':>15}{bbn:>11.0f}")
    make_plots(outdir, rows, summary)
    plot_scalability(outdir, srows)
    print(f"\nSaved CSVs and graphs in '{outdir}/'")
    return rows, summary, srows
