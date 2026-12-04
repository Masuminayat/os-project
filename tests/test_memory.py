"""Tests for memory management (M4): contiguous allocation and paging."""

import pytest

from minios import memory
from minios.shell import MiniShell


def fragmented():
    """1000 KB with holes of 300 KB (100-400) and 400 KB (600-1000)."""
    mem = memory.ContiguousMemory(1000)
    mem.allocate(1, 100, "first")
    mem.allocate(2, 300, "first")
    mem.allocate(3, 200, "first")
    mem.free(2)
    return mem


def test_first_fit_takes_the_first_hole_that_fits():
    block = fragmented().allocate(4, 250, "first")
    assert block.start == 100


def test_best_fit_takes_the_smallest_hole_that_fits():
    mem = fragmented()
    mem.allocate(9, 50, "first")          # holes now 150-400 (250 KB) and 600-1000 (400 KB)
    block = mem.allocate(4, 240, "best")
    assert block.start == 150


def test_worst_fit_takes_the_largest_hole():
    block = fragmented().allocate(4, 100, "worst")
    assert block.start == 600


def test_free_merges_neighbouring_holes():
    mem = fragmented()
    mem.free(3)                           # 100-400 + 400-600 + 600-1000 become one hole
    assert len(mem.holes()) == 1
    assert mem.largest_hole() == 900
    assert mem.blocks[1].start == 100


def test_fragmentation_report_is_sum_of_holes_and_largest_hole():
    mem = fragmented()
    assert mem.external_fragmentation() == 700
    assert mem.largest_hole() == 400
    text = mem.format_map()
    assert "EXTERNAL_FRAGMENTATION=700 KB LARGEST_HOLE=400 KB" in text


def test_allocation_fails_when_no_single_hole_is_big_enough():
    mem = fragmented()                    # 700 KB free in total, but split 300 + 400
    assert mem.allocate(4, 500, "first") is None
    with pytest.raises(ValueError):
        mem.allocate(1, 10, "first")      # pid 1 already has a block


def test_paging_self_check_from_the_brief():
    table = [5, 2, 7, 1]
    assert memory.format_translation(4096, table, 9000) == "PAGE=2 OFFSET=808 FRAME=7 PHYSICAL=29480"
    assert memory.format_translation(4096, table, 16400) == "INVALID: page beyond page table"


def test_last_byte_of_last_page_is_still_valid():
    assert memory.translate(4096, [5, 2, 7, 1], 16383) == (3, 4095, 1, 8191)


def test_paging_and_memory_commands(capsys):
    sh = MiniShell()
    for line in ["malloc 1 10 first", "mem init 100", "malloc 1 60 best", "malloc 2 60 best",
                 "free 7", "pagesize 4096", "pagetable 1 5 2 7 1", "translate 1 9000",
                 "translate 2 10", "translate 1 abc"]:
        sh.execute(line)
    out = capsys.readouterr().out
    assert out.startswith("ERR 70: ")
    assert "FAILED: no hole of 60 KB" in out
    assert "ERR 71: " in out
    assert "PAGE=2 OFFSET=808 FRAME=7 PHYSICAL=29480" in out
    assert "ERR 72: " in out
    assert "ERR 12: " in out


TEXTBOOK_STRING = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]


def test_page_replacement_matches_the_textbook_example():
    assert memory.replace_pages("fifo", 3, TEXTBOOK_STRING)[0] == 15
    assert memory.replace_pages("lru", 3, TEXTBOOK_STRING)[0] == 12
    assert memory.replace_pages("opt", 3, TEXTBOOK_STRING)[0] == 9


def test_fifo_shows_beladys_anomaly_but_lru_does_not():
    assert memory.replace_pages("fifo", 3, memory.BELADY_STRING)[0] == 9
    assert memory.replace_pages("fifo", 4, memory.BELADY_STRING)[0] == 10
    assert memory.replace_pages("lru", 4, memory.BELADY_STRING)[0] <= memory.replace_pages("lru", 3, memory.BELADY_STRING)[0]
    assert "BELADY'S ANOMALY" in memory.belady_demo()


def test_pagerep_command_and_errors(capsys):
    sh = MiniShell()
    for line in ["pagerep opt 3 1,2,3,4,1,2,5", "pagerep clock 3 1", "pagerep fifo 0 1", "pagerep lru 3"]:
        sh.execute(line)
    out = capsys.readouterr().out
    assert "OPT FRAMES=3 FAULTS=5 HITS=2" in out
    assert "ERR 73: " in out
    assert "ERR 13: " in out
    assert "ERR 11: " in out


def test_tlb_uses_lru_replacement():
    tlb = memory.TLB(4)
    for page in [0, 1, 2, 3]:
        tlb.insert(page, page + 10)
    assert tlb.lookup(0) == 10        # page 0 becomes most recently used
    tlb.insert(4, 14)                 # full: evicts page 1, the least recently used
    assert tlb.lookup(1) is None
    assert tlb.lookup(0) == 10


def test_tlb_hit_ratio_and_effective_access_time():
    text = memory.tlb_run(4096, [5, 2, 7, 1], [9000, 9004, 9008, 100, 16400])
    assert "INVALID: page beyond page table" in text
    assert "HITS=2 MISSES=2 HIT_RATIO=50.00% EAT=160.00 ns" in text
    assert memory.effective_access_time(1.0) == 110
    assert memory.effective_access_time(0.0) == 210
