"""Benchmark (M6): run every scheduling algorithm on seeded synthetic workloads.

Concept: Lecture 7, ch. 6 - algorithm evaluation by simulation: generate
workloads, run each algorithm on the same input and compare the criteria.
Everything is driven by random.Random(seed), so the same seed always gives the
same workloads and the same results.
"""

import csv
import os
import random

from minios import pcb
from minios import scheduler

PROCESS_COUNT = 50
WORKLOADS = ["cpu-heavy", "interactive", "mixed"]
QUANTA = [1, 2, 4, 8, 16]
CSV_COLUMNS = ["workload", "seed", "algo", "quantum", "avg_wt", "avg_tat", "avg_rt",
               "cpu_util", "throughput", "switches"]
# Stretch: fairness and Little's formula go to a second file, so bench.csv keeps the brief's columns.
FAIRNESS_COLUMNS = ["workload", "seed", "algo", "quantum", "max_wt", "jain", "little_l", "lambda_w"]


def make_process(pid, arrival, burst, rng):
    """One PCB with a random priority from 1 (high) to 5 (low)."""
    return pcb.PCB(pid, "P" + str(pid), arrival, burst, rng.randint(1, 5))


def generate_workload(kind, seed, count=PROCESS_COUNT):
    """Make `count` processes for one workload kind. Same (kind, seed) -> same list."""
    # Concept: Lecture 3/7 - CPU-bound jobs have few long bursts, I/O-bound (interactive) jobs many short ones
    if kind not in WORKLOADS:
        raise ValueError("unknown workload " + str(kind))
    rng = random.Random(seed)
    # Gaps between arrivals are chosen so the offered load is about 1.2
    # (mean burst / mean gap): a busy shared server where a queue builds up.
    processes = []
    arrival = 0
    for pid in range(1, count + 1):
        if kind == "cpu-heavy":
            burst = rng.randint(20, 60)          # long CPU bursts
            gap = rng.randint(0, 66)             # mean burst 40, mean gap 33
        elif kind == "interactive":
            burst = rng.randint(1, 6)            # many short bursts
            gap = rng.randint(0, 6)              # mean burst 3.5, mean gap 3
        else:                                    # mixed: 80% short, 20% long
            if rng.random() < 0.8:
                burst = rng.randint(1, 6)
            else:
                burst = rng.randint(30, 80)
            gap = rng.randint(0, 23)             # mean burst about 13.8, mean gap 11.5
        processes.append(make_process(pid, arrival, burst, rng))
        arrival = arrival + gap                  # next process arrives a bit later
    return processes


def result_row(kind, seed, result):
    """One bench.csv row for one scheduling run. quantum is empty for non-RR algorithms."""
    quantum = ""
    if result.algorithm == "rr":
        quantum = result.quantum
    return [kind, seed, result.algorithm, quantum,
            round(result.average(result.waiting), 3),
            round(result.average(result.turnaround), 3),
            round(result.average(result.response), 3),
            round(result.cpu_utilization(), 3),
            round(result.throughput(), 4),
            result.switches]


def fairness_row(kind, seed, result):
    """One fairness.csv row: max waiting time, Jain's index and both sides of Little's formula."""
    quantum = ""
    if result.algorithm == "rr":
        quantum = result.quantum
    length, arrival_rate, wait = result.little()
    return [kind, seed, result.algorithm, quantum, result.max_waiting(),
            round(result.jain_index(), 4), round(length, 4), round(arrival_rate * wait, 4)]


def write_rows(path, columns, rows):
    folder = os.path.dirname(path)
    if folder != "":
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")   # LF on every OS, as git stores it
        writer.writerow(columns)
        for row in rows:
            writer.writerow(row)


def run_bench(seed_count=10, base_seed=1, csv_path=None, fairness_path=None):
    """Every algorithm on every workload for seed_count seeds, plus an RR quantum sweep."""
    # Concept: Lecture 7, ch. 6 - algorithm evaluation (simulation of many workloads, same input for every algorithm)
    rows = []
    fairness_rows = []
    for kind in WORKLOADS:
        for seed in range(base_seed, base_seed + seed_count):
            processes = generate_workload(kind, seed)
            results = []
            for algorithm in ["fcfs", "sjf", "srtf", "priority"]:
                results.append(scheduler.schedule(processes, algorithm))
            for quantum in QUANTA:
                results.append(scheduler.schedule(processes, "rr", quantum))
            for result in results:
                rows.append(result_row(kind, seed, result))
                fairness_rows.append(fairness_row(kind, seed, result))
    if csv_path is not None:
        write_rows(csv_path, CSV_COLUMNS, rows)
    if fairness_path is not None:
        write_rows(fairness_path, FAIRNESS_COLUMNS, fairness_rows)
    return rows


def summary_lines(rows):
    """Mean AVG_WT across seeds for each workload (rows) and algorithm (columns)."""
    # Concept: Lecture 7, ch. 6 - comparing algorithms on the waiting-time criterion
    columns = ["fcfs", "sjf", "srtf", "priority"]
    for quantum in QUANTA:
        columns.append("rr" + str(quantum))
    header = "MEAN AVG_WT".ljust(13)
    for name in columns:
        header = header + name.rjust(9)
    lines = [header]
    for kind in WORKLOADS:
        line = kind.ljust(13)
        for name in columns:
            total = 0.0
            count = 0
            for row in rows:
                label = row[2]
                if label == "rr":
                    label = "rr" + str(row[3])
                if row[0] == kind and label == name:
                    total = total + row[4]
                    count = count + 1
            line = line + "{:9.2f}".format(total / count)
        lines.append(line)
    return lines
