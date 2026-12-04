"""Synthetic Euclidean elections, following Section 6.2 of the BOS paper.

Voters and candidates are points in the unit square.  The utility of voter v
for candidate c is 1 / (dist(v, c) + lambda).  Every election has 150 candidates
placed uniformly at random, unit costs and budget 10, and 150 voters: 100 on
the left-hand side and 50 on the right-hand side, drawn from one of three
distributions:

    uniform   left: rectangle (0.05, 0.05)-(0.40, 0.95), right: (0.60, 0.05)-(0.95, 0.95)
    gauss     x ~ N(0.25, sigma_x) for the left group, N(0.75, sigma_x) for the right;
              y ~ N(0.5, sigma_y)
    beta      x as in gauss; y ~ Beta(1.5, 3), so more voters sit at the bottom

Outputs in <out>:
    selected.csv   position of every selected candidate (distribution, rule, election, x, y)
    voters.csv     positions of a sample of voters, for the first panel of the figure
    summary.csv    per distribution and rule: share of selected candidates on the right-hand
                   side, their mean y, average utility of both groups, total overspending
    euclidean.pdf / .png   the figure (needs matplotlib)
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import random
from multiprocessing import Pool
from statistics import mean

import _repo  # noqa: F401  (adds the repository root to sys.path)
from model import Election, Candidate
from gamma_bos_impl import gamma_bos
from equal_shares import equal_shares

DISTRIBUTIONS = ["uniform", "gauss", "beta"]
DEFAULT_RULES = ["utilitarian", "mes", "bos", "gbos:2", "gbos:5"]
N_LEFT, N_RIGHT, N_CANDIDATES, BUDGET = 100, 50, 150, 10


def _in_square(draw):
    while True:
        value = draw()
        if 0.0 <= value <= 1.0:
            return value


def sample_voters(distribution, rng, sigma_x, sigma_y):
    """Returns a list of (x, y, group) with group 'left' or 'right'."""
    voters = []
    for group, count, x_low, x_high, x_center in (("left", N_LEFT, 0.05, 0.40, 0.25),
                                                  ("right", N_RIGHT, 0.60, 0.95, 0.75)):
        for _ in range(count):
            if distribution == "uniform":
                x, y = rng.uniform(x_low, x_high), rng.uniform(0.05, 0.95)
            else:
                x = _in_square(lambda: rng.gauss(x_center, sigma_x))
                if distribution == "gauss":
                    y = _in_square(lambda: rng.gauss(0.5, sigma_y))
                else:
                    y = rng.betavariate(1.5, 3)
            voters.append((x, y, group))
    return voters


def build_election(voters, candidates, lam):
    e = Election()
    e.budget = BUDGET
    e.voters = set(range(len(voters)))
    for j, (cx, cy) in enumerate(candidates):
        e.profile[Candidate(f"c{j}", 1)] = {
            i: 1.0 / (math.hypot(vx - cx, vy - cy) + lam) for i, (vx, vy, _) in enumerate(voters)
        }
    return e


def utilitarian(e):
    order = sorted(e.profile, key=lambda c: (-sum(e.profile[c].values()), int(c.id[1:])))
    W, cost = [], 0
    for c in order:
        if cost + c.cost <= e.budget:
            W.append(c)
            cost += c.cost
    return W


def run_rule(rule, e):
    if rule == "utilitarian":
        return utilitarian(e), None
    if rule == "mes":
        # all utilities are positive, so Equal Shares needs no completion here
        return list(equal_shares(e)), None
    gamma = 1.0 if rule == "bos" else float(rule.split(":", 1)[1])
    info = {}
    W = gamma_bos(e, gamma, info)
    return W, info["overspending"]


def one_election(job):
    distribution, index, rules, lam, sigma_x, sigma_y, seed = job
    rng = random.Random(f"{seed}-{distribution}-{index}")
    voters = sample_voters(distribution, rng, sigma_x, sigma_y)
    candidates = [(rng.random(), rng.random()) for _ in range(N_CANDIDATES)]
    e = build_election(voters, candidates, lam)
    position = {f"c{j}": xy for j, xy in enumerate(candidates)}
    left = [i for i, v in enumerate(voters) if v[2] == "left"]
    right = [i for i, v in enumerate(voters) if v[2] == "right"]
    out = []
    for rule in rules:
        W, overspending = run_rule(rule, e)
        points = [position[c.id] for c in W]
        out.append({
            "distribution": distribution, "rule": rule, "election": index,
            "points": points,
            "num_selected": len(W),
            "right_share": sum(1 for x, _ in points if x > 0.5) / len(points) if points else float("nan"),
            "right_mean_y": mean(y for x, y in points if x > 0.5) if any(x > 0.5 for x, _ in points) else float("nan"),
            "util_left": mean(sum(e.profile[c][i] for c in W) for i in left),
            "util_right": mean(sum(e.profile[c][i] for c in W) for i in right),
            "overspending": overspending if overspending is not None else float("nan"),
        })
    return distribution, index, voters, out


def _avg(values):
    values = [v for v in values if not math.isnan(v)]
    return mean(values) if values else float("nan")


RULE_LABELS = {"utilitarian": "Utilitarian", "mes": "Equal Shares", "bos": "BOS"}


def rule_label(rule):
    return RULE_LABELS.get(rule) or "γ-BOS, γ = %g" % float(rule.split(":", 1)[1])


def draw(out, distributions, rules, voters_sample, results, formats):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, muted, axis, blue = "#fcfcfb", "#0b0b0b", "#898781", "#c3c2b7", "#2a78d6"
    columns = ["Voters"] + [rule_label(r) for r in rules]
    fig, axes = plt.subplots(len(distributions), len(columns),
                             figsize=(2.05 * len(columns), 2.2 * len(distributions)), squeeze=False)
    fig.patch.set_facecolor(surface)
    for row, distribution in enumerate(distributions):
        for col, title in enumerate(columns):
            ax = axes[row][col]
            ax.set_facecolor(surface)
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.set_aspect("equal")
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_color(axis)
            ax.axvline(0.5, color=axis, linewidth=0.6, linestyle=(0, (3, 3)))
            if row == 0:
                ax.set_title(title, fontsize=9.5, color=ink, pad=6)
            if col == 0:
                ax.set_ylabel(distribution, fontsize=9.5, color=muted)
                pts = voters_sample[distribution]
                ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=3, color=ink, alpha=0.12, linewidths=0)
            else:
                pts = [p for r in results if r["distribution"] == distribution and r["rule"] == rules[col - 1]
                       for p in r["points"]]
                alpha = max(0.03, min(0.5, 400.0 / max(len(pts), 1)))
                ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=5, color=blue, alpha=alpha, linewidths=0)
    fig.tight_layout()
    paths = []
    for fmt in formats:
        path = os.path.join(out, "euclidean." + fmt)
        fig.savefig(path, dpi=220, facecolor=surface)
        paths.append(path)
    plt.close(fig)
    return paths


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rules", nargs="+", default=DEFAULT_RULES, help="utilitarian, mes, bos, gbos:<gamma>")
    p.add_argument("--distributions", nargs="+", default=DISTRIBUTIONS, choices=DISTRIBUTIONS)
    p.add_argument("--elections", type=int, default=1000, help="elections per distribution")
    p.add_argument("--lam", type=float, default=1.0, help="shift in the utility 1 / (dist + lam)")
    p.add_argument("--sigma-x", type=float, default=0.1)
    p.add_argument("--sigma-y", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default="results/euclidean")
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    p.add_argument("--no-plot", action="store_true")
    args = p.parse_args(argv)
    for r in args.rules:
        if r not in ("utilitarian", "mes", "bos") and not r.startswith("gbos:"):
            p.error(f"unknown rule '{r}'")

    os.makedirs(args.out, exist_ok=True)
    jobs = [(d, i, args.rules, args.lam, args.sigma_x, args.sigma_y, args.seed)
            for d in args.distributions for i in range(args.elections)]
    print(f"{len(jobs)} elections, {len(args.rules)} rules, lam = {args.lam}, {args.jobs} processes")
    results, voters_sample = [], {d: [] for d in args.distributions}
    with Pool(args.jobs) as pool:
        for done, (distribution, index, voters, out) in enumerate(pool.imap_unordered(one_election, jobs, 8), 1):
            results.extend(out)
            if index < 60:  # enough voters for the first panel
                voters_sample[distribution].extend(voters)
            if done % 250 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)}", flush=True)

    with open(os.path.join(args.out, "selected.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["distribution", "rule", "election", "x", "y"])
        for r in sorted(results, key=lambda r: (r["distribution"], args.rules.index(r["rule"]), r["election"])):
            for x, y in r["points"]:
                w.writerow([r["distribution"], r["rule"], r["election"], "%.5f" % x, "%.5f" % y])
    with open(os.path.join(args.out, "voters.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["distribution", "x", "y", "group"])
        for d in args.distributions:
            for x, y, group in voters_sample[d]:
                w.writerow([d, "%.5f" % x, "%.5f" % y, group])

    fields = ["num_selected", "right_share", "right_mean_y", "util_left", "util_right", "overspending"]
    summary = []
    for d in args.distributions:
        for rule in args.rules:
            sel = [r for r in results if r["distribution"] == d and r["rule"] == rule]
            row = {"distribution": d, "rule": rule, "elections": len(sel)}
            row.update({k: _avg([r[k] for r in sel]) for k in fields})
            summary.append(row)
    with open(os.path.join(args.out, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)

    print("\n%-9s %-12s %8s %12s %13s %10s %11s %13s" % ("distrib.", "rule", "selected", "right share",
                                                        "right mean y", "util left", "util right", "overspending"))
    for r in summary:
        print("%-9s %-12s %8.2f %12.3f %13.3f %10.3f %11.3f %13.3f" % (
            r["distribution"], r["rule"], r["num_selected"], r["right_share"], r["right_mean_y"],
            r["util_left"], r["util_right"], r["overspending"]))
    if not args.no_plot:
        for path in draw(args.out, args.distributions, args.rules, voters_sample, results, ["pdf", "png"]):
            print("Saved " + path)
    print(f"Results written to {args.out}")


if __name__ == "__main__":
    main()
