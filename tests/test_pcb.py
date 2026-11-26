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
