"""Equal Shares with gamma-Bounded Overspending (gamma-BOS).

In each round the rule buys the (alpha, rho)-affordable project that minimizes
rho / alpha**gamma among the projects that still fit in the remaining budget.

    gamma = 1        BOS Equal Shares (Papasotiropoulos et al.)
    gamma -> +inf    Method of Equal Shares followed by a "largest fundable
                     fraction first" completion
    gamma in [0, 1)  gamma*-BOS; gamma = 0 is a budget-aware greedy rule

Only the selection criterion depends on gamma.  Affordability and payments
are those of BOS: a supporter pays min(b_i, alpha * u_i * rho) / alpha, and a
voter who overspends ends the round with an empty account.

The evaluation points of a project are its bankruptcy points and alpha = 1.
"""
from __future__ import annotations

import re

import _repo  # noqa: F401  (adds the repository root to sys.path)
from model import Election, Candidate

REL_TOL = 1e-12   # two scores closer than this (relatively) count as a tie
MIN_ALPHA = 1e-9  # fractions below this are numerical noise


def lexicographic_key(c: Candidate):
    """Tie-breaking key: natural order of ids."""
    parts = re.split(r"(\d+)", str(c.id))
    return [(0, int(p)) if p.isdigit() else (1, p) for p in parts if p != ""]


def _better(score_a, alpha_a, score_b, alpha_b):
    """True if point a is strictly better than point b (lower score, then larger alpha)."""
    if score_b == float("inf"):
        return score_a < float("inf")
    tol = REL_TOL * max(abs(score_a), abs(score_b))
    if score_a < score_b - tol:
        return True
    if score_a > score_b + tol:
        return False
    return alpha_a > alpha_b + REL_TOL


def best_point(cost, supporters, endow, gamma):
    """Best evaluation point of one project.

    supporters: list of (voter, utility) with positive remaining budget.
    Returns (score, alpha, rho) or (inf, 0, inf) if nothing can be bought.
    rho is the price per unit of utility of the simulated alpha-fraction, so
    that a solvent supporter pays alpha * u_i * rho for the fraction and
    u_i * rho in full.
    """
    order = sorted(supporters, key=lambda s: endow[s[0]] / s[1])
    util = sum(u for _, u in order)
    money_used = 0.0
    best = (float("inf"), 0.0, float("inf"))
    for voter, u in order:
        lam = endow[voter] / u            # payment per unit of utility at which this voter goes broke
        paid = money_used + util * lam     # money collected for the fraction at that moment
        if paid >= cost:
            alpha = 1.0
            rho = (cost - money_used) / util
            score = rho
        else:
            alpha = paid / cost
            if alpha < MIN_ALPHA:
                money_used += endow[voter]
                util -= u
                continue
            rho = lam / alpha
            score = rho / (alpha ** gamma)
        if _better(score, alpha, best[0], best[1]):
            best = (score, alpha, rho)
        if alpha >= 1.0:
            break
        money_used += endow[voter]
        util -= u
    return best


def gamma_bos(e: Election, gamma: float = 1.0, info: dict | None = None) -> list[Candidate]:
    if gamma < 0:
        raise ValueError("gamma must be non-negative")
    n = len(e.voters)
    endow = {v: e.budget / n for v in e.voters}
    remaining = [c for c in e.profile if len(e.profile[c]) > 0 and c.cost <= e.budget]
    lex = {c: lexicographic_key(c) for c in remaining}
    # Scores never decrease from round to round (budgets only shrink), so a
    # stale score is a lower bound and projects can be evaluated lazily.
    stale = {c: -1.0 for c in remaining}
    point = {}
    W = []
    cost_W = 0.0
    rounds = []
    overspending = 0.0

    while True:
        remaining = [c for c in remaining if cost_W + c.cost <= e.budget]
        remaining.sort(key=lambda c: stale[c])
        chosen = None
        chosen_point = (float("inf"), 0.0, float("inf"))
        for c in remaining:
            if chosen is not None and stale[c] > chosen_point[0] * (1 + REL_TOL):
                break
            supporters = [(v, u) for v, u in e.profile[c].items() if endow[v] > 0]
            p = best_point(c.cost, supporters, endow, gamma) if supporters else (float("inf"), 0.0, float("inf"))
            stale[c] = p[0]
            point[c] = p
            if p[0] == float("inf"):
                continue
            if chosen is None:
                chosen, chosen_point = c, p
                continue
            tol = REL_TOL * max(p[0], chosen_point[0])
            if p[0] < chosen_point[0] - tol or (abs(p[0] - chosen_point[0]) <= tol and lex[c] < lex[chosen]):
                chosen, chosen_point = c, p
        if chosen is None:
            break

        score, alpha, rho = chosen_point
        W.append(chosen)
        cost_W += chosen.cost
        remaining.remove(chosen)
        rounds.append((chosen.id, alpha, rho, score))
        for v, u in e.profile[chosen].items():
            b = endow[v]
            if b <= 0:
                continue
            full_payment = min(b, alpha * u * rho) / alpha
            if full_payment > b:
                overspending += full_payment - b
                endow[v] = 0.0
            else:
                endow[v] = b - full_payment
                if endow[v] < 1e-9:
                    endow[v] = 0.0

    if info is not None:
        info["rounds"] = rounds
        info["overspending"] = overspending
        info["endow"] = endow
    return W


def bos(e: Election, info: dict | None = None) -> list[Candidate]:
    """BOS Equal Shares, i.e. gamma-BOS with gamma = 1."""
    return gamma_bos(e, 1.0, info)
