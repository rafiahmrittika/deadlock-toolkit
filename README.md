# Deadlock Detection, Avoidance and Recovery Toolkit

A toolkit that **detects**, **avoids**, **recovers from** and **helps prevent** deadlock, then measures how well each approach works with simulation experiments.

## What it does

| Part | Description |
|---|---|
| **Detect** | Finds deadlocked processes for single and multiple-instance resources and shows the exact circular wait. |
| **Avoid** | Banker's algorithm: safety check, safe sequence, and grant or deny for each request. |
| **Recover** | Finds the minimum-cost set of processes to terminate using branch and bound, and compares it with three greedy strategies. |
| **Prevent** | Checks whether a global resource ordering can break circular wait for a workload. |
| **Visualize** | Draws the Resource Allocation Graph and Wait-For Graph, with the deadlock in red. |
| **Experiment** | Simulates thousands of random workloads to compare policies and recovery strategies. |

![Greedy trap example](output/greedy_trap.png)

## Limitations
1. It is a simulation.It models an operating system with data and does not control real processes.
2. The random workloads are deliberately contention-heavy, so the results compare methods rather than measure how often deadlock happens in real systems.
3. Termination costs are random numbers from 1 to 10, and recovery only terminates processes (no preemption or rollback).

##Video Link: https://drive.google.com/file/d/1s1aSRQrtVQ03F5Wq6r3KQqAaZougTzI5/view?usp=drive_link
