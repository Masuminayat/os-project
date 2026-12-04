"""Process Control Block (PCB) for MiniOS.

Concept: Lecture 4, ch. 3 - process concept, process states and the PCB.
Every process in MiniOS is described by one PCB object. The PCB keeps the
identity of the process (pid, name), its current state and the CPU-scheduling
information the scheduler needs (arrival, burst, remaining time, priority).
"""

import csv

# The five process states from the lecture's state diagram.
NEW = "NEW"
READY = "READY"
RUNNING = "RUNNING"
WAITING = "WAITING"
TERMINATED = "TERMINATED"

ALL_STATES = [NEW, READY, RUNNING, WAITING, TERMINATED]

# Largest arrival or burst we accept. The scheduler simulates every tick, so a
# huge number would make it run for hours instead of failing cleanly.
MAX_TICKS = 1000000

# The legal state changes (the arrows of the state diagram).
# A process can also be killed while it is alive, so TERMINATED can be
# reached from every state except TERMINATED itself.
ALLOWED_TRANSITIONS = {
    NEW: [READY, TERMINATED],
    READY: [RUNNING, TERMINATED],
    RUNNING: [READY, WAITING, TERMINATED],
    WAITING: [READY, TERMINATED],
    TERMINATED: [],
}


class PCB:
    """One Process Control Block: everything the OS knows about a process."""

    def __init__(self, pid, name, arrival, burst, priority):
        # Concept: Lecture 4, ch. 3 - Process Control Block fields (identity, state, scheduling info)
        if pid < 1:
            raise ValueError("pid must be 1 or more")
        if name == "":
            raise ValueError("name must not be empty")
        if arrival < 0 or arrival > MAX_TICKS:
            raise ValueError("arrival must be between 0 and " + str(MAX_TICKS))
        if burst < 1 or burst > MAX_TICKS:
            raise ValueError("burst must be between 1 and " + str(MAX_TICKS))
        if priority < 0:
            raise ValueError("priority must be 0 or more")

        self.pid = pid
        self.name = name
        self.state = NEW
        self.arrival = arrival
        self.burst = burst
        self.remaining = burst      # CPU time still needed
        self.priority = priority    # lower number = higher priority
        self.first_run = None       # tick when the process first got the CPU
        self.finish = None          # tick when the process finished
        self.parent = None          # pid of the parent process (set by fork), None = top level

    def set_state(self, new_state):
        """Move the process to a new state, but only along a legal arrow."""
        if new_state not in ALL_STATES:
            raise ValueError("unknown state " + str(new_state))
        allowed = ALLOWED_TRANSITIONS[self.state]
        if new_state not in allowed:
            raise ValueError("illegal state change " + self.state + " -> " + new_state)
        self.state = new_state

    def fresh_copy(self):
        """Return a new PCB with the same static data and a clean run history.

        The scheduler works on copies so the same workload can be scheduled
        again and again with different algorithms.
        """
        return PCB(self.pid, self.name, self.arrival, self.burst, self.priority)

    def __repr__(self):
        return "PCB(pid=" + str(self.pid) + ", name=" + self.name + ", state=" + self.state + ")"


class ProcessTable:
    """The process table: every PCB in the system, looked up by pid."""

    def __init__(self):
        self.processes = {}   # pid -> PCB
        self.log = []         # state-transition log: (tick or None, pid, name, from, to, event)

    def record(self, tick, process, old_state, new_state, event):
        """Add one line to the state-transition log."""
        self.log.append((tick, process.pid, process.name, old_state, new_state, event))

    def add(self, process):
        """Add an existing PCB. Two processes may not share a pid."""
        if process.pid in self.processes:
            raise ValueError("pid " + str(process.pid) + " already exists")
        self.processes[process.pid] = process

    def next_pid(self):
        """The pid a newly spawned process gets: one more than the largest pid."""
        if len(self.processes) == 0:
            return 1
        return max(self.processes.keys()) + 1

    def spawn(self, name, arrival, burst, priority):
        """Create a new process (like fork + exec) and put it in the table."""
        process = PCB(self.next_pid(), name, arrival, burst, priority)
        self.add(process)
        self.record(None, process, "-", NEW, "spawn")
        return process

    def get(self, pid):
        """Return the PCB for pid, or raise KeyError if there is none."""
        if pid not in self.processes:
            raise KeyError(pid)
        return self.processes[pid]

    def kill(self, pid):
        """Terminate a process and remove its PCB from the table."""
        process = self.get(pid)
        if process.state != TERMINATED:
            self.record(None, process, process.state, TERMINATED, "kill")
            process.set_state(TERMINATED)
        del self.processes[pid]
        return process

    def fork(self, pid):
        """fork(): the child is a duplicate of the parent (same program, same burst and priority)."""
        parent = self.get(pid)
        number = len(self.children(pid)) + 1
        child = PCB(self.next_pid(), parent.name + "." + str(number), parent.arrival, parent.burst, parent.priority)
        child.parent = pid
        self.add(child)
        self.record(None, child, "-", NEW, "fork of pid " + str(pid))
        return child

    def children(self, pid):
        """Direct children of pid, in pid order."""
        result = []
        for process in self.all():
            if process.parent == pid:
                result.append(process)
        return result

    def kill_tree(self, pid):
        """Cascading termination: kill the children (and their children) first, then pid itself."""
        killed = []
        for child in self.children(pid):
            killed.extend(self.kill_tree(child.pid))
        killed.append(self.kill(pid))
        return killed

    def tree_lines(self, pid, prefix, is_last):
        """Lines for pid and everything below it, drawn with ASCII branches like pstree."""
        process = self.get(pid)
        branch = "|-- "
        if is_last:
            branch = "`-- "
        lines = [prefix + branch + str(process.pid) + " " + process.name + " [" + process.state + "]"]
        child_prefix = prefix + "|   "
        if is_last:
            child_prefix = prefix + "    "
        kids = self.children(pid)
        for index in range(len(kids)):
            lines.extend(self.tree_lines(kids[index].pid, child_prefix, index == len(kids) - 1))
        return lines

    def tree(self):
        """The whole process tree: top-level processes are the roots."""
        lines = []
        for process in self.all():
            if process.parent is None or process.parent not in self.processes:
                lines.append(str(process.pid) + " " + process.name + " [" + process.state + "]")
                kids = self.children(process.pid)
                for index in range(len(kids)):
                    lines.extend(self.tree_lines(kids[index].pid, "", index == len(kids) - 1))
        return lines

    def all(self):
        """All PCBs, sorted by pid."""
        pids = sorted(self.processes.keys())
        result = []
        for pid in pids:
            result.append(self.processes[pid])
        return result

    def clear(self):
        """Remove every process (used by reset and load)."""
        self.processes = {}

    def __len__(self):
        return len(self.processes)


# The five columns every workload CSV must have (the header row is required).
WORKLOAD_COLUMNS = ["pid", "name", "arrival", "burst", "priority"]


def _int_field(text, column, line_number):
    """Turn one CSV field into an int, or raise a ValueError naming the line."""
    try:
        return int(text.strip())
    except ValueError:
        raise ValueError("line " + str(line_number) + ": " + column
                         + " must be an integer, got '" + text.strip() + "'")


def read_workload(path):
    """Read a workload CSV and return a list of new PCBs.

    The whole file is checked before anything is returned, so a bad file
    never leaves a half-loaded process table behind.
    """
    # Concept: Lecture 4, ch. 3 - process creation: one PCB per job in the job list
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.reader(handle))

    # Find the header: the first row that is not blank.
    line_number = 0
    header = None
    while line_number < len(rows) and header is None:
        cells = [cell.strip().lower() for cell in rows[line_number]]
        line_number += 1
        if "".join(cells) != "":
            header = cells
    if header is None:
        raise ValueError("file is empty")
    while len(header) > 0 and header[-1] == "":
        header.pop()   # allow a trailing comma
    if sorted(header) != sorted(WORKLOAD_COLUMNS):
        raise ValueError("line " + str(line_number) + ": header must be pid,name,arrival,burst,priority")

    # Column position of each field, so the columns may come in any order.
    position = {}
    for column in WORKLOAD_COLUMNS:
        position[column] = header.index(column)

    processes = []
    seen_pids = set()
    while line_number < len(rows):
        row = rows[line_number]
        line_number += 1
        while len(row) > 0 and row[-1].strip() == "":
            row = row[:-1]   # drop empty trailing fields
        if len(row) == 0:
            continue         # skip blank lines
        if len(row) != len(WORKLOAD_COLUMNS):
            raise ValueError("line " + str(line_number) + ": expected 5 fields, got " + str(len(row)))

        pid = _int_field(row[position["pid"]], "pid", line_number)
        name = row[position["name"]].strip()
        arrival = _int_field(row[position["arrival"]], "arrival", line_number)
        burst = _int_field(row[position["burst"]], "burst", line_number)
        priority = _int_field(row[position["priority"]], "priority", line_number)
        if pid in seen_pids:
            raise ValueError("line " + str(line_number) + ": duplicate pid " + str(pid))
        try:
            process = PCB(pid, name, arrival, burst, priority)
        except ValueError as error:
            raise ValueError("line " + str(line_number) + ": " + str(error))
        seen_pids.add(pid)
        processes.append(process)

    if len(processes) == 0:
        raise ValueError("no process rows after the header")
    return processes
