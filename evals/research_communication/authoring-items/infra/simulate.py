#!/usr/bin/env python3
"""Pre-freeze simulation (E0 item 10, TASK §6.7) and the E-R bootstrap coverage check (§6.8).

  simulate.py ew --config CONFIG.json
      CONFIG = {"cases": [{"id", "items": {"W1": 2, "W4": 3, ...}, "hold_rate": 0.4, "critical_rate": 0.05,
                           "nr_items"?: {"W2": 1}, "nr_item_rates"?: {...}, "nr_hold_rate"?: 0.9}, ...],
                "nr": [... same shape: NR items of dropped cases and I1-I3 ...], "runs": 3, "delta": 0.10,
                "n_sim": 1000, "seed": 1, "n_perm_maxt": 200, "alpha": 0.05, "run_sd": 0.0, "min_cases": 3,
                "power"?: true, "power_delta"?: delta, "power_n_sim"?: min(n_sim, 200)}
      A quality case's nr_items are NR items moved there by the ceiling check: graded on the same outputs, merged with
      its quality items per case for max-T (one relabelling per case).
      Items are held per run with their own rate (case "item_rates": {dim: [r, ...]}, else hold_rate), with an
      optional run-level random effect (run_sd, logit scale; vary it as a sensitivity setting); candidate under
      delta: rate + delta, capped at 1, quality cases only; a critical failure occurs per run with the case's
      critical rate. Each simulated evaluation is decided by permutation.decide, the frozen rule itself. Reports
      P(rules 1-3 pass | no change), P(rule 2 or 3 fails | no change), P(rules 1-3 pass | delta), with the limits
      0.05, 0.15 and 0.8; then, per dimension, the number of cases with items (quality and NR merged per case),
      a flag for dimensions below min_cases (outside the max-T family: they cannot reach significance), and the
      power of max-T and of rule 2 to detect a regression of power_delta in that dimension alone (limits unchanged).
  simulate.py er --n 16 [--defects 1,2,3,4] [--detect 0.7] [--spread 8] [--trials 3] [--n-sim 1000] [--boot 999]
      coverage of the studentized bootstrap interval for D (instances resampled) at that N.
Exit codes: 0 ok (limits met / coverage computed); 1 a limit is not met; 2 bad input.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import FAIL, OK, InputError, emit, load_json, main_guard  # noqa: E402
from permutation import DIMS, decide  # noqa: E402

LIMITS = {"p_pass_null": ("<=", 0.05), "p_fail23_null": ("<=", 0.15), "p_pass_delta": (">=", 0.8)}


def _logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _rates(c, key, rates_key, fallback):
    out = []
    for d, n in (c.get(key) or {}).items():
        given = (c.get(rates_key) or {}).get(d)
        if given is not None and len(given) != int(n):
            raise InputError(f"case {c['id']}: {rates_key}[{d}] needs {n} rates")
        out += [(d, k, float(given[k]) if given is not None else float(fallback)) for k in range(int(n))]
    return out


def draw_runs(rng, cases, runs, shift, tag, run_sd=0.0):
    """Simulated grades. Returns (quality, nr, critical) with quality and nr as {"items", "runs"}.
    A case's "items" are quality items (tag "q") or, in the config's "nr" list (tag "n"), NR items; a quality case's
    "nr_items" are NR items graded on the same outputs (the ceiling check moves items into NR within their case),
    so the two sets share the case, its relabelling and its run effect. Per-item base rates ("item_rates" /
    "nr_item_rates": {dim: [rate, ...]}, else hold_rate / nr_hold_rate); the candidate rate is the base rate plus
    shift(dim, kind) (kind "quality" or "nr"), clipped to [0, 1]; a run-level random effect N(0, run_sd) on the
    logit scale is shared by all items of one output. shift may be a number: added to quality items only."""
    if not callable(shift):
        value = float(shift)
        shift = lambda d, k: value if k == "quality" else 0.0  # noqa: E731
    sets = {"quality": ({}, {}), "nr": ({}, {})}
    crit = []
    for c in cases:
        cid = f"{tag}{c['id']}"
        first = "quality" if tag == "q" else "nr"
        rates = [(f"{cid}-{d}-{k}", d, p, first) for d, k, p in _rates(c, "items", "item_rates", c["hold_rate"])]
        rates += [(f"{cid}-nr-{d}-{k}", d, p, "nr")
                  for d, k, p in _rates(c, "nr_items", "nr_item_rates", c.get("nr_hold_rate", c["hold_rate"]))]
        for kind in {r[3] for r in rates}:
            sets[kind][0][cid] = {i: d for i, d, _, k in rates if k == kind}
            sets[kind][1][cid] = {"baseline": [], "candidate": []}
        for v in ("baseline", "candidate"):
            for _ in range(runs):
                e = rng.normal(0.0, run_sd) if run_sd else 0.0
                rows = {kind: {} for kind in sets}
                for i, d, p, kind in rates:
                    q = min(1.0, max(0.0, p + (shift(d, kind) if v == "candidate" else 0.0)))
                    q = 1 / (1 + math.exp(-(_logit(q) + e))) if run_sd else q
                    rows[kind][i] = int(rng.random() < q)
                for kind in sets:
                    if cid in sets[kind][1]:
                        sets[kind][1][cid][v].append(rows[kind])
        for r in range(runs):
            q = c.get("critical_rate", 0.0)
            crit.append({"case": cid, "round": r + 1, "baseline": bool(rng.random() < q),
                         "candidate": bool(rng.random() < q)})
    q, n = ({"items": sets[k][0], "runs": sets[k][1]} for k in ("quality", "nr"))
    return q, n, crit


def draw(rng, cfg, shift):
    sd = float(cfg.get("run_sd", 0.0))
    q, qn, qc = draw_runs(rng, cfg["cases"], cfg["runs"], shift, "q", sd)
    _, nn, nc = draw_runs(rng, cfg.get("nr", []), cfg["runs"], shift, "n", sd)
    nr = {"items": {**qn["items"], **nn["items"]}, "runs": {**qn["runs"], **nn["runs"]}}
    return q, nr, qc + nc


def decide_cfg(cfg, q, nr, crit, seed):
    return decide(q, nr if nr["items"] else None, crit, cfg.get("alpha", 0.05), cfg.get("n_perm_maxt", 200), seed,
                  int(cfg.get("min_cases", 3)))


def one(rng, cfg, delta, seed):
    """One simulated evaluation, decided by permutation.decide (the frozen decision rule itself)."""
    d = decide_cfg(cfg, *draw(rng, cfg, delta), seed)
    return d["rule1"], d["rule2"], d["rule3"]


def dimension_cases(cfg) -> dict:
    """Number of cases with items of each dimension, quality and NR merged per case (as max-T sees them)."""
    seen = {d: set() for d in DIMS}
    for tag, lst in (("q", cfg["cases"]), ("n", cfg.get("nr", []))):
        for c in lst:
            for key in ("items", "nr_items"):
                for d, n in (c.get(key) or {}).items():
                    if d not in seen:
                        raise InputError(f"case {c['id']}: unknown dimension {d}")
                    if int(n) > 0:
                        seen[d].add(tag + c["id"])
    return {d: len(v) for d, v in seen.items()}


def power(cfg, n, seed) -> dict:
    """Per-dimension power of max-T (and of rule 2 as a whole) to detect a regression of power_delta in that
    dimension alone: candidate rate minus power_delta on every item of the dimension (quality and NR), quality
    items otherwise unchanged. Dimensions with items in fewer than min_cases cases are outside the max-T family and
    can never reach significance there."""
    alpha, minc = cfg.get("alpha", 0.05), int(cfg.get("min_cases", 3))
    rd = float(cfg.get("power_delta", cfg.get("delta", 0.10)))
    counts = dimension_cases(cfg)
    rng = np.random.default_rng(seed)
    out = {}
    for d in DIMS:
        if counts[d] == 0:
            continue
        hit = fail2 = 0
        for k in range(n):
            shift = (lambda dd, kind, d=d: -rd if dd == d else 0.0)
            r = decide_cfg(cfg, *draw(rng, cfg, shift), seed + k)
            hit += r["max_t"]["p_adjusted"].get(d, 1.0) <= alpha
            fail2 += not r["rule2"]
        out[d] = {"cases": counts[d], "in_family": counts[d] >= minc, "power_max_t": hit / n,
                  "power_rule2": fail2 / n}
        if counts[d] < minc:
            out[d]["note"] = (f"items in fewer than {minc} cases: outside the max-T family, cannot reach "
                              "significance there (power_max_t is 0); reported descriptively")
    return {"regression": rd, "n_sim": n, "seed": seed, "min_cases": minc, "dimensions": out,
            "unable": sorted(d for d, v in out.items() if not v["in_family"])}


def cmd_ew(a) -> int:
    cfg = load_json(a.config, "config")
    if not cfg.get("cases"):
        raise InputError("config needs cases")
    for c in cfg["cases"] + cfg.get("nr", []):
        if not isinstance(c.get("items"), dict) or not 0 <= c.get("hold_rate", -1) <= 1:
            raise InputError("each case needs items {dim: n} and hold_rate in [0, 1]")
        if "nr_items" in c and not isinstance(c["nr_items"], dict):
            raise InputError("nr_items must be {dim: n}")
    cfg.setdefault("runs", 3)
    counts = dimension_cases(cfg)
    n, seed, delta = int(cfg.get("n_sim", 1000)), int(cfg.get("seed", 1)), float(cfg.get("delta", 0.10))
    rng = np.random.default_rng(seed)
    pass0 = fail23 = pass_d = 0
    for k in range(n):
        r1, r2, r3 = one(rng, cfg, 0.0, seed + k)
        pass0 += r1 and r2 and r3
        fail23 += (not r2) or (not r3)
        d1, d2, d3 = one(rng, cfg, delta, seed + n + k)
        pass_d += d1 and d2 and d3
    res = {"p_pass_null": pass0 / n, "p_fail23_null": fail23 / n, "p_pass_delta": pass_d / n}
    met = {k: (res[k] <= lim if op == "<=" else res[k] >= lim) for k, (op, lim) in LIMITS.items()}
    pw = None
    if cfg.get("power", True):
        pw = power(cfg, int(cfg.get("power_n_sim", min(n, 200))), seed + 2 * n)
    return emit({"status": "ok" if all(met.values()) else "findings", "results": res, "limits_met": met,
                 "limits": {k: f"{op} {lim}" for k, (op, lim) in LIMITS.items()}, "n_sim": n, "seed": seed,
                 "delta": delta, "runs": cfg["runs"], "dimension_cases": {d: v for d, v in counts.items() if v},
                 "power": pw}, OK if all(met.values()) else FAIL)


def instance_D(k: np.ndarray, trials: int) -> float:
    """Instance-level detection: mean over its defects of the fraction of trials detecting each."""
    return float(np.mean(k / trials))


def studentized_bootstrap(values, boot: int, rng, level: float = 0.95) -> tuple:
    """Bootstrap-t interval for the mean of instance-level values (instances resampled)."""
    x = np.asarray(values, float)
    n = len(x)
    m, se = x.mean(), x.std(ddof=1) / np.sqrt(n)
    idx = rng.integers(0, n, size=(boot, n))
    xb = x[idx]
    mb, seb = xb.mean(axis=1), xb.std(axis=1, ddof=1) / np.sqrt(n)
    ok = seb > 0
    t = (mb[ok] - m) / seb[ok]
    if se == 0 or t.size == 0:
        return m, m, m
    lo_q, hi_q = np.quantile(t, [0.5 + level / 2, 0.5 - level / 2])
    return m, m - lo_q * se, m - hi_q * se


def cmd_er(a) -> int:
    if a.n < 3:
        raise InputError("--n must be at least 3")
    rng = np.random.default_rng(a.seed)
    dlist = [int(x) for x in a.defects.split(",")]
    cover, cover_s, widths = 0, 0, []
    for _ in range(a.n_sim):
        vals, true = [], []
        for i in range(a.n):
            d = dlist[i % len(dlist)]
            pi = rng.beta(a.detect * a.spread, (1 - a.detect) * a.spread)  # instance effect
            p = rng.beta(pi * a.spread + 1e-9, (1 - pi) * a.spread + 1e-9, size=d)
            true.append(p.mean())
            vals.append(instance_D(rng.binomial(a.trials, p), a.trials))
        _, lo, hi = studentized_bootstrap(vals, a.boot, rng)
        cover += lo <= a.detect <= hi  # the population mean of D
        cover_s += lo <= float(np.mean(true)) <= hi  # the drawn instances' mean (reported for comparison)
        widths.append(hi - lo)
    return emit({"status": "ok", "n": a.n, "coverage": cover / a.n_sim, "coverage_sample_mean": cover_s / a.n_sim,
                 "nominal": 0.95,
                 "mean_width": float(np.mean(widths)), "n_sim": a.n_sim, "boot": a.boot, "seed": a.seed,
                 "detect": a.detect, "spread": a.spread, "defects": dlist, "trials": a.trials}, OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("ew")
    e.add_argument("--config", required=True)
    r = sub.add_parser("er")
    r.add_argument("--n", type=int, required=True)
    r.add_argument("--defects", default="1,2,3,4")
    r.add_argument("--detect", type=float, default=0.7)
    r.add_argument("--spread", type=float, default=8.0)
    r.add_argument("--trials", type=int, default=3)
    r.add_argument("--n-sim", type=int, default=1000)
    r.add_argument("--boot", type=int, default=999)
    r.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    return cmd_ew(a) if a.cmd == "ew" else cmd_er(a)


if __name__ == "__main__":
    sys.exit(main())
