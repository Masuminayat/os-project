"""Tests for the synchronization lab (M2). These start real threads."""

import threading

from minios import sync_lab
from minios.shell import MiniShell


def quiet_log():
    return sync_lab.EventLog(quiet=True)


def test_lock_gives_the_exact_total():
    lock = threading.Lock()
    total, attempted = sync_lab.run_counter_threads(2, 100000, lock, quiet_log(), "")
    assert total == 200000
    assert attempted == 200000


def test_without_lock_the_total_is_never_too_high():
    total, attempted = sync_lab.run_counter_threads(2, 100000, None, quiet_log(), "")
    assert attempted == 200000
    assert 0 < total <= 200000


def test_race_time_limit_stops_the_threads_early():
    # 100 million increments cannot finish in 1 s, so the time limit must stop both threads
    lock = threading.Lock()
    total, attempted = sync_lab.run_counter_threads(2, 100000000, lock, quiet_log(), "", seconds=1)
    assert 0 < attempted < 200000000
    assert total == attempted                    # with the lock nothing is lost, even when stopped early


def test_race_live_log_reports_progress():
    log = quiet_log()
    sync_lab.run_counter_threads(2, 500000, None, log, "")
    # 2 started + 2 finished + 2 progress lines per thread (250,000 and 500,000)
    assert log.count == 8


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
    sh.execute("sync race 2 5 9")
    sh.execute("sync race 2 0")
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("ERR 50: ")
    assert out[1].startswith("ERR 13: ")
    assert out[2].startswith("ERR 11: ")
    assert out[3].startswith("ERR 13: ")


def test_sync_race_accepts_threads_and_seconds(capsys):
    MiniShell().execute("sync race 2 1")
    out = capsys.readouterr().out
    assert "time limit 1 s per run" in out
    assert "WITH LOCK: total=" in out and "lost_updates=0" in out


def test_find_cycle_in_a_wait_for_graph():
    assert sync_lab.find_cycle({0: 1, 1: 2, 2: 0}) == [0, 1, 2]
    assert sync_lab.find_cycle({0: 1, 1: 2}) == []                 # a chain is not a deadlock
    assert sync_lab.find_cycle({3: 0, 0: 1, 1: 0}) == [0, 1]       # P3 waits on a cycle it is not in


def test_deadlock_demo_detects_the_full_cycle_and_recovers(capsys):
    cycle = sync_lab.deadlock_demo(count=4, timeout=1, log=quiet_log())
    assert sorted(cycle) == [0, 1, 2, 3]
    out = capsys.readouterr().out
    assert "WAIT-FOR CYCLE: " in out
    assert "RECOVERY:" in out
    assert threading.active_count() < 10        # the philosopher threads have ended


def test_readers_writers_never_mix_and_readers_share():
    shared = sync_lab.readers_writers_demo(readers=4, writers=2, seconds=1, log=quiet_log())
    assert shared.violations == 0
    assert len(shared.reader_waits) > 0
    assert len(shared.writer_waits) > 0
    assert shared.data == len(shared.writer_waits)      # every write happened exactly once
    assert isinstance(shared.resource, threading.Semaphore)
