"""Benchmark (M6): run every scheduling algorithm on seeded synthetic workloads.

Concept: Lecture 7, ch. 6 - algorithm evaluation by simulation: generate
workloads, run each algorithm on the same input and compare the criteria.
Everything is driven by random.Random(seed), so the same seed always gives the
same workloads and the same results.
"""

import random

from minios import pcb

PROCESS_COUNT = 50
WORKLOADS = ["cpu-heavy", "interactive", "mixed"]


def make_process(pid, arrival, burst, rng):
    """One PCB with a random priority from 1 (high) to 5 (low)."""
    return pcb.PCB(pid, "P" + str(pid), arrival, burst, rng.randint(1, 5))


def generate_workload(kind, seed, count=PROCESS_COUNT):
    """Make `count` processes for one workload kind. Same (kind, seed) -> same list."""
    # Concept: Lecture 3/7 - CPU-bound jobs have few long bursts, I/O-bound (interactive) jobs many short ones
    if kind not in WORKLOADS:
        raise ValueError("unknown workload " + str(kind))
    rng = random.Random(seed)
    processes = []
    arrival = 0
    for pid in range(1, count + 1):
        if kind == "cpu-heavy":
            burst = rng.randint(20, 60)          # long CPU bursts
            gap = rng.randint(0, 10)
        elif kind == "interactive":
            burst = rng.randint(1, 6)            # many short bursts
            gap = rng.randint(0, 4)
        else:                                    # mixed: 80% short, 20% long
            if rng.random() < 0.8:
                burst = rng.randint(1, 6)
            else:
                burst = rng.randint(30, 80)
            gap = rng.randint(0, 6)
        processes.append(make_process(pid, arrival, burst, rng))
        arrival = arrival + gap                  # next process arrives a bit later
    return processes
