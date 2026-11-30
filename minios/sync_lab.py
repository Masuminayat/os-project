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


def increment_without_lock(counter, times):
    """count = count + 1 as two separate steps: read, then write.

    Another thread can run between the read and the write. It then writes
    its own value, and one of the two increments is lost (a lost update).
    """
    for _ in range(times):
        current = read_value(counter)        # read the shared value
        write_value(counter, current + 1)    # write it back (may overwrite another thread)


def increment_with_lock(counter, times, lock):
    """The same steps, but inside a critical section protected by a mutex lock."""
    for _ in range(times):
        with lock:                           # acquire() ... release()
            current = read_value(counter)
            write_value(counter, current + 1)


def run_counter_threads(thread_count, times, lock, log, label):
    """Start thread_count real threads that each add 1 to the counter `times` times."""
    # Concept: Lecture 8, ch. 5 - race condition on shared data between concurrent threads
    counter = Counter()
    threads = []
    for number in range(1, thread_count + 1):
        if lock is None:
            worker = threading.Thread(target=increment_without_lock, args=(counter, times))
        else:
            worker = threading.Thread(target=increment_with_lock, args=(counter, times, lock))
        worker.name = "T" + str(number)
        threads.append(worker)
    for worker in threads:
        log.log(worker.name + " started " + label)
        worker.start()
    for worker in threads:
        worker.join()
        log.log(worker.name + " finished")
    return counter.value


def race_demo(thread_count=2, times=1000000, log=None):
    """Run the counter first without a lock, then with one. Returns both totals."""
    # Concept: Lecture 8, ch. 5 - critical-section problem and its solution with a mutex lock
    if log is None:
        log = EventLog()
    expected = thread_count * times
    print("RACE CONDITION: " + str(thread_count) + " threads x " + str(times)
          + " increments, expected total " + str(expected))

    print("--- run 1: WITHOUT a lock ---")
    unsafe_total = run_counter_threads(thread_count, times, None, log, "(no lock)")
    lost = expected - unsafe_total
    print("WITHOUT LOCK: total=" + str(unsafe_total) + " expected=" + str(expected)
          + " lost_updates=" + str(lost))
    if lost == 0:
        print("(no update was lost this time; the race depends on timing, run it again)")

    print("--- run 2: WITH a lock ---")
    lock = threading.Lock()
    safe_total = run_counter_threads(thread_count, times, lock, log, "(with lock)")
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
