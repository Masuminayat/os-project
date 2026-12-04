"""Tick-driven CPU scheduler (M1).

Concept: Lecture 7, ch. 6 - CPU scheduling.
Time is an integer tick counter. One pass of the main loop is one tick:
processes that arrive at this tick join the ready queue, the policy picks a
process, and that process runs for exactly one tick. No real time passes, so
there is no time.sleep anywhere (constraint C2).
"""

from minios import pcb

ALGORITHMS = ["fcfs", "sjf", "srtf", "rr", "priority", "mlfq"]
DEFAULT_QUANTUM = 4
# MLFQ (Stretch): queue 0 = RR with quantum 4, queue 1 = RR with quantum 8,
# queue 2 = FCFS (no quantum). New processes enter queue 0.
MLFQ_QUANTA = [4, 8, None]
IDLE = "IDLE"
# The timeline keeps one entry per tick, so one run is capped at 10 million ticks
# (about 30 s and under 100 MB) to keep a huge workload from hanging the shell.
MAX_SIMULATION_TICKS = 10000000


def simulation_length(processes):
    """Upper bound on the ticks a run can take: last arrival + every burst."""
    last_arrival = 0
    total_burst = 0
    for process in processes:
        if process.arrival > last_arrival:
            last_arrival = process.arrival
        total_burst = total_burst + process.burst
    return last_arrival + total_burst


class ScheduleResult:
    """Everything one scheduling run produced."""

    def __init__(self, algorithm, quantum, processes, timeline, switches, levels=None, aged=None):
        self.algorithm = algorithm
        self.aged = aged             # aging only: list of (name, priority before, priority after)
        self.transitions = []        # (tick, pid, name, old state, new state) for every state change
        self.levels = levels         # MLFQ only: pid -> queue the process finished in
        self.quantum = quantum
        self.processes = processes   # finished PCB copies, sorted by pid
        self.timeline = timeline     # one entry per tick: a process name or IDLE
        self.switches = switches     # times the CPU moved to a different process

    # Per-process criteria from Lecture 7 (ch. 6, "Scheduling Criteria").
    def turnaround(self, process):
        """Turnaround time = completion time - arrival time."""
        return process.finish - process.arrival

    def waiting(self, process):
        """Waiting time = time spent in the ready queue = turnaround - burst."""
        return self.turnaround(process) - process.burst

    def response(self, process):
        """Response time = first time on the CPU - arrival time."""
        return process.first_run - process.arrival

    def average(self, metric):
        """Average of one metric (turnaround, waiting or response) over all processes."""
        total = 0
        for process in self.processes:
            total = total + metric(process)
        return total / len(self.processes)

    def makespan(self):
        """Ticks from time 0 until the last process finished."""
        return len(self.timeline)

    def busy_ticks(self):
        busy = 0
        for label in self.timeline:
            if label != IDLE:
                busy = busy + 1
        return busy

    def cpu_utilization(self):
        """Percentage of ticks in which the CPU ran a process (idle ticks lower it)."""
        return 100.0 * self.busy_ticks() / self.makespan()

    def throughput(self):
        """Processes completed per tick."""
        return len(self.processes) / self.makespan()

    # Stretch (M6): fairness and Little's formula.
    def max_waiting(self):
        """The longest waiting time of any process (the worst-treated process)."""
        worst = 0
        for process in self.processes:
            if self.waiting(process) > worst:
                worst = self.waiting(process)
        return worst

    def jain_index(self):
        """Jain's fairness index (sum x)^2 / (n * sum x^2) with x = burst / turnaround.

        x is the share of its time in the system that a process spent running
        (1 = it never waited). The index is 1 when every process got the same
        share and falls towards 1/n when a few processes get everything.
        """
        total = 0.0
        squares = 0.0
        for process in self.processes:
            share = process.burst / self.turnaround(process)
            total = total + share
            squares = squares + share * share
        return total * total / (len(self.processes) * squares)

    def little(self):
        """Little's formula L = lambda x W. Returns (L, lambda, W).

        L is MEASURED tick by tick: the average number of processes in the
        system (arrived, not finished). lambda = processes / makespan is the
        arrival rate, W = average turnaround time.
        """
        # Concept: Lecture 7, ch. 6 - queueing models: Little's formula n = lambda x W
        changes = [0] * (self.makespan() + 1)
        for process in self.processes:
            changes[process.arrival] = changes[process.arrival] + 1   # enters the system
            changes[process.finish] = changes[process.finish] - 1     # leaves the system
        in_system = 0
        total = 0
        for tick in range(self.makespan()):
            in_system = in_system + changes[tick]
            total = total + in_system
        arrival_rate = len(self.processes) / self.makespan()
        return total / self.makespan(), arrival_rate, self.average(self.turnaround)


def selection_key(process, algorithm):
    """Smaller key = chosen first. Every key ends in (arrival, pid): the tie-break rule C5."""
    if algorithm == "sjf":
        # Shortest-Job-First: the shortest CPU burst goes first (optimal average waiting time).
        return (process.burst, process.arrival, process.pid)
    if algorithm == "srtf":
        # Shortest-Remaining-Time-First: pre-emptive SJF, compares the time still needed.
        return (process.remaining, process.arrival, process.pid)
    if algorithm == "priority":
        # Priority (non-pre-emptive): smallest priority number = highest priority.
        return (process.priority, process.arrival, process.pid)
    # FCFS: first come, first served.
    return (process.arrival, process.pid)


def pick_mlfq(ready, running, levels):
    """MLFQ: the front of the highest non-empty queue; a higher queue pre-empts a lower one."""
    best = None
    for process in ready:   # ready keeps queue order, so the first one per level is that queue's front
        if best is None or levels[process.pid] < levels[best.pid]:
            best = process
    if running is None:
        return best
    if best is not None and levels[best.pid] < levels[running.pid]:
        return best         # a process in a higher queue arrived: pre-empt
    return running


def time_limit(algorithm, quantum, levels, process):
    """How many ticks the process may run before it is pre-empted (None = no limit)."""
    if algorithm == "rr":
        return quantum
    if algorithm == "mlfq":
        return MLFQ_QUANTA[levels[process.pid]]
    return None


def is_preemptive(algorithm, preempt):
    """SRTF is always pre-emptive; priority only with --preempt (RR/MLFQ pre-empt on their quantum)."""
    return algorithm == "srtf" or (algorithm == "priority" and preempt)


def pick_next(ready, running, algorithm, levels=None, preempt=False):
    """Choose the process that should hold the CPU for the coming tick."""
    # Concept: Lecture 7, ch. 6 - short-term scheduler: selects from the ready queue (pre-emptive vs non-pre-emptive)
    if algorithm == "mlfq":
        return pick_mlfq(ready, running, levels)
    if running is not None and not is_preemptive(algorithm, preempt):
        return running   # non-pre-emptive: the running process keeps the CPU
    if algorithm == "rr":
        # Round Robin: the ready queue is a FIFO queue, take the process at the front.
        if len(ready) == 0:
            return None
        return ready[0]
    candidates = list(ready)
    if running is not None:
        candidates.append(running)   # pre-emptive: the running process must compete every tick
    best = None
    for process in candidates:
        if best is None or selection_key(process, algorithm) < selection_key(best, algorithm):
            best = process
    return best


def move(process, new_state, tick, transitions):
    """Change a process's state and remember the change (tick, pid, name, from, to) for the log."""
    transitions.append((tick, process.pid, process.name, process.state, new_state))
    process.set_state(new_state)


def age_waiting_processes(ready, waited, aging):
    """Aging: every `aging` ticks spent in the ready queue lowers the priority number by 1.

    Lecture 7: "as time progresses increase the priority of the process", the fix
    for starvation. Only the scheduler's copy of the PCB is changed.
    """
    for process in ready:
        waited[process.pid] = waited.get(process.pid, 0) + 1
        if waited[process.pid] % aging == 0 and process.priority > 0:
            process.priority = process.priority - 1


def schedule(processes, algorithm, quantum=None, preempt=False, aging=None):
    """Run one algorithm on copies of the given PCBs and return a ScheduleResult."""
    # Concept: Lecture 7, ch. 6 - short-term scheduler and dispatcher, simulated one tick at a time
    if algorithm not in ALGORITHMS:
        raise ValueError("unknown algorithm " + str(algorithm))
    if algorithm == "rr" and quantum is None:
        quantum = DEFAULT_QUANTUM
    if algorithm == "mlfq" and quantum is not None:
        raise ValueError("mlfq has fixed quanta 4, 8 and FCFS")
    if (preempt or aging is not None) and algorithm != "priority":
        raise ValueError("--preempt and --aging only apply to priority")
    if aging is not None and aging < 1:
        raise ValueError("aging interval must be 1 or more")
    if quantum is not None and quantum < 1:
        raise ValueError("quantum must be 1 or more")

    jobs = []
    for process in processes:
        jobs.append(process.fresh_copy())
    jobs.sort(key=lambda p: (p.arrival, p.pid))   # arrival order, ties by lower pid (C5)

    ready = []          # the ready queue
    running = None      # the process on the CPU, or None
    used = 0            # ticks the running process has used of its RR quantum
    levels = {}         # MLFQ: pid -> queue number (0 = highest)
    waited = {}         # aging: pid -> ticks spent waiting in the ready queue
    transitions = []    # every state change, for the log command
    last_pid = None     # pid of the last process that used the CPU
    switches = 0
    timeline = []
    next_job = 0        # index of the next job that has not arrived yet
    finished = 0
    time = 0

    while finished < len(jobs):
        # 1. Every process arriving at this tick joins the ready queue.
        while next_job < len(jobs) and jobs[next_job].arrival <= time:
            move(jobs[next_job], pcb.READY, time, transitions)
            ready.append(jobs[next_job])
            levels[jobs[next_job].pid] = 0          # MLFQ: every new process enters queue 0
            next_job = next_job + 1

        # 2. RR/MLFQ: if the quantum ran out, the process goes to the back of the queue.
        #    This happens AFTER this tick's arrivals joined, so a process arriving
        #    at the same tick is queued before the pre-empted one (rule C5).
        if running is not None and used == time_limit(algorithm, quantum, levels, running):
            if algorithm == "mlfq" and levels[running.pid] < len(MLFQ_QUANTA) - 1:
                levels[running.pid] = levels[running.pid] + 1   # MLFQ demotion: used a full quantum
            move(running, pcb.READY, time, transitions)
            ready.append(running)
            running = None

        # 3. The policy decides who runs during this tick (dispatch).
        chosen = pick_next(ready, running, algorithm, levels, preempt)
        if chosen is not running:
            if running is not None:
                # Pre-emption: the running process goes back to the ready queue.
                move(running, pcb.READY, time, transitions)
                ready.append(running)
            if chosen is not None:
                ready.remove(chosen)
                move(chosen, pcb.RUNNING, time, transitions)
                used = 0
            running = chosen

        # 4. Run for one tick (or leave the CPU idle).
        if running is None:
            timeline.append(IDLE)
        else:
            if running.first_run is None:
                running.first_run = time
            if last_pid is not None and last_pid != running.pid:
                switches = switches + 1   # the CPU moved to a different process
            last_pid = running.pid
            running.remaining = running.remaining - 1
            used = used + 1
            timeline.append(running.name)
            if running.remaining == 0:
                running.finish = time + 1
                move(running, pcb.TERMINATED, time + 1, transitions)
                running = None
                finished = finished + 1
        if aging is not None:
            age_waiting_processes(ready, waited, aging)   # everyone still in the ready queue waited this tick
        time = time + 1

    jobs.sort(key=lambda p: p.pid)
    if algorithm != "mlfq":
        levels = None
    aged = None
    if aging is not None:
        aged = []
        for original in sorted(processes, key=lambda p: p.pid):
            for job in jobs:
                if job.pid == original.pid and job.priority != original.priority:
                    aged.append((job.name, original.priority, job.priority))
    result = ScheduleResult(algorithm, quantum, jobs, timeline, switches, levels, aged)
    result.transitions = transitions
    return result


def gantt_blocks(timeline):
    """Merge equal neighbouring ticks into blocks: [start, label, end]."""
    blocks = []
    for tick in range(len(timeline)):
        label = timeline[tick]
        if len(blocks) > 0 and blocks[-1][1] == label:
            blocks[-1][2] = tick + 1          # extend the current block
        else:
            blocks.append([tick, label, tick + 1])
    return blocks


def format_gantt(timeline):
    """GANTT: [0-P1-5] [5-P2-8] ... with idle gaps as [a-IDLE-b]."""
    parts = []
    for block in gantt_blocks(timeline):
        parts.append("[" + str(block[0]) + "-" + block[1] + "-" + str(block[2]) + "]")
    return "GANTT: " + " ".join(parts)


def format_fairness(result):
    """Two extra lines for `sched ... --fairness` (Stretch): fairness and Little's formula."""
    worst_name = ""
    for process in result.processes:
        if result.waiting(process) == result.max_waiting() and worst_name == "":
            worst_name = process.name
    length, arrival_rate, wait = result.little()
    verdict = "holds"
    if abs(length - arrival_rate * wait) > 1e-9:
        verdict = "does NOT hold"
    return "\n".join([
        "FAIRNESS: MAX_WT={} ({}) JAIN={:.3f} (x = burst/TAT; 1 = perfectly fair)".format(
            result.max_waiting(), worst_name, result.jain_index()),
        "LITTLE: L={:.3f} LAMBDA={:.4f} W={:.3f} LAMBDA*W={:.3f} -> L = LAMBDA*W {}".format(
            length, arrival_rate, wait, arrival_rate * wait, verdict)])


def format_result(result):
    """The exact output format from the brief (constraint C7)."""
    # Concept: Lecture 7, ch. 6 - Gantt chart and scheduling criteria (CT, TAT, WT, RT)
    lines = [format_gantt(result.timeline), "PID CT TAT WT RT"]
    for process in result.processes:
        values = [process.name, process.finish, result.turnaround(process),
                  result.waiting(process), result.response(process)]
        words = []
        for value in values:
            words.append(str(value))
        lines.append(" ".join(words))
    summary = "AVG_WT={:.2f} AVG_TAT={:.2f} AVG_RT={:.2f} CPU_UTIL={:.2f}% THROUGHPUT={:.2f} SWITCHES={}".format(
        result.average(result.waiting), result.average(result.turnaround),
        result.average(result.response), result.cpu_utilization(),
        result.throughput(), result.switches)
    lines.append(summary)
    if result.levels is not None:
        finals = []
        for process in result.processes:
            finals.append(process.name + "=Q" + str(result.levels[process.pid]))
        lines.append("MLFQ FINAL QUEUES: " + " ".join(finals))
    if result.aged is not None:
        changes = []
        for name, before, after in result.aged:
            changes.append(name + " " + str(before) + "->" + str(after))
        if len(changes) == 0:
            changes.append("no priority changed")
        lines.append("AGING: " + ", ".join(changes))
    return "\n".join(lines)
