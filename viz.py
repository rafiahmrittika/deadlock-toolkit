"""
viz.py - draws the Resource Allocation Graph and the Wait-For Graph.
Requires matplotlib only:  pip install matplotlib
"""
from __future__ import annotations

import math

import matplotlib
matplotlib.use("Agg")                      # no window needed; saves PNG files
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch

from core import detect, find_cycle, wait_for_edges

RED, BLUE, GRAY, GREEN = "#d62728", "#1f77b4", "#8c8c8c", "#2ca02c"


def _arrow(ax, a, b, color, style="-", rad=0.18, lw=1.8, shrink=20, label=None):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=16,
                                 linestyle=style, color=color, linewidth=lw,
                                 connectionstyle=f"arc3,rad={rad}",
                                 shrinkA=shrink, shrinkB=shrink, zorder=1))
    if label:
        # put the label on the curve itself (midpoint of the quadratic Bezier)
        dx, dy = b[0] - a[0], b[1] - a[1]
        mx = (a[0] + b[0]) / 2 + 0.5 * rad * dy
        my = (a[1] + b[1]) / 2 - 0.5 * rad * dx
        ax.text(mx, my, label, fontsize=9, color=color, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85),
                zorder=3)


def _draw_rag(ax, s, dead):
    pp = {i: ((k + 0.5) / s.n, 0.78) for k, i in enumerate(range(s.n))}
    rp = {r: ((k + 0.5) / s.m, 0.22) for k, r in enumerate(range(s.m))}
    for i in range(s.n):
        for r in range(s.m):
            if s.allocation[i][r] > 0:     # resource -> process (assignment edge)
                _arrow(ax, rp[r], pp[i], RED if i in dead else GRAY,
                       label=str(s.allocation[i][r]) if s.allocation[i][r] > 1 else None)
            if s.request[i][r] > 0:        # process -> resource (request edge)
                _arrow(ax, pp[i], rp[r], RED if i in dead else BLUE, style="--",
                       label=str(s.request[i][r]) if s.request[i][r] > 1 else None)
    for i, (x, y) in pp.items():
        ax.scatter(x, y, s=1500, c="#ffd9d9" if i in dead else "#d9ecff",
                   edgecolors=RED if i in dead else BLUE, linewidths=2, zorder=2)
        ax.text(x, y, s.processes[i], ha="center", va="center", fontsize=9, zorder=4)
    for r, (x, y) in rp.items():
        ax.scatter(x, y, s=1500, marker="s", c="#f2f2f2", edgecolors="black",
                   linewidths=1.5, zorder=2)
        ax.text(x, y, f"{s.resources[r]}\n({s.total[r]})", ha="center", va="center",
                fontsize=8, zorder=4)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title("Resource Allocation Graph  (square label = total instances)")
    ax.legend(handles=[
        Line2D([0], [0], color=GRAY, lw=2, label="assigned (resource -> process)"),
        Line2D([0], [0], color=BLUE, lw=2, ls="--", label="requested (process -> resource)"),
        Line2D([0], [0], color=RED, lw=2, label="involved in deadlock")],
        loc="lower center", fontsize=8, frameon=False, ncol=1,
        bbox_to_anchor=(0.5, -0.12))


def _draw_wfg(ax, s, dead):
    pos = {i: (math.cos(2 * math.pi * k / s.n + math.pi / 2),
               math.sin(2 * math.pi * k / s.n + math.pi / 2))
           for k, i in enumerate(range(s.n))}
    edges = wait_for_edges(s)
    cyc = find_cycle(sorted(dead), wait_for_edges(s, sorted(dead))) if dead else []
    cyc_set = {(a, b) for a, b, _ in cyc}
    for (i, j, r) in edges:
        hot = (i, j) in cyc_set
        _arrow(ax, pos[i], pos[j], RED if hot else GRAY, lw=3 if hot else 1.4,
               rad=0.25, shrink=22, label=s.resources[r])
    for i, (x, y) in pos.items():
        ax.scatter(x, y, s=1500, c="#ffd9d9" if i in dead else "#d9f2d9",
                   edgecolors=RED if i in dead else GREEN, linewidths=2, zorder=2)
        ax.text(x, y, s.processes[i], ha="center", va="center", fontsize=9, zorder=4)
    ax.set_xlim(-1.5, 1.5)
    ax.set_ylim(-1.5, 1.5)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Wait-For Graph  (A -> B: A waits for a resource B holds)")


def draw_scenario(s, outfile: str) -> str:
    det = detect(s)
    dead = set(det.deadlocked)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(15, 6.5))
    _draw_rag(a1, s, dead)
    _draw_wfg(a2, s, dead)
    verdict = ("DEADLOCK: " + ", ".join(s.processes[i] for i in sorted(dead))
               if dead else "No deadlock")
    fig.suptitle(f"{s.name}  -  {verdict}", fontsize=14, fontweight="bold",
                 color=RED if dead else GREEN)
    fig.tight_layout()
    fig.savefig(outfile, dpi=140)
    plt.close(fig)
    return outfile
