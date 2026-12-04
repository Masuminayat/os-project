"""Memory management (M4): contiguous allocation and paging.

Concept: Lecture 12 and 13, ch. 8 - main memory.
Contiguous allocation keeps a list of blocks that covers the whole memory.
Each block is either used by one process or is a hole (free).
"""

STRATEGIES = ["first", "best", "worst"]


class Block:
    """One piece of memory: start address and size in KB, owner pid or None for a hole."""

    def __init__(self, start, size, owner):
        self.start = start
        self.size = size
        self.owner = owner

    def end(self):
        return self.start + self.size

    def is_hole(self):
        return self.owner is None


class ContiguousMemory:
    """Variable-partition memory: the blocks are kept in address order."""

    def __init__(self, size_kb):
        if size_kb < 1:
            raise ValueError("memory size must be at least 1 KB")
        self.size = size_kb
        self.blocks = [Block(0, size_kb, None)]   # at the start everything is one big hole

    def holes(self):
        result = []
        for block in self.blocks:
            if block.is_hole():
                result.append(block)
        return result

    def block_of(self, pid):
        for block in self.blocks:
            if block.owner == pid:
                return block
        return None

    def choose_hole(self, size_kb, strategy):
        """Pick a hole that is big enough, using first, best or worst fit."""
        # Concept: Lecture 12, ch. 8 - dynamic storage allocation: first fit, best fit, worst fit
        chosen = None
        for hole in self.holes():          # holes are in address order
            if hole.size < size_kb:
                continue                   # too small
            if strategy == "first":
                return hole                # first hole that is big enough
            if chosen is None:
                chosen = hole
            elif strategy == "best" and hole.size < chosen.size:
                chosen = hole              # smallest hole that fits
            elif strategy == "worst" and hole.size > chosen.size:
                chosen = hole              # largest hole
        return chosen                      # on equal sizes the lower address stays chosen

    def allocate(self, pid, size_kb, strategy):
        """Give pid a block of size_kb. Returns the Block, or None if no hole fits."""
        # Concept: Lecture 12, ch. 8 - contiguous memory allocation (splitting a hole)
        if strategy not in STRATEGIES:
            raise ValueError("strategy must be first, best or worst")
        if size_kb < 1:
            raise ValueError("size must be at least 1 KB")
        if self.block_of(pid) is not None:
            raise ValueError("pid " + str(pid) + " already has a block")
        hole = self.choose_hole(size_kb, strategy)
        if hole is None:
            return None
        index = self.blocks.index(hole)
        used = Block(hole.start, size_kb, pid)
        if hole.size == size_kb:
            self.blocks[index] = used                      # the hole is used up exactly
        else:
            leftover = Block(hole.start + size_kb, hole.size - size_kb, None)
            self.blocks[index] = used                      # front part goes to the process
            self.blocks.insert(index + 1, leftover)        # the rest stays a smaller hole
        return used

    def total_free(self):
        total = 0
        for hole in self.holes():
            total = total + hole.size
        return total

    def largest_hole(self):
        largest = 0
        for hole in self.holes():
            if hole.size > largest:
                largest = hole.size
        return largest

    def free(self, pid):
        """Release pid's block and merge it with neighbouring holes. Returns the freed size."""
        # Concept: Lecture 12, ch. 8 - releasing a partition and coalescing adjacent holes
        block = self.block_of(pid)
        if block is None:
            raise ValueError("pid " + str(pid) + " has no block")
        freed = block.size
        block.owner = None                       # the block becomes a hole
        # Coalesce: walk the list and merge every pair of neighbouring holes.
        merged = []
        for current in self.blocks:
            if len(merged) > 0 and merged[-1].is_hole() and current.is_hole():
                merged[-1].size = merged[-1].size + current.size
            else:
                merged.append(current)
        self.blocks = merged
        return freed

    def external_fragmentation(self):
        """The brief's definition: the sum of all holes (KB)."""
        return self.total_free()

    def format_map(self):
        """The memory map, one line per block, then the fragmentation report."""
        lines = ["MEMORY MAP (" + str(self.size) + " KB)", "START".ljust(8) + "END".ljust(8) + "SIZE".ljust(8) + "OWNER"]
        for block in self.blocks:
            if block.is_hole():
                owner = "FREE"
            else:
                owner = "P" + str(block.owner)
            lines.append(str(block.start).ljust(8) + str(block.end()).ljust(8) + str(block.size).ljust(8) + owner)
        used = self.size - self.total_free()
        lines.append("USED=" + str(used) + " KB FREE=" + str(self.total_free()) + " KB HOLES=" + str(len(self.holes())))
        lines.append("EXTERNAL_FRAGMENTATION=" + str(self.external_fragmentation()) + " KB LARGEST_HOLE="
                     + str(self.largest_hole()) + " KB")
        return "\n".join(lines)


# ---------------------------------------------------------------- paging

def translate(page_size, page_table, logical):
    """Logical address -> (page, offset, frame, physical), or None if the page is not in the table.

    Lecture 13, ch. 8 - paging: the logical address is split into a page number
    p = logical // page size and an offset d = logical % page size. The page
    table maps p to a frame f, and the physical address is f * page size + d.
    """
    page = logical // page_size
    offset = logical % page_size
    if page >= len(page_table):
        return None                      # beyond the page table: invalid address
    frame = page_table[page]
    physical = frame * page_size + offset
    return page, offset, frame, physical


def format_translation(page_size, page_table, logical):
    """PAGE=<p> OFFSET=<o> FRAME=<f> PHYSICAL=<addr>   or   INVALID: page beyond page table"""
    result = translate(page_size, page_table, logical)
    if result is None:
        return "INVALID: page beyond page table"
    page, offset, frame, physical = result
    return ("PAGE=" + str(page) + " OFFSET=" + str(offset) + " FRAME=" + str(frame)
            + " PHYSICAL=" + str(physical))


# ---------------------------------------------------------------- page replacement (Stretch)

REPLACEMENT_ALGORITHMS = ["fifo", "lru", "opt"]
BELADY_STRING = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]   # the classic textbook example


def choose_victim(algorithm, frames, load_order, last_used, references, now):
    """Pick the page to throw out of memory."""
    # Concept: Textbook ch. 9 (virtual memory, no slide in our set) - FIFO, LRU and optimal victim selection
    if algorithm == "fifo":
        return load_order[0]                  # the page that has been in memory longest
    if algorithm == "lru":
        victim = frames[0]
        for page in frames:
            if last_used[page] < last_used[victim]:
                victim = page                 # the page not used for the longest time
        return victim
    # opt: the page whose next use is furthest in the future (or never used again)
    victim = frames[0]
    victim_next = -1
    for page in frames:
        next_use = len(references)            # "never used again" counts as infinitely far
        for later in range(now + 1, len(references)):
            if references[later] == page:
                next_use = later
                break
        if next_use > victim_next:
            victim = page
            victim_next = next_use
    return victim


def replace_pages(algorithm, frame_count, references):
    """Demand paging with frame_count frames. Returns (faults, trace).

    Each trace row is (page referenced, frame contents after it, fault or not).
    """
    # Concept: Textbook ch. 9 - demand paging: a page fault loads the page, evicting a victim if memory is full
    if algorithm not in REPLACEMENT_ALGORITHMS:
        raise ValueError("algorithm must be fifo, lru or opt")
    frames = []          # pages in memory, in frame order
    load_order = []      # pages in the order they were loaded (FIFO queue)
    last_used = {}       # page -> time of its last reference (LRU)
    faults = 0
    trace = []
    for now in range(len(references)):
        page = references[now]
        fault = page not in frames
        if fault:
            faults = faults + 1
            if len(frames) < frame_count:
                frames.append(page)                       # a free frame is still available
            else:
                victim = choose_victim(algorithm, frames, load_order, last_used, references, now)
                frames[frames.index(victim)] = page       # the new page takes the victim's frame
                load_order.remove(victim)
            load_order.append(page)
        last_used[page] = now
        trace.append((page, list(frames), fault))
    return faults, trace


def format_replacement(algorithm, frame_count, references, show_trace):
    """Optional step-by-step table, then ALGO FAULTS=.. HITS=.. FAULT_RATE=..%"""
    # Concept: Textbook ch. 9 - page-fault trace and fault rate for one replacement algorithm
    faults, trace = replace_pages(algorithm, frame_count, references)
    lines = []
    if show_trace:
        lines.append("REF".ljust(6) + "FRAMES".ljust(4 * frame_count + 2) + "FAULT")
        for page, frames, fault in trace:
            cells = []
            for slot in range(frame_count):
                if slot < len(frames):
                    cells.append(str(frames[slot]).ljust(3))
                else:
                    cells.append("-".ljust(3))
            mark = ""
            if fault:
                mark = "F"
            lines.append(str(page).ljust(6) + " ".join(cells).ljust(4 * frame_count + 2) + mark)
    hits = len(references) - faults
    rate = 100.0 * faults / len(references)
    lines.append("{} FRAMES={} FAULTS={} HITS={} FAULT_RATE={:.2f}%".format(
        algorithm.upper(), frame_count, faults, hits, rate))
    return "\n".join(lines)


def belady_demo():
    """FIFO gets MORE faults with 4 frames than with 3 on the textbook string; LRU does not."""
    words = []
    for page in BELADY_STRING:
        words.append(str(page))
    lines = ["Reference string: " + " ".join(words)]
    for algorithm in ["fifo", "lru"]:
        three, trace = replace_pages(algorithm, 3, BELADY_STRING)
        four, trace = replace_pages(algorithm, 4, BELADY_STRING)
        lines.append("{}: 3 frames -> {} faults, 4 frames -> {} faults".format(algorithm.upper(), three, four))
    fifo_three, trace = replace_pages("fifo", 3, BELADY_STRING)
    fifo_four, trace = replace_pages("fifo", 4, BELADY_STRING)
    if fifo_four > fifo_three:
        lines.append("BELADY'S ANOMALY: FIFO has more faults with more frames")
    return "\n".join(lines)


# ---------------------------------------------------------------- TLB (Stretch)

TLB_NS = 10        # time to search the TLB
MEMORY_NS = 100    # time for one memory access


class TLB:
    """A small, fast cache of page -> frame entries with LRU replacement."""

    def __init__(self, size=4):
        self.size = size
        self.entries = []      # [page, frame] pairs; index 0 = least recently used

    def lookup(self, page):
        """Return the frame on a hit (and mark the entry as most recently used), else None."""
        for entry in self.entries:
            if entry[0] == page:
                self.entries.remove(entry)
                self.entries.append(entry)
                return entry[1]
        return None

    def insert(self, page, frame):
        """Add an entry after a miss; if the TLB is full, evict the least recently used one."""
        if len(self.entries) == self.size:
            self.entries.pop(0)
        self.entries.append([page, frame])


def effective_access_time(hit_ratio):
    """EAT = h * (TLB + memory) + (1 - h) * (TLB + 2 * memory)  (a miss also reads the page table)."""
    return hit_ratio * (TLB_NS + MEMORY_NS) + (1 - hit_ratio) * (TLB_NS + 2 * MEMORY_NS)


def tlb_run(page_size, page_table, addresses, tlb_size=4):
    """Translate every address through a fresh TLB and report hits, hit ratio and EAT."""
    # Concept: Lecture 13, ch. 8 - paging hardware with a TLB; effective access time
    tlb = TLB(tlb_size)
    lines = ["ADDR".ljust(10) + "PAGE".ljust(6) + "TLB".ljust(6) + "FRAME".ljust(7) + "PHYSICAL".ljust(10) + "TIME"]
    hits = 0
    valid = 0
    for logical in addresses:
        page = logical // page_size
        offset = logical % page_size
        if page >= len(page_table):
            lines.append(str(logical).ljust(10) + "INVALID: page beyond page table")
            continue
        valid = valid + 1
        frame = tlb.lookup(page)
        if frame is not None:
            hits = hits + 1
            result = "HIT"
            cost = TLB_NS + MEMORY_NS
        else:
            frame = page_table[page]          # walk the page table in memory
            tlb.insert(page, frame)
            result = "MISS"
            cost = TLB_NS + 2 * MEMORY_NS
        physical = frame * page_size + offset
        lines.append(str(logical).ljust(10) + str(page).ljust(6) + result.ljust(6) + str(frame).ljust(7)
                     + str(physical).ljust(10) + str(cost) + " ns")
    if valid == 0:
        lines.append("TLB: no valid addresses")
        return "\n".join(lines)
    ratio = hits / valid
    lines.append("TLB: HITS={} MISSES={} HIT_RATIO={:.2f}% EAT={:.2f} ns (hit {} ns, miss {} ns)".format(
        hits, valid - hits, 100 * ratio, effective_access_time(ratio), TLB_NS + MEMORY_NS, TLB_NS + 2 * MEMORY_NS))
    return "\n".join(lines)
