"""Tests for the synchronization lab (M2). These start real threads."""

import threading

from minios import sync_lab
from minios.shell import MiniShell


def quiet_log():
    return sync_lab.EventLog(quiet=True)


def test_lock_gives_the_exact_total():
    lock = threading.Lock()
    total = sync_lab.run_counter_threads(2, 100000, lock, quiet_log(), "")
    assert total == 200000


def test_without_lock_the_total_is_never_too_high():
    total = sync_lab.run_counter_threads(2, 100000, None, quiet_log(), "")
    assert 0 < total <= 200000


def test_race_demo_reports_correct_total_with_lock(capsys):
    unsafe_total, safe_total = sync_lab.race_demo(2, 50000, quiet_log())
    assert safe_total == 100000
    assert "WITH LOCK: total=100000" in capsys.readouterr().out


def test_bounded_buffer_never_overflows_and_loses_nothing():
    buffer = sync_lab.bounded_buffer_demo(pairs=2, seconds=1, size=5, log=quiet_log())
    assert buffer.max_fill <= 5
    assert buffer.produced == buffer.consumed
    assert buffer.produced > 0
    assert len(buffer.items) == 0
    assert isinstance(buffer.mutex, type(threading.Lock()))
    assert isinstance(buffer.empty, threading.Semaphore)
    assert isinstance(buffer.full, threading.Semaphore)


def test_every_philosopher_eats_and_nobody_deadlocks(capsys):
    meals = sync_lab.philosophers_demo(count=5, seconds=1, log=quiet_log())
    assert len(meals) == 5
    assert min(meals) >= 1
    out = capsys.readouterr().out
    assert "EVERY PHILOSOPHER ATE AT LEAST ONCE: YES" in out
    assert "DEADLOCK: none" in out


def test_sync_command_errors(capsys):
    sh = MiniShell()
    sh.execute("sync juggling")
    sh.execute("sync philosophers 1")
    sh.execute("sync race 2 5")
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("ERR 50: ")
    assert out[1].startswith("ERR 13: ")
    assert out[2].startswith("ERR 11: ")
