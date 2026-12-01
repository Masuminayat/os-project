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
