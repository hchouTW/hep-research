#!/usr/bin/env python3
"""Patched copy of authoring-items/tools/permutation_test.py (E0 item 10; the original stays unchanged because it
splits ties when given floating-point scores). Tests of the E-W decision rule (TASK §6.7):

* exact within-case permutation test, the output as the unit, by convolution of the per-case split distributions (as
  the original); scores are exact Fractions, scaled to integers by their common denominator, so ties never split;
  case statistic = mean(candidate runs) - mean(baseline runs) of the case score (fraction of the case's items held),
  so every case counts once whatever its number of items or runs;
* leave-one-case-out p-values;
* a case-level interval for the effect (t interval over the case differences);
* Westfall-Young max-T, one-sided, over dimensions (seeded Monte Carlo, the same within-case relabelling applied to
  every dimension; statistics standardised by their exact permutation SD; number of permutations recorded);
  dimensions with items in fewer than --min-cases cases are reported descriptively, outside the family;
* exact one-sided sign test on discordant (case, round) pairs of critical failures.

Input (--data): {"items": {case: {item_id: dim}},
                 "runs": {case: {"baseline": [{item_id: 0|1}, ...], "candidate": [...]}},
                 "critical": [{"case", "round", "baseline": bool, "candidate": bool}, ...]}   (critical optional)
or the original's simple form {"cases": {case: {"baseline": [s, ...], "candidate": [s, ...]}}} with s an integer or
"a/b", or the decision form {"quality": {"items", "runs"}, "nr": {"items", "runs"}, "critical": [...]}, which
applies rules 1-3 of §6.7 (function `decide`, also used by simulate.py). A missing grade is refused. Usage: permutation.py --data D.json [--n-perm 20000] [--seed 1] [--min-cases 3]
Exit codes: 0 ok; 2 bad input.
"""
from __future__ import annotations

import argparse
import itertools
import math
import random
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import OK, InputError, emit, load_json, main_guard  # noqa: E402

DIMS = [f"W{i}" for i in range(11)]
GROUPS = {"W1-W7": DIMS[1:8], "W8-W10": DIMS[8:11]}


def frac(x) -> Fraction:
    if isinstance(x, bool):
        raise InputError("scores must be numbers or 'a/b' strings")
    if isinstance(x, (int, str)):
        return Fraction(x)
    raise InputError("floating-point scores are refused: give integers or 'a/b' strings")


def mean(xs) -> Fraction:
    return sum(xs, Fraction(0)) / len(xs)


def case_stats(base: list, cand: list) -> list:
    """Statistic of every within-case relabelling: mean(candidate part) - mean(baseline part)."""
    pool = list(base) + list(cand)
    nc, out = len(cand), []
    for idx in itertools.combinations(range(len(pool)), nc):
        s = set(idx)
        c = [pool[i] for i in idx]
        b = [pool[i] for i in range(len(pool)) if i not in s]
        out.append(mean(c) - mean(b))
    return out


def common_scale(per_case: list, extra=()) -> int:
    den = 1
    for stats in per_case:
        for s in stats:
            den = math.lcm(den, s.denominator)
    for s in extra:
        den = math.lcm(den, Fraction(s).denominator)
    return den


def p_value(per_case: list, observed: Fraction, direction: int) -> Fraction:
    """Exact p by convolution over cases, on integers (scaled by the common denominator)."""
    L = common_scale(per_case, [observed])
    dist = {0: 1}
    for stats in per_case:
        ints = [int(s * L) for s in stats]
        new = {}
        for t, w in dist.items():
            for s in ints:
                new[t + s] = new.get(t + s, 0) + w
        dist = new
    obs = int(observed * L)
    n = sum(dist.values())
    hit = sum(w for t, w in dist.items() if (t >= obs if direction > 0 else t <= obs))
    return Fraction(hit, n)


def t_interval(diffs: list, level: float = 0.95) -> dict:
    n = len(diffs)
    m = float(mean(diffs))
    if n < 2:
        return {"mean": m, "low": None, "high": None, "n": n}
    sd = math.sqrt(float(sum((d - mean(diffs)) ** 2 for d in diffs)) / (n - 1))
    try:
        from scipy.stats import t
    except ImportError:
        raise InputError("scipy is required for the t interval (no silent normal approximation)") from None
    q = float(t.ppf(0.5 + level / 2, n - 1))
    h = q * sd / math.sqrt(n)
    return {"mean": m, "low": m - h, "high": m + h, "n": n, "level": level}


def analyse(cases: dict) -> dict:
    """cases: {case: {"baseline": [Fraction], "candidate": [Fraction]}}."""
    ids = sorted(cases)
    if not ids:
        raise InputError("no cases")
    obs = {c: mean(cases[c]["candidate"]) - mean(cases[c]["baseline"]) for c in ids}
    per = {c: case_stats(cases[c]["baseline"], cases[c]["candidate"]) for c in ids}
    T = sum(obs.values(), Fraction(0))
    loo = {}
    for c in ids:
        rest = [per[k] for k in ids if k != c]
        Tr = T - obs[c]
        loo[c] = {"p_candidate_better": str(p_value(rest, Tr, +1)) if rest else None,
                  "p_baseline_better": str(p_value(rest, Tr, -1)) if rest else None}
    pu, pd = p_value(list(per.values()), T, +1), p_value(list(per.values()), T, -1)
    return {"T": str(T), "mean_effect": str(T / len(ids)), "per_case": {c: str(v) for c, v in obs.items()},
            "p_candidate_better": str(pu), "p_baseline_better": str(pd),
            "p_candidate_better_float": float(pu), "p_baseline_better_float": float(pd),
            "leave_one_case_out": loo, "interval": t_interval([obs[c] for c in ids]),
            "n_assignments": math.prod(len(s) for s in per.values())}


def scores(items: dict, runs: dict, dims=None) -> dict:
    """Case scores per run (fraction of the case's items held, restricted to DIMS); cases with no such item drop."""
    out = {}
    for c in sorted(runs):
        keep = [i for i, d in items[c].items() if dims is None or d in dims]
        if not keep:
            continue
        for v in ("baseline", "candidate"):
            for r in runs[c][v]:
                gap = [i for i in keep if i not in r]
                if gap:  # a missing grade is an error, never "not held"
                    raise InputError(f"case {c}: {v} run without a grade for {', '.join(gap[:5])}")
        out[c] = {v: [Fraction(sum(int(bool(r[i])) for i in keep), len(keep)) for r in runs[c][v]]
                  for v in ("baseline", "candidate")}
    return out


def max_t(items: dict, runs: dict, n_perm: int, seed: int, min_cases: int = 3, direction: int = -1) -> dict:
    """Westfall-Young max-T over dimensions, one-sided (direction -1: baseline > candidate)."""
    per_dim = {d: scores(items, runs, {d}) for d in DIMS}
    family = [d for d in DIMS if len(per_dim[d]) >= min_cases]
    descriptive = {d: {"cases": len(per_dim[d]),
                       "difference": str(sum((mean(v["candidate"]) - mean(v["baseline"]) for v in per_dim[d].values()),
                                             Fraction(0)) / len(per_dim[d])) if per_dim[d] else None}
                   for d in DIMS if d not in family}
    cases = sorted(runs)
    sign = -1 if direction < 0 else 1
    combos = {c: list(itertools.combinations(range(len(runs[c]["baseline"]) + len(runs[c]["candidate"])),
                                             len(runs[c]["candidate"]))) for c in cases}
    observed = {c: combos[c].index(tuple(range(len(runs[c]["baseline"]),
                                               len(runs[c]["baseline"]) + len(runs[c]["candidate"])))) for c in cases}
    table, zobs = {}, {}
    for d in family:  # per case, the standardised contribution of every relabelling (same order as combos)
        st = {c: case_stats(v["baseline"], v["candidate"]) for c, v in per_dim[d].items()}
        var = sum(float(sum((s - mean(x)) ** 2 for s in x) / len(x)) for x in st.values())
        sd = math.sqrt(var) if var > 0 else None
        table[d] = {c: [sign * float(s) / sd if sd else 0.0 for s in x] for c, x in st.items()}
        zobs[d] = sum(table[d][c][observed[c]] for c in table[d])
    rng = random.Random(seed)
    exceed = {d: 0 for d in family}
    eps = 1e-9
    for _ in range(n_perm):
        pick = {c: rng.randrange(len(combos[c])) for c in cases}  # one relabelling per case, for every dimension
        m = max((sum(t[c][pick[c]] for c in t) for t in table.values()), default=0.0)
        for d in family:
            if m >= zobs[d] - eps:
                exceed[d] += 1
    adj = {d: (exceed[d] + 1) / (n_perm + 1) for d in family}
    return {"direction": "baseline > candidate" if direction < 0 else "candidate > baseline", "family": family,
            "z": zobs, "p_adjusted": adj, "n_perm": n_perm, "seed": seed, "min_cases": min_cases,
            "descriptive": descriptive}


def sign_test(critical: list) -> dict:
    """Exact one-sided sign test that the candidate fails more often, on discordant (case, round) pairs."""
    b = sum(1 for x in critical if x["baseline"] and not x["candidate"])
    c = sum(1 for x in critical if x["candidate"] and not x["baseline"])
    n = b + c
    p = Fraction(sum(math.comb(n, k) for k in range(c, n + 1)), 2 ** n) if n else Fraction(1)
    return {"discordant": n, "candidate_only": c, "baseline_only": b, "p_candidate_worse": str(p),
            "p_candidate_worse_float": float(p),
            "candidate_failures": sorted(f"{x['case']}#r{x['round']}" for x in critical if x["candidate"])}


def merge_sets(*sets) -> tuple:
    """Merge item sets per case for max-T: a case in several sets keeps the union of its items and, per run index and
    version, the union of the item verdicts, so one relabelling per case covers all its items. An item id given
    twice in a case with different dimensions or verdicts, or a case with different run counts, is refused."""
    items: dict = {}
    runs: dict = {}
    for st in sets:
        if not st:
            continue
        si, sr = st.get("items") or {}, st.get("runs") or {}
        if set(si) != set(sr):
            raise InputError("items and runs must name the same cases")
        for c in si:
            ci = items.setdefault(c, {})
            for i, d in si[c].items():
                if i in ci and ci[i] != d:
                    raise InputError(f"case {c}: item {i} has two dimensions")
                ci[i] = d
            if c not in runs:
                runs[c] = {v: [dict(r) for r in sr[c][v]] for v in ("baseline", "candidate")}
                continue
            for v in ("baseline", "candidate"):
                if len(runs[c][v]) != len(sr[c][v]):
                    raise InputError(f"case {c}: {v} run counts differ between item sets")
                for have, add in zip(runs[c][v], sr[c][v]):
                    for i, g in add.items():
                        if i in have and have[i] != g:
                            raise InputError(f"case {c}: item {i} graded twice with different verdicts")
                        have[i] = g
    return items, runs


def decide(quality: dict, nr: dict | None, critical: list, alpha: float = 0.05, n_perm: int = 20000,
           seed: int = 1, min_cases: int = 3) -> dict:
    """TASK §6.7 rules 1-3, exactly as frozen (the pre-freeze simulation calls this same function).
    QUALITY and NR: {"items": {case: {item: dim}}, "runs": {case: {version: [{item: 0|1}]}}}.
    1: within-case permutation over the quality cases, one-sided candidate > baseline, p <= alpha;
    2: on NR (with I1-I3), one-sided baseline > candidate does not reject at alpha, and Westfall-Young max-T over
       W0-W10 on all items (quality and NR), one-sided baseline > candidate, rejects for no dimension;
    3: exact sign test on discordant (case, round) critical-failure pairs does not show the candidate worse."""
    r1 = analyse(scores(quality["items"], quality["runs"]))
    rule1 = r1["p_candidate_better_float"] <= alpha
    r2 = None
    rule2 = True
    if nr and nr.get("runs"):
        r2 = analyse(scores(nr["items"], nr["runs"]))
        rule2 = r2["p_baseline_better_float"] > alpha
    items, runs = merge_sets(quality, nr)
    mt = max_t(items, runs, n_perm, seed, min_cases)
    rule2 = rule2 and all(p > alpha for p in mt["p_adjusted"].values())
    st = sign_test(critical)
    rule3 = st["p_candidate_worse_float"] > alpha
    return {"rule1": rule1, "rule2": rule2, "rule3": rule3, "pass": rule1 and rule2 and rule3, "alpha": alpha,
            "improvement": r1, "nr": r2, "max_t": mt, "sign_test": st}


def from_simple(doc: dict) -> dict:
    out = {}
    for c, v in doc["cases"].items():
        if not v.get("baseline") or not v.get("candidate"):
            raise InputError(f"case {c} needs baseline and candidate scores")
        out[c] = {k: [frac(x) for x in v[k]] for k in ("baseline", "candidate")}
    return out


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--n-perm", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-cases", type=int, default=3)
    ap.add_argument("--alpha", type=float, default=0.05)
    a = ap.parse_args(argv)
    doc = load_json(a.data, "data")
    if "quality" in doc:
        return emit({"status": "ok", "decision": decide(doc["quality"], doc.get("nr"), doc.get("critical") or [],
                                                        a.alpha, a.n_perm, a.seed, a.min_cases)}, OK)
    if "cases" in doc:
        return emit({"status": "ok", "all": analyse(from_simple(doc))}, OK)
    items, runs = doc.get("items"), doc.get("runs")
    if not isinstance(items, dict) or not isinstance(runs, dict) or set(items) != set(runs):
        raise InputError("need items and runs for the same cases")
    out = {"status": "ok", "all": analyse(scores(items, runs))}
    for g, dims in GROUPS.items():
        s = scores(items, runs, set(dims))
        out[g] = analyse(s) if s else None
    out["max_t"] = max_t(items, runs, a.n_perm, a.seed, a.min_cases)
    if doc.get("critical"):
        out["sign_test"] = sign_test(doc["critical"])
    return emit(out, OK)


if __name__ == "__main__":
    sys.exit(main())
