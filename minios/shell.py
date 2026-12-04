"""MiniOS command shell (REPL).

Concept: Lecture 4, ch. 3 - the shell is the user's interface to the OS.
It reads one command, runs it, prints the result and shows the prompt again.
"""

import os
import sys

from minios import animate
from minios import banker
from minios import bench
from minios import memory
from minios import pcb
from minios import probe
from minios import scheduler
from minios import sync_lab

PROMPT = "minios> "

# Every error code the shell can print, in one table (constraint C6).
# A bad command or argument prints:  ERR <code>: <message>
ERROR_CODES = {
    10: "unknown command",
    11: "wrong number of arguments",
    12: "argument is not a valid integer",
    13: "argument out of range",
    20: "file not found",
    21: "bad file format",
    30: "no processes loaded",
    31: "no such process",
    40: "unknown scheduling algorithm",
    50: "unknown synchronization problem",
    60: "no Banker's data loaded",
    70: "memory not initialised",
    71: "memory request rejected",
    72: "no page table for this pid",
    73: "unknown page-replacement algorithm",
    80: "probe not supported on this system",
    99: "internal error",
}


class ShellError(Exception):
    """Raised by a command when its input is bad. Carries an ERR code."""

    def __init__(self, code, detail=""):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def format_error(code, detail=""):
    """Build the exact error line:  ERR <code>: <message> (<detail>)"""
    message = ERROR_CODES.get(code, "error")
    if detail != "":
        message = message + " (" + detail + ")"
    return "ERR " + str(code) + ": " + message


def check_arg_count(args, low, high, usage):
    """Raise ERR 11 unless the command got between low and high arguments."""
    if len(args) < low or len(args) > high:
        raise ShellError(11, "usage: " + usage)


def parse_int(text, what, minimum=None, maximum=None):
    """Turn an argument into an int. ERR 12 if it is not a number, ERR 13 if out of range."""
    try:
        value = int(text)
    except ValueError:
        raise ShellError(12, what + " must be an integer, got '" + text + "'")
    if minimum is not None and value < minimum:
        raise ShellError(13, what + " must be at least " + str(minimum))
    if maximum is not None and value > maximum:
        raise ShellError(13, what + " must be at most " + str(maximum))
    return value


def show(value):
    """Print None as '-' in tables."""
    if value is None:
        return "-"
    return str(value)


def find_file(name):
    """Return a path to an existing file: as given, or inside workloads/."""
    if os.path.isfile(name):
        return name
    inside_workloads = os.path.join("workloads", name)
    if os.path.isfile(inside_workloads):
        return inside_workloads
    raise ShellError(20, name)


class MiniShell:
    """The MiniOS shell. One object holds the whole simulated system."""

    def __init__(self, seed=None):
        # Concept: Lecture 4, ch. 3 - the OS keeps one process table; the shell is the user interface to it
        self.seed = seed
        self.table = pcb.ProcessTable()
        self.banker_state = None
        self.memory = None
        self.page_size = 4096       # bytes; change with pagesize
        self.page_tables = {}       # pid -> list of frame numbers
        self.running = True

        # command name -> (method, usage text, short description)
        self.commands = {}
        self.register("help", self.cmd_help, "help [errors]", "list all commands, or all ERR codes")
        self.register("load", self.cmd_load, "load <file>", "load a workload CSV into the process table")
        self.register("ps", self.cmd_ps, "ps [--tree]", "show the process table (or the parent/child tree)")
        self.register("log", self.cmd_log, "log [n | clear]", "state-transition log (last n entries)")
        self.register("fork", self.cmd_fork, "fork <pid>", "create a child process (duplicate of pid)")
        self.register("spawn", self.cmd_spawn, "spawn <name> <arrival> <burst> <priority>", "create a new process")
        self.register("kill", self.cmd_kill, "kill <pid>", "terminate a process")
        self.register("sched", self.cmd_sched, "sched <fcfs|sjf|srtf|rr|priority|mlfq> [quantum] [--preempt] [--aging N] [--animate] [--fairness]",
                      "run a CPU scheduling algorithm on the process table")
        self.register("sync", self.cmd_sync, "sync <race|bounded-buffer|philosophers|readers-writers> [threads] [seconds] [--deadlock]",
                      "run a real multithreaded synchronization demo")
        self.register("bankers", self.cmd_bankers, "bankers <file>", "load Banker's data, print Need and SAFE/UNSAFE")
        self.register("detect", self.cmd_detect, "detect <file>", "deadlock detection: deadlocked processes + wait-for graph")
        self.register("request", self.cmd_request, "request <pid> <r1 r2 ...>", "Banker's resource-request algorithm")
        self.register("mem", self.cmd_mem, "mem [init <KB>]", "create memory, or print the memory map and fragmentation")
        self.register("malloc", self.cmd_malloc, "malloc <pid> <KB> <first|best|worst>", "allocate a contiguous block")
        self.register("free", self.cmd_free, "free <pid>", "release a process's memory block")
        self.register("pagesize", self.cmd_pagesize, "pagesize <bytes>", "set the page size (default 4096)")
        self.register("pagetable", self.cmd_pagetable, "pagetable <pid> <f0 f1 ...>", "define a page table (page i -> frame fi)")
        self.register("translate", self.cmd_translate, "translate <pid> <logical>", "translate a logical address")
        self.register("probe", self.cmd_probe, "probe [runs] | probe compare [runs]",
                      "Linux experiment: real children, nice, taskset, /proc (compare: policies, 1 vs all cores)")
        self.register("bench", self.cmd_bench, "bench [seeds]", "benchmark all algorithms, write results/bench.csv")
        self.register("tlb", self.cmd_tlb, "tlb <pid> <logical> [logical ...]", "translate through a 4-entry LRU TLB")
        self.register("pagerep", self.cmd_pagerep, "pagerep <fifo|lru|opt|all> <frames> <refs...> | belady",
                      "page replacement faults (belady = FIFO anomaly demo)")
        self.register("reset", self.cmd_reset, "reset", "clear the whole simulated system")
        self.register("exit", self.cmd_exit, "exit", "leave MiniOS")

    def register(self, name, method, usage, description):
        self.commands[name] = (method, usage, description)

    def execute(self, line):
        """Run one command line. Errors are printed, never raised."""
        # Concept: Lecture 1-2, ch. 1-2 - command interpreter (shell) as an OS service
        words = line.split()
        if len(words) == 0 or words[0].startswith("#"):
            return
        name = words[0].lower()
        args = words[1:]
        try:
            if name not in self.commands:
                raise ShellError(10, "'" + words[0] + "', type help")
            method = self.commands[name][0]
            method(args)
        except ShellError as error:
            print(format_error(error.code, error.detail))
        except KeyboardInterrupt:
            print(format_error(99, "command interrupted"))
        except Exception as error:
            # Last safety net: a bug in a command must never crash the shell (C6).
            print(format_error(99, type(error).__name__ + ": " + str(error)))

    def run_interactive(self):
        """The read-eval-print loop."""
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(errors="replace")   # bad bytes become '?' marks instead of a crash
        while self.running:
            try:
                line = input(PROMPT)
            except EOFError:          # Ctrl-D or end of piped input
                print()
                break
            except KeyboardInterrupt:  # Ctrl-C at the prompt: just show a new prompt
                print()
                continue
            self.execute(line)

    def run_script(self, path):
        """Run every command in a file, echoing each one after the prompt."""
        # Concept: Lecture 1-2, ch. 1-2 - batch interface: commands read from a file instead of a user
        try:
            with open(path, encoding="utf-8-sig") as handle:
                lines = handle.readlines()
        except OSError:
            print(format_error(20, path))
            return
        except UnicodeDecodeError:
            print(format_error(21, path + " is not a UTF-8 text file"))
            return
        for line in lines:
            line = line.strip()
            if line == "" or line.startswith("#"):
                continue
            print(PROMPT + line)
            self.execute(line)
            if not self.running:
                break

    # ----- commands -----

    def cmd_help(self, args):
        check_arg_count(args, 0, 1, "help [errors]")
        if len(args) == 1:
            if args[0] != "errors":
                raise ShellError(13, "usage: help [errors]")
            print("Error codes:")
            for code in sorted(ERROR_CODES.keys()):
                print("  ERR " + str(code) + ": " + ERROR_CODES[code])
            return
        print("Commands:")
        for name in self.commands:
            usage = self.commands[name][1]
            description = self.commands[name][2]
            print("  " + usage.ljust(46) + description)

    def cmd_load(self, args):
        if len(args) == 0:
            raise ShellError(11, "usage: load <file>")
        path = find_file(" ".join(args))   # a file name may contain spaces
        try:
            processes = pcb.read_workload(path)
        except ValueError as error:      # also catches bad text encodings
            raise ShellError(21, str(error))
        except OSError as error:
            raise ShellError(21, "cannot read file: " + str(error))
        self.table.clear()
        for process in processes:
            self.table.add(process)
            self.table.record(None, process, "-", pcb.NEW, "load")
        print("Loaded " + str(len(processes)) + " processes from " + path)

    def cmd_ps(self, args):
        # Concept: Lecture 4, ch. 3 - the process table (one row per PCB) and the tree of processes
        check_arg_count(args, 0, 1, "ps [--tree]")
        if len(args) == 1 and args[0] != "--tree":
            raise ShellError(11, "usage: ps [--tree]")
        if len(self.table) == 0:
            print("(no processes)")
            return
        if len(args) == 1:
            for line in self.table.tree():
                print(line)
            return
        widths = [5, 10, 12, 9, 7, 11, 10, 11, 7]
        header = ["PID", "NAME", "STATE", "ARRIVAL", "BURST", "REMAINING", "PRIORITY", "FIRST_RUN", "FINISH"]
        print(self.table_line(header, widths))
        for process in self.table.all():
            values = [process.pid, process.name, process.state, process.arrival, process.burst,
                      process.remaining, process.priority, show(process.first_run), show(process.finish)]
            print(self.table_line(values, widths))

    def table_line(self, values, widths):
        """Join values into one line, each padded to its column width."""
        line = ""
        for index in range(len(values)):
            line = line + str(values[index]).ljust(widths[index])
        return line.rstrip()

    def cmd_spawn(self, args):
        usage = "spawn <name> <arrival> <burst> <priority>"
        check_arg_count(args, 4, 4, usage)
        name = args[0]
        if "," in name:
            raise ShellError(13, "name must not contain a comma")
        arrival = parse_int(args[1], "arrival", 0, pcb.MAX_TICKS)
        burst = parse_int(args[2], "burst", 1, pcb.MAX_TICKS)
        priority = parse_int(args[3], "priority", 0)
        process = self.table.spawn(name, arrival, burst, priority)
        print("Spawned " + process.name + " with pid " + str(process.pid))

    def cmd_kill(self, args):
        check_arg_count(args, 1, 1, "kill <pid>")
        pid = parse_int(args[0], "pid", 1)
        if pid not in self.table.processes:
            raise ShellError(31, "pid " + str(pid))
        killed = self.table.kill_tree(pid)
        process = killed[-1]
        print("Killed " + process.name + " (pid " + str(pid) + ")")
        if len(killed) > 1:
            names = []
            for child in killed[:-1]:
                names.append(child.name + " (pid " + str(child.pid) + ")")
            print("Cascading termination of its descendants: " + ", ".join(names))

    def cmd_log(self, args):
        # Concept: Lecture 4, ch. 3 - process state diagram: every transition NEW/READY/RUNNING/TERMINATED
        check_arg_count(args, 0, 1, "log [n | clear]")
        if len(args) == 1 and args[0].lower() == "clear":
            self.table.log = []
            print("Log cleared.")
            return
        entries = self.table.log
        if len(args) == 1:
            count = parse_int(args[0], "n", 1)
            entries = entries[-count:]
        if len(entries) == 0:
            print("(log is empty)")
            return
        widths = [6, 5, 10, 12, 12]
        print(self.table_line(["TICK", "PID", "NAME", "FROM", "TO", "EVENT"], widths + [0]))
        for tick, pid, name, old_state, new_state, event in entries:
            print(self.table_line([show(tick), pid, name, old_state, new_state, event], widths + [0]))

    def cmd_fork(self, args):
        check_arg_count(args, 1, 1, "fork <pid>")
        pid = parse_int(args[0], "pid", 1)
        if pid not in self.table.processes:
            raise ShellError(31, "pid " + str(pid))
        child = self.table.fork(pid)
        print("fork: " + self.table.get(pid).name + " (pid " + str(pid) + ") created child " + child.name
              + " (pid " + str(child.pid) + ")")

    def cmd_sched(self, args):
        # Concept: Lecture 7, ch. 6 - CPU scheduling algorithms run on the process table
        usage = "sched <fcfs|sjf|srtf|rr|priority|mlfq> [quantum] [--preempt] [--aging N] [--animate] [--fairness]"
        if len(args) == 0:
            raise ShellError(11, "usage: " + usage)
        algorithm = args[0].lower()
        if algorithm not in scheduler.ALGORITHMS:
            raise ShellError(40, "'" + args[0] + "', choose one of " + ", ".join(scheduler.ALGORITHMS))
        quantum = None
        preempt = False
        aging = None
        animated = False
        fairness = False
        index = 1
        while index < len(args):
            word = args[index]
            if word == "--preempt":
                preempt = True
            elif word == "--animate":
                animated = True
            elif word == "--fairness":
                fairness = True
            elif word == "--aging":
                if index + 1 >= len(args):
                    raise ShellError(11, "--aging needs a number of ticks")
                aging = parse_int(args[index + 1], "aging interval", 1)
                index = index + 1
            elif word.startswith("--"):
                raise ShellError(13, "unknown option " + word)
            elif quantum is None:
                quantum = parse_int(word, "quantum", 1)
            else:
                raise ShellError(11, "usage: " + usage)
            index = index + 1
        if quantum is not None and algorithm != "rr":
            raise ShellError(13, "a quantum is only used by rr")
        if (preempt or aging is not None) and algorithm != "priority":
            raise ShellError(13, "--preempt and --aging only apply to priority")
        if len(self.table) == 0:
            raise ShellError(30, "use load or spawn first")
        if scheduler.simulation_length(self.table.all()) > scheduler.MAX_SIMULATION_TICKS:
            raise ShellError(13, "workload too long to simulate (more than 10,000,000 ticks)")
        result = scheduler.schedule(self.table.all(), algorithm, quantum, preempt, aging)
        if animated:
            animate.animate(result)          # Bonus: replay the finished run as a live Gantt chart
        print(scheduler.format_result(result))
        if fairness:
            print(scheduler.format_fairness(result))   # Stretch: max WT, Jain's index, Little's formula
        self.record_run(result)

    def cmd_sync(self, args):
        # Concept: Lecture 8 and 9, ch. 5 - synchronization demos with real threads, locks and semaphores
        usage = "sync <race|bounded-buffer|philosophers|readers-writers> [threads] [seconds] [--deadlock]"
        check_arg_count(args, 1, 4, usage)
        problem = args[0].lower()
        if problem == "race":
            check_arg_count(args, 1, 3, "sync race [threads] [seconds]")
            threads = 2
            seconds = None                   # no time limit: every thread does all its increments
            if len(args) >= 2:
                threads = parse_int(args[1], "threads", 1, 8)
            if len(args) == 3:
                seconds = parse_int(args[2], "seconds", 1, 60)
            sync_lab.race_demo(threads, seconds=seconds)
        elif problem == "bounded-buffer":
            check_arg_count(args, 1, 3, "sync bounded-buffer [threads] [seconds]")
            pairs = 2
            seconds = 3
            if len(args) >= 2:
                pairs = parse_int(args[1], "threads (producer/consumer pairs)", 1, 10)
            if len(args) == 3:
                seconds = parse_int(args[2], "seconds", 1, 60)
            sync_lab.bounded_buffer_demo(pairs, seconds)
        elif problem == "philosophers":
            deadlock = False
            if "--deadlock" in args:
                deadlock = True
                without_flag = []
                for word in args:
                    if word != "--deadlock":
                        without_flag.append(word)
                args = without_flag
            check_arg_count(args, 1, 3, "sync philosophers [N] [seconds] [--deadlock]")
            count = 5
            seconds = 3
            if deadlock:
                seconds = 2                  # with --deadlock, seconds = watchdog timeout
            if len(args) >= 2:
                count = parse_int(args[1], "philosophers", 2, 20)
            if len(args) == 3:
                seconds = parse_int(args[2], "seconds", 1, 60)
            if deadlock:
                sync_lab.deadlock_demo(count, seconds)
            else:
                sync_lab.philosophers_demo(count, seconds)
        elif problem == "readers-writers":
            check_arg_count(args, 1, 3, "sync readers-writers [readers] [seconds]")
            readers = 3
            seconds = 3
            if len(args) >= 2:
                readers = parse_int(args[1], "readers", 1, 10)
            if len(args) == 3:
                seconds = parse_int(args[2], "seconds", 1, 60)
            sync_lab.readers_writers_demo(readers, 2, seconds)
        else:
            raise ShellError(50, "'" + args[0] + "', choose race, bounded-buffer, philosophers or readers-writers")

    def cmd_bankers(self, args):
        if len(args) == 0:
            raise ShellError(11, "usage: bankers <file>")
        path = find_file(" ".join(args))
        try:
            state = banker.read_banker_file(path)
        except ValueError as error:
            raise ShellError(21, str(error))
        except OSError as error:
            raise ShellError(21, "cannot read file: " + str(error))
        self.banker_state = state
        print(banker.format_need(state))
        print(banker.format_safety(state))

    def cmd_detect(self, args):
        if len(args) == 0:
            raise ShellError(11, "usage: detect <file>")
        path = find_file(" ".join(args))
        try:
            available, allocation, request = banker.read_detection_file(path)
        except ValueError as error:
            raise ShellError(21, str(error))
        except OSError as error:
            raise ShellError(21, "cannot read file: " + str(error))
        print(banker.format_detection(available, allocation, request))

    def cmd_request(self, args):
        # Concept: Lecture 10-11, ch. 7 - a process asks the Banker for resources
        if self.banker_state is None:
            raise ShellError(60, "use bankers <file> first")
        m = self.banker_state.resource_count()
        if len(args) != m + 1:
            raise ShellError(11, "usage: request <pid> <" + str(m) + " numbers>")
        pid_text = args[0]
        if pid_text.upper().startswith("P"):
            pid_text = pid_text[1:]          # accept both 1 and P1
        pid = parse_int(pid_text, "pid", 0)
        if pid >= self.banker_state.process_count():
            raise ShellError(31, "P" + str(pid) + " is not in the Banker's data")
        request = []
        for text in args[1:]:
            request.append(parse_int(text, "request", 0))
        print(banker.request_resources(self.banker_state, pid, request))

    def cmd_mem(self, args):
        if len(args) == 0:
            if self.memory is None:
                raise ShellError(70, "use mem init <KB> first")
            print(self.memory.format_map())
            return
        check_arg_count(args, 2, 2, "mem init <KB>")
        if args[0].lower() != "init":
            raise ShellError(11, "usage: mem init <KB>")
        size = parse_int(args[1], "memory size (KB)", 1)
        self.memory = memory.ContiguousMemory(size)
        print("Memory initialised: " + str(size) + " KB, one hole 0-" + str(size))

    def cmd_malloc(self, args):
        # Concept: Lecture 12, ch. 8 - contiguous allocation; a failure with enough total free memory is external fragmentation
        check_arg_count(args, 3, 3, "malloc <pid> <KB> <first|best|worst>")
        if self.memory is None:
            raise ShellError(70, "use mem init <KB> first")
        pid = parse_int(args[0], "pid", 1)
        size = parse_int(args[1], "size (KB)", 1)
        strategy = args[2].lower()
        if strategy not in memory.STRATEGIES:
            raise ShellError(13, "strategy must be first, best or worst")
        if self.memory.block_of(pid) is not None:
            raise ShellError(71, "pid " + str(pid) + " already has a block, free it first")
        block = self.memory.allocate(pid, size, strategy)
        if block is None:
            message = "FAILED: no hole of " + str(size) + " KB (largest hole " + str(self.memory.largest_hole()) + " KB"
            if self.memory.total_free() >= size:
                message = message + ", total free " + str(self.memory.total_free()) + " KB: external fragmentation"
            print(message + ")")
            return
        print("ALLOCATED pid " + str(pid) + ": " + str(size) + " KB at " + str(block.start) + "-"
              + str(block.end()) + " (" + strategy + " fit)")

    def cmd_free(self, args):
        check_arg_count(args, 1, 1, "free <pid>")
        if self.memory is None:
            raise ShellError(70, "use mem init <KB> first")
        pid = parse_int(args[0], "pid", 1)
        block = self.memory.block_of(pid)
        if block is None:
            raise ShellError(71, "pid " + str(pid) + " has no memory block")
        start = block.start
        size = self.memory.free(pid)
        print("FREED pid " + str(pid) + ": " + str(size) + " KB at " + str(start) + "-" + str(start + size))

    def cmd_pagesize(self, args):
        check_arg_count(args, 1, 1, "pagesize <bytes>")
        self.page_size = parse_int(args[0], "page size", 1)
        print("Page size set to " + str(self.page_size) + " bytes")

    def cmd_pagetable(self, args):
        if len(args) < 2:
            raise ShellError(11, "usage: pagetable <pid> <f0 f1 ...>")
        pid = parse_int(args[0], "pid", 1)
        frames = []
        for text in args[1:]:
            frames.append(parse_int(text, "frame", 0))
        self.page_tables[pid] = frames
        print("Page table for pid " + str(pid) + ": " + str(len(frames)) + " pages, frames " + " ".join(args[1:]))

    def cmd_translate(self, args):
        check_arg_count(args, 2, 2, "translate <pid> <logical>")
        pid = parse_int(args[0], "pid", 1)
        logical = parse_int(args[1], "logical address", 0)
        if pid not in self.page_tables:
            raise ShellError(72, "use pagetable " + str(pid) + " <f0 f1 ...> first")
        print(memory.format_translation(self.page_size, self.page_tables[pid], logical))

    def cmd_probe(self, args):
        # Concept: Lecture 3, 4 and 7 - real processes under the Linux scheduler (nice, policies, cores)
        check_arg_count(args, 0, 2, "probe [runs] | probe compare [runs]")
        compare = len(args) > 0 and args[0].lower() == "compare"
        if compare:
            args = args[1:]
        elif len(args) == 2:
            raise ShellError(11, "usage: probe [runs] | probe compare [runs]")
        runs = 1
        if len(args) == 1:
            runs = parse_int(args[0], "runs", 1, 10)
        reason = probe.unsupported_reason()
        if reason is not None:
            raise ShellError(80, reason)
        if compare:
            probe.run_compare(runs)      # Stretch: SCHED_OTHER/BATCH/RR, 1 core vs all cores
        else:
            probe.run_probe(runs)

    def cmd_bench(self, args):
        # Concept: Lecture 7, ch. 6 - algorithm evaluation by simulation (bench.csv, fairness.csv)
        check_arg_count(args, 0, 1, "bench [seeds]")
        seeds = 10
        if len(args) == 1:
            seeds = parse_int(args[0], "seeds", 1, 100)
        base_seed = 1
        if self.seed is not None:
            base_seed = self.seed            # --seed N moves the whole seed range
        path = os.path.join("results", "bench.csv")
        print("bench: 3 workloads x " + str(seeds) + " seeds (" + str(base_seed) + ".."
              + str(base_seed + seeds - 1) + ") x 5 algorithms, RR quanta 1 2 4 8 16")
        fairness_path = os.path.join("results", "fairness.csv")
        rows = bench.run_bench(seeds, base_seed, path, fairness_path)
        for line in bench.summary_lines(rows):
            print(line)
        print("Wrote " + str(len(rows)) + " rows to " + path + " and " + fairness_path)

    def cmd_tlb(self, args):
        if len(args) < 2:
            raise ShellError(11, "usage: tlb <pid> <logical> [logical ...]")
        pid = parse_int(args[0], "pid", 1)
        if pid not in self.page_tables:
            raise ShellError(72, "use pagetable " + str(pid) + " <f0 f1 ...> first")
        addresses = []
        for text in args[1:]:
            addresses.append(parse_int(text, "logical address", 0))
        print(memory.tlb_run(self.page_size, self.page_tables[pid], addresses))

    def cmd_pagerep(self, args):
        # Concept: Textbook ch. 9 - page-replacement algorithms and Belady's anomaly
        usage = "pagerep <fifo|lru|opt|all> <frames> <reference string> | pagerep belady"
        if len(args) == 1 and args[0].lower() == "belady":
            print(memory.belady_demo())
            return
        if len(args) < 3:
            raise ShellError(11, "usage: " + usage)
        algorithm = args[0].lower()
        if algorithm != "all" and algorithm not in memory.REPLACEMENT_ALGORITHMS:
            raise ShellError(73, "'" + args[0] + "', choose fifo, lru, opt or all")
        frame_count = parse_int(args[1], "frames", 1, 64)
        references = []
        for word in " ".join(args[2:]).replace(",", " ").split():
            references.append(parse_int(word, "page number", 0))
        if len(references) == 0 or len(references) > 1000:
            raise ShellError(13, "give between 1 and 1000 page references")
        if algorithm == "all":
            for name in memory.REPLACEMENT_ALGORITHMS:
                print(memory.format_replacement(name, frame_count, references, False))
        else:
            print(memory.format_replacement(algorithm, frame_count, references, True))

    def record_run(self, result):
        """Copy the outcome of a run back into the process table, so ps and log show it."""
        for tick, pid, name, old_state, new_state in result.transitions:
            self.table.log.append((tick, pid, name, old_state, new_state, "sched " + result.algorithm))
        for finished in result.processes:
            process = self.table.get(finished.pid)
            process.state = finished.state
            process.remaining = finished.remaining
            process.first_run = finished.first_run
            process.finish = finished.finish

    def cmd_reset(self, args):
        check_arg_count(args, 0, 0, "reset")
        self.table.clear()
        self.table.log = []
        self.banker_state = None
        self.memory = None
        self.page_size = 4096
        self.page_tables = {}
        print("Reset: process table, log, Banker's data, memory and page tables cleared.")

    def cmd_exit(self, args):
        check_arg_count(args, 0, 0, "exit")
        print("Bye.")
        self.running = False
