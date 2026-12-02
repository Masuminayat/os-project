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
