"""Tick-driven CPU scheduler (M1).

Concept: Lecture 7, ch. 6 - CPU scheduling.
Time is an integer tick counter. One pass of the main loop is one tick:
processes that arrive at this tick join the ready queue, the policy picks a
process, and that process runs for exactly one tick. No real time passes, so
there is no time.sleep anywhere (constraint C2).
"""

from minios import pcb

ALGORITHMS = ["fcfs", "sjf", "srtf", "rr", "priority"]
DEFAULT_QUANTUM = 4
IDLE = "IDLE"


class ScheduleResult:
    """Everything one scheduling run produced."""

    def __init__(self, algorithm, quantum, processes, timeline, switches):
        self.algorithm = algorithm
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


def pick_next(ready, running, algorithm):
    """Choose the process that should hold the CPU for the coming tick."""
    # Concept: Lecture 7, ch. 6 - short-term scheduler: selects from the ready queue (pre-emptive vs non-pre-emptive)
    if running is not None and algorithm != "srtf":
        return running   # non-pre-emptive: the running process keeps the CPU
    if algorithm == "rr":
        # Round Robin: the ready queue is a FIFO queue, take the process at the front.
        if len(ready) == 0:
            return None
        return ready[0]
    candidates = list(ready)
    if running is not None:
        candidates.append(running)   # SRTF: the running process must compete every tick
    best = None
    for process in candidates:
        if best is None or selection_key(process, algorithm) < selection_key(best, algorithm):
            best = process
    return best


def schedule(processes, algorithm, quantum=None):
    """Run one algorithm on copies of the given PCBs and return a ScheduleResult."""
    # Concept: Lecture 7, ch. 6 - short-term scheduler and dispatcher, simulated one tick at a time
    if algorithm not in ALGORITHMS:
        raise ValueError("unknown algorithm " + str(algorithm))
    if algorithm == "rr" and quantum is None:
        quantum = DEFAULT_QUANTUM
    if quantum is not None and quantum < 1:
        raise ValueError("quantum must be 1 or more")

    jobs = []
    for process in processes:
        jobs.append(process.fresh_copy())
    jobs.sort(key=lambda p: (p.arrival, p.pid))   # arrival order, ties by lower pid (C5)

    ready = []          # the ready queue
    running = None      # the process on the CPU, or None
    used = 0            # ticks the running process has used of its RR quantum
    last_pid = None     # pid of the last process that used the CPU
    switches = 0
    timeline = []
    next_job = 0        # index of the next job that has not arrived yet
    finished = 0
    time = 0

    while finished < len(jobs):
        # 1. Every process arriving at this tick joins the ready queue.
        while next_job < len(jobs) and jobs[next_job].arrival <= time:
            jobs[next_job].set_state(pcb.READY)
            ready.append(jobs[next_job])
            next_job = next_job + 1

        # 2. RR: if the quantum ran out, the process goes to the back of the queue.
        #    This happens AFTER this tick's arrivals joined, so a process arriving
        #    at the same tick is queued before the pre-empted one (rule C5).
        if algorithm == "rr" and running is not None and used == quantum:
            running.set_state(pcb.READY)
            ready.append(running)
            running = None

        # 3. The policy decides who runs during this tick (dispatch).
        chosen = pick_next(ready, running, algorithm)
        if chosen is not running:
            if running is not None:
                # Pre-emption: the running process goes back to the ready queue.
                running.set_state(pcb.READY)
                ready.append(running)
            if chosen is not None:
                ready.remove(chosen)
                chosen.set_state(pcb.RUNNING)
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
                running.set_state(pcb.TERMINATED)
                running = None
                finished = finished + 1
        time = time + 1

    jobs.sort(key=lambda p: p.pid)
    return ScheduleResult(algorithm, quantum, jobs, timeline, switches)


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
    return "\n".join(lines)
