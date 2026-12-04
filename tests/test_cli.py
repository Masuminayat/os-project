"""C4: every shell command works non-interactively through --script, together with --seed."""

import os

from minios import shell
from minios.__main__ import main

WORKLOADS = os.path.abspath("workloads")

# One line (or more) per command; {W} becomes the absolute workloads folder, because the
# test runs in a temporary folder so that bench and probe cannot overwrite results/.
SCRIPT = """help
help errors
load {W}/sample.csv
ps
spawn web 4 2 0
fork 5
ps --tree
log 5
kill 5
sched fcfs
sched rr 4 --fairness
sched mlfq
sched priority --preempt --aging 2
sched srtf --animate
log clear
sync race 2
sync bounded-buffer 1 1
sync philosophers 2 1
sync philosophers 2 1 --deadlock
sync readers-writers 1 1
bankers {W}/bankers.txt
request 1 1 0 2
detect {W}/detect_deadlock.txt
mem init 1024
malloc 1 100 first
mem
free 1
pagesize 4096
pagetable 1 5 2 7 1
translate 1 9000
tlb 1 0 4100
pagerep fifo 3 1 2 3 4 1 2 5
pagerep belady
bench 1
probe 1
reset
exit
"""


def test_script_covers_every_registered_command():
    used = set()
    for line in SCRIPT.splitlines():
        used.add(line.split()[0])
    registered = set(shell.MiniShell().commands)
    assert registered - used == set()          # a new command must be added to SCRIPT


def test_every_command_runs_from_a_script_with_a_seed(tmp_path, monkeypatch, capsys):
    script = tmp_path / "all_commands.txt"
    script.write_text(SCRIPT.replace("{W}", WORKLOADS))
    monkeypatch.chdir(tmp_path)
    assert main(["--seed", "7", "--script", str(script)]) == 0
    out = capsys.readouterr().out
    assert "minios> ERR 99" not in out and "Traceback" not in out   # (help errors lists ERR 99 itself)
    assert out.count("minios> ") == len(SCRIPT.splitlines())    # every line ran
    assert "AVG_WT=5.75" in out                                  # FCFS self-check
    assert "SAFE: P1,P3,P4,P0,P2" in out
    assert "PHYSICAL=29480" in out
    assert out.rstrip().endswith("Bye.")
    assert os.path.exists(tmp_path / "results" / "bench.csv")   # written here, not in the repo
