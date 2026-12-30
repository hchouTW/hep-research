#!/usr/bin/env python3
"""Pre-freeze simulation of the E-R2 decision rule (EV7; task 6.7 with the user's decision of 2026-12-24).

  simulate_er2.py --config CONFIG.json [--jobs 8]

CONFIG: {"controls": 14, "trials_a": 2, "trials_b": 3, "both_arm_defects": 8, "burden": [burden per control paper on
development papers], "majors": mean rejected majors per arm-A trial, "rejected": mean rejected findings per arm-A control
trial, "mc_instances": 11, "defects": [defects per instance, cycled], "ratio_sd": spread of the
ratio between papers (standard deviation of its logarithm, mean kept; default 0), "n_sim", "seed", "grid": {"ratio": [B's burden as a
share of A's], "cv": [trial-to-trial coefficient of variation beyond Poisson], "d_b": [...], "spread": [...]},
"target": {"ratio", "cv", "d_b", "spread"},
"empty_queries": [queries of arm B per control review that are false or without a consequence, on development papers; default none],
"material": [material findings per control paper] and "material_ratio": share of them arm B keeps (default: not simulated),
"trial_failure": chance that an arm-B trial fails for good (default 0), "max_failed": how many of them rule 5 allows (default 0), "extra_cells": [cells of their own, any field]}.
A control's arm-A mean is drawn from "burden"; a trial is Poisson around it times a gamma factor of the given cv; arm B's
mean is ratio times it, for burden, rejected findings and majors alike; with ratio_sd each control has a ratio of its own. Rule 1 needs both tests of
score.py, within papers and over papers; rule1_within is the first alone. Rule 2 needs the same two tests for burden plus
empty queries, which only arm B has. Rule 6: the material findings of B are at least 0.75 times those of A. "all" adds rule 5: at most
max_failed failed arm-B trials. A failed one counts against arm B, as in score.py: on a control it gets the highest burden any
review had on that paper and no material finding, on a defect instance it detects nothing. Not simulated: errors of the graders. Detection is simulated per instance with a beta
effect and judged with intervals.mean_interval, as score.py does. Also reported: the power of the earlier rule on the
share of control trials with any rejected finding, on the same simulated trials.
Exit codes: 0 limits met; 1 a limit is not met (type-I error above 0.05 + 2 standard errors, target below 0.8); 2 bad input.
"""
from __future__ import annotations

import argparse
import itertools
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import intervals  # noqa: E402
from e0.common import FAIL, OK, InputError, emit, load_json, main_guard  # noqa: E402

DEFAULT = {"controls": 14, "trials_a": 2, "trials_b": 3, "both_arm_defects": 8, "majors": 0.4, "rejected": 3.5, "mc_instances": 11,
           "defects": [1, 2, 2, 3], "ratio_sd": 0.0, "n_sim": 1000, "seed": 1}


def exact_p(a: np.ndarray, b: np.ndarray) -> tuple:
    """(P(T <= observed), P(T >= observed)) for T = sum over instances of mean(b) - mean(a), all relabellings within an
    instance; equal to permutation.analyse, on integers. A, B: instances x trials."""
    na, nb = a.shape[1], b.shape[1]
    pool, combos = np.hstack([a, b]).astype(int), list(itertools.combinations(range(na + nb), nb))
    pick = np.array([[i in c for i in range(na + nb)] for c in combos])
    s = pool @ pick.T  # sum of the b part for every relabelling
    vals = na * s - nb * (pool.sum(axis=1, keepdims=True) - s)  # times na * nb
    obs = int((na * b.sum(axis=1) - nb * a.sum(axis=1)).sum())
    off = vals.min(axis=1)
    dist = np.ones(1)
    for row in vals - off[:, None]:
        dist = np.convolve(dist, np.bincount(row) / len(combos))
    k = obs - int(off.sum())
    return float(dist[:k + 1].sum()), float(dist[k:].sum())


def draw(rng, mean_a: np.ndarray, ratio, cv: float, na: int, nb: int) -> tuple:
    def arm(mu, t):
        g = rng.gamma(1 / cv ** 2, cv ** 2, (len(mu), t)) if cv else 1.0
        return rng.poisson(np.broadcast_to(mu[:, None] * g, (len(mu), t)))
    return arm(mean_a, na), arm(mean_a * ratio, nb)


def flips(a: np.ndarray, b: np.ndarray) -> float:
    return intervals.sign_flip((a.shape[1] * b.sum(axis=1) - b.shape[1] * a.sum(axis=1)).tolist())


def simulate(cfg: dict) -> dict:
    """One grid cell: {rule or combination: share of simulated evaluations in which it holds}."""
    cfg = {**DEFAULT, **cfg}
    rng = np.random.default_rng(cfg["seed"])
    na, nb, hit = cfg["trials_a"], cfg["trials_b"], dict.fromkeys(("rule1", "rule1_within", "rule2", "rule3", "rule4", "rules1-4", "rule6", "rules1-4+6", "all", "old_rule1"), 0)
    planned_b = nb * (cfg["controls"] + cfg["mc_instances"] + cfg.get("other_b", 5))
    for k in range(cfg["n_sim"]):
        mu = rng.choice(np.asarray(cfg["burden"], float), cfg["controls"])
        sd = cfg["ratio_sd"]
        ratio = cfg["ratio"] * rng.lognormal(-sd ** 2 / 2, sd, cfg["controls"]) if sd else cfg["ratio"]
        a, b = draw(rng, mu, ratio, cfg["cv"], na, nb)
        lost = rng.random(planned_b) < cfg.get("trial_failure", 0.0)
        r5, lost_c = lost.sum() <= cfg.get("max_failed", 0), lost[:nb * cfg["controls"]].reshape(-1, nb)
        lost_d = lost[lost_c.size:][:nb * cfg["mc_instances"]].reshape(-1, nb)
        worst = np.maximum(a.max(axis=1), (b * ~lost_c).max(axis=1))[:, None]
        b = np.where(lost_c, worst, b)
        lower = exact_p(a, b)[0]
        within = lower <= 0.05
        r1 = within and flips(a, b) <= 0.025
        if cfg.get("empty_queries"):
            q = b + draw(rng, rng.choice(np.asarray(cfg["empty_queries"], float), cfg["controls"]), 1.0, cfg["cv"], 1, nb)[1] * ~lost_c
            r2 = exact_p(a, q)[0] <= 0.05 and flips(a, q) <= 0.025
        else:
            r2 = r1
        r6 = True
        if cfg.get("material"):
            ma, mb = draw(rng, rng.choice(np.asarray(cfg["material"], float), cfg["controls"]), cfg["material_ratio"], cfg["cv"], na, nb)
            r6 = (mb * ~lost_c).mean() >= 0.75 * ma.mean()
        ja, jb = draw(rng, np.full(cfg["controls"] + cfg["both_arm_defects"], float(cfg["majors"])), cfg["ratio"], cfg["cv"], na, nb)
        r4 = exact_p(ja, jb)[1] > 0.05
        ra, rb = draw(rng, np.full(cfg["controls"], float(cfg["rejected"])), cfg["ratio"], cfg["cv"], na, nb)
        old = exact_p((ra > 0).astype(int), (rb > 0).astype(int))[0] <= 0.05
        r3 = True
        if cfg.get("d_b"):
            v, maj, tot = [], 0, 0
            for i in range(cfg["mc_instances"]):
                d = cfg["defects"][i % len(cfg["defects"])]
                x = rng.binomial(nb, rng.beta(cfg["d_b"] * cfg["spread"], (1 - cfg["d_b"]) * cfg["spread"]), d) if not lost_d[i].any() else (rng.random((d, nb)) < rng.beta(cfg["d_b"] * cfg["spread"], (1 - cfg["d_b"]) * cfg["spread"], (d, 1)))[:, ~lost_d[i]].sum(axis=1)
                v.append(x.mean() / nb)
                maj, tot = maj + int((x >= nb // 2 + 1).sum()), tot + d
            r3 = (intervals.mean_interval(v, seed=k, boot=999, exact=(maj, tot))["low"] or 0) >= 0.80
        for n, x in (("rule1", r1), ("rule1_within", within), ("rule2", r2), ("rule3", r3), ("rule4", r4), ("rules1-4", r1 and r2 and r3 and r4), ("rule6", r6), ("rules1-4+6", r1 and r2 and r3 and r4 and r6),
                     ("all", r1 and r2 and r3 and r4 and r5 and r6), ("old_rule1", old)):
            hit[n] += bool(x)
    if not cfg.get("d_b"):  # detection was not simulated in this cell
        for k in ("rule3", "rules1-4", "rules1-4+6", "all"):
            del hit[k]
    return {k: v / cfg["n_sim"] for k, v in hit.items()}


def rule1_rate(cfg: dict) -> float:
    return simulate(cfg)["rule1"]


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args(argv)
    cfg = {**DEFAULT, **load_json(a.config, "config")}
    if not cfg.get("burden") or not cfg.get("grid") or not cfg.get("target"):
        raise InputError("config needs burden, grid and target")
    g, t = cfg.pop("grid"), cfg.pop("target")
    cells = [{"ratio": r, "cv": c} for r in g["ratio"] for c in g["cv"]] + [{"ratio": t["ratio"], "cv": t["cv"], "d_b": d, "spread": s} for d in g["d_b"] for s in g["spread"]]
    cells += cfg.pop("extra_cells", [])
    cells.append(dict(t))
    with ProcessPoolExecutor(a.jobs) as ex:
        res = list(ex.map(simulate, [{**cfg, **c} for c in cells]))
    n = cfg["n_sim"]
    null = [r["rule1"] for c, r in zip(cells, res) if c["ratio"] == 1.0]
    met = {"type_one_rule1": bool(null) and max(null) <= 0.05 + 2 * math.sqrt(0.05 * 0.95 / n), "target_rules1-4": res[-1]["rules1-4"] >= 0.8,
           "target_rule3": res[-1]["rule3"] >= 0.8}
    return emit({"status": "ok" if all(met.values()) else "findings", "limits_met": met, "target": {**t, **res[-1]},
                 "cells": [{**c, **r} for c, r in zip(cells[:-1], res)], "n_sim": n, "seed": cfg["seed"]}, OK if all(met.values()) else FAIL)


if __name__ == "__main__":
    sys.exit(main())
