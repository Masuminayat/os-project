"""Process Control Block (PCB) for MiniOS.

Concept: Lecture 4, ch. 3 - process concept, process states and the PCB.
Every process in MiniOS is described by one PCB object. The PCB keeps the
identity of the process (pid, name), its current state and the CPU-scheduling
information the scheduler needs (arrival, burst, remaining time, priority).
"""

# The five process states from the lecture's state diagram.
NEW = "NEW"
READY = "READY"
RUNNING = "RUNNING"
WAITING = "WAITING"
TERMINATED = "TERMINATED"

ALL_STATES = [NEW, READY, RUNNING, WAITING, TERMINATED]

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
        if pid < 1:
            raise ValueError("pid must be 1 or more")
        if name == "":
            raise ValueError("name must not be empty")
        if arrival < 0:
            raise ValueError("arrival must be 0 or more")
        if burst < 1:
            raise ValueError("burst must be 1 or more")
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
            process.set_state(TERMINATED)
        del self.processes[pid]
        return process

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
