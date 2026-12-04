"""Tests for the benchmark (M6)."""

import csv

from minios import bench
from minios.shell import MiniShell


def bursts(kind, seed):
    result = []
    for process in bench.generate_workload(kind, seed):
        result.append(process.burst)
    return result


def test_each_workload_has_50_processes_and_is_repeatable():
    for kind in bench.WORKLOADS:
        assert len(bench.generate_workload(kind, 3)) == 50
        assert bursts(kind, 3) == bursts(kind, 3)        # same seed, same workload
    assert bursts("mixed", 3) != bursts("mixed", 4)       # different seed, different workload


def test_workload_shapes_match_their_names():
    assert min(bursts("cpu-heavy", 1)) >= 20
    assert max(bursts("interactive", 1)) <= 6
    mixed = []
    for seed in range(1, 11):
        mixed.extend(bursts("mixed", seed))
    short = 0
    for burst in mixed:
        if burst <= 6:
            short += 1
    assert 0.7 < short / len(mixed) < 0.9                 # about 80% short jobs


def test_bench_writes_every_algorithm_and_quantum(tmp_path):
    path = tmp_path / "bench.csv"
    rows = bench.run_bench(seed_count=2, base_seed=1, csv_path=str(path))
    assert len(rows) == 3 * 2 * 9                         # workloads x seeds x (4 + 5 RR quanta)
    with open(path, newline="") as handle:
        table = list(csv.DictReader(handle))
    assert list(table[0].keys()) == bench.CSV_COLUMNS
    quanta = set()
    for row in table:
        if row["algo"] == "rr":
            quanta.add(int(row["quantum"]))
        else:
            assert row["quantum"] == ""
    assert quanta == {1, 2, 4, 8, 16}


def test_srtf_never_waits_longer_than_fcfs_on_average():
    rows = bench.run_bench(seed_count=3)
    for kind in bench.WORKLOADS:
        for seed in range(1, 4):
            waits = {}
            for row in rows:
                if row[0] == kind and row[1] == seed and row[2] != "rr":
                    waits[row[2]] = row[4]
            assert waits["srtf"] <= waits["fcfs"]
            assert waits["sjf"] <= waits["fcfs"]


def test_bench_command_writes_results_csv(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    MiniShell(seed=5).execute("bench 1")
    out = capsys.readouterr().out
    assert "Wrote 27 rows" in out
    assert (tmp_path / "results" / "bench.csv").exists()


def test_bench_writes_fairness_csv_with_little_holding(tmp_path):
    bench_path = tmp_path / "bench.csv"
    fairness_path = tmp_path / "fairness.csv"
    bench.run_bench(1, 1, str(bench_path), str(fairness_path))
    with open(fairness_path, newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 27                                 # 3 workloads x 9 runs
    for row in rows:
        assert 0 < float(row["jain"]) <= 1
        assert abs(float(row["little_l"]) - float(row["lambda_w"])) < 0.001


def test_bench_csv_uses_lf_line_endings_on_every_os(tmp_path):
    path = tmp_path / "bench.csv"
    bench.run_bench(1, 1, str(path))
    assert b"\r" not in path.read_bytes()      # same bytes as the copy git stores
