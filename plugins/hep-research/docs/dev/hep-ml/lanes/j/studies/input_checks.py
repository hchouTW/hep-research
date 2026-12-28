#!/usr/bin/env python3
"""Rows D2 to D4 of the card of lane J: what sbi_diagnostics.py says about honest input, about columns computed from truth or draws and copied
draws, and about honest input with a wrong posterior. Synthetic data only.

Run:    input_checks.py run --out DIR [--share K/N] [--base SEED] [--runs R] [--only TEXT]    one JSON line per case and share: counts
Judge:  input_checks.py judge DIR...                                        adds the shares and applies the conditions of the card
Seeds: [base + toy, number of the case]; study 20270101, pilots of the tuning 900000000.
"""
import argparse
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import special

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acceptance_study import BINNED, HALF, call, normal  # noqa: E402


def log_uniform(rng, simulations, draws, decades, resolution):
    """theta log-uniform, measured with a constant relative resolution: exact posterior, a truncated normal of ln theta."""
    top = decades * math.log(10)
    theta = top * rng.random(simulations)
    x = theta + resolution * rng.standard_normal(simulations)
    # x near the upper edge is mirrored, so that the normal integral is taken in its small tail, where it keeps its digits
    mirrored = x > top / 2
    y = np.where(mirrored, top - x, x)[:, None]
    small, large = special.ndtr((y - top) / resolution), special.ndtr(y / resolution)
    value = y - resolution * special.ndtri(small + (large - small) * rng.random((simulations, draws)))
    value = np.clip(np.where(mirrored[:, None], top - value, value), 0, top)
    return {"truth": np.exp(theta), "x": np.exp(x), "draws": np.exp(value)}


def two_regions(rng, simulations, draws):
    """40% of the simulations are measured with a width of 1e-4, the others with 0.3; flat prior and normal noise, far from the edges."""
    precise = rng.random(simulations) < 0.4
    width = np.where(precise, 1e-4, 0.3)
    x = np.where(precise, 100.0, 0.0) + 10 * rng.random(simulations)
    return {"truth": x + width * rng.standard_normal(simulations), "x": x, "draws": x[:, None] + width[:, None] * rng.standard_normal((simulations, draws))}


def two_modes(rng, simulations, draws):
    """x = |theta| with a normal error of 0.01 of ln|theta|, prior of ln|theta| normal: two narrow modes of equal weight."""
    size = rng.standard_normal(simulations)
    x = size + 0.01 * rng.standard_normal(simulations)
    gain = 1 / (1 + 1e-4)
    values = gain * x[:, None] + 0.01 * math.sqrt(gain) * rng.standard_normal((simulations, draws))
    return {"truth": np.exp(size) * rng.choice([-1, 1], simulations), "x": np.exp(x), "draws": np.exp(values) * rng.choice([-1, 1], (simulations, draws))}


def cauchy(rng, simulations, draws):
    a, s = rng.standard_normal(simulations), np.exp(0.5 * rng.standard_normal(simulations))
    return {"truth": a + 0.1 * s * rng.standard_cauchy(simulations), "x": a, "draws": a[:, None] + 0.1 * s[:, None] * rng.standard_cauchy((simulations, draws))}


def thinned_counts(rng, simulations, draws, mean=6, efficiency=0.5):
    """theta ~ Poisson(mean), x ~ Binomial(theta, efficiency): theta - x given x is Poisson(mean (1 - efficiency))."""
    theta = rng.poisson(mean, simulations)
    x = rng.binomial(theta, efficiency)
    return {"truth": theta * 1.0, "x": x * 1.0, "draws": 1.0 * x[:, None] + rng.poisson(mean * (1 - efficiency), (simulations, draws))}


def noise_free_sum(rng, simulations, draws):
    """x = theta1 + theta2 without noise, normal priors: the draws keep the sum too."""
    theta = rng.standard_normal((simulations, 2))
    x = theta.sum(axis=1)
    half = HALF * rng.standard_normal((simulations, draws))
    return {"truth": theta, "x": x, "draws": np.stack([x[:, None] / 2 + half, x[:, None] / 2 - half], axis=2)}


def digits(d, decimals=None, significant=None):
    if decimals is not None:
        return {k: np.round(v, decimals) for k, v in d.items()}
    if significant is not None:
        def cut(v):
            unit = 10.0 ** (np.floor(np.log10(np.maximum(np.abs(v), 1e-300))) - significant + 1)
            return np.round(v / unit) * unit
        return {k: cut(v) for k, v in d.items()}
    return d


def with_fault(d, rng, fault):
    draws, rows = d["draws"], np.arange(len(d["draws"]))
    if fault == "copies of 60":
        return {**d, "draws": np.take_along_axis(draws, rng.integers(0, 60, draws.shape), axis=1)}
    column = {"exp(truth)": lambda: np.exp(d["truth"] / d["truth"].std()), "square of the truth": lambda: d["truth"] ** 2, "truth": lambda: d["truth"] + 0.0,
              "function of the mean": lambda: np.arctan(draws.mean(axis=1)), "median": lambda: np.median(draws, axis=1),
              "a random draw": lambda: draws[rows, rng.integers(0, draws.shape[1], len(rows))]}[fault]()
    return {**d, "x": column}


def cases():
    out = {}
    for decades in (2, 3, 3.5, 4):
        for resolution in (0.01, 0.05, 0.2):
            for n in (300, 1000, 3000, 10_000):
                out["D2", f"log-uniform, {decades} decades, resolution {resolution}, {n}"] = (25, lambda r, a=(n, 100, decades, resolution): log_uniform(r, *a))
    honest = {"two regions": lambda r: two_regions(r, 3000, 100), "two modes": lambda r: two_modes(r, 3000, 100), "Cauchy": lambda r: cauchy(r, 3000, 100),
              "3 significant digits": lambda r: digits(log_uniform(r, 3000, 100, 3, 0.2), significant=3), "noise-free sum": lambda r: noise_free_sum(r, 3000, 100),
              "2 decimals": lambda r: digits(normal(r, 3000, 200), 2), "4 decimals": lambda r: digits(normal(r, 5000, 200), 4),
              **{f"counts, {k} draws": lambda r, k=k: thinned_counts(r, 2000, k) for k in (3, 4, 5, 6, 100)}}
    out.update({("D2", name): (50, make) for name, make in honest.items()})
    for places in (None, 5, 4, 3):
        for fault in ("exp(truth)", "function of the mean", "median", "a random draw", "copies of 60"):
            def make(r, places=places, fault=fault):
                d = with_fault(normal(r, 5000, 200), r, fault)
                return digits(d, places)
            out["D3", f"{fault}, {places or 'all'} decimals"] = (50, make)
    for fault in ("square of the truth", "function of the mean", "median", "copies of 60"):
        for resolution in (0.05, 0.2):
            out["D3", f"{fault}, log-uniform, 3 decades, resolution {resolution}"] = (50, lambda r, f=fault, s=resolution: with_fault(log_uniform(r, 5000, 200, 3, s), r, f))
    for fault in ("truth", "square of the truth"):
        out["D3", f"{fault}, counts"] = (50, lambda r, f=fault: with_fault(thinned_counts(r, 5000, 100), r, f))

    def wrong(rng, noise, factor, places=None):
        theta = rng.standard_normal(3000)
        x = theta + noise * rng.standard_normal(3000)
        gain, width = 1 / (1 + noise ** 2), noise / math.sqrt(1 + noise ** 2)
        return digits({"truth": theta, "x": x, "draws": gain * x[:, None] + factor * width * rng.standard_normal((3000, 100))}, places)
    out["D4", "10 times too wide"] = (50, lambda r: wrong(r, 0.1, 10))
    out["D4", "5 times too narrow, 3 decimals"] = (50, lambda r: wrong(r, 0.2, 0.2, 3))
    out["D4", "half too wide, log-uniform"] = (50, stretched)
    return out


def stretched(rng):
    d = log_uniform(rng, 3000, 100, 3, 0.05)
    logs = np.log(d["draws"])
    return {**d, "draws": np.exp(np.log(d["x"])[:, None] + 1.5 * (logs - np.log(d["x"])[:, None]))}


def outcome(report) -> dict:
    column = report["data_columns"][0]
    return {"runs": 1, "verdict " + report["verdict"]: 1, "column refused": int(not column["used"]), "column noted": int(bool(column.get("notes"))),
            "checks not made": int(bool(column.get("not_checked") or report["independence"]["not_looked_at"])),
            "draws refused": int(bool(report["independence"]["found"])), "problem: " + str(column.get("problem", "-"))[:60]: 1,
            **{"found: " + f[:50]: 1 for f in report["independence"]["found"]}}


def run(args):
    k, n = (int(v) for v in args.share.split("/"))
    Path(args.out).mkdir(parents=True, exist_ok=True)
    with open(Path(args.out) / f"input-{k}-of-{n}.jsonl", "a", encoding="utf-8") as handle:
        for number, ((row, case), (runs, make)) in enumerate(cases().items()):
            if args.only and args.only not in f"{row} {case}":
                continue
            total, started = Counter(), time.time()
            for toy in range(k - 1, args.runs or runs, n):
                rng = np.random.default_rng([args.base + toy, number])
                total.update(outcome(call(make(rng), BINNED, args.base + toy + 1_000_000)[1]))
            handle.write(json.dumps({"row": row, "case": case, "seconds": round(time.time() - started, 1), **total}) + "\n")
            handle.flush()


def judge(args):
    table: dict = {}
    for folder in args.folders:
        for path in sorted(Path(folder).rglob("input-*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                table.setdefault((entry.pop("row"), entry.pop("case")), Counter()).update(entry)
    results, failed, honest = [], 0, Counter()
    for key, (runs, _) in cases().items():
        t = table.get(key, Counter())
        checks = {"all runs": t["runs"] == runs}
        if key[0] == "D2":
            honest.update({k: t[k] for k in ("runs", "column refused", "draws refused", "verdict miscalibrated")})
            if key[1] == "Cauchy":
                checks["never uninformative"], checks["no note"] = t["verdict uninformative"] == 0, t["column noted"] == 0
        if key[0] == "D3":
            checks["named in all"] = t["draws refused" if key[1].startswith("copies") else "column refused"] == runs
        if key[0] == "D4":
            checks["miscalibrated in all"] = t["verdict miscalibrated"] == runs
        failed += not all(checks.values())
        results.append({"row": key[0], "case": key[1], "counts": {k: round(v, 1) for k, v in t.items()}, "conditions": checks})
    n = honest["runs"]
    limit = 0.05 * n + 3 * math.sqrt(0.05 * 0.95 * n)
    together = {"counts": dict(honest), "conditions": {"at most 1 column refused": honest["column refused"] <= 1, "at most 1 set of draws refused": honest["draws refused"] <= 1,
                                                       f"at most {limit:.0f} false alarms": n > 0 and honest["verdict miscalibrated"] <= limit}}
    failed += not all(together["conditions"].values())
    print(json.dumps({"failed": failed, "D2 together": together, "results": results}, indent=1))
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("run")
    one.add_argument("--out", required=True)
    one.add_argument("--share", default="1/1")
    one.add_argument("--base", type=int, default=20270101)
    one.add_argument("--runs", type=int, help="fewer runs, for a pilot")
    one.add_argument("--only", help="cases whose row and name contain this text")
    two = sub.add_parser("judge")
    two.add_argument("folders", nargs="+")
    args = parser.parse_args()
    return run(args) if args.command == "run" else judge(args)


if __name__ == "__main__":
    sys.exit(main())
