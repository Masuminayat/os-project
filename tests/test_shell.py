"""Tests for the MiniOS shell (M0): commands, ERR codes, --script and --seed."""

import re

from minios import shell
from minios.__main__ import main


def run(commands, capsys):
    """Run several command lines on a fresh shell and return what it printed."""
    sh = shell.MiniShell()
    for line in commands:
        sh.execute(line)
    return sh, capsys.readouterr().out


def test_unknown_command_prints_err_10(capsys):
    sh, out = run(["frobnicate"], capsys)
    assert out.startswith("ERR 10: ")


def test_load_sample_fills_the_process_table(capsys):
    sh, out = run(["load workloads/sample.csv"], capsys)
    assert len(sh.table) == 4
    assert sh.table.get(3).burst == 8


def test_load_finds_files_inside_workloads_folder(capsys):
    sh, out = run(["load sample.csv"], capsys)
    assert len(sh.table) == 4


def test_load_missing_file_prints_err_20(capsys):
    sh, out = run(["load nothing_here.csv"], capsys)
    assert out.startswith("ERR 20: ")


def test_bad_csv_prints_err_21_and_keeps_old_table(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("pid,name,arrival,burst,priority\n1,A,0,5,1\n2,B,1,-3,1\n")
    sh, out = run(["load workloads/sample.csv", "load " + str(bad)], capsys)
    assert "ERR 21: " in out
    assert "line 3" in out
    assert len(sh.table) == 4     # the earlier good load is untouched


def test_csv_with_other_column_order_and_blank_lines_loads(tmp_path, capsys):
    odd = tmp_path / "odd.csv"
    odd.write_text("name,pid,priority,burst,arrival\n\nA,7,1,4,0\nB,3,2,2,1\n")
    sh, out = run(["load " + str(odd)], capsys)
    assert len(sh.table) == 2
    assert sh.table.get(7).burst == 4


def test_bad_arguments_print_err_lines_not_exceptions(capsys):
    sh, out = run(["spawn a b c d", "spawn a 0 0 1", "kill 42", "ps extra"], capsys)
    lines = out.strip().splitlines()
    assert lines[0].startswith("ERR 12: ")
    assert lines[1].startswith("ERR 13: ")
    assert lines[2].startswith("ERR 31: ")
    assert lines[3].startswith("ERR 11: ")


def test_every_printed_err_code_is_in_the_table(capsys):
    commands = ["x", "load", "load nope.csv", "spawn a b 1 1", "spawn a 0 0 0", "kill 5", "help x"]
    sh, out = run(commands, capsys)
    codes = re.findall(r"ERR (\d+): ", out)
    assert len(codes) == len(commands)
    for code in codes:
        assert int(code) in shell.ERROR_CODES


def test_ps_shows_spawned_process(capsys):
    sh, out = run(["spawn web 4 2 0", "ps"], capsys)
    assert "PID" in out
    assert "web" in out


def test_script_mode_echoes_commands_and_stops_at_exit(tmp_path, capsys):
    script = tmp_path / "demo.txt"
    script.write_text("# comment\nload workloads/sample.csv\nexit\nps\n")
    main(["--script", str(script), "--seed", "42"])
    out = capsys.readouterr().out
    assert "minios> load workloads/sample.csv" in out
    assert "minios> exit" in out
    assert "minios> ps" not in out     # nothing runs after exit


def test_log_records_creation_scheduling_and_kill(capsys):
    sh, out = run(["load workloads/sample.csv", "spawn web 30 1 0", "sched fcfs", "kill 5", "log"], capsys)
    log = sh.table.log
    assert log[0] == (None, 1, "P1", "-", "NEW", "load")
    assert (None, 5, "web", "-", "NEW", "spawn") in log
    assert (0, 1, "P1", "NEW", "READY", "sched fcfs") in log
    assert (5, 1, "P1", "RUNNING", "TERMINATED", "sched fcfs") in log
    sched_lines = 0
    for entry in log:
        if entry[5] == "sched fcfs":
            sched_lines += 1
    assert sched_lines == 5 * 3          # every process: NEW->READY, READY->RUNNING, RUNNING->TERMINATED
    assert "TICK  PID" in out


def test_log_clear_and_bad_argument(capsys):
    sh, out = run(["spawn a 0 1 0", "log clear", "log", "log zero"], capsys)
    assert "(log is empty)" in out
    assert "ERR 12: " in out


def test_binary_script_file_is_an_error_not_a_crash(tmp_path, capsys):
    script = tmp_path / "binary.txt"
    script.write_bytes(bytes([0x8d, 0xff, 0x00, 0xc3, 0x28]))
    assert main(["--script", str(script)]) == 0
    assert capsys.readouterr().out.startswith("ERR 21: ")
