# MiniOS

MiniOS is a command-line simulator of core operating-system subsystems, built for the
CS 225 Operating Systems semester project. It covers processes, CPU scheduling,
synchronization, deadlocks and memory management, and includes a small experiment that
checks the simulator against the real Linux kernel.

## How to run

```
python3 -m minios                                   # interactive shell
python3 -m minios --script commands.txt --seed 42   # run commands from a file
python3 -m pytest -q                                # run the test suite
```

Requirements: Ubuntu 22.04/24.04, Python 3.10+. The core uses only the Python standard
library. `pandas` and `matplotlib` are needed only for `analysis.py`.

## Command list (planned)

| Module | Commands |
|---|---|
| M0 Shell and PCB | `help`, `load <file>`, `ps`, `spawn <name> <arrival> <burst> <priority>`, `kill <pid>`, `reset`, `exit` |
| M1 Scheduler | `sched <fcfs\|sjf\|srtf\|rr\|priority> [quantum]` |
| M2 Synchronization | `sync <race\|bounded-buffer\|philosophers> [threads] [seconds]` |
| M3 Deadlock | `bankers <file>`, `request <pid> <r1 r2 ...>` |
| M4 Memory | `mem init <KB>`, `malloc <pid> <KB> <first\|best\|worst>`, `free <pid>`, `mem`, `pagesize <bytes>`, `pagetable <pid> <f0 f1 ...>`, `translate <pid> <logical>` |
| M5 Ubuntu probe | `probe` |
| M6 Benchmark | `bench` |

## Repository layout

```
minios/      the simulator package (shell, PCB, scheduler, sync, banker, memory, probe, bench)
analysis.py  plots from results/bench.csv
tests/       automated tests (pytest)
workloads/   sample.csv, bankers.txt, secret.csv
results/     bench.csv, probe.csv, system.txt, plots/
```

## Task split

| Module | Owner |
|---|---|
| M0 Shell and process table | (to fill in) |
| M1 CPU scheduler | (to fill in) |
| M2 Synchronization lab | (to fill in) |
| M3 Banker's algorithm | (to fill in) |
| M4 Memory management | (to fill in) |
| M5 Ubuntu probe | (to fill in) |
| M6 Benchmark and analysis | (to fill in) |

## Known limitations

To be completed as the project progresses.
