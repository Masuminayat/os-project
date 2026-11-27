"""MiniOS command shell (REPL).

Concept: Lecture 4, ch. 3 - the shell is the user's interface to the OS.
It reads one command, runs it, prints the result and shows the prompt again.
"""

import os

from minios import pcb

PROMPT = "minios> "

# Every error code the shell can print, in one table (constraint C6).
# A bad command or argument prints:  ERR <code>: <message>
ERROR_CODES = {
    10: "unknown command",
    11: "wrong number of arguments",
    20: "file not found",
    21: "bad file format",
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
        self.seed = seed
        self.table = pcb.ProcessTable()
        self.running = True

        # command name -> (method, usage text, short description)
        self.commands = {}
        self.register("help", self.cmd_help, "help", "list all commands")
        self.register("load", self.cmd_load, "load <file>", "load a workload CSV into the process table")
        self.register("exit", self.cmd_exit, "exit", "leave MiniOS")

    def register(self, name, method, usage, description):
        self.commands[name] = (method, usage, description)

    def execute(self, line):
        """Run one command line. Errors are printed, never raised."""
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

    def run_interactive(self):
        """The read-eval-print loop."""
        while self.running:
            try:
                line = input(PROMPT)
            except EOFError:
                print()
                break
            self.execute(line)

    # ----- commands -----

    def cmd_help(self, args):
        check_arg_count(args, 0, 0, "help")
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
        print("Loaded " + str(len(processes)) + " processes from " + path)

    def cmd_exit(self, args):
        check_arg_count(args, 0, 0, "exit")
        print("Bye.")
        self.running = False
