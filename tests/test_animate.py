"""Tests for the bonus live Gantt chart (sched <algo> --animate)."""

import io

from minios import animate
from minios import pcb
from minios import scheduler
from minios import shell


class FakeTerminal(io.StringIO):
    """A StringIO that says it is a terminal, so the redraw path runs."""

    def isatty(self):
        return True


def sample_result(algorithm, quantum=None):
    table = pcb.ProcessTable()
    for process in pcb.read_workload("workloads/sample.csv"):
        table.add(process)
    return scheduler.schedule(table.all(), algorithm, quantum)


def test_normal_sched_output_is_unchanged_after_the_chart(capsys):
    sh = shell.MiniShell()
    sh.execute("load workloads/sample.csv")
    capsys.readouterr()
    sh.execute("sched rr 4")
    plain = capsys.readouterr().out
    sh.execute("sched rr 4 --animate")
    animated = capsys.readouterr().out
    assert animated.startswith("ANIMATE rr  t=22/22")
    assert animated.endswith(plain)                   # exact same GANTT, table and summary
    assert "\033[" not in animated                    # not a terminal: no cursor codes


def test_final_frame_shows_running_and_waiting_ticks():
    out = io.StringIO()
    animate.animate(sample_result("fcfs"), out)
    lines = out.getvalue().splitlines()
    assert lines[3] == "P1    #####                   TERMINATED"
    assert lines[4] == "P2     ....###                TERMINATED"   # arrives at 1, waits 4, runs 3


def test_terminal_redraws_every_tick_with_cursor_up():
    out = FakeTerminal()
    animate.animate(sample_result("srtf"), out, delay=0)
    text = out.getvalue()
    frames = text.count("ANIMATE srtf")
    assert frames == 22 + 1                           # t=0 .. t=22, one frame per column
    assert "\033[7A" in text                          # 3 header lines + 4 processes redrawn in place
    assert "t=22/22" in text
    assert text.endswith("\033[?25h")                 # the cursor is shown again


def test_long_timeline_is_scaled_to_fit():
    processes = [pcb.PCB(1, "A", 0, 400, 1), pcb.PCB(2, "B", 0, 300, 2)]
    result = scheduler.schedule(processes, "fcfs")
    out = io.StringIO()
    animate.animate(result, out)
    lines = out.getvalue().splitlines()
    assert "1 column = 12 ticks" in lines[0]          # 700 ticks / 60 columns, rounded up
    ruler = lines[2][len("IDLE  "):]
    assert len(ruler) == 59                           # 700 / 12 rounded up: fits in 60 columns
    assert lines[3].startswith("A     " + "#" * 34 + " ")   # A runs ticks 0-399 = columns 0-33


def test_bad_animate_option_is_an_error(capsys):
    sh = shell.MiniShell()
    sh.execute("load workloads/sample.csv")
    sh.execute("sched fcfs --animat")
    assert "ERR 13: " in capsys.readouterr().out


def test_workload_longer_than_the_simulation_cap_is_refused(capsys):
    sh = shell.MiniShell()
    for number in range(11):
        sh.execute("spawn big" + str(number) + " 0 1000000 1")
    capsys.readouterr()
    sh.execute("sched fcfs")
    assert capsys.readouterr().out.startswith("ERR 13: ")
