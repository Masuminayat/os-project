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
