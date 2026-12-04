"""Tests for the PCB and the process table (M0)."""

import pytest

from minios import pcb


def test_new_pcb_starts_in_new_state_with_full_remaining_time():
    p = pcb.PCB(1, "P1", 0, 5, 2)
    assert p.state == pcb.NEW
    assert p.remaining == 5
    assert p.first_run is None
    assert p.finish is None


def test_legal_state_changes_follow_the_state_diagram():
    p = pcb.PCB(1, "P1", 0, 5, 2)
    p.set_state(pcb.READY)
    p.set_state(pcb.RUNNING)
    p.set_state(pcb.WAITING)
    p.set_state(pcb.READY)
    p.set_state(pcb.RUNNING)
    p.set_state(pcb.TERMINATED)
    assert p.state == pcb.TERMINATED


def test_illegal_state_change_is_rejected():
    p = pcb.PCB(1, "P1", 0, 5, 2)
    with pytest.raises(ValueError):
        p.set_state(pcb.RUNNING)   # NEW cannot jump straight to RUNNING


def test_bad_pcb_values_are_rejected():
    with pytest.raises(ValueError):
        pcb.PCB(1, "P1", 0, 0, 2)      # burst must be at least 1
    with pytest.raises(ValueError):
        pcb.PCB(1, "P1", -1, 5, 2)     # arrival cannot be negative


def test_spawn_gives_increasing_pids_and_kill_removes_the_process():
    table = pcb.ProcessTable()
    first = table.spawn("A", 0, 4, 1)
    second = table.spawn("B", 2, 3, 2)
    assert first.pid == 1
    assert second.pid == 2
    killed = table.kill(1)
    assert killed.state == pcb.TERMINATED
    assert len(table) == 1
    with pytest.raises(KeyError):
        table.get(1)


def test_duplicate_pid_is_rejected():
    table = pcb.ProcessTable()
    table.add(pcb.PCB(7, "P7", 0, 1, 0))
    with pytest.raises(ValueError):
        table.add(pcb.PCB(7, "Other", 0, 1, 0))


def test_fork_makes_a_child_copy_and_tree_shows_it():
    table = pcb.ProcessTable()
    table.spawn("web", 0, 5, 2)
    child = table.fork(1)
    grandchild = table.fork(child.pid)
    assert child.parent == 1
    assert (child.name, child.burst, child.priority) == ("web.1", 5, 2)
    assert grandchild.name == "web.1.1"
    assert table.tree() == ["1 web [NEW]", "`-- 2 web.1 [NEW]", "    `-- 3 web.1.1 [NEW]"]


def test_kill_of_a_parent_is_cascading_termination():
    table = pcb.ProcessTable()
    table.spawn("a", 0, 1, 0)
    table.spawn("b", 0, 1, 0)
    table.fork(1)
    table.fork(3)
    killed = table.kill_tree(1)
    names = []
    for process in killed:
        names.append(process.name)
    assert names == ["a.1.1", "a.1", "a"]        # children first, then the parent
    assert len(table) == 1                         # only b is left
