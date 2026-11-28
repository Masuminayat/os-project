"""Self-check tests for the CPU scheduler (M1) on the sample workload."""

import pytest

from minios import pcb, scheduler


def sample():
    return pcb.read_workload("workloads/sample.csv")


def averages(result):
    """(AVG_WT, AVG_TAT, AVG_RT, SWITCHES) rounded the way the output prints them."""
    return (round(result.average(result.waiting), 2),
            round(result.average(result.turnaround), 2),
            round(result.average(result.response), 2),
            result.switches)


def test_fcfs_self_check():
    result = scheduler.schedule(sample(), "fcfs")
    assert averages(result) == (5.75, 11.25, 5.75, 3)


def test_fcfs_exact_output_matches_the_brief():
    text = scheduler.format_result(scheduler.schedule(sample(), "fcfs"))
    lines = text.splitlines()
    assert lines[0] == "GANTT: [0-P1-5] [5-P2-8] [8-P3-16] [16-P4-22]"
    assert lines[1] == "PID CT TAT WT RT"
    assert lines[2] == "P1 5 5 0 0"
    assert lines[-1] == ("AVG_WT=5.75 AVG_TAT=11.25 AVG_RT=5.75 CPU_UTIL=100.00% "
                         "THROUGHPUT=0.18 SWITCHES=3")


def test_sjf_self_check():
    result = scheduler.schedule(sample(), "sjf")
    assert averages(result) == (5.25, 10.75, 5.25, 3)
    assert scheduler.format_gantt(result.timeline) == "GANTT: [0-P1-5] [5-P2-8] [8-P4-14] [14-P3-22]"


def test_sjf_tie_break_earlier_arrival_then_lower_pid():
    jobs = [pcb.PCB(1, "A", 0, 4, 0),    # runs first (only one there)
            pcb.PCB(3, "C", 1, 2, 0),    # same burst as B and D, arrived earlier than D
            pcb.PCB(2, "B", 1, 2, 0),    # same burst and arrival as C, lower pid -> before C
            pcb.PCB(4, "D", 2, 2, 0)]
    result = scheduler.schedule(jobs, "sjf")
    assert scheduler.format_gantt(result.timeline) == "GANTT: [0-A-4] [4-B-6] [6-C-8] [8-D-10]"


def test_scheduler_does_not_change_the_original_pcbs():
    jobs = sample()
    scheduler.schedule(jobs, "fcfs")
    assert jobs[0].state == pcb.NEW
    assert jobs[0].remaining == 5


def test_unknown_algorithm_is_rejected():
    with pytest.raises(ValueError):
        scheduler.schedule(sample(), "lottery")
