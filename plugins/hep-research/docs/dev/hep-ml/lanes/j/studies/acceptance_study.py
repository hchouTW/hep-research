#!/usr/bin/env python3
"""Rows N1, N2, F1 to F3, P1, M1, M2, D1, R1, R2 and C1 of the card of lane J, through the command line of sbi_diagnostics.py.

Run:    acceptance_study.py run --out DIR [--rows N1 N2 ...] [--share K/N]    one JSON line per case and share: counts, no verdicts
Judge:  acceptance_study.py judge DIR...                                    adds the shares and applies the conditions of the card
Seeds: [20261228 + 1000 x row number + toy, number of the case]. Synthetic data only.
"""
import argparse
import contextlib
import io
import json
import math
import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "skills" / "hep-ml" / "scripts"))
import sbi_diagnostics as tool  # noqa: E402

BASE = 20261228
ROWS = ["N1", "N2", "F1", "F2", "F3", "P1", "M1", "M2", "D1", "R1", "R2", "C1"]
HALF = math.sqrt(0.5)
INDEPENDENT = ["--kind", "posterior", "--draws-are", "independent"]
BINNED = [*INDEPENDENT, "--data-columns", "x"]
AVERAGE = [*INDEPENDENT, "--average-only"]
RATIO = ["--kind", "ratio", "--log-ratio-column", "log_r"]


def call(columns, options, seed):
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
        path = str(Path(folder) / "estimates.npz")
        np.savez(path, **columns)
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = tool.main(["--estimates", path, "--seed", str(seed), *options])
    return code, json.loads(text.getvalue())


def normal(rng, simulations, draws, width=1.0, shift=0.0):
    """Prior N(0, 1), x = theta + N(0, 1): posterior N(x / 2, 1 / 2)."""
    theta = rng.standard_normal(simulations)
    x = theta + rng.standard_normal(simulations)
    return {"truth": theta, "x": x, "draws": x[:, None] / 2 + HALF * (shift + width * rng.standard_normal((simulations, draws)))}


def three_parameters(rng, simulations, draws):
    prior = np.full((3, 3), 0.8) + 0.2 * np.eye(3)
    gain = prior @ np.linalg.inv(prior + np.eye(3))
    root = np.linalg.cholesky(prior - gain @ prior)
    theta = rng.standard_normal((simulations, 3)) @ np.linalg.cholesky(prior).T
    x = theta + rng.standard_normal(theta.shape)
    return {"truth": theta, "x": x[:, 0], "y": x[:, 1] + x[:, 2], "draws": (x @ gain.T)[:, None] + rng.standard_normal((simulations, draws, 3)) @ root.T}


def discrete(rng, simulations, draws, values, prior, noise):
    theta = rng.choice(len(values), simulations, p=prior)
    x = values[theta] + noise * rng.standard_normal(simulations)
    weight = prior * np.exp(-0.5 * ((x[:, None] - values) / noise) ** 2)
    edges = np.cumsum(weight / weight.sum(axis=1, keepdims=True), axis=1)
    u = rng.random((simulations, draws))
    picked = np.stack([np.searchsorted(e[:-1], v) for e, v in zip(edges, u)])
    return {"truth": values[theta], "x": x, "draws": values[picked]}


def bounded(rng, simulations, draws):
    """theta = max(0, N(0, 1)): half of the prior sits at the bound."""
    theta = np.maximum(rng.standard_normal(simulations), 0)
    x = theta + rng.standard_normal(simulations)
    zero = 0.5 * stats.norm.pdf(x)
    above = stats.norm.pdf(x, scale=math.sqrt(2)) * stats.norm.cdf(x / 2 / HALF)
    low = stats.norm.cdf(0, x / 2, HALF)[:, None]
    values = stats.norm.ppf(low + (1 - low) * rng.random((simulations, draws))) * HALF + x[:, None] / 2
    return {"truth": theta, "x": x, "draws": np.where(rng.random((simulations, draws)) < (zero / (zero + above))[:, None], 0.0, np.maximum(values, 1e-12))}


def student(rng, simulations, draws):
    x = rng.standard_normal(simulations)
    return {"truth": x + rng.standard_t(2, simulations), "x": x, "draws": x[:, None] + rng.standard_t(2, (simulations, draws))}


def single_precision(rng, simulations, draws, both):
    d = normal(rng, simulations, draws)
    d["draws"] = d["draws"].astype("float32")
    if both:
        d["truth"], d["x"] = d["truth"].astype("float32"), d["x"].astype("float32")
    return d


def region(rng, simulations, draws):
    """For x in the upper 30% the draws come from p(theta | x in this region): correct on average, wrong for every single x there."""
    d = normal(rng, simulations, draws)
    inside = d["x"] > math.sqrt(2) * stats.norm.ppf(0.7)
    other = math.sqrt(2) * stats.norm.ppf(0.7 + 0.3 * rng.random((int(inside.sum()), draws)))
    d["draws"][inside] = other / 2 + HALF * rng.standard_normal(other.shape)
    return d


def prior_draws(rng, simulations, draws):
    return {**normal(rng, simulations, 1), "draws": rng.standard_normal((simulations, draws))}


def chains(rng, simulations, draws, coefficient):
    d = normal(rng, simulations, 1)
    z = rng.standard_normal((simulations, draws))
    for k in range(1, draws):
        z[:, k] = coefficient * z[:, k - 1] + math.sqrt(1 - coefficient ** 2) * z[:, k]
    return {**d, "draws": d["x"][:, None] / 2 + HALF * z}


def resampled(rng, simulations, draws):
    d = normal(rng, simulations, 200)
    return {**d, "draws": np.take_along_axis(d["draws"], rng.integers(0, 200, (simulations, draws)), axis=1)}


def shared_numbers(rng, simulations, draws):
    d = normal(rng, simulations, 1)
    return {**d, "draws": d["x"][:, None] / 2 + HALF * rng.standard_normal(draws)}


def with_column(change):
    def make(rng):
        d = normal(rng, 3000, 200)
        return {**d, "x": change(d)}
    return make


def gaussians(rng, distance, change=lambda v: v, zeros=10_000, ones=10_000):
    label = np.repeat([0, 1], [zeros, ones])
    x = rng.standard_normal(zeros + ones) + distance * label
    return {"label": label, "log_r": change(distance * x - distance ** 2 / 2)}


def cauchys(rng):
    label = np.repeat([0, 1], 10_000)
    x = rng.standard_cauchy(20_000) + label
    return {"label": label, "log_r": np.log1p(x ** 2) - np.log1p((x - 1) ** 2)}


# row -> case -> (runs, generator, options)
CASES = {
    "N1": {f"{n} draws": (200, lambda r, n=n: normal(r, 10_000, n), BINNED) for n in (100, 1000)},
    "N2": {
        "three parameters": (400, lambda r: three_parameters(r, 2000, 100), [*INDEPENDENT, "--data-columns", "x,y"]),
        "binary": (400, lambda r: discrete(r, 2000, 100, np.array([0.0, 1.0]), np.array([0.7, 0.3]), 1.0), BINNED),
        "counts": (400, lambda r: discrete(r, 2000, 100, np.arange(20.0), stats.poisson.pmf(np.arange(20), 4) / stats.poisson.cdf(19, 4), 1.5), BINNED),
        "point mass at the bound": (400, lambda r: bounded(r, 2000, 100), BINNED),
        "50 simulations": (400, lambda r: normal(r, 50, 99), BINNED),
        "7 draws": (400, lambda r: normal(r, 1000, 7), BINNED),
        "98 draws": (400, lambda r: normal(r, 1000, 98), BINNED),
        "Student 2": (400, lambda r: student(r, 2000, 100), BINNED),
        "float32": (400, lambda r: single_precision(r, 2000, 100, True), BINNED),
        "float32 draws only": (400, lambda r: single_precision(r, 2000, 100, False), BINNED)},
    "F1": {name: (100, lambda r, w=w, s=s: normal(r, 2000, 100, w, s), BINNED)
           for name, w, s in (("too-narrow", 0.7, 0), ("too-wide", 1.4, 0), ("shifted-high", 1, 0.3), ("shifted-low", 1, -0.3))},
    "F2": {"region": (100, lambda r: region(r, 10_000, 100), BINNED)},
    "F3": {"average": (100, lambda r: prior_draws(r, 10_000, 100), AVERAGE), "bins": (100, lambda r: prior_draws(r, 10_000, 100), BINNED)},
    "P1": {f"{name}, {n} simulations": (400, lambda r, w=w, s=s, n=n: normal(r, n, 100, w, s), AVERAGE)
           for name, w, s, sizes in (("width", 0.7, 0, (60, 90)), ("shift", 1, -0.3, (90, 130))) for n in sizes},
    "M1": {f"coefficient {c}": (200, lambda r, c=c: chains(r, 2000, 2000, c), ["--kind", "posterior", "--draws-are", "correlated", "--data-columns", "x"])
           for c in (0.5, 0.9)},
    "M2": {"chains 0.5": (50, lambda r: chains(r, 2000, 200, 0.5), BINNED), "chains 0.9": (50, lambda r: chains(r, 2000, 200, 0.9), BINNED),
           "resampled": (50, lambda r: resampled(r, 2000, 200), BINNED), "shared numbers": (50, lambda r: shared_numbers(r, 2000, 200), BINNED)},
    "D1": {name: (50, with_column(change), BINNED) for name, change in (
        ("mean", lambda d: d["draws"].mean(axis=1)), ("median", lambda d: np.median(d["draws"], axis=1)),
        ("function of the mean", lambda d: np.exp(-d["draws"].mean(axis=1))), ("true value", lambda d: d["truth"] + 0.0),
        ("function of the true value", lambda d: d["truth"] ** 2))},
    "R1": {**{f"distance {s}": (400, lambda r, s=s: gaussians(r, s), RATIO) for s in (0.5, 1, 1.5, 2, 3)}, "Cauchy": (400, cauchys, RATIO),
           "20 to 1": (400, lambda r: gaussians(r, 1, zeros=10_000, ones=500), RATIO)},
    "R2": {name: (100, lambda r, f=f: gaussians(r, 1, f), RATIO) for name, f in (
        ("x 1.35", lambda v: v + math.log(1.35)), ("stretched", lambda v: v / 0.7), ("inverse", lambda v: -v))},
    "C1": {"true value": (20, lambda r: normal(r, 20_000, 100), [*BINNED, "--true-value-bins", "10"])},
}


def closed_form(low, high, cut, draws):
    """Coverage of the ranks cut..draws - cut for a true value in [low, high]: average over x of the binomial law of the rank."""
    theta = np.linspace(low, high, 41)
    noise = np.linspace(-6, 6, 241)
    chance = stats.norm.cdf((theta[:, None] - (theta[:, None] + noise) / 2) / HALF)
    inside = stats.binom.cdf(draws - cut, draws, chance) - stats.binom.cdf(cut - 1, draws, chance)
    per_theta = (inside * stats.norm.pdf(noise)).sum(axis=1) / stats.norm.pdf(noise).sum()
    return float((per_theta * stats.norm.pdf(theta)).sum() / stats.norm.pdf(theta).sum())


def outcome(row, case, columns, code, report) -> dict:
    found = report["findings"]
    out = {"runs": 1, "verdict " + report["verdict"]: 1}
    if report["kind"] == "ratio":
        return out
    average = [t for t in found if t["where"] == "all simulations"]
    out["dependence noticed"] = int(bool(report["independence"].get("found")))
    out["column refused"] = int(any(not c["used"] for c in report["data_columns"]))
    if row == "F1":
        out["right shape"] = int(any(t["shape"] == [case] for t in average))
    if row == "F2":
        edge = math.sqrt(2) * stats.norm.ppf(0.7)
        out["average silent"] = int(not average)
        out["found in the region"] = int(any(t["where"] != "all simulations" and t["where"]["to"] > edge for t in found))
    if row == "F3":
        out["width 1 within 0.03"] = int(abs(report["sharpness"][0]["posterior_over_prior_width"] - 1) < 0.03)
    if row == "P1":
        fault = "width x 0.7" if case.startswith("width") else "shift 0.3 widths"
        out["reported power"] = next(p["power"] for p in report["power"]["injections"] if p["fault"] == fault and p["quantity"] == "truth")
    if row == "M1":
        out["lag"] = report["independence"]["thinning"].get("every", 0)
    if row == "C1":
        pulls = []
        for b in report["coverage_by_true_value"]["bins"]:
            entry = b["coverage"][0]
            expected = closed_form(b["from"], b["to"], round((1 - entry["nominal"]) * 101 / 2), 100)
            pulls.append(abs(entry["observed"] - expected) / math.sqrt(expected * (1 - expected) / b["simulations"]))
        out["bins"], out["bins within 4"] = len(pulls), sum(p < 4 for p in pulls)
        out["edge coverage"] = report["coverage_by_true_value"]["bins"][0]["coverage"][0]["observed"]
    return out


def run(args):
    k, n = (int(v) for v in args.share.split("/"))
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"share-{k}-of-{n}.jsonl", "a", encoding="utf-8") as handle:
        for row in args.rows:
            for number, (case, (runs, make, options)) in enumerate(CASES[row].items()):
                total: Counter = Counter()
                started = time.time()
                for toy in range(k - 1, runs if args.runs is None else args.runs, n):
                    seed = BASE + 1000 * (ROWS.index(row) + 1) + toy  # the tool gets another one: [seed, 0] and seed are one stream
                    columns = make(np.random.default_rng([seed, number]))
                    total.update(outcome(row, case, columns, *call(columns, options, seed + 1_000_000)))
                handle.write(json.dumps({"row": row, "case": case, "seconds": round(time.time() - started, 1), **total}) + "\n")
                handle.flush()


def judge(args):
    table: dict = {}
    for folder in args.folders:
        for path in sorted(Path(folder).rglob("share-*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                table.setdefault((entry.pop("row"), entry.pop("case")), Counter()).update(entry)
    conditions, failed = [], 0
    for (row, case), t in sorted(table.items(), key=lambda item: ROWS.index(item[0][0])):
        runs, wrong, quiet = t["runs"], t["verdict miscalibrated"], t["verdict inconclusive"]
        planned = CASES[row][case][0]
        checks = {"all runs": runs == planned}
        if row in ("N1", "M1"):
            checks["at most 19 false alarms"] = wrong <= 19
        if row == "N1":
            checks["draws never called dependent"] = t["dependence noticed"] == 0
            checks["column never refused"] = t["column refused"] == 0
        if row in ("N2", "R1"):
            checks["at most 33 false alarms"] = wrong <= 33
        if row == "R1" and case in ("distance 2", "distance 3"):
            checks["inconclusive in 380"] = quiet >= 380
        if row == "F1":
            checks["right shape in 95"] = t["right shape"] >= 95
        if row == "F2":
            checks["average silent in 90"], checks["region found in 95"] = t["average silent"] >= 90, t["found in the region"] >= 95
        if row == "F3":
            checks["width 1 within 0.03"] = t["width 1 within 0.03"] == runs
            checks["uninformative in 90" if case == "average" else "found in bins in 95"] = (t["verdict uninformative"] >= 90 if case == "average" else wrong >= 95)
        if row == "P1":
            difference = wrong / runs - t["reported power"] / runs
            t["detected minus reported"] = round(difference, 4)
            checks["-0.075 to 0.15"] = -0.075 <= difference <= 0.15
            checks["power between 0.3 and 0.9"] = 0.3 <= t["reported power"] / runs <= 0.9
        if row == "M2":
            checks["noticed in all"] = t["dependence noticed"] == runs and quiet == runs
        if row == "D1":
            checks["named in all"] = t["column refused"] == runs
        if row == "R2":
            checks["found in 95"] = wrong >= 95
        if row == "C1":
            checks["all bins within 4 errors"] = t["bins"] == t["bins within 4"] > 0
        failed += not all(checks.values())
        conditions.append({"row": row, "case": case, "counts": {k: round(v, 3) for k, v in t.items()}, "conditions": checks})
    missing = [f"{r}: {c}" for r in ROWS for c in CASES[r] if (r, c) not in table]
    print(json.dumps({"rows_failed": failed, "missing": missing, "results": conditions}, indent=1))
    return 1 if failed or missing else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("run")
    one.add_argument("--out", required=True)
    one.add_argument("--rows", nargs="+", default=ROWS, choices=ROWS)
    one.add_argument("--share", default="1/1")
    one.add_argument("--runs", type=int, help="fewer runs, for a pilot")
    two = sub.add_parser("judge")
    two.add_argument("folders", nargs="+")
    args = parser.parse_args()
    return run(args) if args.command == "run" else judge(args)


if __name__ == "__main__":
    sys.exit(main())
