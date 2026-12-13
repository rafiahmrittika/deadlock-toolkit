# Deadlock Detection, Avoidance and Recovery Toolkit

A toolkit that detects, avoids, recovers from and helps prevent deadlock, then measures how well each approach works with simulation experiments.

## What it does
 
1.Detect: Finds deadlocked processes for single and multiple-instance resources and shows the exact circular wait. 
2.Avoid: Banker's algorithm: safety check, safe sequence, and grant or deny for each request. 
3.Recover: Finds the minimum-cost set of processes to terminate using branch and bound, and compares it with three greedy strategies. 
4.Prevent: Checks whether a global resource ordering can break circular wait for a workload. 
5.Visualize: Draws the Resource Allocation Graph and Wait-For Graph, with the deadlock in red. 
6.Experiment: Simulates thousands of random workloads to compare policies and recovery strategies. 

## Limitations
1. It is a simulation.It models an operating system with data and does not control real processes.
2. The random workloads are deliberately contention-heavy, so the results compare methods rather than measure how often deadlock happens in real systems.
3. Termination costs are random numbers from 1 to 10, and recovery only terminates processes (no preemption or rollback).
