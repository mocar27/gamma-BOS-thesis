"""Experiments for Chapter 4: gamma-BOS against the baseline rules on Pabulib.

Outcomes of the rules are cached in <out>/outcomes, so adding or changing
metrics does not recompute the rules.  Use --recompute to force it.

Outputs in <out>:
    instances.csv   one row per (instance, rule) with all metrics
    summary.csv     means and 90% confidence half-widths, overall and per size bin
    table.tex       LaTeX table of the overall means (rules in columns)
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
from multiprocessing import Pool
from statistics import mean, stdev

import _repo  # adds the repository root to sys.path
from model import Election, Candidate
from gamma_bos_impl import gamma_bos, lexicographic_key
from equal_shares import equal_shares

DEFAULT_DATA = os.path.join(_repo.ROOT, "all_pb_files_20261110_211455")
DEFAULT_GAMMAS = [0, 0.5, 1, 1.5, 2, 3, 5, 10]
DEFAULT_BASELINES = ["utilitarian", "mes"]
DEFAULT_METRICS = ["cost_sat_rel", "score_sat_rel", "ejr_plus_up_to_one",
                   "exclusion_ratio", "budget_spent"]
DEFAULT_SIZE_BINS = [8, 15, 27]  # 1-8, 9-15, 16-27, 28+ projects, as in the BOS paper


# --------------------------------------------------------------------------
# Reading Pabulib files
# --------------------------------------------------------------------------

def read_meta(path):
    """Read only the META section (used for filtering)."""
    meta = {}
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        section = ""
        for row in csv.reader(f, delimiter=";"):
            if not row:
                continue
            head = row[0].strip().lower()
            if head in ("meta", "projects", "votes"):
                if head != "meta":
                    break
                section = head
                continue
            if section == "meta" and len(row) >= 2:
                meta[row[0].strip()] = row[1].strip()
    return meta


def _number(text):
    value = float(str(text).strip().replace(",", "."))
    return int(value) if value == int(value) else value


def read_election(path):
    """Parse a .pb file into an Election with cost utilities.

    Every project listed on a ballot counts as approved (points and ranks of
    cumulative / ordinal ballots are ignored).  Projects more expensive than
    the budget or without votes are dropped.
    """
    meta = {}
    projects = {}
    ballots = []
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=";")
        section, header = "", []
        for row in reader:
            if not row:
                continue
            head = row[0].strip().lower()
            if head in ("meta", "projects", "votes"):
                section = head
                header = [h.strip() for h in next(reader)]
                continue
            if section == "meta":
                if len(row) >= 2:
                    meta[row[0].strip()] = row[1].strip()
            elif section == "projects":
                rec = dict(zip(header, [x.strip() for x in row]))
                pid = row[0].strip()
                projects[pid] = Candidate(pid, _number(rec["cost"]), rec.get("name", pid))
            elif section == "votes":
                rec = dict(zip(header, [x.strip() for x in row]))
                vote = rec.get("vote", "")
                ballots.append([p.strip() for p in vote.split(",") if p.strip() != ""])

    e = Election(name=os.path.splitext(os.path.basename(path))[0])
    e.budget = _number(meta["budget"])
    e.voters = set(range(len(ballots)))
    profile = {c: {} for c in projects.values()}
    for v, ballot in enumerate(ballots):
        for pid in ballot:
            c = projects.get(pid)
            if c is not None:
                profile[c][v] = c.cost
    e.profile = {c: supp for c, supp in profile.items()
                 if len(supp) > 0 and 0 < c.cost <= e.budget}
    return e, meta


# --------------------------------------------------------------------------
# Rules.  Each returns (list of selected projects, dict of extra numbers).
# --------------------------------------------------------------------------

def utilitarian(e):
    order = sorted(e.profile, key=lambda c: (-len(e.profile[c]), lexicographic_key(c)))
    W, cost = [], 0
    for c in order:
        if cost + c.cost <= e.budget:
            W.append(c)
            cost += c.cost
    return W


def run_rule(spec, e):
    if spec == "utilitarian":
        return utilitarian(e), {}
    if spec == "mes":
        return list(equal_shares(e)), {}
    if spec == "mes_add1u":
        return list(equal_shares(e, "add1_utilitarian")), {}
    if spec == "bos":
        spec = "gbos:1"
    if spec.startswith("gbos:"):
        info = {}
        W = gamma_bos(e, float(spec.split(":", 1)[1]), info)
        return W, {"overspending": info["overspending"]}
    raise ValueError(f"Unknown rule '{spec}'. Known: utilitarian, mes, mes_add1u, bos, gbos:<gamma>")


def rule_gamma(spec):
    if spec == "bos":
        return 1.0
    if spec.startswith("gbos:"):
        return float(spec.split(":", 1)[1])
    return None


def canonical(spec):
    """'gbos:1.0' and 'gbos:1' are the same rule; 'bos' is kept as its own label."""
    if spec.startswith("gbos:"):
        return "gbos:%g" % float(spec.split(":", 1)[1])
    return spec


# --------------------------------------------------------------------------
# Metrics.  Each takes (ctx, rule) and returns a number.
# Add a function here and register it in METRICS to make it available.
# --------------------------------------------------------------------------

class Context:
    """One instance: the election plus lazily computed, cached outcomes."""

    def __init__(self, path, out_dir, recompute=False):
        self.path = path
        self.out_dir = out_dir
        self.recompute = recompute
        self.e, self.meta = read_election(path)
        self.n = len(self.e.voters)
        self.by_id = {str(c.id): c for c in self.e.profile}
        self._outcomes = {}
        self._sat = {}

    def outcome(self, rule):
        rule = canonical(rule)
        if rule in self._outcomes:
            return self._outcomes[rule]
        cache = os.path.join(self.out_dir, "outcomes", rule.replace(":", "_"), self.e.name + ".json")
        data = None
        if os.path.isfile(cache) and not self.recompute:
            with open(cache) as f:
                data = json.load(f)
            if any(pid not in self.by_id for pid in data["selected"]):
                data = None  # cache from a different reading of the instance
        if data is None:
            start = time.perf_counter()
            W, extra = run_rule(rule, self.e)
            data = {"selected": [str(c.id) for c in W],
                    "runtime": time.perf_counter() - start}
            data.update(extra)
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(cache, "w") as f:
                json.dump(data, f)
        data["W"] = [self.by_id[pid] for pid in data["selected"]]
        self._outcomes[rule] = data
        return data

    def W(self, rule):
        return self.outcome(rule)["W"]

    def voter_cost_sat(self, rule):
        """Cost satisfaction of every voter under the outcome of the rule."""
        rule = canonical(rule)
        if rule not in self._sat:
            sat = [0.0] * self.n
            for c in self.W(rule):
                for v in self.e.profile[c]:
                    sat[v] += c.cost
            self._sat[rule] = sat
        return self._sat[rule]


def cost_sat(ctx, rule):
    return sum(c.cost * len(ctx.e.profile[c]) for c in ctx.W(rule)) / ctx.n


def score_sat(ctx, rule):
    return sum(len(ctx.e.profile[c]) for c in ctx.W(rule)) / ctx.n


def _relative(metric):
    def f(ctx, rule):
        base = metric(ctx, "utilitarian")
        return metric(ctx, rule) / base if base > 0 else float("nan")
    return f


def exclusion_ratio(ctx, rule):
    return sum(1 for s in ctx.voter_cost_sat(rule) if s == 0) / ctx.n


def _ejr_plus_violations(ctx, rule, up_to_one):
    """Number of unselected projects witnessing an EJR+ violation (cost utilities)."""
    sat = ctx.voter_cost_sat(rule)
    selected = set(ctx.W(rule))
    share = ctx.e.budget / ctx.n
    violations = 0
    for c, supporters in ctx.e.profile.items():
        if c in selected:
            continue
        slack = c.cost if up_to_one else 0
        for k, s in enumerate(sorted(sat[v] for v in supporters), start=1):
            if s < k * share - slack:
                violations += 1
                break
    return violations


def budget_spent(ctx, rule):
    return sum(c.cost for c in ctx.W(rule)) / ctx.e.budget


def exhaustive(ctx, rule):
    selected = set(ctx.W(rule))
    left = ctx.e.budget - sum(c.cost for c in selected)
    return float(all(c.cost > left for c in ctx.e.profile if c not in selected))


def overspending_rel(ctx, rule):
    value = ctx.outcome(rule).get("overspending")
    return float("nan") if value is None else value / ctx.e.budget


def _same_as(other):
    return lambda ctx, rule: float(set(ctx.W(rule)) == set(ctx.W(other)))


METRICS = {
    "cost_sat": cost_sat,
    "score_sat": score_sat,
    "cost_sat_rel": _relative(cost_sat),            # relative to the Utilitarian Method
    "score_sat_rel": _relative(score_sat),
    "exclusion_ratio": exclusion_ratio,
    "ejr_plus_up_to_one": lambda ctx, r: _ejr_plus_violations(ctx, r, True),
    "ejr_plus_up_to_one_any": lambda ctx, r: float(_ejr_plus_violations(ctx, r, True) > 0),
    "ejr_plus": lambda ctx, r: _ejr_plus_violations(ctx, r, False),
    "budget_spent": budget_spent,
    "exhaustive": exhaustive,
    "num_selected": lambda ctx, r: len(ctx.W(r)),
    "max_project_share": lambda ctx, r: max((c.cost for c in ctx.W(r)), default=0) / ctx.e.budget,
    "overspending_rel": overspending_rel,           # total overspending / budget (gamma-BOS only)
    "runtime": lambda ctx, r: ctx.outcome(r)["runtime"],
    "same_as_bos": _same_as("gbos:1"),
    "same_as_mes": _same_as("mes"),
    "contains_mes": lambda ctx, r: float(set(ctx.W("mes")) <= set(ctx.W(r))),
}

PERCENT_METRICS = {"exclusion_ratio", "budget_spent", "exhaustive", "ejr_plus_up_to_one_any",
                   "max_project_share", "overspending_rel", "same_as_bos", "same_as_mes",
                   "contains_mes"}


# --------------------------------------------------------------------------
# Running
# --------------------------------------------------------------------------

def size_bin(num_projects, bins):
    low = 1
    for high in bins:
        if num_projects <= high:
            return f"{low}-{high}"
        low = high + 1
    return f"{low}+"


def process_instance(job):
    path, rules, metrics, out_dir, recompute, bins = job
    try:
        ctx = Context(path, out_dir, recompute)
        if ctx.n == 0 or len(ctx.e.profile) == 0:
            return path, [], "no voters or no eligible projects"
        rows = []
        for rule in rules:
            row = {
                "instance": ctx.e.name,
                "country": ctx.meta.get("country", ""),
                "unit": ctx.meta.get("unit", ""),
                "vote_type": ctx.meta.get("vote_type", ""),
                "num_voters": ctx.n,
                "num_projects": len(ctx.e.profile),
                "size_bin": size_bin(len(ctx.e.profile), bins),
                "budget": ctx.e.budget,
                "rule": rule,
                "gamma": "" if rule_gamma(rule) is None else "%g" % rule_gamma(rule),
            }
            for m in metrics:
                row[m] = METRICS[m](ctx, rule)
            rows.append(row)
        return path, rows, None
    except Exception as exc:  # one broken file should not stop the run
        return path, [], f"{type(exc).__name__}: {exc}"


def select_instances(args):
    files = sorted(f for f in os.listdir(args.data) if f.endswith(".pb"))
    chosen = []
    for name in files:
        if any(s not in name for s in args.contains):
            continue
        path = os.path.join(args.data, name)
        meta = read_meta(path)
        if meta.get("vote_type", "").lower() not in args.vote_types:
            continue
        try:
            projects = int(meta.get("num_projects", 0))
            votes = int(meta.get("num_votes", 0))
        except ValueError:
            continue
        if not (args.min_projects <= projects <= args.max_projects):
            continue
        if not (args.min_voters <= votes <= args.max_voters):
            continue
        chosen.append((votes * max(projects, 1), path))
    chosen.sort()  # small instances first, so results appear early
    paths = [p for _, p in chosen]
    return paths[:args.limit] if args.limit else paths


def _mean_ci(values):
    values = [v for v in values if v is not None and not math.isnan(v)]
    if not values:
        return float("nan"), float("nan"), 0
    half = 1.645 * stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0.0
    return mean(values), half, len(values)


def summarize(rows, rules, metrics):
    groups = ["all"] + sorted({r["size_bin"] for r in rows}, key=lambda b: int(b.split("-")[0].rstrip("+")))
    out = []
    for group in groups:
        for rule in rules:
            sel = [r for r in rows if r["rule"] == rule and (group == "all" or r["size_bin"] == group)]
            if not sel:
                continue
            row = {"group": group, "rule": rule, "gamma": sel[0]["gamma"], "instances": len(sel)}
            for m in metrics:
                avg, half, _ = _mean_ci([float(r[m]) for r in sel])
                row[m] = avg
                row[m + "_ci90"] = half
            out.append(row)
    return out


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _fmt(metric, value):
    if value is None or math.isnan(value):
        return "--"
    if metric in PERCENT_METRICS:
        return "%.2f\\%%" % (100 * value)
    return "%.3f" % value


def write_latex(path, summary, rules, metrics):
    overall = {r["rule"]: r for r in summary if r["group"] == "all"}
    cols = [r for r in rules if r in overall]
    lines = ["\\begin{tabular}{l" + "r" * len(cols) + "}", "\\toprule",
             "Metric & " + " & ".join(_latex_rule(r) for r in cols) + " \\\\", "\\midrule"]
    for m in metrics:
        cells = [_fmt(m, overall[r][m]) for r in cols]
        lines.append(m.replace("_", "\\_") + " & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    with open(path, "w") as f:
        f.write("\n".join(lines))


def _latex_rule(rule):
    names = {"utilitarian": "Util.", "mes": "Eq. Shares", "mes_add1u": "Eq. Shares (Add1U)", "bos": "BOS"}
    if rule in names:
        return names[rule]
    return "$\\gamma=%g$" % rule_gamma(rule)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", default=DEFAULT_DATA, help="directory with .pb files")
    p.add_argument("--out", default="results/tradeoff", help="output directory")
    p.add_argument("--gammas", type=float, nargs="*", default=DEFAULT_GAMMAS,
                   help="gamma grid for gamma-BOS (ignored if --rules is given)")
    p.add_argument("--baselines", nargs="*", default=DEFAULT_BASELINES,
                   help="baseline rules run next to the gamma grid")
    p.add_argument("--rules", nargs="+", default=None,
                   help="explicit list of rules: utilitarian, mes, mes_add1u, bos, gbos:<gamma>")
    p.add_argument("--metrics", nargs="+", default=DEFAULT_METRICS,
                   help="metrics to compute: " + ", ".join(METRICS))
    p.add_argument("--vote-types", nargs="+", default=["approval"],
                   help="Pabulib vote types to include (approval, choose-1, cumulative, ordinal)")
    p.add_argument("--contains", nargs="*", default=[], help="substrings required in the file name")
    p.add_argument("--min-projects", type=int, default=1)
    p.add_argument("--max-projects", type=int, default=10 ** 9)
    p.add_argument("--min-voters", type=int, default=1)
    p.add_argument("--max-voters", type=int, default=10 ** 12)
    p.add_argument("--limit", type=int, default=0, help="use only the N smallest matching instances")
    p.add_argument("--size-bins", type=int, nargs="*", default=DEFAULT_SIZE_BINS,
                   help="upper ends of the project-count bins")
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    p.add_argument("--recompute", action="store_true", help="ignore cached outcomes")
    args = p.parse_args(argv)

    unknown = [m for m in args.metrics if m not in METRICS]
    if unknown:
        p.error("unknown metrics: " + ", ".join(unknown) + ". Known: " + ", ".join(METRICS))
    args.vote_types = [v.lower() for v in args.vote_types]
    rules = args.rules or (list(args.baselines) + ["gbos:%g" % g for g in args.gammas])
    rules = list(dict.fromkeys(canonical(r) for r in rules))
    for r in rules:
        if r not in ("utilitarian", "mes", "mes_add1u", "bos") and not r.startswith("gbos:"):
            p.error(f"unknown rule '{r}'")

    paths = select_instances(args)
    if not paths:
        p.error("no instances match the filters")
    os.makedirs(args.out, exist_ok=True)
    print(f"{len(paths)} instances, {len(rules)} rules, {len(args.metrics)} metrics, {args.jobs} processes")

    jobs = [(path, rules, args.metrics, args.out, args.recompute, args.size_bins) for path in paths]
    rows, failed = [], []
    start = time.time()
    with Pool(args.jobs) as pool:
        for done, (path, inst_rows, error) in enumerate(pool.imap_unordered(process_instance, jobs), start=1):
            if error:
                failed.append((path, error))
            rows.extend(inst_rows)
            if done % 25 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)} instances, {time.time() - start:.0f}s", flush=True)

    rows.sort(key=lambda r: (r["instance"], rules.index(r["rule"])))
    summary = summarize(rows, rules, args.metrics)
    write_csv(os.path.join(args.out, "instances.csv"), rows)
    write_csv(os.path.join(args.out, "summary.csv"), summary)
    write_latex(os.path.join(args.out, "table.tex"), summary, rules, args.metrics)
    with open(os.path.join(args.out, "run.json"), "w") as f:
        json.dump({"rules": rules, "metrics": args.metrics, "instances": len(paths),
                   "failed": failed, "argv": sys.argv[1:] if argv is None else argv}, f, indent=2)

    print("\nOverall means")
    header = ["rule"] + args.metrics
    print("  " + "  ".join(f"{h:>20}" for h in header))
    for r in summary:
        if r["group"] == "all":
            print("  " + "  ".join([f"{r['rule']:>20}"] + [f"{r[m]:>20.4f}" for m in args.metrics]))
    if failed:
        print(f"\n{len(failed)} instances skipped (listed in run.json), e.g. {failed[0][0]}: {failed[0][1]}")
    print(f"\nResults written to {args.out}")


if __name__ == "__main__":
    main()
