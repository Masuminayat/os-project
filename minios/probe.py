"""Ubuntu validation experiment (M5): real child processes on the real Linux kernel.

Concept: Lecture 3, 4 and 7 - process creation (fork + exec), nice values and
how the Linux scheduler shares one CPU between CPU-bound and I/O-bound work.
The simulator is only a model; this module measures the real kernel.
Linux only: it needs /proc, taskset and nice.
"""

import csv
import os
import shutil
import subprocess
import sys
import time

NICE_VALUES = [0, 5, 10]
GROUPS = ["cpu", "io"]

# A CPU-bound child: pure computation, it never blocks, so the kernel has to
# pre-empt it (non-voluntary context switches).
CPU_CHILD_CODE = """
total = 0
for i in range(15000000):
    total = total + i * i
"""

# An I/O-bound child: short bursts of work, then it blocks on disk writes and
# sleeps, giving the CPU away by itself (voluntary context switches).
IO_CHILD_CODE = """
import os, tempfile, time
handle, path = tempfile.mkstemp()
os.close(handle)
for i in range(150):
    with open(path, "w") as f:
        f.write("x" * 4096)
        f.flush()
        os.fsync(f.fileno())
    time.sleep(0.005)
os.remove(path)
"""


def unsupported_reason():
    """None if the probe can run here, otherwise a short reason why not."""
    if not sys.platform.startswith("linux"):
        return "probe needs Linux (/proc, taskset, nice); this system is " + sys.platform
    if not os.path.isdir("/proc"):
        return "/proc is not mounted"
    if shutil.which("taskset") is None:
        return "taskset not found (sudo apt install util-linux)"
    if shutil.which("nice") is None:
        return "nice not found (sudo apt install coreutils)"
    return None


def child_command(group, nice, pinned=True):
    """The command line for one child: pinned to CPU 0 with taskset, started with nice.

    taskset and nice both replace themselves with the next program (exec), so
    the pid we get back from Popen is the pid of the Python child itself.
    pinned=False leaves out taskset, so the child may run on any core.
    """
    if group == "cpu":
        code = CPU_CHILD_CODE
    else:
        code = IO_CHILD_CODE
    command = ["nice", "-n", str(nice), sys.executable, "-c", code]
    if pinned:
        command = ["taskset", "-c", "0"] + command
    return command


class Child:
    """What we know about one launched child process."""

    def __init__(self, run, group, nice, process, start):
        self.run = run
        self.group = group
        self.nice = nice
        self.process = process      # the subprocess.Popen object
        self.pid = process.pid
        self.start = start          # time.perf_counter() at launch
        self.end = None
        self.user_s = None
        self.system_s = None
        self.voluntary = None
        self.nonvoluntary = None

    def label(self):
        return self.group + "-nice" + str(self.nice)


def launch_children(run, clock, pinned=True, policy=None):
    """Start 3 CPU-bound and 3 I/O-bound children with nice 0, 5 and 10 (fork + exec).

    policy (Stretch): a Linux scheduling policy given to each child with
    os.sched_setscheduler right after it starts; the policy survives the exec.
    """
    children = []
    for group in GROUPS:
        for nice in NICE_VALUES:
            process = subprocess.Popen(child_command(group, nice, pinned))
            if policy is not None:
                os.sched_setscheduler(process.pid, policy, os.sched_param(policy_priority(policy)))
            children.append(Child(run, group, nice, process, clock()))
    return children


# ---------------------------------------------------------------- Stretch: policies and cores

def policy_priority(policy):
    """Real-time policies (SCHED_RR, SCHED_FIFO) need a priority 1-99; the others use 0."""
    if policy == getattr(os, "SCHED_RR", None):
        return 10
    return 0


def policy_allowed(policy):
    """Try the policy on a short `sleep` child: SCHED_RR needs root (CAP_SYS_NICE)."""
    helper = subprocess.Popen(["sleep", "1"])
    try:
        os.sched_setscheduler(helper.pid, policy, os.sched_param(policy_priority(policy)))
        return True
    except PermissionError:
        return False
    finally:
        helper.kill()
        helper.wait()


def compare_configurations():
    """(name, policy name, cores, policy constant, pinned) for every configuration we compare."""
    return [
        ("1core-other", "SCHED_OTHER", "1", None, True),
        ("1core-batch", "SCHED_BATCH", "1", os.SCHED_BATCH, True),
        ("1core-rr", "SCHED_RR", "1", os.SCHED_RR, True),
        ("allcores-other", "SCHED_OTHER", str(os.cpu_count()), None, False),
    ]


# ---------------------------------------------------------------- reading /proc

def parse_status(text):
    """(voluntary, nonvoluntary) context switches from the text of /proc/<pid>/status."""
    voluntary = None
    nonvoluntary = None
    for line in text.splitlines():
        if line.startswith("voluntary_ctxt_switches:"):
            voluntary = int(line.split(":")[1])
        elif line.startswith("nonvoluntary_ctxt_switches:"):
            nonvoluntary = int(line.split(":")[1])
    return voluntary, nonvoluntary


def parse_stat(text, ticks_per_second):
    """(user seconds, system seconds) from the text of /proc/<pid>/stat.

    Field 2 is the program name in brackets and may itself contain spaces or
    brackets, so we only split what comes after the LAST ')'. After it,
    field 3 (state) is index 0, so field 14 (utime) is index 11 and
    field 15 (stime) is index 12. Both are counted in clock ticks.
    """
    after_name = text[text.rindex(")") + 1:].split()
    utime = int(after_name[11])
    stime = int(after_name[12])
    return utime / ticks_per_second, stime / ticks_per_second


def read_proc(child):
    """Fill in a finished child's switches and CPU times from /proc."""
    ticks_per_second = os.sysconf("SC_CLK_TCK")
    try:
        with open("/proc/" + str(child.pid) + "/status") as handle:
            child.voluntary, child.nonvoluntary = parse_status(handle.read())
        with open("/proc/" + str(child.pid) + "/stat") as handle:
            child.user_s, child.system_s = parse_stat(handle.read(), ticks_per_second)
    except OSError:
        pass    # the values stay None and are written as empty cells


def wait_and_measure(children, clock):
    """Wait for every child; read /proc for each one just before reaping it."""
    # Concept: Lecture 4, ch. 3 - process termination: a dead child stays a zombie (its PCB is kept) until the parent waits
    waiting = list(children)
    while len(waiting) > 0:
        still_running = []
        for child in waiting:
            # WNOWAIT: tell us if it exited, but do NOT reap it yet, so /proc/<pid> still exists.
            info = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if info is None:
                still_running.append(child)
                continue
            child.end = clock()
            read_proc(child)
            child.process.wait()            # now reap the zombie
        waiting = still_running
        if len(waiting) > 0:
            time.sleep(0.01)                # poll again shortly (real time; this is not the simulator)


# ---------------------------------------------------------------- results

def run_command(command):
    """Run a system command and return its output (or a note if it is missing)."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=20)
        return result.stdout + result.stderr
    except (OSError, subprocess.SubprocessError) as error:
        return "(could not run " + " ".join(command) + ": " + str(error) + ")\n"


def system_snapshot():
    """uname -r, ps and pstree output, taken while the children are running."""
    commands = [["uname", "-r"], ["ps", "-eo", "pid,ni,pri,stat,comm"], ["pstree", "-p", str(os.getpid())]]
    text = ""
    for command in commands:
        text = text + "$ " + " ".join(command) + "\n" + run_command(command) + "\n"
    return text


def cell(value, digits):
    """A CSV/table cell: empty if unknown, otherwise rounded."""
    if value is None:
        return ""
    if digits == 0:
        return str(int(round(value)))      # counts: 586, not 586.0
    return str(round(value, digits))


def write_csv(children, path):
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")   # LF on every OS, as git stores it
        writer.writerow(["run", "group", "nice", "pid", "wall_s", "user_s", "sys_s",
                         "voluntary_ctxt_switches", "nonvoluntary_ctxt_switches"])
        for child in children:
            wall = None
            if child.end is not None:
                wall = child.end - child.start
            writer.writerow([child.run, child.group, child.nice, child.pid, cell(wall, 3),
                             cell(child.user_s, 2), cell(child.system_s, 2),
                             cell(child.voluntary, 0), cell(child.nonvoluntary, 0)])


def mean(values):
    known = []
    for value in values:
        if value is not None:
            known.append(value)
    if len(known) == 0:
        return None
    return sum(known) / len(known)


def summary_lines(children):
    """One line per (group, nice): averages over all runs."""
    # Concept: Lecture 7, ch. 6 - comparing CPU-bound and I/O-bound processes under the real scheduler
    widths = [10, 6, 9, 9, 9, 12, 12]
    header = ["GROUP", "NICE", "WALL_S", "USER_S", "SYS_S", "VOLUNTARY", "NONVOLUNTARY"]
    lines = [join_cells(header, widths)]
    for group in GROUPS:
        for nice in NICE_VALUES:
            walls = []
            users = []
            systems = []
            vols = []
            nonvols = []
            for child in children:
                if child.group == group and child.nice == nice:
                    if child.end is not None:
                        walls.append(child.end - child.start)
                    users.append(child.user_s)
                    systems.append(child.system_s)
                    vols.append(child.voluntary)
                    nonvols.append(child.nonvoluntary)
            row = [group, nice, cell(mean(walls), 2), cell(mean(users), 2), cell(mean(systems), 2),
                   cell(mean(vols), 0), cell(mean(nonvols), 0)]
            lines.append(join_cells(row, widths))
    return lines


def join_cells(values, widths):
    line = ""
    for index in range(len(values)):
        line = line + str(values[index]).ljust(widths[index])
    return line.rstrip()


def group_means(children, group):
    """(wall, user, voluntary, nonvoluntary) means for one group of children."""
    walls = []
    users = []
    vols = []
    nonvols = []
    for child in children:
        if child.group == group:
            if child.end is not None:
                walls.append(child.end - child.start)
            users.append(child.user_s)
            vols.append(child.voluntary)
            nonvols.append(child.nonvoluntary)
    return mean(walls), mean(users), mean(vols), mean(nonvols)


def compare_lines(results):
    """Summary of `probe compare`: one line per configuration and group, averaged over runs and nice."""
    # Concept: Lecture 7, ch. 6 - scheduling policies (normal, batch, real-time RR) and multiprocessor scheduling
    widths = [16, 13, 7, 6, 9, 9, 11, 13, 22]
    header = ["CONFIG", "POLICY", "CORES", "GROUP", "WALL_S", "USER_S", "VOLUNTARY",
              "NONVOLUNTARY", "WALL nice 0/5/10"]
    lines = [join_cells(header, widths)]
    for name, policy_name, cores, children in results:
        if children is None:
            lines.append(join_cells([name, policy_name, cores, "-", "not permitted (run as root)"], widths))
            continue
        for group in GROUPS:
            wall, user, vols, nonvols = group_means(children, group)
            per_nice = []
            for nice in NICE_VALUES:
                walls = []
                for child in children:
                    if child.group == group and child.nice == nice and child.end is not None:
                        walls.append(child.end - child.start)
                per_nice.append(cell(mean(walls), 2))
            row = [name, policy_name, cores, group, cell(wall, 2), cell(user, 2), cell(vols, 0),
                   cell(nonvols, 0), "/".join(per_nice)]
            lines.append(join_cells(row, widths))
    return lines


def write_compare_csv(results, path):
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")   # LF on every OS, as git stores it
        writer.writerow(["config", "policy", "cores", "run", "group", "nice", "pid", "wall_s", "user_s",
                         "sys_s", "voluntary_ctxt_switches", "nonvoluntary_ctxt_switches"])
        for name, policy_name, cores, children in results:
            if children is None:
                continue
            for child in children:
                wall = None
                if child.end is not None:
                    wall = child.end - child.start
                writer.writerow([name, policy_name, cores, child.run, child.group, child.nice, child.pid,
                                 cell(wall, 3), cell(child.user_s, 2), cell(child.system_s, 2),
                                 cell(child.voluntary, 0), cell(child.nonvoluntary, 0)])


def run_compare(runs=1, results_dir="results"):
    """Stretch: the same 6 children under SCHED_OTHER, SCHED_BATCH and SCHED_RR on one core,
    and under SCHED_OTHER on all cores. Writes results/probe_compare.csv."""
    # Concept: Lecture 7, ch. 6 - Linux scheduling classes and multiprocessor scheduling, measured on the real kernel
    reason = unsupported_reason()
    if reason is not None:
        raise RuntimeError(reason)
    os.makedirs(results_dir, exist_ok=True)
    results = []
    for name, policy_name, cores, policy, pinned in compare_configurations():
        if policy is not None and not policy_allowed(policy):
            print(name + ": " + policy_name + " not permitted for this user (needs root), skipped")
            results.append((name, policy_name, cores, None))
            continue
        children = []
        for run in range(1, runs + 1):
            print(name + " run " + str(run) + "/" + str(runs) + ": " + policy_name + " on " + cores + " core(s)")
            launched = launch_children(run, time.perf_counter, pinned, policy)
            wait_and_measure(launched, time.perf_counter)
            children.extend(launched)
        results.append((name, policy_name, cores, children))
    csv_path = os.path.join(results_dir, "probe_compare.csv")
    write_compare_csv(results, csv_path)
    for line in compare_lines(results):
        print(line)
    print("Wrote " + csv_path)
    return results


def run_probe(runs=1, results_dir="results"):
    """The whole experiment. Returns the list of children (raises RuntimeError off Linux)."""
    # Concept: Lecture 3, 4 and 7 - validating the scheduling model against the real Linux kernel
    reason = unsupported_reason()
    if reason is not None:
        raise RuntimeError(reason)
    os.makedirs(results_dir, exist_ok=True)
    everything = []
    snapshot = None
    for run in range(1, runs + 1):
        print("run " + str(run) + "/" + str(runs) + ": 3 CPU-bound + 3 I/O-bound children, nice 0/5/10, taskset -c 0")
        children = launch_children(run, time.perf_counter)
        if snapshot is None:
            # Give taskset and nice half a second to exec into python3, so ps and
            # pstree show the real children with their nice values. Wall time is
            # measured from launch, so this pause does not change the results.
            time.sleep(0.5)
            snapshot = system_snapshot()   # taken while this run's children are alive
        wait_and_measure(children, time.perf_counter)
        everything.extend(children)

    csv_path = os.path.join(results_dir, "probe.csv")
    write_csv(everything, csv_path)
    with open(os.path.join(results_dir, "system.txt"), "w") as handle:
        handle.write(snapshot)
    for line in summary_lines(everything):
        print(line)
    print("Wrote " + csv_path + " and " + os.path.join(results_dir, "system.txt"))
    return everything
