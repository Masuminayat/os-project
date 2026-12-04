"""Synchronization lab (M2): real OS threads with real locks and semaphores.

Concept: Lecture 8 and 9, ch. 5 - the critical-section problem, mutex locks,
semaphores and the classic synchronization problems.
Every demo here starts real threading.Thread objects (constraint C3).
"""

import random
import threading
import time


class EventLog:
    """A live event log that many threads can write to safely."""

    def __init__(self, quiet=False):
        self.lock = threading.Lock()     # only one thread prints at a time
        self.start = time.perf_counter()
        self.quiet = quiet               # tests turn printing off
        self.count = 0

    def log(self, text):
        with self.lock:
            self.count = self.count + 1
            if not self.quiet:
                elapsed = time.perf_counter() - self.start
                print("[{:7.3f}s] {}".format(elapsed, text), flush=True)


# ---------------------------------------------------------------- race condition

class Counter:
    """The shared variable both threads update."""

    def __init__(self):
        self.value = 0


def read_value(counter):
    return counter.value


def write_value(counter, value):
    counter.value = value


PROGRESS_EVERY = 250000     # live log line every 250,000 increments
CHECK_CLOCK_EVERY = 10000   # look at the clock every 10,000 increments


def should_stop(count, times, deadline, log):
    """Called by a thread after each increment: logs progress and checks the time limit."""
    name = threading.current_thread().name
    if count % PROGRESS_EVERY == 0:
        log.log(name + " has done " + str(count) + " increments")
    if count == times:
        return False                         # all work done, the loop ends by itself
    if deadline is not None and count % CHECK_CLOCK_EVERY == 0:
        if time.perf_counter() >= deadline:
            log.log(name + " stops: time limit reached after " + str(count) + " increments")
            return True
    return False


def increment_without_lock(counter, times, done, deadline, log):
    """count = count + 1 as two separate steps: read, then write.

    Another thread can run between the read and the write. It then writes
    its own value, and one of the two increments is lost (a lost update).
    """
    count = 0
    while count < times:
        current = read_value(counter)        # read the shared value
        write_value(counter, current + 1)    # write it back (may overwrite another thread)
        count = count + 1
        if should_stop(count, times, deadline, log):
            break
    done[threading.current_thread().name] = count   # each thread writes only its own key


def increment_with_lock(counter, times, done, deadline, log, lock):
    """The same steps, but inside a critical section protected by a mutex lock."""
    count = 0
    while count < times:
        with lock:                           # acquire() ... release()
            current = read_value(counter)
            write_value(counter, current + 1)
        count = count + 1
        if should_stop(count, times, deadline, log):
            break
    done[threading.current_thread().name] = count


def run_counter_threads(thread_count, times, lock, log, label, seconds=None):
    """Start thread_count real threads that each add 1 to the counter `times` times
    (or until `seconds` have passed). Returns (counter value, increments really done)."""
    # Concept: Lecture 8, ch. 5 - race condition on shared data between concurrent threads
    counter = Counter()
    done = {}                                # thread name -> increments it did
    deadline = None
    if seconds is not None:
        deadline = time.perf_counter() + seconds
    threads = []
    for number in range(1, thread_count + 1):
        if lock is None:
            worker = threading.Thread(target=increment_without_lock,
                                      args=(counter, times, done, deadline, log))
        else:
            worker = threading.Thread(target=increment_with_lock,
                                      args=(counter, times, done, deadline, log, lock))
        worker.name = "T" + str(number)
        threads.append(worker)
    for worker in threads:
        log.log(worker.name + " started " + label)
        worker.start()
    attempted = 0
    for worker in threads:
        worker.join()
        log.log(worker.name + " finished")
        attempted = attempted + done[worker.name]
    return counter.value, attempted


def race_demo(thread_count=2, times=1000000, log=None, seconds=None):
    """Run the counter first without a lock, then with one. Returns both totals.

    seconds (optional) is a time limit for each run; then `expected` is the number
    of increments the threads really did before they stopped."""
    # Concept: Lecture 8, ch. 5 - critical-section problem and its solution with a mutex lock
    if log is None:
        log = EventLog()
    limit_text = ""
    if seconds is not None:
        limit_text = ", time limit " + str(seconds) + " s per run"
    print("RACE CONDITION: " + str(thread_count) + " threads x " + str(times)
          + " increments, expected total " + str(thread_count * times) + limit_text)

    print("--- run 1: WITHOUT a lock ---")
    unsafe_total, expected = run_counter_threads(thread_count, times, None, log, "(no lock)", seconds)
    lost = expected - unsafe_total
    print("WITHOUT LOCK: total=" + str(unsafe_total) + " expected=" + str(expected)
          + " lost_updates=" + str(lost))
    if lost == 0:
        print("(no update was lost this time; the race depends on timing, run it again)")

    print("--- run 2: WITH a lock ---")
    lock = threading.Lock()
    safe_total, expected = run_counter_threads(thread_count, times, lock, log, "(with lock)", seconds)
    print("WITH LOCK: total=" + str(safe_total) + " expected=" + str(expected)
          + " lost_updates=" + str(expected - safe_total))
    return unsafe_total, safe_total


# ---------------------------------------------------------------- bounded buffer

class BoundedBuffer:
    """Producer-consumer buffer: one mutex and two counting semaphores."""

    def __init__(self, size, log):
        self.size = size
        self.items = []
        self.mutex = threading.Lock()              # protects self.items
        self.empty = threading.Semaphore(size)     # counts free slots
        self.full = threading.Semaphore(0)         # counts filled slots
        self.log = log
        self.produced = 0
        self.consumed = 0
        self.max_fill = 0                          # proves we never went above size

    def put(self, item, who):
        """Called by a producer that already did wait(empty)."""
        with self.mutex:
            self.items.append(item)
            self.produced = self.produced + 1
            if len(self.items) > self.max_fill:
                self.max_fill = len(self.items)
            self.log.log(who + " produced " + item + "  buffer=" + str(len(self.items)) + "/" + str(self.size))
        self.full.release()                        # signal(full)

    def take(self, who):
        """Called by a consumer that already did wait(full)."""
        with self.mutex:
            item = self.items.pop(0)
            self.consumed = self.consumed + 1
            self.log.log(who + " consumed " + item + "  buffer=" + str(len(self.items)) + "/" + str(self.size))
        self.empty.release()                       # signal(empty)
        return item


def producer(buffer, name, stop):
    """Make items faster than consumers use them, so the buffer fills up."""
    count = 0
    while not stop.is_set():
        time.sleep(random.uniform(0.02, 0.1))      # time to make the next item
        count = count + 1
        if not buffer.empty.acquire(blocking=False):   # wait(empty) ...
            buffer.log.log(name + " waits: buffer full")
            got_slot = False
            while not got_slot and not stop.is_set():
                got_slot = buffer.empty.acquire(timeout=0.1)   # ... blocks until a slot is free
            if not got_slot:
                return                             # time is up while waiting
        buffer.put(name + "-" + str(count), name)


def consumer(buffer, name, producers_done):
    while True:
        if not buffer.full.acquire(timeout=0.1):   # wait(full)
            if producers_done.is_set():
                return                             # nothing left and nothing coming
            continue
        buffer.take(name)
        time.sleep(random.uniform(0.1, 0.3))       # time to use the item


def bounded_buffer_demo(pairs=2, seconds=3, size=5, log=None):
    """Run `pairs` producers and `pairs` consumers for `seconds`, then report."""
    # Concept: Lecture 9, ch. 5 - bounded-buffer problem with a mutex and two semaphores
    if log is None:
        log = EventLog()
    buffer = BoundedBuffer(size, log)
    stop = threading.Event()
    producers_done = threading.Event()
    print("BOUNDED BUFFER: " + str(pairs) + " producers, " + str(pairs) + " consumers, buffer size "
          + str(size) + ", " + str(seconds) + " s")

    producer_threads = []
    consumer_threads = []
    for number in range(1, pairs + 1):
        producer_threads.append(threading.Thread(target=producer, args=(buffer, "Prod" + str(number), stop)))
        consumer_threads.append(threading.Thread(target=consumer, args=(buffer, "Cons" + str(number), producers_done)))
    for worker in producer_threads + consumer_threads:
        worker.start()

    stop.wait(seconds)            # let the threads work (the main thread just waits)
    stop.set()
    for worker in producer_threads:
        worker.join()
    producers_done.set()          # consumers finish what is left, then stop
    for worker in consumer_threads:
        worker.join()

    print("RESULT: produced=" + str(buffer.produced) + " consumed=" + str(buffer.consumed)
          + " left_in_buffer=" + str(len(buffer.items)) + " max_fill=" + str(buffer.max_fill) + "/" + str(size))
    return buffer


# ---------------------------------------------------------------- dining philosophers

def philosopher(number, forks, meals, stop, log):
    """One philosopher: think, pick up two forks, eat, put the forks down, repeat."""
    # Concept: Deadlock Prevention slides (Lecture 10) - break circular wait with a fixed resource order
    count = len(forks)
    left = number
    right = (number + 1) % count
    # Always pick up the LOWER-numbered fork first. The last philosopher therefore
    # reaches for fork 0 before fork N-1, so a cycle of waiting can never close.
    first = min(left, right)
    second = max(left, right)
    name = "Phil" + str(number)
    # Keep going until time is up, but never stop before eating at least once.
    while not stop.is_set() or meals[number] == 0:
        time.sleep(random.uniform(0.05, 0.2))       # thinking
        with forks[first]:
            with forks[second]:
                meals[number] = meals[number] + 1
                log.log(name + " picks up forks " + str(first) + " and " + str(second)
                        + ", eating (meal " + str(meals[number]) + ")")
                time.sleep(random.uniform(0.05, 0.15))   # eating
        log.log(name + " puts down forks " + str(first) + " and " + str(second) + ", thinking")


def philosophers_demo(count=5, seconds=3, log=None):
    """Run `count` philosophers for `seconds` and check that everyone ate."""
    # Concept: Lecture 9, ch. 5 - dining-philosophers problem (one mutex lock per fork)
    if log is None:
        log = EventLog()
    forks = []
    for _ in range(count):
        forks.append(threading.Lock())
    meals = [0] * count
    stop = threading.Event()
    print("DINING PHILOSOPHERS: " + str(count) + " philosophers, " + str(seconds)
          + " s, forks taken in increasing order (no circular wait)")

    threads = []
    for number in range(count):
        threads.append(threading.Thread(target=philosopher, args=(number, forks, meals, stop, log)))
    for worker in threads:
        worker.start()
    stop.wait(seconds)
    stop.set()

    # Watchdog: if a thread is still stuck long after time is up, report it.
    stuck = []
    for worker in threads:
        worker.join(timeout=5)
        if worker.is_alive():
            stuck.append(worker.name)

    for number in range(count):
        print("Phil" + str(number) + " ate " + str(meals[number]) + " times")
    everyone_ate = min(meals) >= 1
    if everyone_ate:
        print("EVERY PHILOSOPHER ATE AT LEAST ONCE: YES")
    else:
        print("EVERY PHILOSOPHER ATE AT LEAST ONCE: NO")
    if len(stuck) == 0:
        print("DEADLOCK: none (all threads finished)")
    else:
        print("DEADLOCK SUSPECTED: still blocked: " + ", ".join(stuck))
    return meals


# ---------------------------------------------------------------- deadlock on purpose (Stretch)

class ForkTable:
    """Who holds each fork and which fork each philosopher waits for (the resource-allocation data)."""

    def __init__(self, count):
        self.lock = threading.Lock()
        self.holder = [None] * count        # fork -> philosopher holding it
        self.waiting_for = [None] * count   # philosopher -> fork it is waiting for
        self.meals = [0] * count


def greedy_philosopher(number, forks, table, abort, log):
    """Always LEFT fork first, then RIGHT: all four deadlock conditions can now hold."""
    # Concept: Lecture 10-11, ch. 7 - deadlock: mutual exclusion, hold and wait, no pre-emption, circular wait
    count = len(forks)
    left = number
    right = (number + 1) % count
    name = "Phil" + str(number)
    while not abort.is_set():
        forks[left].acquire()
        with table.lock:
            table.holder[left] = number
        log.log(name + " picks up left fork " + str(left))
        time.sleep(0.2)                      # hold it: by now every neighbour has its left fork too
        with table.lock:
            table.waiting_for[number] = right
        log.log(name + " waits for right fork " + str(right))
        got_right = False
        while not got_right and not abort.is_set():
            got_right = forks[right].acquire(timeout=0.1)   # blocks; the timeout only lets us see abort
        ate = False
        with table.lock:
            table.waiting_for[number] = None
            if got_right and not abort.is_set():   # after an abort nobody eats any more
                table.holder[right] = number
                table.meals[number] = table.meals[number] + 1
                ate = True
        if ate:
            log.log(name + " eats")
            time.sleep(0.05)
            with table.lock:
                table.holder[right] = None
        if got_right:
            forks[right].release()
        with table.lock:
            table.holder[left] = None
        forks[left].release()                # recovery path: give the fork back when aborted


def wait_for_graph(table):
    """Edges Pi -> Pj: philosopher i waits for a fork that philosopher j holds."""
    edges = {}
    with table.lock:
        for number in range(len(table.waiting_for)):
            fork = table.waiting_for[number]
            if fork is not None and table.holder[fork] is not None:
                edges[number] = table.holder[fork]
    return edges


def find_cycle(edges):
    """Follow the wait-for edges from every node; return the first cycle as a list, or []."""
    # Concept: Lecture 10-11, ch. 7 - a cycle in the wait-for graph means deadlock (single-instance resources)
    for start in edges:
        path = [start]
        node = start
        while node in edges:
            node = edges[node]
            if node in path:
                return path[path.index(node):]   # the part of the path that loops back
            path.append(node)
    return []


def deadlock_demo(count=5, timeout=2, log=None):
    """Let the philosophers deadlock, detect it with a watchdog, print the cycle, then recover."""
    # Concept: Lecture 10-11, ch. 7 - deadlock detection with a timeout watchdog and a wait-for graph
    if log is None:
        log = EventLog()
    forks = []
    for _ in range(count):
        forks.append(threading.Lock())
    table = ForkTable(count)
    abort = threading.Event()
    print("DEADLOCK DEMO: " + str(count) + " philosophers, everyone takes the LEFT fork first; watchdog timeout "
          + str(timeout) + " s")
    threads = []
    for number in range(count):
        threads.append(threading.Thread(target=greedy_philosopher, args=(number, forks, table, abort, log), daemon=True))
    for worker in threads:
        worker.start()

    # Watchdog: if no meal happens for `timeout` seconds, inspect the wait-for graph.
    start = time.perf_counter()
    last_meals = -1
    last_progress = start
    cycle = []
    while len(cycle) == 0 and time.perf_counter() - start < timeout + 10:
        abort.wait(0.1)
        with table.lock:
            meals_now = sum(table.meals)
        if meals_now != last_meals:
            last_meals = meals_now
            last_progress = time.perf_counter()
        elif time.perf_counter() - last_progress >= timeout:
            cycle = find_cycle(wait_for_graph(table))

    if len(cycle) == 0:
        print("NO DEADLOCK DETECTED (meals eaten: " + str(last_meals) + ")")
    else:
        names = []
        for number in cycle + [cycle[0]]:
            names.append("Phil" + str(number))
        print("DEADLOCK DETECTED: no progress for " + str(timeout) + " s")
        print("WAIT-FOR CYCLE: " + " -> ".join(names))
        for number in cycle:
            fork = table.waiting_for[number]
            print("  Phil" + str(number) + " holds fork " + str(number) + ", waits for fork " + str(fork)
                  + " held by Phil" + str(table.holder[fork]))
    abort.set()                              # recovery: everyone drops their forks
    for worker in threads:
        worker.join(timeout=5)
    print("RECOVERY: watchdog aborted the philosophers, all forks released")
    return cycle


# ---------------------------------------------------------------- readers-writers (Stretch)

class ReadersWriters:
    """Shared data with many readers OR one writer; writers have priority (2nd readers-writers problem)."""

    def __init__(self, log):
        # Concept: Textbook ch. 5 - readers-writers: counters, mutexes and two semaphores (read_try, resource)
        self.log = log
        self.data = 0
        self.read_count = 0
        self.write_count = 0
        self.read_count_mutex = threading.Lock()
        self.write_count_mutex = threading.Lock()
        self.read_try = threading.Semaphore(1)   # gate for readers; a waiting writer closes it
        self.resource = threading.Semaphore(1)   # the data: held by one writer or by the readers as a group
        # Bookkeeping only, to PROVE the rules were never broken.
        self.check = threading.Lock()
        self.active_readers = 0
        self.active_writers = 0
        self.max_readers = 0
        self.violations = 0
        self.reader_waits = []
        self.writer_waits = []

    def start_read(self):
        asked = time.perf_counter()
        self.read_try.acquire()                  # blocked while a writer is waiting or writing
        with self.read_count_mutex:
            self.read_count = self.read_count + 1
            if self.read_count == 1:
                self.resource.acquire()          # the first reader locks the writers out
        self.read_try.release()
        with self.check:
            if self.active_writers > 0:
                self.violations = self.violations + 1
            self.active_readers = self.active_readers + 1
            self.max_readers = max(self.max_readers, self.active_readers)
            self.reader_waits.append(time.perf_counter() - asked)
            return self.active_readers

    def end_read(self):
        with self.check:
            self.active_readers = self.active_readers - 1
        with self.read_count_mutex:
            self.read_count = self.read_count - 1
            if self.read_count == 0:
                self.resource.release()          # the last reader lets writers in

    def start_write(self):
        asked = time.perf_counter()
        with self.write_count_mutex:
            self.write_count = self.write_count + 1
            if self.write_count == 1:
                self.read_try.acquire()          # the first waiting writer stops NEW readers (writer priority)
        self.resource.acquire()                  # wait until current readers/writer are done
        with self.check:
            if self.active_readers > 0 or self.active_writers > 0:
                self.violations = self.violations + 1
            self.active_writers = self.active_writers + 1
            self.writer_waits.append(time.perf_counter() - asked)

    def end_write(self):
        with self.check:
            self.active_writers = self.active_writers - 1
        self.resource.release()
        with self.write_count_mutex:
            self.write_count = self.write_count - 1
            if self.write_count == 0:
                self.read_try.release()          # no writer waiting any more: readers may come in


def reader(shared, name, stop):
    while not stop.is_set():
        time.sleep(random.uniform(0.05, 0.2))
        inside = shared.start_read()
        shared.log.log(name + " reads value " + str(shared.data) + "  (readers inside: " + str(inside) + ")")
        time.sleep(random.uniform(0.05, 0.1))   # reading
        shared.end_read()


def writer(shared, name, stop):
    while not stop.is_set():
        time.sleep(random.uniform(0.1, 0.3))
        shared.start_write()
        shared.data = shared.data + 1
        shared.log.log(name + " WRITES value " + str(shared.data) + "  (alone)")
        time.sleep(random.uniform(0.05, 0.1))   # writing
        shared.end_write()


def average_ms(values):
    if len(values) == 0:
        return 0.0
    return 1000.0 * sum(values) / len(values)


def readers_writers_demo(readers=3, writers=2, seconds=3, log=None):
    """Run readers and writers on shared data, then check that the rules always held."""
    # Concept: Textbook ch. 5 (no slide in our set) - readers-writers problem with writer priority, semaphores
    if log is None:
        log = EventLog()
    shared = ReadersWriters(log)
    stop = threading.Event()
    print("READERS-WRITERS (writer priority): " + str(readers) + " readers, " + str(writers)
          + " writers, " + str(seconds) + " s")
    threads = []
    for number in range(1, readers + 1):
        threads.append(threading.Thread(target=reader, args=(shared, "Reader" + str(number), stop)))
    for number in range(1, writers + 1):
        threads.append(threading.Thread(target=writer, args=(shared, "Writer" + str(number), stop)))
    for worker in threads:
        worker.start()
    stop.wait(seconds)
    stop.set()
    for worker in threads:
        worker.join()
    print("RESULT: reads=" + str(len(shared.reader_waits)) + " writes=" + str(len(shared.writer_waits))
          + " max_readers_together=" + str(shared.max_readers) + " violations=" + str(shared.violations))
    print("AVERAGE WAIT: readers {:.1f} ms, writers {:.1f} ms".format(
        average_ms(shared.reader_waits), average_ms(shared.writer_waits)))
    return shared
