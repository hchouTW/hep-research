#!/usr/bin/env python3
"""WP-D study: bias and coverage of the weighted efficiency operations of hep-statistics efficiency.py.

The design (weight spreads, efficiencies, event numbers, seed, toy counts, level, bands) is fixed in tasks/wp-d.md and
repeated in DESIGN. The study imports efficiency.py and does not change it. Every toy is analysed twice:
  weighted            effective-sample-size Wilson interval; as in the tool's command line, a toy with n_eff below the
                      threshold of the tool contract is passed to the bootstrap (the share is recorded);
  weighted-bootstrap  event-level Poisson bootstrap, percentile interval.
Part A: weights independent of the outcome, gamma distributed with mean 1 and relative spread s (s = 0: unit weights).
Part B: weight and efficiency both depend on x; the target is E[w p]/E[w] (arXiv:2110.00294, Eq. 24).
Bias: many toys of the estimator alone, compared with zero (part A) and with the first-order bias (part B).

Run: python3 coverage_study.py --out result.json [--seed S --toys T --bias-toys B --workers 4]
"""
import argparse
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import scipy
from scipy import integrate, stats

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
TOOL = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
CONTRACT = PLUGIN / "contracts" / "tool_contracts" / "efficiency.json"
CARD = PLUGIN / "docs" / "dev" / "hep-measurement" / "tasks" / "wp-d.md"
sys.path.insert(0, str(PLUGIN))

DESIGN = {
    "seed": 20261224, "toys": 2500, "bias_toys": 200000, "n_boot": 1000, "level": 0.6827, "coverage_tolerance": 0.03,
    "spreads": [0.0, 0.5, 1.0, 2.0], "efficiencies": [0.01, 0.05, 0.2, 0.5, 0.85, 0.99], "events": [100, 300, 1000],
    "models": ["paper", "spectrum"], "bias_events": [30, 100, 1000],
    "bias_sigma": 4.0, "bias_relative": 0.20, "bias_judged_from": 100, "exact_sigma": 4.0,
}


def load_tool():
    spec = importlib.util.spec_from_file_location("efficiency_tool", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def route_threshold():
    """The n_eff threshold below which the command line passes `weighted` to the bootstrap, from the tool contract."""
    found = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("id") == "effective-sample-size":
                found.append(node["threshold"]["value"])
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
    walk(json.loads(CONTRACT.read_text(encoding="utf-8")))
    if len(set(found)) != 1:
        raise SystemExit(f"expected one threshold in the tool contract, found {found}")
    return found[0]


# ---- part B models: x, its density, the weight and the efficiency
def model_functions(name):
    if name == "paper":  # arXiv:2110.00294, Figs. 4 and 5
        return (lambda u: u), (lambda x: x ** 3), (lambda x: x)
    if name == "spectrum":  # generated as 1/x on [1, 10], target x^-2.7, efficiency rising with log10(x)
        return (lambda u: 10.0 ** u), (lambda x: x ** -1.7), (lambda x: 0.2 + 0.7 * np.log10(x))
    raise ValueError(name)


def model_truth(name):
    """Target efficiency, coefficient c of the first-order bias c/n, and the ratio of Eq. 27 to Eq. 22 (variances)."""
    draw, weight, success = model_functions(name)

    def mean(function):
        return integrate.quad(lambda u: function(draw(u)), 0, 1, epsabs=1e-13, epsrel=1e-12)[0]
    weight_mean = mean(weight)
    target = mean(lambda x: weight(x) * success(x)) / weight_mean
    coefficient = -mean(lambda x: weight(x) ** 2 * (success(x) - target)) / weight_mean ** 2
    full = mean(lambda x: weight(x) ** 2 * (success(x) * (1 - success(x)) + (success(x) - target) ** 2))
    return target, coefficient, full / (target * (1 - target) * mean(lambda x: weight(x) ** 2))


def draw_events(rng, point, shape):
    if point["part"] == "A":
        spread = point["spread"]
        weights = np.ones(shape) if spread == 0 else rng.gamma(1 / spread ** 2, spread ** 2, shape)
        return rng.random(shape) < point["efficiency"], weights
    draw, weight, success = model_functions(point["model"])
    x = draw(rng.random(shape))
    return rng.random(shape) < success(x), weight(x)


def coverage_point(task):
    point, toys, n_boot, level, threshold = task
    tool = load_tool()
    rng = np.random.default_rng(np.random.SeedSequence([point["seed"], 1, point["index"]]))
    target = point["efficiency"]
    hits = {"weighted": 0, "weighted-bootstrap": 0, "kish-reference": 0}
    widths = {"weighted": 0.0, "weighted-bootstrap": 0.0}
    routed = boundary = zero_width = 0
    for toy in range(toys):
        passed, weights = draw_events(rng, point, point["events"])
        summary = tool.weighted_summary(passed, weights)
        boot = tool.weighted_bootstrap(passed, weights, level, n_boot, int(rng.integers(2 ** 31)))["interval"]
        if summary["n_eff"] < threshold:
            routed += 1
            direct = boot
        else:
            direct = tool.weighted(passed, weights, level)["interval"]
        kish = tool.wilson_score(summary["estimate"], summary["n_eff_kish"], level)
        boundary += summary["estimate"] in (0.0, 1.0)
        zero_width += boot[0] == boot[1]
        for method, (low, high) in (("weighted", direct), ("weighted-bootstrap", boot), ("kish-reference", kish)):
            hits[method] += low <= target <= high
            if method in widths:
                widths[method] += high - low
    result = dict(point, toys=toys, routed_fraction=routed / toys, estimate_at_0_or_1=boundary / toys,
                  bootstrap_zero_width=zero_width / toys)
    for method, count in hits.items():
        rate = count / toys
        result[method] = {"coverage": rate, "standard_error": math.sqrt(rate * (1 - rate) / toys)}
        if method in widths:
            result[method]["mean_width"] = widths[method] / toys
    return result


def bias_point(task):
    point, toys = task
    rng = np.random.default_rng(np.random.SeedSequence([point["seed"], 2, point["index"]]))
    total = squares = 0.0
    done = 0
    while done < toys:
        size = min(2000, toys - done)
        passed, weights = draw_events(rng, point, (size, point["events"]))
        shift = (weights * passed).sum(axis=1) / weights.sum(axis=1) - point["efficiency"]
        total += float(shift.sum())
        squares += float((shift ** 2).sum())
        done += size
    mean = total / toys
    spread = math.sqrt(squares / toys - mean ** 2)
    return dict(point, toys=toys, bias=mean, standard_error=spread / math.sqrt(toys), standard_deviation=spread)


def build_points(seed):
    grid, bias = [], []
    for spread in DESIGN["spreads"]:
        for efficiency in DESIGN["efficiencies"]:
            for events in DESIGN["events"]:
                grid.append({"part": "A", "spread": spread, "efficiency": efficiency, "events": events})
    for spread in DESIGN["spreads"][1:]:
        for efficiency in (0.05, 0.5):
            bias.append({"part": "A", "spread": spread, "efficiency": efficiency, "events": 30})
    for name in DESIGN["models"]:
        target, coefficient, ratio = model_truth(name)
        extra = {"part": "B", "model": name, "efficiency": target, "variance_ratio_eq27_eq22": ratio}
        grid += [dict(extra, events=events) for events in DESIGN["events"]]
        bias += [dict(extra, events=events, first_order_bias=coefficient / events) for events in DESIGN["bias_events"]]
    for index, point in enumerate(grid):
        point.update(index=index, seed=seed)
    for index, point in enumerate(bias):
        point.update(index=index, seed=seed)
    return grid, bias


def judge(grid, bias, level):
    tool = load_tool()
    floor = level - DESIGN["coverage_tolerance"]
    for row in grid:
        for method in ("weighted", "weighted-bootstrap"):
            rate = row[method]["coverage"]
            row[method]["verdict"] = ("below the band" if rate < floor else
                                      "conservative" if rate > level + DESIGN["coverage_tolerance"] else "in the band")
        if row["part"] == "A" and row["spread"] == 0:  # harness check: exact binomial sum of the same Wilson interval
            count = row["events"]
            exact = sum(float(stats.binom.pmf(k, count, row["efficiency"])) for k in range(count + 1)
                        if (lambda ends: ends[0] <= row["efficiency"] <= ends[1])(
                            tool.wilson_score(k / count, count, level)))
            error = math.sqrt(exact * (1 - exact) / row["toys"])
            row["exact_coverage"] = exact
            row["harness_ok"] = abs(row["weighted"]["coverage"] - exact) <= DESIGN["exact_sigma"] * error + 1e-12
    for row in bias:
        expected = row.get("first_order_bias", 0.0)
        allowed = DESIGN["bias_sigma"] * row["standard_error"] + DESIGN["bias_relative"] * abs(expected)
        row["allowed_difference"] = allowed
        row["judged"] = row["part"] == "A" or row["events"] >= DESIGN["bias_judged_from"]
        row["within_band"] = abs(row["bias"] - expected) <= allowed


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=DESIGN["seed"])
    parser.add_argument("--toys", type=int, default=DESIGN["toys"])
    parser.add_argument("--bias-toys", type=int, default=DESIGN["bias_toys"])
    parser.add_argument("--workers", type=int, default=4)
    options = parser.parse_args()
    started = time.time()
    threshold = route_threshold()
    grid, bias = build_points(options.seed)
    tasks = [(point, options.toys, DESIGN["n_boot"], DESIGN["level"], threshold)
             for point in sorted(grid, key=lambda row: -row["events"])]
    with ProcessPoolExecutor(max_workers=options.workers) as pool:
        bias_rows = list(pool.map(bias_point, [(point, options.bias_toys) for point in bias]))
        grid_rows = sorted(pool.map(coverage_point, tasks), key=lambda row: row["index"])
    judge(grid_rows, bias_rows, DESIGN["level"])
    registered = (options.seed, options.toys, options.bias_toys) == (
        DESIGN["seed"], DESIGN["toys"], DESIGN["bias_toys"])
    head = subprocess.run(["git", "-C", str(PLUGIN), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    record = {"label": "synthetic toy study, no physics result", "registered_run": registered, "design": DESIGN,
              "seed": options.seed, "n_eff_route_threshold": threshold, "commit": head,
              "sha256": {"efficiency.py": file_hash(TOOL), "wp-d.md": file_hash(CARD),
                         "coverage_study.py": file_hash(Path(__file__).resolve())},
              "versions": {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": scipy.__version__},
              "seconds": round(time.time() - started, 1), "coverage": grid_rows, "bias": bias_rows}
    Path(options.out).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(f"{len(grid_rows)} coverage points, {len(bias_rows)} bias points, {record['seconds']} s -> {options.out}")


if __name__ == "__main__":
    main()
