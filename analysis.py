"""Analysis of results/bench.csv (M6). pandas and matplotlib are allowed only here (C1).

Run:  python3 analysis.py            (after: python3 -m minios bench)
Makes three plots in results/plots/:
  1. wait_by_algorithm.png      average waiting time per algorithm per workload, mean with 95% CI
  2. rr_quantum_sweep.png       RR quantum vs waiting time and vs context switches
  3. response_by_algorithm.png  average response time per algorithm per workload, mean with 95% CI
"""

import math
import os

import matplotlib
matplotlib.use("Agg")          # draw to files, no window needed
import matplotlib.pyplot as plt
import pandas as pd

CSV_PATH = os.path.join("results", "bench.csv")
PLOT_DIR = os.path.join("results", "plots")
WORKLOADS = ["cpu-heavy", "interactive", "mixed"]
ALGORITHMS = ["fcfs", "sjf", "srtf", "priority", "rr"]
RR_FOR_COMPARISON = 4          # the RR quantum shown next to the other algorithms
QUANTA = [1, 2, 4, 8, 16]

BAR_COLOR = "#257de0"          # one series per panel, so one color
TEXT_COLOR = "#444444"
GRID_COLOR = "#e5e5e5"

# Student-t critical values for a two-sided 95% interval (df = n - 1).
T_95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
        9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
        16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 25: 2.060, 30: 2.042}


def t_critical(df):
    """The t value for df degrees of freedom (largest table entry not above df; 1.96 for big df)."""
    if df > 30:
        return 1.96
    best = 12.706
    for key in sorted(T_95.keys()):
        if key <= df:
            best = T_95[key]
    return best


def mean_and_ci(values):
    """Mean and half-width of the 95% confidence interval: t * sd / sqrt(n)."""
    n = len(values)
    mean = sum(values) / n
    if n < 2:
        return mean, 0.0
    squares = 0.0
    for value in values:
        squares = squares + (value - mean) ** 2
    sd = math.sqrt(squares / (n - 1))
    return mean, t_critical(n - 1) * sd / math.sqrt(n)


def comparison_rows(data):
    """The four non-RR algorithms plus RR with the comparison quantum."""
    is_rr = data["algo"] == "rr"
    keep = (~is_rr) | (data["quantum"] == RR_FOR_COMPARISON)
    return data[keep]


def style_axis(axis, title, xlabel, ylabel):
    axis.set_title(title, color=TEXT_COLOR, fontsize=11)
    axis.set_xlabel(xlabel, color=TEXT_COLOR)
    axis.set_ylabel(ylabel, color=TEXT_COLOR)
    axis.tick_params(colors=TEXT_COLOR)
    axis.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
    axis.set_axisbelow(True)
    for side in ["top", "right"]:
        axis.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        axis.spines[side].set_color("#999999")


def bar_panels(data, metric, ylabel, title, filename, value_format="{:.1f}"):
    """One panel per workload: mean of `metric` per algorithm with a 95% CI error bar."""
    # Concept: Lecture 7, ch. 6 - comparing scheduling criteria across algorithms (CLO 3)
    rows = comparison_rows(data)
    figure, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    for index in range(len(WORKLOADS)):
        workload = WORKLOADS[index]
        means = []
        errors = []
        labels = []
        for algorithm in ALGORITHMS:
            subset = rows[(rows["workload"] == workload) & (rows["algo"] == algorithm)]
            mean, half_width = mean_and_ci(list(subset[metric]))
            means.append(mean)
            errors.append(half_width)
            if algorithm == "rr":
                labels.append("RR q=" + str(RR_FOR_COMPARISON))
            else:
                labels.append(algorithm.upper())
        axis = axes[index]
        axis.bar(labels, means, width=0.6, color=BAR_COLOR, yerr=errors,
                 error_kw={"ecolor": TEXT_COLOR, "capsize": 4, "linewidth": 1})
        for position in range(len(means)):
            axis.annotate(value_format.format(means[position]), (position, means[position] + errors[position]),
                          textcoords="offset points", xytext=(0, 5), ha="center",
                          fontsize=8, color=TEXT_COLOR)
        style_axis(axis, workload, "Algorithm", ylabel)
    seeds = data["seed"].nunique()
    figure.suptitle(title + " (mean of " + str(seeds) + " seeds, error bars = 95% CI)", color=TEXT_COLOR)
    figure.tight_layout()
    figure.savefig(os.path.join(PLOT_DIR, filename), dpi=150)
    plt.close(figure)


def quantum_sweep(data, filename):
    """Top row: RR quantum vs waiting time. Bottom row: RR quantum vs context switches."""
    # Concept: Lecture 7, ch. 6 - RR time quantum: small q = many switches, large q = FCFS behaviour
    rr = data[data["algo"] == "rr"]
    figure, axes = plt.subplots(2, 3, figsize=(13, 7), sharex=True)
    metrics = [("avg_wt", "Average waiting time (ticks)"), ("switches", "Context switches (count)")]
    for row_index in range(2):
        metric = metrics[row_index][0]
        ylabel = metrics[row_index][1]
        for column in range(len(WORKLOADS)):
            workload = WORKLOADS[column]
            means = []
            errors = []
            for quantum in QUANTA:
                subset = rr[(rr["workload"] == workload) & (rr["quantum"] == quantum)]
                mean, half_width = mean_and_ci(list(subset[metric]))
                means.append(mean)
                errors.append(half_width)
            axis = axes[row_index][column]
            axis.errorbar(QUANTA, means, yerr=errors, color=BAR_COLOR, linewidth=2,
                          marker="o", markersize=7, capsize=4, ecolor=TEXT_COLOR)
            axis.set_xscale("log", base=2)
            axis.set_xticks(QUANTA)
            axis.set_xticklabels([str(q) for q in QUANTA])
            axis.set_ylim(bottom=0)
            style_axis(axis, workload, "RR time quantum (ticks)", ylabel)
    seeds = data["seed"].nunique()
    figure.suptitle("Round Robin quantum sweep (mean of " + str(seeds) + " seeds, error bars = 95% CI)",
                    color=TEXT_COLOR)
    figure.tight_layout()
    figure.savefig(os.path.join(PLOT_DIR, filename), dpi=150)
    plt.close(figure)


def main():
    # Concept: Lecture 7, ch. 6 - algorithm evaluation: plots of the scheduling criteria (CLO 3)
    data = pd.read_csv(CSV_PATH)
    os.makedirs(PLOT_DIR, exist_ok=True)
    bar_panels(data, "avg_wt", "Average waiting time (ticks)",
               "Average waiting time per algorithm and workload", "wait_by_algorithm.png")
    quantum_sweep(data, "rr_quantum_sweep.png")
    bar_panels(data, "avg_rt", "Average response time (ticks)",
               "Average response time per algorithm and workload", "response_by_algorithm.png")
    count = 3
    fairness_path = os.path.join(os.path.dirname(CSV_PATH), "fairness.csv")
    if os.path.exists(fairness_path):
        # Stretch: Jain's fairness index (1 = every process got the same share of its time running)
        fairness = pd.read_csv(fairness_path)
        bar_panels(fairness, "jain", "Jain's fairness index (0-1, higher = fairer)",
                   "Jain's fairness index of x = burst / turnaround", "fairness_by_algorithm.png", "{:.2f}")
        count = 4
    print("Wrote " + str(count) + " plots to " + PLOT_DIR)


if __name__ == "__main__":
    main()
