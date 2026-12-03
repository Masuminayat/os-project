"""Checks for the hard constraints in the brief (C1, C2, C3, C6, C8)."""

import ast
import glob
import sys

from minios.shell import MiniShell

CORE_FILES = glob.glob("minios/*.py")


def imported_modules(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.append(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module.split(".")[0])
    return names


def test_c1_core_uses_only_the_standard_library():
    for path in CORE_FILES:
        for name in imported_modules(path):
            assert name == "minios" or name in sys.stdlib_module_names, path + " imports " + name


def test_c2_scheduler_never_sleeps():
    tree = ast.parse(open("minios/scheduler.py", encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            assert name != "sleep"
    assert "time" not in imported_modules("minios/scheduler.py")


def test_c3_sync_lab_uses_real_threads():
    assert "threading" in imported_modules("minios/sync_lab.py")


def test_c6_garbage_input_never_reaches_the_safety_net(capsys):
    sh = MiniShell()
    for line in ["", "   ", "load", "load workloads", "load README.md", "sched", "sched rr x",
                 "spawn a 0 99999999999999 1", "kill -5", "request", "translate 1 2",
                 "mem init 0", "malloc 1 2", "free", "pagetable 1", "bankers README.md",
                 "probe 0", "bench 0", "sync race 0", "help me"]:
        sh.execute(line)
    out = capsys.readouterr().out
    assert "ERR 99" not in out
    assert "Traceback" not in out


def test_c8_long_functions_name_their_lecture_concept():
    for path in CORE_FILES + ["analysis.py"]:
        source = open(path, encoding="utf-8").read()
        lines = source.splitlines()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef):
                length = node.end_lineno - node.lineno + 1
                body = "\n".join(lines[node.lineno - 1:node.end_lineno])
                if length > 15:
                    assert "Concept:" in body, path + ": " + node.name + " needs a Concept comment"
