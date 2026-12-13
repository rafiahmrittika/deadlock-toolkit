"""
core.py - Deadlock detection, avoidance, recovery and prevention algorithms.
CSE 323 - Operating System Design

Data model (matrix form, same notation as Silberschatz):
    total[r]          total instances of resource type r
    allocation[i][r]  instances of r currently HELD by process i
    request[i][r]     instances of r process i is WAITING for right now
    maximum[i][r]     maximum instances of r process i may ever need (Banker's)
    cost[i]           penalty for killing process i (priority / lost work)
    available[r]      total[r] - sum_i allocation[i][r]
"""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field
from itertools import combinations


# ----------------------------------------------------------------------------
# Data model
# ----------------------------------------------------------------------------
@dataclass
class System:
    name: str
    processes: list
    resources: list
    total: list
    allocation: list
    request: list
    maximum: list
    cost: list
    description: str = ""

    @property
    def n(self) -> int:
        return len(self.processes)

    @property
    def m(self) -> int:
        return len(self.resources)

    def available(self) -> list:
        return [self.total[r] - sum(self.allocation[i][r] for i in range(self.n))
                for r in range(self.m)]

    def need(self) -> list:
        return [[self.maximum[i][r] - self.allocation[i][r] for r in range(self.m)]
                for i in range(self.n)]


def validate(s: System) -> None:
    if any(a < 0 for a in s.available()):
        raise ValueError("Invalid system: allocated more instances than exist.")
    for i in range(s.n):
        for r in range(s.m):
            if min(s.allocation[i][r], s.request[i][r], s.maximum[i][r]) < 0:
                raise ValueError("Negative value in matrix.")
            if s.maximum[i][r] < s.allocation[i][r]:
                raise ValueError(f"{s.processes[i]}: max < allocation for {s.resources[r]}")


def system_from_dict(d: dict) -> System:
    resources = list(d["resources"].keys())
    total = [int(d["resources"][r]) for r in resources]
    ridx = {r: k for k, r in enumerate(resources)}

    def vec(spec):
        v = [0] * len(resources)
        for r, k in (spec or {}).items():
            if r not in ridx:
                raise ValueError(f"Unknown resource '{r}'")
            v[ridx[r]] = int(k)
        return v

    processes = list(d["processes"].keys())
    alloc, req, mx, cost = [], [], [], []
    for p in processes:
        info = d["processes"][p]
        a, q = vec(info.get("allocation")), vec(info.get("request"))
        alloc.append(a)
        req.append(q)
        # if no explicit max is given, assume max = what it holds + what it wants
        mx.append(vec(info["max"]) if "max" in info
                  else [a[k] + q[k] for k in range(len(resources))])
        cost.append(float(info.get("cost", 1)))
    s = System(d.get("name", "unnamed"), processes, resources, total,
               alloc, req, mx, cost, d.get("description", ""))
    validate(s)
    return s


def load_system(path: str) -> System:
    with open(path, encoding="utf-8") as f:
        return system_from_dict(json.load(f))


def random_system(n: int, m: int, seed: int | None = None) -> System:
    """Random scenario for quick experiments from the command line."""
    rng = random.Random(seed)
    total = [rng.randint(1, 3) for _ in range(m)]
    alloc = [[0] * m for _ in range(n)]
    for r in range(m):
        for _ in range(total[r]):
            if rng.random() < 0.85:
                alloc[rng.randrange(n)][r] += 1
    req = [[0] * m for _ in range(n)]
    for i in range(n):
        for r in rng.sample(range(m), k=rng.randint(0, min(2, m))):
            req[i][r] = rng.randint(1, total[r])
    mx = [[alloc[i][r] + req[i][r] for r in range(m)] for i in range(n)]
    return System(f"random_n{n}_m{m}_seed{seed}",
                  [f"P{i + 1}" for i in range(n)], [f"R{r + 1}" for r in range(m)],
                  total, alloc, req, mx, [float(rng.randint(1, 10)) for _ in range(n)],
                  "Randomly generated scenario")


# ----------------------------------------------------------------------------
# 1. DETECTION   (O(m * n^2))
# ----------------------------------------------------------------------------
@dataclass
class Detection:
    deadlocked: list          # indices of processes that can never finish
    order: list               # order in which the other processes can finish

    @property
    def has_deadlock(self) -> bool:
        return bool(self.deadlocked)


def detect(s: System, removed=()) -> Detection:
    """
    Deadlock detection for multiple-instance resources.
    Repeatedly let any process whose request can be satisfied run to completion
    (it then releases everything it holds). Whoever is left over is deadlocked.
    'removed' = processes that were killed (their resources are released).
    """
    removed = set(removed)
    work = s.available()
    for i in removed:
        for r in range(s.m):
            work[r] += s.allocation[i][r]
    remaining = [i for i in range(s.n) if i not in removed]
    order = []
    changed = True
    while changed:
        changed = False
        for i in list(remaining):
            if all(s.request[i][r] <= work[r] for r in range(s.m)):
                for r in range(s.m):
                    work[r] += s.allocation[i][r]
                remaining.remove(i)
                order.append(i)
                changed = True
    return Detection(deadlocked=remaining, order=order)


def wait_for_edges(s: System, nodes=None) -> list:
    """Edges (i, j, r): process i waits for resource r which process j holds."""
    nodes = range(s.n) if nodes is None else nodes
    edges = []
    for i in nodes:
        for r in range(s.m):
            if s.request[i][r] > 0:
                for j in nodes:
                    if j != i and s.allocation[j][r] > 0:
                        edges.append((i, j, r))
    return edges


def find_cycle(nodes, edges) -> list:
    """Depth-first search; returns the edges of one cycle, or [] if none."""
    adj = {i: [] for i in nodes}
    for (i, j, r) in edges:
        if i in adj and j in adj:
            adj[i].append((j, r))
    color = {i: 0 for i in nodes}      # 0 = new, 1 = on current path, 2 = done
    path = []

    def dfs(u):
        color[u] = 1
        for v, r in adj[u]:
            path.append((u, v, r))
            if color[v] == 1:
                k = next(x for x, e in enumerate(path) if e[0] == v)
                return path[k:]
            if color[v] == 0:
                found = dfs(v)
                if found:
                    return found
            path.pop()
        color[u] = 2
        return None

    for start in nodes:
        if color[start] == 0:
            found = dfs(start)
            if found:
                return list(found)
    return []


def coffman_conditions(s: System) -> dict:
    det = detect(s)
    dead = det.deadlocked
    cycle = find_cycle(dead, wait_for_edges(s, dead)) if dead else []
    hold_wait = any(any(s.allocation[i]) and any(s.request[i]) for i in range(s.n))
    return {
        "mutual_exclusion": True,       # resources are non-shareable (assumed)
        "hold_and_wait": hold_wait,
        "no_preemption": True,          # resources are only released voluntarily
        "circular_wait": bool(cycle),
    }


# ----------------------------------------------------------------------------
# 2. AVOIDANCE: Banker's algorithm
# ----------------------------------------------------------------------------
def is_safe(avail, alloc, need):
    """Safety algorithm. Returns (is_safe, safe_sequence_as_indices)."""
    n, m = len(alloc), len(avail)
    work = list(avail)
    done = [False] * n
    seq = []
    progress = True
    while progress:
        progress = False
        for i in range(n):
            if not done[i] and all(need[i][r] <= work[r] for r in range(m)):
                for r in range(m):
                    work[r] += alloc[i][r]
                done[i] = True
                seq.append(i)
                progress = True
    return all(done), seq


def check_safety(s: System):
    return is_safe(s.available(), s.allocation, s.need())


def request_resources(s: System, p: int, req: list):
    """
    Banker's resource-request algorithm.
    Returns (granted, message, safe_sequence).
    """
    need = s.need()
    avail = s.available()
    if any(req[r] > need[p][r] for r in range(s.m)):
        return False, f"{s.processes[p]} exceeded its maximum claim.", []
    if any(req[r] > avail[r] for r in range(s.m)):
        return False, f"Not enough free instances: {s.processes[p]} must wait.", []
    new_avail = [avail[r] - req[r] for r in range(s.m)]
    new_alloc = [row[:] for row in s.allocation]
    new_need = [row[:] for row in need]
    for r in range(s.m):
        new_alloc[p][r] += req[r]
        new_need[p][r] -= req[r]
    safe, seq = is_safe(new_avail, new_alloc, new_need)
    if safe:
        return True, "Request can be GRANTED: the resulting state is safe.", seq
    return False, "Request DENIED: granting it would lead to an UNSAFE state.", []


# ----------------------------------------------------------------------------
# 3. RECOVERY: choose which processes to kill (minimum total cost)
# ----------------------------------------------------------------------------
@dataclass
class Plan:
    strategy: str
    victims: list
    cost: float
    runtime_ms: float
    resolved: bool
    explored: int = 0          # search nodes (optimal / brute force only)


def _candidates(s: System, det: Detection) -> list:
    # only a deadlocked process that HOLDS something can free anything by dying
    return [i for i in det.deadlocked if any(s.allocation[i])]


_GREEDY_KEYS = {
    "lowest_cost":    lambda s: (lambda i: (s.cost[i], -sum(s.allocation[i]))),
    "most_resources": lambda s: (lambda i: (-sum(s.allocation[i]), s.cost[i])),
    "cost_benefit":   lambda s: (lambda i: (s.cost[i] / max(1, sum(s.allocation[i])), s.cost[i])),
}
GREEDY_STRATEGIES = list(_GREEDY_KEYS)


def recover_greedy(s: System, strategy: str) -> Plan:
    t0 = time.perf_counter()
    key = _GREEDY_KEYS[strategy](s)
    victims = []
    while True:
        det = detect(s, victims)
        if not det.deadlocked:
            break
        cands = _candidates(s, det)
        if not cands:
            break
        victims.append(min(cands, key=key))
    det = detect(s, victims)
    return Plan(strategy, victims, sum(s.cost[i] for i in victims),
                (time.perf_counter() - t0) * 1000, not det.has_deadlock)


def recover_optimal(s: System, max_candidates: int = 22) -> Plan:
    """
    Branch-and-bound search for the MINIMUM-COST set of victims.
      - Only deadlocked processes holding resources are candidates.
      - Upper bound starts from the best greedy answer.
      - A branch is cut as soon as its cost >= the best known cost.
      - Killing more processes never makes things worse, so a branch stops
        growing as soon as it resolves the deadlock.
    Falls back to the best greedy answer if there are too many candidates.
    """
    t0 = time.perf_counter()
    det = detect(s)
    cands = _candidates(s, det)
    greedy = [recover_greedy(s, g) for g in GREEDY_STRATEGIES]
    best = min(greedy, key=lambda p: p.cost)
    best_cost, best_set = best.cost, list(best.victims)
    if not det.has_deadlock:
        return Plan("optimal", [], 0.0, 0.0, True)
    if len(cands) > max_candidates:
        return Plan("optimal(fallback:greedy)", best_set, best_cost,
                    (time.perf_counter() - t0) * 1000, best.resolved)

    cands.sort(key=lambda i: s.cost[i] / max(1, sum(s.allocation[i])))
    explored = 0

    def search(idx, chosen, cost):
        nonlocal best_cost, best_set, explored
        explored += 1
        if cost >= best_cost - 1e-12:
            return
        if chosen and not detect(s, chosen).has_deadlock:
            best_cost, best_set = cost, list(chosen)
            return
        if idx == len(cands):
            return
        chosen.append(cands[idx])                       # branch 1: kill it
        search(idx + 1, chosen, cost + s.cost[cands[idx]])
        chosen.pop()
        search(idx + 1, chosen, cost)                   # branch 2: keep it

    search(0, [], 0.0)
    resolved = not detect(s, best_set).has_deadlock
    return Plan("optimal", best_set, best_cost,
                (time.perf_counter() - t0) * 1000, resolved, explored)


def recover_bruteforce(s: System) -> Plan:
    """Try EVERY subset of candidates (used only to benchmark branch & bound)."""
    t0 = time.perf_counter()
    det = detect(s)
    cands = _candidates(s, det)
    best_cost, best_set, explored = float("inf"), [], 0
    if not det.has_deadlock:
        return Plan("bruteforce", [], 0.0, 0.0, True)
    for k in range(1, len(cands) + 1):
        for subset in combinations(cands, k):
            explored += 1
            c = sum(s.cost[i] for i in subset)
            if c < best_cost and not detect(s, subset).has_deadlock:
                best_cost, best_set = c, list(subset)
    return Plan("bruteforce", best_set, best_cost,
                (time.perf_counter() - t0) * 1000, True, explored)


# ----------------------------------------------------------------------------
# 4. PREVENTION ADVISOR: can a global resource ordering break circular wait?
# ----------------------------------------------------------------------------
def resource_order_advice(s: System) -> dict:
    """
    Build the 'resource order graph': an edge r -> q means some process holds r
    while it wants q (now or later, using the max claim). If this graph has no
    cycle, numbering resources in topological order and forcing every process
    to request in increasing order makes circular wait impossible.
    """
    need = s.need()
    edges = {}
    for i in range(s.n):
        holds = [r for r in range(s.m) if s.allocation[i][r] > 0]
        wants = [q for q in range(s.m) if s.request[i][q] > 0 or need[i][q] > 0]
        for r in holds:
            for q in wants:
                if r != q:
                    edges.setdefault((r, q), i)
    elist = [(r, q, p) for (r, q), p in edges.items()]
    cycle = find_cycle(list(range(s.m)), elist)
    if cycle:
        return {"possible": False, "order": [],
                "cycle": [(s.resources[a], s.resources[b], s.processes[p])
                          for a, b, p in cycle]}
    indeg = {r: 0 for r in range(s.m)}
    for (r, q, _p) in elist:
        indeg[q] += 1
    ready = sorted(r for r in indeg if indeg[r] == 0)
    order = []
    while ready:
        r = ready.pop(0)
        order.append(r)
        for (a, b, _p) in elist:
            if a == r:
                indeg[b] -= 1
                if indeg[b] == 0:
                    ready.append(b)
    return {"possible": True, "order": [s.resources[r] for r in order], "cycle": []}
