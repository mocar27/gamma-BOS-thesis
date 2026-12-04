"""
Runs gamma-BOS against the examples presented in the thesis.
Works under pytest.  Exit code 1 if a check fails.
"""
import logging
import sys

import _repo  # noqa: F401  (adds the repository root to sys.path)
from model import Election, Candidate
from gamma_bos_impl import gamma_bos
from equal_shares import equal_shares
from experiments import utilitarian

log = logging.getLogger("test_gamma_bos")
FAILURES = []
CHECKS = 0


def check(label, got, expected, tol=None):
    """Check that got == expected (or within tol) and log the result."""
    global CHECKS
    CHECKS += 1
    ok = abs(got - expected) <= tol if tol is not None else got == expected
    if ok:
        log.info("  PASS  %-58s = %s", label, got)
    else:
        log.error("  FAIL  %-58s = %s, expected %s", label, got, expected)
        FAILURES.append(label)
    assert ok, f"{label}: got {got}, expected {expected}"


def make(budget, n, projects):
    """Create the PB instance with the given projects under cost utilities."""
    e = Election()
    e.budget = budget
    e.voters = set(range(1, n + 1))
    for name, (cost, voters) in projects.items():
        e.profile[Candidate(name, cost)] = {v: cost for v in voters}
    return e


def ids(W):
    return sorted(c.id for c in W)


def run_gbos(e, gamma):
    """gamma-BOS outcome; the rounds are logged at debug level."""
    info = {}
    W = gamma_bos(e, gamma, info)
    for number, (project, alpha, rho, score) in enumerate(info["rounds"], start=1):
        log.debug("        gamma=%g round %d: %s  alpha=%.4f  rho=%.4f  rho/alpha^gamma=%.4f",
                  gamma, number, project, alpha, rho, score)
    log.debug("        gamma=%g total overspending: %.4f", gamma, info["overspending"])
    return ids(W), info


def running_example():
    # Example 2.2.1; approval sets consistent with the tables of Examples 2.3.1-3.4.1
    return make(100, 10, {
        "A": (30, [1, 2, 3, 4, 5, 6]),
        "B": (70, [2, 3, 4, 5, 6, 7]),
        "C": (55, [6, 7, 8, 9, 10]),
        "D": (30, [6, 7, 8]),
        "E": (25, [2, 3, 4, 5]),
        "F": (15, [1, 9, 10]),
    })


def second_example():
    # Example 3.1.2
    return make(100, 10, {
        "A": (75, [1, 2, 3, 4, 5, 6, 7]),
        "B": (35, [3, 4, 5, 6, 7]),
        "C": (25, [5, 6, 7, 8, 9, 10]),
        "D": (10, [1, 2, 3]),
    })


def majority_example():
    # Limitation 2.4.1.1
    return make(100, 100, {
        "G": (100, list(range(1, 63))),
        "M": (55, list(range(1, 46))),
        "S": (32, list(range(63, 101))),
    })


def test_running_example():
    """Examples 2.2.1, 2.3.1, 2.4.2, 3.1.1, 3.4.1: outcomes on the six-project instance"""
    check("Utilitarian (Ex. 2.2.1)", ids(utilitarian(running_example())), ["A", "B"])
    check("Equal Shares (Ex. 2.3.1)", ids(equal_shares(running_example())), ["A", "F"])
    check("BOS, gamma=1 (Ex. 2.4.2)", run_gbos(running_example(), 1)[0], ["A", "C", "F"])
    check("gamma-BOS, gamma=2 (Ex. 3.1.1)", run_gbos(running_example(), 2)[0], ["A", "C", "F"])
    check("gamma-BOS, gamma=3 (Ex. 3.1.1)", run_gbos(running_example(), 3)[0], ["A", "D", "E", "F"])
    check("gamma*-BOS, gamma=0.01 (Ex. 3.4.1)", run_gbos(running_example(), 0.01)[0], ["A", "B"])


def test_running_example_scores():
    """Example 2.4.2: alpha, rho, rho/alpha and overspending of BOS round by round"""
    _, info = run_gbos(running_example(), 1)
    (first, a1, r1, _), (second, a2, r2, s2) = info["rounds"][:2]
    check("round 1 project", first, "A")
    check("round 1 alpha", a1, 1.0, tol=1e-9)
    check("round 1 rho (1/6)", r1, 1 / 6, tol=1e-9)
    check("round 2 project", second, "C")
    check("round 2 alpha (9/11)", a2, 9 / 11, tol=1e-9)
    check("round 2 rho (2/9)", r2, 2 / 9, tol=1e-9)
    check("round 2 rho/alpha (22/81)", s2, 22 / 81, tol=1e-9)
    # v6 overspends 10/9, v7-v10 overspend 20/9 each, then v1 overspends 10 on F
    check("total overspending (10/9 + 4*20/9 + 10)", info["overspending"], 10 / 9 + 4 * 20 / 9 + 10, tol=1e-6)


def test_second_example():
    """Example 3.1.2: gamma=5 coincides with Equal Shares, BOS picks the expensive project"""
    check("Equal Shares", ids(equal_shares(second_example())), ["B", "C", "D"])
    check("BOS, gamma=1", run_gbos(second_example(), 1)[0], ["A", "C"])
    check("gamma-BOS, gamma=5", run_gbos(second_example(), 5)[0], ["B", "C", "D"])


def test_majority_example():
    """Limitation 2.4.1.1: a 62% majority takes the whole budget under BOS, not for gamma=2"""
    check("Equal Shares", ids(equal_shares(majority_example())), ["S"])
    check("BOS, gamma=1", run_gbos(majority_example(), 1)[0], ["G"])
    check("gamma-BOS, gamma=2", run_gbos(majority_example(), 2)[0], ["M", "S"])


def test_domination_threshold():
    """Proposition 3.2.1.1: a group of s*n voters takes the whole budget iff s > s*(gamma)"""
    def outcome(s, gamma):
        e = make(1000, 1000, {
            "G": (1000, list(range(1, s + 1))),
            "P": (100, list(range(s + 1, 1001))),
        })
        return run_gbos(e, gamma)[0]
    for gamma, threshold in [(0, 0.5), (1, 0.618), (2, 0.682), (3, 0.724), (5, 0.778)]:
        below, above = int(threshold * 1000) - 5, int(threshold * 1000) + 5
        check(f"gamma={gamma}, s*={threshold}: majority of {below}/1000", outcome(below, gamma), ["P"])
        check(f"gamma={gamma}, s*={threshold}: majority of {above}/1000", outcome(above, gamma), ["G"])


def main(argv):
    level = logging.DEBUG if "-v" in argv else logging.ERROR if "-q" in argv else logging.INFO
    logging.basicConfig(level=level, format="%(message)s", stream=sys.stdout)
    tests = [(name, f) for name, f in globals().items() if name.startswith("test_") and callable(f)]
    failed_tests = []
    
    for name, test in tests:
        log.info("%s: %s", name, test.__doc__)
        try:
            test()
        except AssertionError:
            failed_tests.append(name)
        except Exception:
            log.exception("  ERROR in %s", name)
            failed_tests.append(name)
        log.info("")
    print(f"{len(tests) - len(failed_tests)}/{len(tests)} tests passed, "
          f"{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
    if failed_tests:
        print("Failed: " + ", ".join(failed_tests))
    return 1 if failed_tests else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
