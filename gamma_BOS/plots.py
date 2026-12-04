"""Plots for the output of experiments.py.

Trade-off plot: one panel per metric, gamma on the x-axis (evenly spaced grid
points), gamma-BOS as a line with a 90% confidence band, baselines as dashed
reference lines.

Size plot: one panel per metric, project-count bins on the x-axis, one line
per rule (at most eight; choose them with --rules).

Requires matplotlib.
"""
from __future__ import annotations

import argparse
import csv
import math
import os

import matplotlib
import matplotlib.pyplot as plt

matplotlib.use("Agg")
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
# Categorical slots in fixed order; a rule keeps its colour in every figure.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]

METRIC_LABELS = {
    "cost_sat_rel": "Cost satisfaction (relative to Utilitarian)",
    "score_sat_rel": "Score satisfaction (relative to Utilitarian)",
    "cost_sat": "Avg. cost satisfaction",
    "score_sat": "Avg. score satisfaction",
    "exclusion_ratio": "Exclusion ratio",
    "ejr_plus_up_to_one": "EJR+ up to one violations per instance",
    "ejr_plus_up_to_one_any": "Instances with an EJR+ up to one violation",
    "ejr_plus": "EJR+ violations per instance",
    "budget_spent": "Budget spent",
    "exhaustive": "Exhaustive outcomes",
    "num_selected": "Selected projects",
    "max_project_share": "Largest selected project (share of budget)",
    "overspending_rel": "Total overspending (share of budget)",
    "runtime": "Running time (s)",
    "same_as_bos": "Same outcome as BOS",
    "same_as_mes": "Same outcome as Equal Shares",
    "contains_mes": "Outcome contains the Equal Shares outcome",
}

SHORT_LABELS = {
    "cost_sat_rel": "Cost satisfaction",
    "score_sat_rel": "Score satisfaction",
    "ejr_plus_up_to_one": "EJR+ up to one violations",
    "ejr_plus_up_to_one_any": "Instances with an EJR+ violation",
    "max_project_share": "Largest selected project",
    "overspending_rel": "Total overspending",
    "contains_mes": "Contains Equal Shares outcome",
}
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
DODGE = [0.6]  # width of a size group used to spread the rules, set by --dodge
PANEL = [4.6, 3.3]  # width and height of one panel in inches, set by --panel
PERCENT = {"exclusion_ratio", "budget_spent", "exhaustive", "ejr_plus_up_to_one_any",
           "max_project_share", "overspending_rel", "same_as_bos", "same_as_mes", "contains_mes"}
RULE_LABELS = {"utilitarian": "Utilitarian", "mes": "Equal Shares",
               "mes_add1u": "Equal Shares (Add1U)", "bos": "BOS"}


def rule_label(rule):
    if rule in RULE_LABELS:
        return RULE_LABELS[rule]
    return "γ-BOS, γ = %s" % rule.split(":", 1)[1]


def read_summary(results):
    with open(os.path.join(results, "summary.csv")) as f:
        rows = list(csv.DictReader(f))
    metrics = [k for k in rows[0] if k not in ("group", "rule", "gamma", "instances") and not k.endswith("_ci90")]
    return rows, metrics


def num(row, key):
    try:
        return float(row[key])
    except (KeyError, ValueError):
        return float("nan")


def style(ax, metric):
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    label = METRIC_LABELS.get(metric, metric)
    if PANEL[0] < 4:
        label = SHORT_LABELS.get(metric, label)
    ax.set_title(label, loc="left", fontsize=10.5, color=INK, pad=10)
    if metric in PERCENT:
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    if metric == "runtime":
        ax.set_yscale("log")
    ax.tick_params(which="both", colors=MUTED, labelsize=9, length=0)


def grid_shape(count, columns):
    cols = min(columns, count)
    return math.ceil(count / cols), cols


def plot_tradeoff(rows, metrics, out, fmt, columns, extra_baselines=()):
    overall = [r for r in rows if r["group"] == "all"]
    gbos = sorted((r for r in overall if r["rule"].startswith("gbos:")), key=lambda r: float(r["gamma"]))
    baselines = [r for r in overall if not r["rule"].startswith("gbos:")] + list(extra_baselines)
    if not gbos:
        raise SystemExit("summary.csv has no gbos:<gamma> rules to plot over gamma")
    xs = list(range(len(gbos)))
    ticks = ["%g" % float(r["gamma"]) for r in gbos]
    n_rows, n_cols = grid_shape(len(metrics), columns)
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(PANEL[0] * n_cols, PANEL[1] * n_rows), squeeze=False)
    fig.patch.set_facecolor(SURFACE)
    for ax, metric in zip(axes.flat, metrics):
        style(ax, metric)
        ys = [num(r, metric) for r in gbos]
        ci = [num(r, metric + "_ci90") for r in gbos]
        ax.fill_between(xs, [y - c for y, c in zip(ys, ci)], [y + c for y, c in zip(ys, ci)],
                        color=SERIES[0], alpha=0.3, linewidth=0)
        ax.plot(xs, ys, color=SERIES[0], linewidth=2, marker="o", markersize=6,
                markeredgecolor=SURFACE, markeredgewidth=1.5, label="γ-BOS")
        for i, b in enumerate(baselines):
            y = num(b, metric)
            if math.isnan(y):
                continue
            # every other baseline starts its dashes half a period later, so that two
            # baselines with the same value (e.g. no EJR+ violations) both stay visible
            ax.axhline(y, color=SERIES[1 + i % 7], linewidth=1.5, linestyle=(4 * (i % 2), (4, 4)),
                       label=rule_label(b["rule"]))
            half = num(b, metric + "_ci90")
            if half > 0:
                ax.axhspan(y - half, y + half, color=SERIES[1 + i % 7], alpha=0.18, linewidth=0)
        ax.set_xticks(xs, ticks)
        ax.set_xlabel("γ", color=INK_2, fontsize=9.5)
    for ax in list(axes.flat)[len(metrics):]:
        ax.set_visible(False)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=len(labels), frameon=False,
               fontsize=9.5, labelcolor=INK_2)
    fig.tight_layout(rect=(0, 0.4 / (PANEL[1] * n_rows), 1, 1))
    path = os.path.join(out, "tradeoff." + fmt)
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return path


def plot_by_size(rows, metrics, rules, out, fmt, columns, split=0):
    groups = sorted({r["group"] for r in rows if r["group"] != "all"},
                    key=lambda g: int(g.split("-")[0].rstrip("+")))
    present = list(dict.fromkeys(r["rule"] for r in rows))
    rules = [r for r in (rules or present) if r in present]
    if len(rules) > len(SERIES):
        raise SystemExit(f"{len(rules)} rules is too many for one plot; pick at most {len(SERIES)} with --rules")
    xs = list(range(len(groups)))
    # With split = k the first k metrics are stacked inside the first tile of the grid,
    # as k smaller panels sharing the x axis; every other metric gets a tile of its own.
    split = split if 1 < split <= len(metrics) else 0
    n_tiles = len(metrics) - max(split - 1, 0)
    n_rows, n_cols = grid_shape(n_tiles, columns)
    fig = plt.figure(figsize=(PANEL[0] * n_cols, PANEL[1] * n_rows), layout="constrained" if split else None)
    grid = fig.add_gridspec(n_rows, n_cols)
    cells = [grid[k // n_cols, k % n_cols] for k in range(n_tiles)]
    panels = []  # (axes, metric, stacked, has x labels)
    if split:
        inner = cells.pop(0).subgridspec(split, 1, hspace=0.06)
        for j in range(split):
            panels.append((fig.add_subplot(inner[j]), metrics[j], True, j == split - 1))
    for cell, metric in zip(cells, metrics[split:]):
        panels.append((fig.add_subplot(cell), metric, False, True))
    fig.patch.set_facecolor(SURFACE)
    for ax, metric, stacked, x_labels in panels:
        style(ax, metric)
        if stacked:
            ax.set_title(METRIC_LABELS.get(metric, metric),
                         loc="left", fontsize=10, color=INK, pad=4)
        for i, rule in enumerate(rules):
            by_group = {r["group"]: r for r in rows if r["rule"] == rule}
            ys = [num(by_group.get(g, {}), metric) for g in groups]
            ci = [num(by_group.get(g, {}), metric + "_ci90") for g in groups]
            # Rules are spread horizontally inside each size group, so that rules with
            # almost equal values stay visible next to each other instead of overlapping.
            shift = (i - (len(rules) - 1) / 2) * DODGE[0] / max(len(rules), 1)
            px = [x + shift for x in xs]
            if DODGE[0] > 0:
                ax.plot(px, ys, color=SERIES[i], linewidth=1.8, alpha=0.9)
            ax.errorbar(px, ys, yerr=ci, color=SERIES[i], linewidth=2 if DODGE[0] == 0 else 0,
                        marker=MARKERS[i % len(MARKERS)], markersize=6 if stacked else 8,
                        markeredgecolor=SURFACE, markeredgewidth=0.8, elinewidth=1.5, capsize=0,
                        label=rule_label(rule))
        if DODGE[0] > 0:
            for x in xs[:-1]:
                ax.axvline(x + 0.5, color=GRID, linewidth=0.8)
        ax.set_xticks(xs, groups if x_labels else [""] * len(groups))
        if x_labels:
            ax.set_xlabel("number of projects", color=INK_2, fontsize=9.5)
    handles, labels = panels[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center" if split else "lower center",
               ncol=min(len(labels), 4), frameon=False, fontsize=9.5, labelcolor=INK_2)
    if not split:
        fig.tight_layout(rect=(0, 0.04 + 0.04 * math.ceil(len(labels) / 4), 1, 1))
    path = os.path.join(out, "by_size." + fmt)
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return path


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--results", default="results/tradeoff", help="output directory of experiments.py")
    p.add_argument("--metrics", nargs="+", default=None, help="metrics to draw (default: all in summary.csv)")
    p.add_argument("--rules", nargs="+", default=None, help="rules to draw in the --by-size plot")
    p.add_argument("--by-size", action="store_true", help="plot by number of projects instead of by gamma")
    p.add_argument("--columns", type=int, default=2, help="panels per row")
    p.add_argument("--panel", type=float, nargs=2, default=PANEL, metavar=("W", "H"),
                   help="size of one panel in inches; a smaller panel gives relatively larger text")
    p.add_argument("--dodge", type=float, default=DODGE[0],
                   help="--by-size: share of a size group over which the rules are spread (0 = one line per rule)")
    p.add_argument("--split", type=int, default=0, metavar="K",
                   help="--by-size: stack the first K metrics as smaller panels inside one tile")
    p.add_argument("--extra-baseline", nargs=2, action="append", default=[], metavar=("DIR", "RULE"),
                   help="tradeoff plot: also draw RULE from the summary.csv of another results directory")
    p.add_argument("--format", default="pdf", choices=["pdf", "png", "svg"])
    p.add_argument("--out", default=None, help="where to save (default: the results directory)")
    args = p.parse_args(argv)

    PANEL[:] = args.panel
    DODGE[0] = args.dodge
    rows, available = read_summary(args.results)
    metrics = args.metrics or available
    missing = [m for m in metrics if m not in available]
    if missing:
        p.error("not in summary.csv: " + ", ".join(missing) + ". Available: " + ", ".join(available))
    out = args.out or args.results
    os.makedirs(out, exist_ok=True)
    if args.by_size:
        path = plot_by_size(rows, metrics, args.rules, out, args.format, args.columns, args.split)
    else:
        extra = []
        for directory, rule in args.extra_baseline:
            found = [r for r in read_summary(directory)[0] if r["group"] == "all" and r["rule"] == rule]
            if not found:
                p.error(f"rule '{rule}' not in {directory}/summary.csv")
            extra += found
        path = plot_tradeoff(rows, metrics, out, args.format, args.columns, extra)
    print("Saved " + path)


if __name__ == "__main__":
    main()
