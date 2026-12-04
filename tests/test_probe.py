"""Tests for the Ubuntu probe (M5). The /proc parsers are tested with sample text,
so these tests also run on machines that are not Linux."""

import csv

from minios import probe
from minios.shell import MiniShell

STATUS_SAMPLE = """Name:\tpython3
State:\tZ (zombie)
Pid:\t4242
voluntary_ctxt_switches:\t153
nonvoluntary_ctxt_switches:\t87
"""

# Field 2 (the name) contains a space and a bracket on purpose.
STAT_SAMPLE = ("4242 (odd) name) Z 4200 4242 4200 0 -1 4194560 300 0 0 0 "
               "250 12 0 0 25 5 1 0 100 0 0")


def test_parse_status_reads_both_switch_counters():
    assert probe.parse_status(STATUS_SAMPLE) == (153, 87)


def test_parse_stat_reads_user_and_system_time_after_the_name():
    user, system = probe.parse_stat(STAT_SAMPLE, 100)
    assert user == 2.5      # 250 ticks / 100 ticks per second
    assert system == 0.12   # 12 ticks / 100


def test_child_command_pins_to_cpu0_and_sets_nice():
    command = probe.child_command("io", 10)
    assert command[:6] == ["taskset", "-c", "0", "nice", "-n", "10"]


class FakeChild:
    def __init__(self, group, nice):
        self.run = 1
        self.group = group
        self.nice = nice
        self.pid = 100 + nice
        self.start = 1.0
        self.end = 3.5
        self.user_s = 2.0
        self.system_s = None          # unknown values become empty cells
        self.voluntary = 4
        self.nonvoluntary = 90


def test_probe_csv_has_one_row_per_child(tmp_path):
    children = []
    for group in probe.GROUPS:
        for nice in probe.NICE_VALUES:
            children.append(FakeChild(group, nice))
    path = tmp_path / "probe.csv"
    probe.write_csv(children, str(path))
    with open(path, newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 6
    assert rows[0]["wall_s"] == "2.5"
    assert rows[0]["sys_s"] == ""
    assert len(probe.summary_lines(children)) == 7    # header + 6 groups


def test_probe_off_linux_prints_err_and_does_not_crash(monkeypatch, capsys):
    monkeypatch.setattr(probe.sys, "platform", "win32")
    MiniShell().execute("probe")
    assert capsys.readouterr().out.startswith("ERR 80: ")


def test_unpinned_child_command_has_no_taskset():
    command = probe.child_command("cpu", 5, pinned=False)
    assert command[:3] == ["nice", "-n", "5"]


def test_compare_summary_marks_a_policy_that_was_not_permitted():
    children = [FakeChild("cpu", 0), FakeChild("io", 0)]
    results = [("1core-other", "SCHED_OTHER", "1", children), ("1core-rr", "SCHED_RR", "1", None)]
    lines = probe.compare_lines(results)
    assert lines[0].startswith("CONFIG")
    assert len(lines) == 1 + 2 + 1             # header, cpu + io rows, one 'not permitted' line
    assert "not permitted (run as root)" in lines[-1]


def test_probe_compare_with_too_many_arguments_is_err_11(capsys):
    shell = MiniShell()
    shell.execute("probe compare 1 2")
    assert "ERR 11: " in capsys.readouterr().out
