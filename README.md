# MiniOS

MiniOS is a command-line simulator of core operating-system subsystems, built for the
CS 225 Operating Systems semester project. It covers processes, CPU scheduling,
synchronization, deadlocks and memory management, and includes an experiment that
checks the simulator against the real Linux kernel.

## Install on Ubuntu 22.04 / 24.04

```
sudo apt update
sudo apt install -y python3 python3-pytest python3-pandas python3-matplotlib psmisc util-linux git
git clone https://github.com/Masuminayat/os-project.git
cd os-project
python3 -m pytest -q          # all tests should pass
python3 -m minios             # start the shell
```

The core uses only the Python standard library (Python 3.10+). `pandas` and `matplotlib` are
needed only by `analysis.py`. `probe` needs `taskset` (util-linux) and `pstree` (psmisc).
On Windows the shell, tests, `bench` and `analysis.py` also run (`pip install pytest pandas matplotlib`);
only `probe` needs Linux.

## How to run

```
python3 -m minios                                   # interactive shell (prompt: minios> )
python3 -m minios --script tests/scripts/phase4.txt # run commands from a file, then exit
python3 -m minios --seed 42                         # reproducible random choices (bench, sync)
python3 -m minios probe 5                           # run one command and exit
python3 -m pytest -q                                # run the test suite
python3 -m minios bench && python3 analysis.py      # benchmark, then make the plots
```

In a script file, blank lines and lines starting with `#` are skipped; every other line is
echoed after `minios> ` and run. `exit` stops the script.

Demo scripts in `tests/scripts/`: `viva_demo.txt` (5-minute tour of every module; run it without
`--seed`), `phase2.txt` ... `phase8.txt` (one per build phase), `stretch_*.txt` (one per Stretch
item) and `bonus_animate.txt`.

## Commands

### M0 Shell and process table

| Command | What it does |
|---|---|
| `help` / `help errors` | list all commands / list all ERR codes |
| `load <file>` | load a workload CSV (looks in the current folder, then in `workloads/`); replaces the table |
| `ps` | print the process table (PID, NAME, STATE, ARRIVAL, BURST, REMAINING, PRIORITY, FIRST_RUN, FINISH) |
| `ps --tree` | (Stretch) the parent/child tree, drawn like `pstree` |
| `log [n \| clear]` | (Stretch) state-transition log: creation (load/spawn/fork), every NEW->READY->RUNNING->TERMINATED change of the last `sched` runs with its tick, and kills; `n` = last n entries |
| `fork <pid>` | (Stretch) create a child that duplicates pid (same burst and priority), named `<parent>.<n>` |
| `spawn <name> <arrival> <burst> <priority>` | create a process; its pid is the largest pid + 1 |
| `kill <pid>` | terminate a process and remove it from the table; its children are terminated too (cascading termination) |
| `reset` | clear the process table, the log, Banker's data, memory and page tables |
| `exit` | leave MiniOS |

Workload CSV (header required, lower priority number = higher priority):

```
pid,name,arrival,burst,priority
1,P1,0,5,2
2,P2,1,3,1
```

### M1 CPU scheduler

`sched <fcfs|sjf|srtf|rr|priority|mlfq> [quantum] [--preempt] [--aging N] [--animate]` runs a tick-driven simulation on the loaded
processes. `sjf` and `priority` are non-pre-emptive; `rr` uses quantum 4 if none is given.
Ties go to the earlier arrival, then the lower pid. In RR a process arriving on the tick a
quantum ends joins the queue before the pre-empted process.

```
minios> sched fcfs
GANTT: [0-P1-5] [5-P2-8] [8-P3-16] [16-P4-22]
PID CT TAT WT RT
P1 5 5 0 0
P2 8 7 4 4
P3 16 14 6 6
P4 22 19 13 13
AVG_WT=5.75 AVG_TAT=11.25 AVG_RT=5.75 CPU_UTIL=100.00% THROUGHPUT=0.18 SWITCHES=3
```

Idle time prints as `[a-IDLE-b]` and lowers CPU_UTIL. SWITCHES counts how often the CPU
moves to a different process (starting the first one is not a switch).

Stretch options:

| Command | What it does |
|---|---|
| `sched mlfq` | multilevel feedback queue: Q0 = RR q=4, Q1 = RR q=8, Q2 = FCFS. New processes enter Q0; a process that uses a full quantum drops one queue; a process arriving in a higher queue pre-empts a lower one. Prints an extra `MLFQ FINAL QUEUES:` line. |
| `sched priority --preempt` | pre-emptive priority: a newly arrived process with a smaller priority number takes the CPU at once |
| `sched <algo> ... --fairness` | prints two extra lines after the normal output: `FAIRNESS: MAX_WT=` (worst waiting time and who) `JAIN=` (Jain's index of x = burst / turnaround, 1 = perfectly fair) and `LITTLE: L= LAMBDA= W= LAMBDA*W=` (L measured tick by tick as the average number of processes in the system; checks L = lambda x W) |
| `sched priority [--preempt] --aging N` | aging: every N ticks a process waits in the ready queue, its priority number drops by 1 (min 0). Prints an extra `AGING:` line. `workloads/starve.csv` shows LOW starving (waits 32 ticks) and aging rescuing it (`--aging 2`: 20 ticks). |

Bonus: `sched <algo> [options] --animate` first runs the normal simulation, then replays it
as a live Gantt chart, one column per tick (`#` running, `.` waiting in the ready queue, an
`IDLE` row for idle ticks, the current state of each process on the right). It redraws in place
with ANSI codes, so it works in Ubuntu terminals and Windows Terminal; Ctrl-C jumps to the end.
Timelines longer than the terminal are scaled (one column = several ticks). When the output is a
file or pipe (e.g. `--script ... > out.txt`), only the final chart is printed, with no delay.
The normal `sched` output follows, unchanged.

```
minios> sched rr 4 --animate
ANIMATE rr  t=22/22  (1 column = 1 tick, # running, . ready)
      0         10        20
      |---------|---------|-
P1    ####...........#        TERMINATED
P2     ...###                 TERMINATED
P3      .....####.....####    TERMINATED
P4       ........####.....##  TERMINATED
GANTT: [0-P1-4] [4-P2-7] [7-P3-11] [11-P4-15] [15-P1-16] [16-P3-20] [20-P4-22]
...
```

### M2 Synchronization lab (real threads)

| Command | What it does |
|---|---|
| `sync race [threads] [seconds]` | 2 threads (1-8) x 1,000,000 increments: first without a lock (wrong total, lost updates), then with a `Lock` (correct total). The live log shows every 250,000 increments. `seconds` (optional) is a time limit per run; then `expected` = the increments really done before the threads stopped |
| `sync bounded-buffer [threads] [seconds]` | `threads` producers and `threads` consumers (default 2, 3 s) on a buffer of 5, using one mutex and two semaphores |
| `sync philosophers [N] [seconds]` | N dining philosophers (default 5, 3 s); forks are taken in increasing order, so no deadlock; prints meals per philosopher |
| `sync readers-writers [readers] [seconds]` | (Stretch) `readers` readers (default 3) and 2 writers share data; many readers may read together, a writer is alone; writer priority: a waiting writer stops new readers. Prints reads, writes, `violations=0` and average waits |
| `sync philosophers [N] [timeout] --deadlock` | (Stretch) everyone takes the LEFT fork first, so they deadlock; a watchdog sees no meal for `timeout` s (default 2), builds the wait-for graph, prints `WAIT-FOR CYCLE: Phil0 -> Phil1 -> ... -> Phil0`, then aborts the threads so all forks are released |

### M3 Deadlock (Banker's algorithm)

| Command | Output |
|---|---|
| `bankers <file>` | the Need matrix, then `SAFE: P1,P3,P4,P0,P2` or `UNSAFE` |
| `detect <file>` | (Stretch) deadlock detection algorithm on `available` (or `total`), `allocation` and `request` matrices: prints `NO DEADLOCK: ...` or `DEADLOCKED: P1,P2,...`, then the wait-for graph and any `CYCLE:`. Examples: `workloads/detect_safe.txt`, `detect_deadlock.txt`, `detect_lab12.txt` |
| `request <pid> <r1 r2 ...>` | `GRANTED`, `DENIED (exceeds need)`, `DENIED (insufficient available)` or `DENIED (unsafe state)` |

Processes are numbered P0, P1, ... in file order; `request` accepts `1` or `P1`. File format: see
`workloads/bankers.txt` (`available ...`, then `allocation` rows, then `max` rows).

### M4 Memory management

| Command | What it does |
|---|---|
| `mem init <KB>` | create a memory of the given size (one hole) |
| `malloc <pid> <KB> <first\|best\|worst>` | allocate one contiguous block for pid |
| `free <pid>` | release the block and merge neighbouring holes |
| `mem` | memory map, `EXTERNAL_FRAGMENTATION` (sum of all holes) and `LARGEST_HOLE` in KB |
| `pagesize <bytes>` | set the page size (default 4096) |
| `pagetable <pid> <f0 f1 ...>` | page i of pid is in frame fi |
| `translate <pid> <logical>` | `PAGE=2 OFFSET=808 FRAME=7 PHYSICAL=29480` or `INVALID: page beyond page table` |
| `pagerep <fifo\|lru\|opt> <frames> <refs...>` | (Stretch) page-replacement trace and `FAULTS=` / `HITS=` / `FAULT_RATE=`; refs separated by spaces or commas |
| `tlb <pid> <logical> [logical ...]` | (Stretch) translates each address through a fresh 4-entry TLB with LRU replacement; prints HIT/MISS per address, `HIT_RATIO` and `EAT` (TLB 10 ns, memory 100 ns: hit 110 ns, miss 210 ns) |
| `pagerep all <frames> <refs...>` | (Stretch) fault summary for FIFO, LRU and OPT on the same string |
| `pagerep belady` | (Stretch) FIFO on 1 2 3 4 1 2 5 1 2 3 4 5: 9 faults with 3 frames but 10 with 4 (Belady's anomaly); LRU does not suffer from it |

### M5 Ubuntu validation experiment

`probe [runs]` (Linux only, default 1 run) starts 3 CPU-bound and 3 I/O-bound children with
nice 0, 5 and 10, all pinned with `taskset -c 0`. For each child it reads voluntary and
non-voluntary context switches from `/proc/<pid>/status` and user/system time from
`/proc/<pid>/stat`, and measures wall time with `time.perf_counter`. It writes
`results/probe.csv` and `results/system.txt` (`uname -r`, `ps -eo pid,ni,pri,stat,comm`,
`pstree -p`) and prints a summary. On other systems it prints `ERR 80`.

`probe compare [runs]` (Stretch) runs the same six children in four configurations and writes
`results/probe_compare.csv` (it does not touch `probe.csv`): `SCHED_OTHER`, `SCHED_BATCH` and
`SCHED_RR` (real-time, priority 10) on one core, and `SCHED_OTHER` on all cores without
`taskset`. Policies are set with `os.sched_setscheduler`. `SCHED_RR` needs root
(`sudo python3 -m minios probe compare 5`); without permission that line says `not permitted`.

### M6 Benchmark and analysis

`bench [seeds]` (default 10 seeds; `--seed N` moves the seed range to N..N+9) generates three
workloads of 50 processes per seed: CPU-heavy (bursts 20-60), interactive (bursts 1-6) and
mixed (80% bursts 1-6, 20% bursts 30-80), all at an offered load of about 1.2. It runs FCFS,
SJF, SRTF and Priority, plus RR with quanta 1, 2, 4, 8, 16, writes `results/bench.csv`
(`workload,seed,algo,quantum,avg_wt,avg_tat,avg_rt,cpu_util,throughput,switches`) and prints
the mean waiting time table.

`bench` also writes `results/fairness.csv` (Stretch: `workload,seed,algo,quantum,max_wt,jain,little_l,lambda_w`),
so `bench.csv` keeps exactly the brief's columns. Little's formula holds in every run.

`python3 analysis.py` then makes the plots in `results/plots/`: waiting time per algorithm
and workload (mean with 95% CI), the RR quantum sweep (waiting time and switches),
response time per algorithm and workload, and (Stretch) Jain's fairness index per algorithm.

## Error codes

Every bad command or argument prints `ERR <code>: <message>` and the shell continues.

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| 10 | unknown command | 50 | unknown synchronization problem |
| 11 | wrong number of arguments | 60 | no Banker's data loaded |
| 12 | argument is not a valid integer | 70 | memory not initialised |
| 13 | argument out of range | 71 | memory request rejected |
| 20 | file not found | 72 | no page table for this pid |
| 21 | bad file format | 80 | probe not supported on this system |
| 30 | no processes loaded | 99 | internal error (safety net) |
| 31 | no such process | 73 | unknown page-replacement algorithm |
| 40 | unknown scheduling algorithm | | |

## Repository layout

```
minios/      __main__.py (entry point)  shell.py (REPL, ERR table)  pcb.py (PCB, process table, CSV)
             scheduler.py  animate.py (bonus live Gantt)  sync_lab.py  banker.py  memory.py  probe.py  bench.py
analysis.py  plots from results/bench.csv
tests/       pytest tests; tests/scripts/phaseN.txt are demo scripts for --script
workloads/   sample.csv, gaps.csv (idle gaps), starve.csv (starvation/aging), bankers.txt,
             detect_safe.txt, detect_deadlock.txt, detect_lab12.txt, secret.csv (added Day 12)
results/     bench.csv, probe.csv, system.txt, plots/*.png; Stretch: fairness.csv, probe_compare.csv
```

## Task split

| Module | Owner |
|---|---|
| Setup (repository, entry point, `--script`/`--seed`), M0 shell and process table | Masum Abbas |
| M0 Stretch: `fork`, `ps --tree`, `log` | Asfaar Maham Ghazi |
| M1 CPU scheduler: FCFS, SJF, SRTF, RR, priority | Masum Abbas |
| M1 Stretch: `mlfq`, `--preempt`, aging | Zaheem Sajid |
| Bonus: `sched --animate` | Asfaar Maham Ghazi |
| M2 Synchronization lab (incl. readers-writers, `--deadlock`) | Asfaar Maham Ghazi |
| M3 Deadlock: Banker's algorithm (incl. `detect`, wait-for graph) | Asfaar Maham Ghazi |
| M4 Memory management (incl. TLB, `pagerep`) | Zaheem Sajid |
| M5 Ubuntu probe (incl. `probe compare`) | Zaheem Sajid |
| M6 Benchmark and analysis (incl. fairness, Little's formula) | Zaheem Sajid |
| README | Zaheem Sajid |
| Report | Masum Abbas |

## Known limitations

- The scheduler models one CPU and pure CPU bursts: no I/O waits (the WAITING state exists in
  the PCB but the simulator never uses it), no context-switch cost.
- Names are used as labels in the Gantt chart and the PID column; give processes unique names.
- `sync race` relies on thread timing; on rare runs fewer updates may be lost. The increment is
  written as a separate read and write so that CPython's GIL cannot hide the race.
- `probe` only runs on Linux, and its numbers depend on the machine; run it on a quiet machine.
- One contiguous block per pid; `malloc` places a block at the start of the chosen hole.
- One `sched` run is limited to 10,000,000 simulated ticks (last arrival + all bursts); arrival and
  burst are limited to 1,000,000 each. Longer workloads get `ERR 13`.
- `kill` removes a process (and its children) from the table; there is no zombie state in the
  simulator. Aging changes only the scheduler's copies, not the priorities shown by `ps`.
- `detect` finds and names deadlocked processes but does not recover automatically;
  `sync philosophers --deadlock` recovers by aborting all philosophers.
- `tlb` starts every command with an empty TLB (no state is kept between commands).
- `sched --animate` needs a terminal that understands ANSI codes (any Ubuntu terminal, Windows
  Terminal); in a file or pipe it prints only the final chart.
- `probe` and `bench` overwrite their files in `results/`. Our committed `results/probe.csv` is
  `probe 5` on Ubuntu 24.04 under WSL2 (kernel 6.18), not on bare-metal Ubuntu.
- `bench` does not include `mlfq` or `priority --preempt` (the brief lists five algorithms).
