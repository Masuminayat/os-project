"""Banker's algorithm for deadlock avoidance (M3).

Concept: Lecture 10 and 11, ch. 7 - deadlock avoidance with the Banker's
algorithm. n processes (P0 .. Pn-1), m resource types.
  Available  vector of length m: free instances of each resource type
  Max        n x m matrix: the most each process may ever ask for
  Allocation n x m matrix: what each process holds now
  Need       n x m matrix: Max - Allocation, what each process may still ask for
"""


def copy_matrix(matrix):
    """A new list of new rows, so later changes do not touch the caller's data."""
    result = []
    for row in matrix:
        result.append(list(row))
    return result


class BankerState:
    """Available, Max and Allocation for one system; Need is worked out from them."""

    def __init__(self, available, allocation, maximum):
        # Concept: Lecture 10-11, ch. 7 - data structures for the Banker's algorithm
        if len(allocation) == 0:
            raise ValueError("allocation matrix is empty")
        if len(allocation) != len(maximum):
            raise ValueError("allocation has " + str(len(allocation)) + " rows but max has "
                             + str(len(maximum)))
        m = len(available)
        for value in available:
            if value < 0:
                raise ValueError("available values must be 0 or more")
        for i in range(len(allocation)):
            if len(allocation[i]) != m or len(maximum[i]) != m:
                raise ValueError("row P" + str(i) + " must have " + str(m) + " values")
            for j in range(m):
                if allocation[i][j] < 0 or maximum[i][j] < 0:
                    raise ValueError("row P" + str(i) + " has a negative value")
                if allocation[i][j] > maximum[i][j]:
                    raise ValueError("P" + str(i) + " holds more than its max")
        self.available = list(available)
        self.allocation = copy_matrix(allocation)
        self.maximum = copy_matrix(maximum)

    def process_count(self):
        return len(self.allocation)

    def resource_count(self):
        return len(self.available)

    def need(self):
        """Need[i][j] = Max[i][j] - Allocation[i][j]"""
        result = []
        for i in range(self.process_count()):
            row = []
            for j in range(self.resource_count()):
                row.append(self.maximum[i][j] - self.allocation[i][j])
            result.append(row)
        return result


def vector_fits(small, big):
    """True if small[j] <= big[j] for every j (the lecture's 'X <= Y' for vectors)."""
    for j in range(len(small)):
        if small[j] > big[j]:
            return False
    return True


def safety_check(state):
    """The safety algorithm. Returns (True, safe sequence) or (False, partial sequence)."""
    # Concept: Lecture 10-11, ch. 7 - Banker's safety algorithm (Work, Finish, safe sequence)
    need = state.need()
    work = list(state.available)                  # 1. Work = Available
    finish = [False] * state.process_count()      #    Finish[i] = false for all i
    sequence = []
    progress = True
    while progress:
        progress = False
        # 2. Find an i with Finish[i] == false and Need_i <= Work.
        for i in range(state.process_count()):
            if not finish[i] and vector_fits(need[i], work):
                # 3. Pi can finish and give back what it holds: Work = Work + Allocation_i
                for j in range(state.resource_count()):
                    work[j] = work[j] + state.allocation[i][j]
                finish[i] = True
                sequence.append("P" + str(i))
                progress = True
    # 4. Safe only if every process could finish.
    all_finished = True
    for done in finish:
        if not done:
            all_finished = False
    return all_finished, sequence


def read_numbers(words, line_number):
    numbers = []
    for word in words:
        try:
            numbers.append(int(word))
        except ValueError:
            raise ValueError("line " + str(line_number) + ": '" + word + "' is not an integer")
    return numbers


def read_banker_file(path):
    """Read 'available a b c', then 'allocation' rows, then 'max' rows."""
    # Concept: Lecture 10-11, ch. 7 - loading the Banker's state (Available, Allocation, Max)
    available = None
    sections = {"allocation": [], "max": []}
    current = None
    with open(path, encoding="utf-8-sig") as handle:
        lines = handle.readlines()
    for line_number in range(1, len(lines) + 1):
        words = lines[line_number - 1].split()
        if len(words) == 0 or words[0].startswith("#"):
            continue
        keyword = words[0].lower()
        if keyword == "available":
            available = read_numbers(words[1:], line_number)
            current = "available"
        elif keyword == "allocation" or keyword == "max":
            current = keyword
            if len(words) > 1:
                raise ValueError("line " + str(line_number) + ": put the " + keyword + " rows on the next lines")
        elif current == "available" and len(available) == 0:
            available = read_numbers(words, line_number)   # numbers on the line after 'available'
        elif current in sections:
            sections[current].append(read_numbers(words, line_number))
        else:
            raise ValueError("line " + str(line_number) + ": expected available, allocation or max")
    if available is None or len(available) == 0:
        raise ValueError("missing 'available' line")
    return BankerState(available, sections["allocation"], sections["max"])


def resource_names(count):
    """A, B, C ... like the lecture example (R26, R27 ... after Z)."""
    names = []
    for j in range(count):
        if j < 26:
            names.append(chr(ord("A") + j))
        else:
            names.append("R" + str(j))
    return names


def format_need(state):
    """The Need matrix as text, one row per process."""
    header = []
    for name in resource_names(state.resource_count()):
        header.append(name.rjust(3))
    lines = ["Need matrix (Max - Allocation):", "    " + " ".join(header)]
    need = state.need()
    for i in range(state.process_count()):
        cells = []
        for value in need[i]:
            cells.append(str(value).rjust(3))
        lines.append(("P" + str(i)).ljust(4) + " ".join(cells))
    return "\n".join(lines)


def format_safety(state):
    """SAFE: P1,P3,P4,P0,P2   or   UNSAFE"""
    safe, sequence = safety_check(state)
    if safe:
        return "SAFE: " + ",".join(sequence)
    return "UNSAFE"


GRANTED = "GRANTED"
DENIED_NEED = "DENIED (exceeds need)"
DENIED_AVAILABLE = "DENIED (insufficient available)"
DENIED_UNSAFE = "DENIED (unsafe state)"


def request_resources(state, pid, request):
    """Resource-request algorithm for process P<pid>. Changes state only if GRANTED."""
    # Concept: Lecture 10-11, ch. 7 - Banker's resource-request algorithm
    need = state.need()
    # 1. A process may not ask for more than it said it could ever need.
    if not vector_fits(request, need[pid]):
        return DENIED_NEED
    # 2. If the resources are not free right now, the process has to wait.
    if not vector_fits(request, state.available):
        return DENIED_AVAILABLE
    # 3. Pretend to allocate:  Available -= Request, Allocation_i += Request (Need_i -= Request).
    for j in range(state.resource_count()):
        state.available[j] = state.available[j] - request[j]
        state.allocation[pid][j] = state.allocation[pid][j] + request[j]
    safe, sequence = safety_check(state)
    if safe:
        return GRANTED
    # Unsafe: roll the pretend allocation back, the process must wait.
    for j in range(state.resource_count()):
        state.available[j] = state.available[j] + request[j]
        state.allocation[pid][j] = state.allocation[pid][j] - request[j]
    return DENIED_UNSAFE
