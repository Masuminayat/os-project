"""Tests for the Banker's algorithm (M3), using the lecture example in workloads/bankers.txt."""

import pytest

from minios import banker
from minios.shell import MiniShell


def textbook():
    return banker.read_banker_file("workloads/bankers.txt")


def sequence_is_valid(state, sequence):
    """Replay a safe sequence by hand: every process must fit into Work when its turn comes."""
    work = list(state.available)
    need = state.need()
    for name in sequence:
        i = int(name[1:])
        if not banker.vector_fits(need[i], work):
            return False
        for j in range(len(work)):
            work[j] += state.allocation[i][j]
    return len(sequence) == state.process_count()


def test_need_matrix_is_max_minus_allocation():
    assert textbook().need() == [[7, 4, 3], [1, 2, 2], [6, 0, 0], [0, 1, 1], [4, 3, 1]]


def test_textbook_state_is_safe_with_a_valid_sequence():
    state = textbook()
    safe, sequence = banker.safety_check(state)
    assert safe
    assert sequence_is_valid(state, sequence)
    assert banker.format_safety(state).startswith("SAFE: P")


def test_state_without_free_resources_is_unsafe():
    state = textbook()
    state.available = [0, 0, 0]
    assert banker.format_safety(state) == "UNSAFE"


def test_request_outcomes_follow_the_lecture_example():
    state = textbook()
    assert banker.request_resources(state, 1, [1, 0, 2]) == "GRANTED"
    assert state.available == [2, 3, 0]
    assert banker.request_resources(state, 4, [3, 3, 0]) == "DENIED (insufficient available)"
    assert banker.request_resources(state, 0, [0, 2, 0]) == "DENIED (unsafe state)"
    assert state.available == [2, 3, 0]          # the unsafe request was rolled back
    assert banker.request_resources(state, 3, [0, 2, 0]) == "DENIED (exceeds need)"


def test_bad_banker_file_is_rejected(tmp_path):
    bad = tmp_path / "bad.txt"
    bad.write_text("available 1 1\nallocation\n2 0\nmax\n1 1\n")   # holds more than max
    with pytest.raises(ValueError):
        banker.read_banker_file(str(bad))


def test_bankers_and_request_commands(capsys):
    sh = MiniShell()
    sh.execute("request 1 1 0 2")
    sh.execute("bankers bankers.txt")
    sh.execute("request P1 1 0 2")
    sh.execute("request 1 1 0")
    sh.execute("request 9 0 0 0")
    out = capsys.readouterr().out
    assert out.startswith("ERR 60: ")
    assert "SAFE: " in out
    assert "GRANTED" in out
    assert "ERR 11: " in out
    assert "ERR 31: " in out


def test_detection_textbook_example_has_no_deadlock():
    available, allocation, request = banker.read_detection_file("workloads/detect_safe.txt")
    order, deadlocked = banker.detect_deadlock(available, allocation, request)
    assert deadlocked == []
    assert len(order) == 5


def test_detection_finds_deadlocked_processes_after_extra_request():
    available, allocation, request = banker.read_detection_file("workloads/detect_deadlock.txt")
    order, deadlocked = banker.detect_deadlock(available, allocation, request)
    assert order == ["P0"]
    assert deadlocked == ["P1", "P2", "P3", "P4"]


def test_lab12_total_gives_available_and_a_two_process_cycle():
    available, allocation, request = banker.read_detection_file("workloads/detect_lab12.txt")
    assert available == [0, 0, 0]                       # Total - sum of allocation
    order, deadlocked = banker.detect_deadlock(available, allocation, request)
    assert order == []                                  # P2 holds nothing, so it was finished from the start
    assert deadlocked == ["P0", "P1"]
    edges = banker.wait_for_edges(allocation, request)
    assert sorted(banker.find_graph_cycle(edges)) == [0, 1]


def test_detect_command_and_wrong_file(capsys):
    sh = MiniShell()
    sh.execute("detect detect_deadlock.txt")
    sh.execute("detect bankers.txt")
    out = capsys.readouterr().out
    assert "DEADLOCKED: P1,P2,P3,P4" in out
    assert "unknown section 'max'" in out
