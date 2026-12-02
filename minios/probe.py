"""Ubuntu validation experiment (M5): real child processes on the real Linux kernel.

Concept: Lecture 3, 4 and 7 - process creation (fork + exec), nice values and
how the Linux scheduler shares one CPU between CPU-bound and I/O-bound work.
The simulator is only a model; this module measures the real kernel.
Linux only: it needs /proc, taskset and nice.
"""

import os
import shutil
import subprocess
import sys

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


def child_command(group, nice):
    """The command line for one child: pinned to CPU 0 with taskset, started with nice.

    taskset and nice both replace themselves with the next program (exec), so
    the pid we get back from Popen is the pid of the Python child itself.
    """
    if group == "cpu":
        code = CPU_CHILD_CODE
    else:
        code = IO_CHILD_CODE
    return ["taskset", "-c", "0", "nice", "-n", str(nice), sys.executable, "-c", code]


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


def launch_children(run, clock):
    """Start 3 CPU-bound and 3 I/O-bound children with nice 0, 5 and 10 (fork + exec)."""
    children = []
    for group in GROUPS:
        for nice in NICE_VALUES:
            process = subprocess.Popen(child_command(group, nice))
            children.append(Child(run, group, nice, process, clock()))
    return children
