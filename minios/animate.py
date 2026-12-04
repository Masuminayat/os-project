"""Bonus: live Gantt chart for `sched <algo> --animate`.

The scheduler has ALREADY finished the whole simulation (integer ticks, no sleeping,
constraint C2). This module only REPLAYS the finished timeline on the screen, one
column at a time, so a person can watch it. The short pause between frames is a
display delay for human eyes; it does not change any result.

One row per process:  '#' = RUNNING in that tick,  '.' = READY (waiting in the
ready queue),  ' ' = not arrived yet or already finished. An IDLE row appears when
the CPU had nothing to run.

Works in Ubuntu terminals and Windows Terminal: it uses plain ASCII and the ANSI
"cursor up" code to redraw the same lines. When the output is not a terminal
(a file, a pipe, a test), only the final frame is printed, with no delay.
"""

import os
import shutil
import sys
import time

from minios import scheduler

RUN_CHAR = "#"
WAIT_CHAR = "."
MAX_COLUMNS = 60       # widest chart we draw; longer timelines are scaled down
FRAME_DELAY = 0.08     # seconds between frames (display only)


def chart_width(name_width):
    """Number of chart columns that fit in the terminal next to the names."""
    terminal_columns = shutil.get_terminal_size((80, 24)).columns
    width = terminal_columns - name_width - 14     # room for the state word on the right
    if width > MAX_COLUMNS:
        width = MAX_COLUMNS
    if width < 10:
        width = 10
    return width


def ticks_per_column(makespan, width):
    """How many ticks one column stands for (1 if the whole timeline fits)."""
    scale = 1
    while makespan > width * scale:
        scale = scale + 1
    return scale


def labels_per_column(timeline, scale, columns):
    """One pass over the timeline: for every column, the set of labels that ran in it."""
    ran = []
    for column in range(columns):
        ran.append(set())
    for tick in range(len(timeline)):
        ran[tick // scale].add(timeline[tick])
    return ran


def process_lane(process, ran, scale):
    """The full row of one process: '#' ran in the column, '.' was waiting, ' ' not in the system."""
    lane = ""
    for column in range(len(ran)):
        first_tick = column * scale
        last_tick = first_tick + scale
        if process.name in ran[column]:
            lane = lane + RUN_CHAR
        elif process.arrival < last_tick and process.finish > first_tick:
            lane = lane + WAIT_CHAR
        else:
            lane = lane + " "
    return lane


def idle_lane(ran):
    """The IDLE row: '#' in every column where the CPU was idle for at least one tick."""
    lane = ""
    for labels in ran:
        if scheduler.IDLE in labels:
            lane = lane + RUN_CHAR
        else:
            lane = lane + " "
    return lane


def state_at(result, process, now):
    """The PCB state of a process just after tick `now` (for the label on the right)."""
    if process.finish <= now:
        return "TERMINATED"
    if process.arrival >= now:
        return "NEW"
    if result.timeline[now - 1] == process.name:
        return "RUNNING"
    return "READY"


def time_ruler(columns, scale, name_width):
    """Two header lines: tick numbers every 10 columns, then a |---- ruler."""
    numbers = [" "] * (columns + 6)
    marks = []
    for column in range(columns):
        if column % 10 == 0:
            marks.append("|")
            label = str(column * scale)
            for i in range(len(label)):
                numbers[column + i] = label[i]
        else:
            marks.append("-")
    padding = " " * name_width
    return [padding + "".join(numbers).rstrip(), padding + "".join(marks)]


def build_lanes(result, scale, columns):
    """Every row of the finished chart, computed once: list of (name, process or None, lane)."""
    ran = labels_per_column(result.timeline, scale, columns)
    lanes = []
    for process in result.processes:
        lanes.append((process.name, process, process_lane(process, ran, scale)))
    if scheduler.IDLE in result.timeline:
        lanes.append((scheduler.IDLE, None, idle_lane(ran)))
    return lanes


def build_frame(result, lanes, shown, columns, scale, name_width):
    """All lines of the chart with the first `shown` columns filled in."""
    # Concept: Lecture 7, ch. 6 - Gantt chart; Lecture 4, ch. 3 - process states READY/RUNNING over time
    makespan = len(result.timeline)
    now = shown * scale
    if now > makespan:
        now = makespan
    unit = " tick"
    if scale > 1:
        unit = " ticks"
    header = "ANIMATE " + result.algorithm + "  t=" + str(now) + "/" + str(makespan)
    header = header + "  (1 column = " + str(scale) + unit
    header = header + ", " + RUN_CHAR + " running, " + WAIT_CHAR + " ready)"
    lines = [header] + time_ruler(columns, scale, name_width)
    for name, process, lane in lanes:
        visible = lane[:shown] + " " * (columns - shown)
        state = ""
        if process is not None and now > 0:
            state = "  " + state_at(result, process, now)
        lines.append((name.ljust(name_width) + visible + state).rstrip())
    return lines


def enable_ansi():
    """Windows consoles understand ANSI codes once VT mode is on; os.system('') turns it on."""
    if os.name == "nt":
        os.system("")


def animate(result, out=None, delay=FRAME_DELAY):
    """Replay the finished schedule as a growing Gantt chart, then leave the final frame."""
    # Concept: Lecture 7, ch. 6 - Gantt chart of the dispatcher's decisions, replayed tick by tick
    if out is None:
        out = sys.stdout
    name_width = len(scheduler.IDLE) + 2
    for process in result.processes:
        if len(process.name) + 2 > name_width:
            name_width = len(process.name) + 2
    makespan = len(result.timeline)
    scale = ticks_per_column(makespan, chart_width(name_width))
    columns = (makespan + scale - 1) // scale      # round up so the last ticks get a column
    lanes = build_lanes(result, scale, columns)

    is_terminal = hasattr(out, "isatty") and out.isatty()
    if not is_terminal:
        # File, pipe or test: no cursor movement and no waiting, just the finished chart.
        for line in build_frame(result, lanes, columns, columns, scale, name_width):
            out.write(line + "\n")
        return

    enable_ansi()
    height = 0
    shown = 0
    try:
        out.write("\033[?25l")                      # hide the cursor while drawing
        while shown <= columns:
            frame = build_frame(result, lanes, shown, columns, scale, name_width)
            draw(out, frame, height)
            height = len(frame)
            shown = shown + 1
            if shown <= columns:
                time.sleep(delay)                   # display pause only, the result is already known
    except KeyboardInterrupt:
        draw(out, build_frame(result, lanes, columns, columns, scale, name_width), height)   # Ctrl-C: jump to the end
    finally:
        out.write("\033[?25h")                      # show the cursor again
        out.flush()


def draw(out, lines, previous_height):
    """Move the cursor up over the previous frame and overwrite it line by line."""
    if previous_height > 0:
        out.write("\033[" + str(previous_height) + "A")
    for line in lines:
        out.write("\r\033[2K" + line + "\n")
    out.flush()
