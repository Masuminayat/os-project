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


def test_srtf_self_check():
    result = scheduler.schedule(sample(), "srtf")
    assert averages(result) == (5.00, 10.50, 4.25, 4)
    assert scheduler.format_gantt(result.timeline) == "GANTT: [0-P1-1] [1-P2-4] [4-P1-8] [8-P4-14] [14-P3-22]"


def test_rr_quantum_4_self_check():
    result = scheduler.schedule(sample(), "rr", 4)
    assert averages(result) == (9.25, 14.75, 4.00, 6)
    assert scheduler.format_gantt(result.timeline) == (
        "GANTT: [0-P1-4] [4-P2-7] [7-P3-11] [11-P4-15] [15-P1-16] [16-P3-20] [20-P4-22]")


def test_rr_new_arrival_joins_queue_before_preempted_process():
    # A's quantum ends at tick 2, the same tick B arrives: B must run next (rule C5).
    jobs = [pcb.PCB(1, "A", 0, 4, 0), pcb.PCB(2, "B", 2, 2, 0)]
    result = scheduler.schedule(jobs, "rr", 2)
    assert scheduler.format_gantt(result.timeline) == "GANTT: [0-A-2] [2-B-4] [4-A-6]"


def test_priority_is_non_preemptive_and_lower_number_wins():
    result = scheduler.schedule(pcb.read_workload("workloads/gaps.csv"), "priority")
    # P1 keeps the CPU although P3 (priority 1) arrives while it runs.
    assert scheduler.format_gantt(result.timeline) == (
        "GANTT: [0-IDLE-2] [2-P1-6] [6-P3-7] [7-P2-9] [9-IDLE-12] [12-P4-15]")


def test_idle_gaps_lower_cpu_utilization():
    result = scheduler.schedule(pcb.read_workload("workloads/gaps.csv"), "fcfs")
    assert result.busy_ticks() == 10
    assert result.makespan() == 15
    assert "CPU_UTIL=66.67%" in scheduler.format_result(result)


def test_sched_command_handles_quantum_and_errors(capsys):
    from minios.shell import MiniShell
    sh = MiniShell()
    sh.execute("load workloads/sample.csv")
    sh.execute("sched rr 4")
    sh.execute("sched rr 0")
    sh.execute("sched fcfs 3")
    out = capsys.readouterr().out
    assert "SWITCHES=6" in out
    assert "ERR 13: " in out
    assert out.count("ERR ") == 2


def test_mlfq_demotes_and_higher_queue_preempts():
    # A uses its Q0 quantum (4) and drops to Q1; B arrives in Q0 at tick 6 and
    # pre-empts A; A later uses a full Q1 quantum (8) and ends in Q2 (FCFS).
    jobs = [pcb.PCB(1, "A", 0, 20, 1), pcb.PCB(2, "B", 6, 2, 1)]
    result = scheduler.schedule(jobs, "mlfq")
    assert scheduler.format_gantt(result.timeline) == "GANTT: [0-A-6] [6-B-8] [8-A-22]"
    assert result.levels == {1: 2, 2: 0}
    assert scheduler.format_result(result).endswith("MLFQ FINAL QUEUES: A=Q2 B=Q0")


def test_mlfq_short_jobs_finish_in_the_top_queue():
    result = scheduler.schedule(sample(), "mlfq")
    assert result.levels[2] == 0          # P2 (burst 3) finishes inside its first quantum
    assert result.levels[3] == 1          # P3 (burst 8) needed a second queue


def test_mlfq_rejects_a_quantum():
    with pytest.raises(ValueError):
        scheduler.schedule(sample(), "mlfq", 4)


def low_job(result):
    for process in result.processes:
        if process.name == "LOW":
            return process
    return None


def test_priority_starves_a_low_job_and_aging_fixes_it():
    jobs = pcb.read_workload("workloads/starve.csv")
    plain = scheduler.schedule(jobs, "priority")
    aged = scheduler.schedule(jobs, "priority", aging=2)
    assert low_job(plain).finish == 35          # runs last, after all eight high-priority jobs
    assert low_job(aged).finish == 23           # aging lifted it ahead of H6, H7 and H8
    assert ("LOW", 9, 0) in aged.aged
    assert jobs[0].priority == 9                # the loaded PCB keeps its real priority


def test_preemptive_priority_interrupts_a_lower_priority_job():
    result = scheduler.schedule(sample(), "priority", preempt=True)
    # P2 (priority 1) arrives at tick 1 and pre-empts P1 (priority 2).
    assert scheduler.format_gantt(result.timeline) == "GANTT: [0-P1-1] [1-P2-4] [4-P1-8] [8-P4-14] [14-P3-22]"
    assert "AGING" not in scheduler.format_result(result)


def test_preempt_and_aging_only_for_priority():
    with pytest.raises(ValueError):
        scheduler.schedule(sample(), "fcfs", preempt=True)
    with pytest.raises(ValueError):
        scheduler.schedule(sample(), "priority", aging=0)


def test_fairness_metrics_on_the_sample_fcfs_run():
    result = scheduler.schedule(sample(), "fcfs")
    assert result.max_waiting() == 13                      # P4 waits 13 ticks
    assert round(result.jain_index(), 3) == 0.833          # x = 5/5, 3/7, 8/14, 6/19
    length, arrival_rate, wait = result.little()
    assert round(length, 3) == 2.045                       # sum of TAT 45 / makespan 22
    assert abs(length - arrival_rate * wait) < 1e-9        # Little's formula L = lambda * W


def test_aging_lowers_the_worst_wait_of_the_starving_process():
    processes = pcb.read_workload("workloads/starve.csv")
    plain = scheduler.schedule(processes, "priority")
    aged = scheduler.schedule(processes, "priority", aging=2)
    assert plain.max_waiting() == 32
    assert aged.max_waiting() == 20
