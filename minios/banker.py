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


def read_sections(path, vector_names, matrix_names):
    """Read a file of 'name a b c' vector lines and 'name' + rows matrix sections."""
    # Concept: Lecture 10-11, ch. 7 - loading the deadlock data structures (vectors and n x m matrices)
    vectors = {}
    matrices = {}
    for name in matrix_names:
        matrices[name] = []
    current = None
    with open(path, encoding="utf-8-sig") as handle:
        lines = handle.readlines()
    for line_number in range(1, len(lines) + 1):
        words = lines[line_number - 1].split()
        if len(words) == 0 or words[0].startswith("#"):
            continue
        keyword = words[0].lower()
        if keyword in vector_names:
            vectors[keyword] = read_numbers(words[1:], line_number)
            current = keyword
        elif keyword in matrix_names:
            current = keyword
            if len(words) > 1:
                raise ValueError("line " + str(line_number) + ": put the " + keyword + " rows on the next lines")
        elif keyword[0].isalpha():
            raise ValueError("line " + str(line_number) + ": unknown section '" + words[0] + "', expected "
                             + ", ".join(vector_names + matrix_names))
        elif current in vectors and len(vectors[current]) == 0:
            vectors[current] = read_numbers(words, line_number)   # numbers on the line after the name
        elif current in matrices:
            matrices[current].append(read_numbers(words, line_number))
        else:
            raise ValueError("line " + str(line_number) + ": expected " + ", ".join(vector_names + matrix_names))
    return vectors, matrices


def read_banker_file(path):
    """Read 'available a b c', then 'allocation' rows, then 'max' rows."""
    vectors, matrices = read_sections(path, ["available"], ["allocation", "max"])
    if "available" not in vectors or len(vectors["available"]) == 0:
        raise ValueError("missing 'available' line")
    return BankerState(vectors["available"], matrices["allocation"], matrices["max"])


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


# ---------------------------------------------------------------- deadlock detection (Stretch)

def read_detection_file(path):
    """Read 'available ...' (or 'total ...'), then 'allocation' rows, then 'request' rows.

    With 'total', Available = Total - the sum of each column of Allocation (Lab 12).
    Returns (available, allocation, request).
    """
    # Concept: Lecture 10-11, ch. 7 and Lab 12 - detection data: Available, Allocation, Request
    vectors, matrices = read_sections(path, ["available", "total"], ["allocation", "request"])
    allocation = matrices["allocation"]
    request = matrices["request"]
    if len(allocation) == 0 or len(allocation) != len(request):
        raise ValueError("allocation and request need the same number of rows (at least one)")
    if "available" in vectors:
        available = vectors["available"]
    elif "total" in vectors:
        available = list(vectors["total"])
        for row in allocation:
            for j in range(min(len(row), len(available))):
                available[j] = available[j] - row[j]
    else:
        raise ValueError("missing 'available' or 'total' line")
    m = len(available)
    for i in range(len(allocation)):
        if len(allocation[i]) != m or len(request[i]) != m:
            raise ValueError("row P" + str(i) + " must have " + str(m) + " values")
        for j in range(m):
            if allocation[i][j] < 0 or request[i][j] < 0:
                raise ValueError("row P" + str(i) + " has a negative value")
    for value in available:
        if value < 0:
            raise ValueError("more instances allocated than exist (available < 0)")
    return available, allocation, request


def detect_deadlock(available, allocation, request):
    """The detection algorithm. Returns (order of processes that can finish, deadlocked list)."""
    # Concept: Lecture 10-11, ch. 7 - deadlock detection algorithm (several instances per resource type)
    n = len(allocation)
    work = list(available)                       # 1. Work = Available
    finish = []
    for i in range(n):
        holds_nothing = True
        for value in allocation[i]:
            if value != 0:
                holds_nothing = False
        finish.append(holds_nothing)             #    Finish[i] = true if Allocation_i == 0
    order = []
    progress = True
    while progress:
        progress = False
        for i in range(n):
            # 2. Find i with Finish[i] == false and Request_i <= Work.
            if not finish[i] and vector_fits(request[i], work):
                for j in range(len(work)):
                    work[j] = work[j] + allocation[i][j]   # 3. it finishes and releases everything
                finish[i] = True
                order.append("P" + str(i))
                progress = True
    deadlocked = []
    for i in range(n):
        if not finish[i]:
            deadlocked.append("P" + str(i))      # 4. Finish[i] == false -> Pi is deadlocked
    return order, deadlocked


def wait_for_edges(allocation, request):
    """Pi -> Pj when Pi requests some resource type that Pj holds instances of."""
    edges = {}
    for i in range(len(request)):
        targets = []
        for j in range(len(allocation)):
            if i == j:
                continue
            for k in range(len(request[i])):
                if request[i][k] > 0 and allocation[j][k] > 0 and j not in targets:
                    targets.append(j)
        if len(targets) > 0:
            edges[i] = targets
    return edges


def find_graph_cycle(edges):
    """Depth-first search for a cycle; returns it as a list of process numbers, or []."""
    # Concept: Lecture 10-11, ch. 7 - cycle in the wait-for graph (depth-first search)
    finished = []                                # nodes already searched without finding a cycle

    def search(node, path):
        if node in path:
            return path[path.index(node):]
        if node in finished:
            return []
        for target in edges.get(node, []):
            cycle = search(target, path + [node])
            if len(cycle) > 0:
                return cycle
        finished.append(node)
        return []

    for start in sorted(edges.keys()):
        cycle = search(start, [])
        if len(cycle) > 0:
            return cycle
    return []


def format_detection(available, allocation, request):
    """Request matrix, the detection result and the wait-for graph."""
    # Concept: Lecture 10-11, ch. 7 - detection result plus wait-for graph built from allocation data
    header = []
    for name in resource_names(len(available)):
        header.append(name.rjust(3))
    lines = ["Request matrix:", "    " + " ".join(header)]
    for i in range(len(request)):
        cells = []
        for value in request[i]:
            cells.append(str(value).rjust(3))
        lines.append(("P" + str(i)).ljust(4) + " ".join(cells))
    order, deadlocked = detect_deadlock(available, allocation, request)
    if len(deadlocked) == 0:
        lines.append("NO DEADLOCK: every process can finish, e.g. " + ",".join(order))
    else:
        lines.append("DEADLOCKED: " + ",".join(deadlocked))
    edges = wait_for_edges(allocation, request)
    lines.append("WAIT-FOR GRAPH (Pi -> Pj: Pi requests a resource type that Pj holds):")
    if len(edges) == 0:
        lines.append("  (no edges)")
    for i in sorted(edges.keys()):
        targets = []
        for j in edges[i]:
            targets.append("P" + str(j))
        lines.append("  P" + str(i) + " -> " + ", ".join(targets))
    cycle = find_graph_cycle(edges)
    if len(cycle) > 0:
        names = []
        for i in cycle + [cycle[0]]:
            names.append("P" + str(i))
        lines.append("CYCLE: " + " -> ".join(names))
        if len(deadlocked) == 0:
            lines.append("(with several instances per resource type a cycle does not have to mean deadlock;"
                         " the detection algorithm above decides)")
    else:
        lines.append("CYCLE: none")
    return "\n".join(lines)
