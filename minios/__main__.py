"""Entry point (constraint C4).

    python3 -m minios                         interactive shell
    python3 -m minios --script file.txt       run the commands in a file
    python3 -m minios --seed 42               make random choices repeatable
    python3 -m minios probe                   run one command and exit
"""

import argparse
import random
import sys

from minios.shell import MiniShell


def main(argv=None):
    # Concept: Lecture 1-2, ch. 1-2 - user interfaces to the OS: interactive (CLI) and batch (script)
    parser = argparse.ArgumentParser(prog="minios", description="MiniOS operating-system simulator")
    parser.add_argument("--script", help="run the commands in this file, then exit")
    parser.add_argument("--seed", type=int, help="random seed for reproducible results")
    # REMAINDER: everything after the command name belongs to the command (e.g. --deadlock).
    parser.add_argument("command", nargs=argparse.REMAINDER, help="one command to run, then exit (e.g. probe)")
    options = parser.parse_args(argv)

    if options.seed is not None:
        random.seed(options.seed)
    shell = MiniShell(seed=options.seed)

    if options.script is not None:
        shell.run_script(options.script)
    elif len(options.command) > 0:
        shell.execute(" ".join(options.command))
    else:
        print("MiniOS shell. Type help for the command list, exit to quit.")
        shell.run_interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
