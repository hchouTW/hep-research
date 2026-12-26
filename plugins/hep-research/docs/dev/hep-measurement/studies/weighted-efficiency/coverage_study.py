#!/usr/bin/env python3
"""Coverage of the intervals of hep-statistics efficiency.py `weighted` and `weighted-bootstrap` (synthetic toys).

Design, floors and criteria S1 to S4: docs/dev/hep-measurement/tasks/weighted-efficiency-coverage.md, repeated in DESIGN.
Every toy goes through the tool's functions with the routing and the warning of its contract.

Run one part:  coverage_study.py run --part I --parts N --out DIR [--toys T --seed S]
Join and judge: coverage_study.py judge --parts N --out DIR
"""
import argparse
import functools
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import scipy
from scipy import stats

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
TOOL = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
CONTRACT = PLUGIN / "contracts" / "tool_contracts" / "efficiency.json"
PLAN = PLUGIN / "docs" / "dev" / "hep-measurement" / "tasks" / "weighted-efficiency-coverage.md"

DESIGN = {"seed": 20261226, "toys": 10000, "n_boot": 2000, "levels": [0.6827, 0.95], "tolerance": 0.03,
          "events": [100, 300, 1000], "warned_share_large_weights": 0.5, "warned_share_quiet": 0.1, "exact_sigma": 4.0}
OPERATIONS = ("weighted", "weighted-bootstrap")


def load_tool():
    spec = importlib.util.spec_from_file_location("efficiency_tool", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def warning_threshold():
    operations = json.loads(CONTRACT.read_text(encoding="utf-8"))["operations"]
    found = {c["threshold"]["value"] for o in operations if o["operation_id"] in OPERATIONS
             for c in o["applicability"]["conditions"] if c["id"] == "rarer-outcome-effective-count"}
    if len(found) != 1:
        raise SystemExit(f"expected one threshold, found {found}")
    return found.pop()


def independent(name, group, efficiency, draw_weights):
    return {"name": name, "group": group, "efficiency": efficiency,
            "draw": lambda rng, n: (rng.random(n) < efficiency, draw_weights(rng, n))}


def through_x(name, group, draw_x, weight, success):
    """Weight and pass probability both depend on x; the target is E[w p]/E[w], by the midpoint rule in 400,000 cells."""
    x = draw_x((np.arange(400000) + 0.5) / 400000)
    target = float((weight(x) * success(x)).sum() / weight(x).sum())

    def draw(rng, n):
        x = draw_x(rng.random(n))
        return rng.random(n) < success(x), weight(x)
    return {"name": name, "group": group, "efficiency": target, "draw": draw}


def by_outcome(name, fail_weight, pass_weight, heavy_share, share):
    """Passing events weigh pass_weight; a share heavy_share of the failing ones weighs fail_weight, the others 1."""
    passing = share * pass_weight
    failing = (1 - share) * (heavy_share * fail_weight + 1 - heavy_share)

    def draw(rng, n):
        passed, heavy = rng.random(n) < share, rng.random(n) < heavy_share
        return passed, np.where(passed, float(pass_weight), np.where(heavy, float(fail_weight), 1.0))
    return {"name": name, "group": "large", "efficiency": passing / (passing + failing), "draw": draw}


def models():
    found = []
    for spread in (0.0, 0.5, 1.0, 2.0):
        for eff in (0.01, 0.05, 0.2, 0.5, 0.85, 0.99):
            draw = ((lambda rng, n: np.ones(n)) if spread == 0 else
                    (lambda rng, n, s=spread: rng.gamma(1 / s ** 2, s ** 2, n)))
            found.append(independent(f"gamma weights, spread {spread}, efficiency {eff}", "wp-d", eff, draw))
            found[-1]["unit_weights"] = spread == 0
    found.append(through_x("w = x^3, p = x", "wp-d", lambda u: u, lambda x: x ** 3, lambda x: x))
    found.append(through_x("spectrum", "wp-d", lambda u: 10.0 ** u, lambda x: x ** -1.7, lambda x: 0.2 + 0.7 * np.log10(x)))
    for c in (0.05, 0.3, 0.9):
        found.append(through_x(f"w = x^3, p = 1 - {c} x^2", "correlated", lambda u: u, lambda x: x ** 3,
                               lambda x, c=c: 1 - c * x ** 2))
    for c in (0.05, 0.3):
        found.append(through_x(f"w = x^4, p = {c} x^4", "correlated", lambda u: u, lambda x: x ** 4, lambda x, c=c: c * x ** 4))
    found.append(through_x("step at x = 0.9: w 1 to 10, p 0.99 to 0.5", "correlated", lambda u: u,
                           lambda x: np.where(x > 0.9, 10.0, 1.0), lambda x: np.where(x > 0.9, 0.5, 0.99)))
    found += [by_outcome("failing x10", 10, 1, 1.0, 0.97), by_outcome("half of failing x10", 10, 1, 0.5, 0.97),
              by_outcome("10% of failing x30", 30, 1, 0.1, 0.9), by_outcome("passing x10", 1, 10, 1.0, 0.05),
              by_outcome("5% of failing x100", 100, 1, 0.05, 0.8)]
    for eff in (0.05, 0.5):
        found.append(independent(f"log-normal weights, spread 3, efficiency {eff}", "large", eff,
                                 lambda rng, n: rng.lognormal(0.0, math.sqrt(math.log(10.0)), n)))
    for negative in (0.05, 0.15, 0.3):
        for eff in (0.05, 0.5, 0.9):
            found.append(independent(f"weights +-1, negative share {negative}, efficiency {eff}", "signed", eff,
                                     lambda rng, n, f=negative: np.where(rng.random(n) < f, -1.0, 1.0)))
    return found


def points():
    return [dict(model, events=n, index=3 * i + j) for i, model in enumerate(models())
            for j, n in enumerate(DESIGN["events"])]


def run_point(point, tool, toys, seed, limit):
    rng = np.random.default_rng(np.random.SeedSequence([seed, point["index"]]))
    target, levels = point["efficiency"], DESIGN["levels"]
    hits = {op: [0] * len(levels) for op in OPERATIONS}
    widths = {op: [0.0] * len(levels) for op in OPERATIONS}
    unwarned_hits = [0] * len(levels)
    warned = routed = undefined = 0
    for _ in range(toys):
        passed, weights = point["draw"](rng, point["events"])
        boot_seed = int(rng.integers(2 ** 31))
        if not weights.sum() > 0:
            undefined += 1  # the tool refuses the input: no interval, counted as not covering
            continue
        summary = tool.weighted_summary(passed, weights)
        warns = min(summary["n_eff_kish_pass"], summary["n_eff_kish_fail"]) < limit
        routes = not summary["all_weights_positive"]
        warned += warns
        routed += routes
        for i, level in enumerate(levels):
            boot = tool.weighted_bootstrap(passed, weights, level, DESIGN["n_boot"], boot_seed)["interval"]
            direct = boot if routes else tool.weighted(passed, weights, level)["interval"]
            for op, (low, high) in zip(OPERATIONS, (direct, boot)):
                hits[op][i] += low <= target <= high
                widths[op][i] += high - low
            unwarned_hits[i] += (not warns) and boot[0] <= target <= boot[1]
    row = {k: point[k] for k in ("index", "name", "group", "efficiency", "events")}
    row.update(unit_weights=point.get("unit_weights", False), toys=toys, undefined=undefined,
               warned_share=warned / toys, routed_share=routed / toys)
    for op in OPERATIONS:
        row[op] = [{"level": level, "coverage": hits[op][i] / toys, "mean_width": widths[op][i] / max(1, toys - undefined)}
                   for i, level in enumerate(levels)]
    row["bootstrap_hits_in_unwarned_toys"] = unwarned_hits
    return row


@functools.lru_cache(maxsize=None)
def exact_ends(n, level):
    return [stats.binomtest(k, n).proportion_ci(level, "exact") for k in range(n + 1)]


def exact_binomial_coverage(n, efficiency, level):
    """Clopper-Pearson summed over the binomial distribution, with the ends from scipy's exact interval."""
    return sum(float(stats.binom.pmf(k, n, efficiency)) for k, ends in enumerate(exact_ends(n, level))
               if ends.low <= efficiency <= ends.high)


def judge(rows):
    failures = {"S1": [], "S2": [], "S3": [], "S4": []}
    for row in rows:
        for i, level in enumerate(DESIGN["levels"]):
            floor = level - DESIGN["tolerance"]
            tag = {"index": row["index"], "name": row["name"], "events": row["events"], "level": level}
            direct, boot = (row[op][i]["coverage"] for op in OPERATIONS)
            if row["group"] in ("wp-d", "correlated") and direct < floor:
                failures["S1"].append(dict(tag, coverage=direct))
            if row["group"] == "large" and direct < floor and row["warned_share"] < DESIGN["warned_share_large_weights"]:
                failures["S2"].append(dict(tag, coverage=direct, warned_share=row["warned_share"]))
            if row["warned_share"] <= DESIGN["warned_share_quiet"] and boot < floor:
                failures["S3"].append(dict(tag, coverage=boot, warned_share=row["warned_share"]))
            if row["unit_weights"]:
                exact = exact_binomial_coverage(row["events"], row["efficiency"], level)
                row.setdefault("exact_coverage", []).append(exact)
                if abs(direct - exact) > DESIGN["exact_sigma"] * math.sqrt(exact * (1 - exact) / row["toys"]) + 1e-12:
                    failures["S4"].append(dict(tag, coverage=direct, exact=exact))
    return failures


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance():
    head = subprocess.run(["git", "-C", str(PLUGIN), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    return {"commit": head, "sha256": {p.name: digest(p) for p in (TOOL, CONTRACT, PLAN, Path(__file__).resolve())},
            "versions": {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": scipy.__version__}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "judge"))
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--parts", type=int, default=1)
    parser.add_argument("--out", required=True)
    parser.add_argument("--toys", type=int, default=DESIGN["toys"])
    parser.add_argument("--seed", type=int, default=DESIGN["seed"])
    options = parser.parse_args()
    folder = Path(options.out)
    if options.action == "run":
        folder.mkdir(parents=True, exist_ok=True)
        tool, limit, started = load_tool(), warning_threshold(), time.time()
        mine = [p for p in points() if p["index"] % options.parts == options.part]
        rows = [run_point(p, tool, options.toys, options.seed, limit) for p in mine]
        record = dict(provenance(), seed=options.seed, toys=options.toys, part=options.part, parts=options.parts,
                      seconds=round(time.time() - started, 1), rows=rows)
        (folder / f"part-{options.part:03d}.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
        print(f"part {options.part}: {len(rows)} points, {record['seconds']} s")
        return 0
    parts = [json.loads((folder / f"part-{i:03d}.json").read_text(encoding="utf-8")) for i in range(options.parts)]
    same = ("commit", "sha256", "versions", "seed", "toys", "parts")
    if any(part[key] != parts[0][key] for part in parts for key in same):
        raise SystemExit("the parts differ in code, versions, seed or toys")
    rows = sorted((row for part in parts for row in part["rows"]), key=lambda row: row["index"])
    if [row["index"] for row in rows] != list(range(len(points()))):
        raise SystemExit("points are missing or repeated")
    failures = judge(rows)
    registered = (parts[0]["seed"], parts[0]["toys"]) == (DESIGN["seed"], DESIGN["toys"])
    record = {"label": "synthetic toy study, no physics result", "registered_run": registered, "design": DESIGN,
              **{key: parts[0][key] for key in same[:5]}, "core_seconds": round(sum(p["seconds"] for p in parts), 1),
              "criteria": {key: "failed" if found else "passed" for key, found in failures.items()},
              "failures": failures, "points": rows}
    (folder / "coverage_result.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"registered_run": registered, "criteria": record["criteria"], "core_seconds": record["core_seconds"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
