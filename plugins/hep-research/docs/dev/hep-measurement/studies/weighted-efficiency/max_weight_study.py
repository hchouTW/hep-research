#!/usr/bin/env python3
"""Coverage of efficiency.py `weighted --max-weight` (method gamma-max-weight) on synthetic events.

Design, floors and criteria M1 to M6: docs/dev/hep-measurement/tasks/weighted-efficiency-max-weight.md, repeated in DESIGN.
Two kinds of points: toys (the tool's functions, one call per toy) and exact sums over all outcomes of few events.

Run one part:   max_weight_study.py run --part I --parts N --out DIR [--toys T --seed S]
Join and judge: max_weight_study.py judge --parts N --out DIR
"""
import argparse
import importlib.util
import itertools
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import scipy

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve()
PLUGIN = HERE.parents[5]
TOOL = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
PLAN = PLUGIN / "docs" / "dev" / "hep-measurement" / "tasks" / "weighted-efficiency-max-weight.md"
EARLIER = HERE.with_name("coverage_study.py")

DESIGN = {"seed": 20261228, "toys": 20000, "levels": [0.6827, 0.95], "tolerance": 0.01, "events": [30, 150, 700, 3000],
          "declared_factors": [1.0, 3.0, 0.5], "judged_factors": [1.0, 3.0], "width_events": 700, "width_ratio": 1.5,
          "control_gap": 0.05, "control_points": 3, "exact_sigma": 4.0, "exact_sets": 60, "exact_two_weights": [12, 25],
          "exact_three_weights": 9}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


earlier = load(EARLIER, "earlier_coverage_study")


def by_class(name, group, classes):
    """classes: (probability, weight, pass probability) per class of events."""
    chance = np.cumsum([c[0] for c in classes])
    weight, success = (np.array([c[i] for c in classes], dtype=float) for i in (1, 2))
    share = np.array([c[0] for c in classes])
    target = float((share * weight * success).sum() / (share * weight).sum())

    def draw(rng, n):
        kind = np.minimum(np.searchsorted(chance, rng.random(n), side="right"), len(classes) - 1)
        return rng.random(n) < success[kind], weight[kind]
    return {"name": name, "group": group, "efficiency": target, "draw": draw, "top": float(weight.max())}


def bounded(model, top):
    return dict(model, top=float(top))


def pareto(index, top):
    """Weights from 1 to top with density w^-(index + 1)."""
    return lambda rng, n: (1 - rng.random(n) * (1 - top ** -index)) ** (-1 / index)


def models():
    found = [by_class(f"unit weights, efficiency {e}", "unit", [(1.0, 1, e)]) for e in (0.03, 0.4, 0.9)]
    # The five models with rare large weights of the earlier study: used for the choice of the method.
    found += [bounded(earlier.by_outcome(*args), top) for args, top in (
        (("failing x10", 10, 1, 1.0, 0.97), 10), (("half of failing x10", 10, 1, 0.5, 0.97), 10),
        (("10% of failing x30", 30, 1, 0.1, 0.9), 30), (("passing x10", 1, 10, 1.0, 0.05), 10),
        (("5% of failing x100", 100, 1, 0.05, 0.8), 100))]
    # Models below were not looked at before the freeze.
    for rare, heavy in itertools.product((0.002, 0.007, 0.03), (20, 60, 250)):
        found.append(by_class(f"class {rare} x{heavy} always fails, others pass 0.9", "rare", [(1 - rare, 1, 0.9), (rare, heavy, 0.0)]))
    for rare, heavy in itertools.product((0.002, 0.007, 0.03), (20, 250)):
        found.append(by_class(f"class {rare} x{heavy} passes 0.8, others 0.05", "rare", [(1 - rare, 1, 0.05), (rare, heavy, 0.8)]))
    for eff in (0.1, 0.5, 0.95):
        found.append(by_class(f"class 0.01 x40, efficiency {eff} in both", "rare", [(0.99, 1, eff), (0.01, 40, eff)]))
    found.append(by_class("weights 1, 7, 60", "spread", [(0.9, 1, 0.8), (0.08, 7, 0.5), (0.02, 60, 0.3)]))
    found.append(by_class("weights 1, 0.1, 0.01", "spread", [(0.05, 1, 0.3), (0.25, 0.1, 0.6), (0.7, 0.01, 0.9)]))
    for eff in (0.05, 0.5, 0.95):
        found.append(bounded(earlier.independent(f"power-law weights 1 to 300, efficiency {eff}", "spread", eff, pareto(1.5, 300.0)), 300))
        found.append(bounded(earlier.independent(f"uniform weights 0 to 2, efficiency {eff}", "spread", eff,
                                                 lambda rng, n: 2 * (1 - rng.random(n))), 2))
    for name, success in (("p = x", lambda x: x), ("p = 1 - x", lambda x: 1 - x), ("p = 0.98 - 0.9 (x < 0.1)", lambda x: np.where(x < 0.1, 0.08, 0.98))):
        found.append(bounded(earlier.through_x(f"w = x^-2, x 0.05 to 1, {name}", "spread", lambda u: 0.05 + 0.95 * u,
                                               lambda x: x ** -2.0, success), 400.0000001))
    return found


def points():
    listed = [dict(model, kind="toys", events=n) for model in models() for n in DESIGN["events"]]
    for n in DESIGN["exact_two_weights"]:
        listed += [{"kind": "exact", "events": n, "weights": [1.0, heavy]} for heavy in (3.0, 20.0, 200.0)]
    listed.append({"kind": "exact", "events": DESIGN["exact_three_weights"], "weights": [1.0, 6.0, 80.0]})
    return [dict(point, index=i) for i, point in enumerate(listed)]


def run_toys(point, tool, toys, seed):
    rng = np.random.default_rng(np.random.SeedSequence([seed, point["index"]]))
    target, levels = point["efficiency"], DESIGN["levels"]
    names = ["default"] + [f"declared x{f:g}" for f in DESIGN["declared_factors"]]
    hits = {name: [0] * len(levels) for name in names}
    widths = {name: [0.0] * len(levels) for name in names}
    refused = 0
    for _ in range(toys):
        passed, weights = point["draw"](rng, point["events"])
        largest = float(weights.max())
        for name, factor in zip(names, [None] + DESIGN["declared_factors"]):
            top = None if factor is None else factor * point["top"]
            if top is not None and top < largest:
                if factor >= 1:
                    raise SystemExit(f"point {point['index']}: a weight above the declared maximum")
                refused += 1  # the tool refuses a declared maximum below a weight of the sample
                continue
            for i, level in enumerate(levels):
                low, high = tool.weighted(passed, weights, level, max_weight=top)["interval"]
                hits[name][i] += low <= target <= high
                widths[name][i] += high - low
    row = {k: point[k] for k in ("index", "kind", "name", "group", "efficiency", "events", "top")}
    row.update(toys=toys, refused_understated=refused)
    for name in names:
        given = toys - refused if name == "declared x0.5" else toys
        row[name] = [{"level": level, "coverage": hits[name][i] / given if given else None,
                      "mean_width": widths[name][i] / given if given else None} for i, level in enumerate(levels)]
    return row


def outcomes(events, cells):
    """All ways to put `events` events into `cells` cells."""
    if cells == 1:
        yield (events,)
        return
    for first in range(events + 1):
        for rest in outcomes(events - first, cells - 1):
            yield (first, *rest)


def run_exact(point, tool, seed):
    """Cells: passing and failing events of each weight. Class probabilities: seeded Dirichlet draws, half of them sparse."""
    rng = np.random.default_rng(np.random.SeedSequence([seed, point["index"]]))
    weights, n, sets = np.array(point["weights"]), point["events"], DESIGN["exact_sets"]
    cells = 2 * len(weights)
    chances = np.vstack([rng.dirichlet(np.full(cells, 0.25), sets // 2), rng.dirichlet(np.ones(cells), sets - sets // 2)])
    chances = np.maximum(chances, 1e-12)
    chances /= chances.sum(axis=1, keepdims=True)
    cell_weights, cell_passes = np.repeat(weights, 2), np.tile([True, False], len(weights))
    targets = (chances * cell_weights * cell_passes).sum(axis=1) / (chances * cell_weights).sum(axis=1)
    total = np.zeros(sets)
    cover = {name: np.zeros((len(DESIGN["levels"]), sets)) for name in ("default", "declared x1")}
    for numbers in outcomes(n, cells):
        ways = math.lgamma(n + 1) - sum(math.lgamma(m + 1) for m in numbers)
        chance = np.exp(ways + np.log(chances) @ np.array(numbers, dtype=float))
        total += chance
        passed, events = np.repeat(cell_passes, numbers), np.repeat(cell_weights, numbers)
        for name, top in (("default", None), ("declared x1", float(weights.max()))):
            for i, level in enumerate(DESIGN["levels"]):
                low, high = tool.weighted(passed, events, level, max_weight=top)["interval"]
                cover[name][i] += chance * ((low <= targets) & (targets <= high))
    row = {k: point[k] for k in ("index", "kind", "events", "weights")}
    row.update(sets=sets, largest_error_of_total=float(np.abs(total - 1).max()))
    for name, values in cover.items():
        row[name] = [{"level": level, "lowest": float(values[i].min()), "mean": float(values[i].mean()),
                      "sets_below_level": int((values[i] < level - 1e-9).sum()),
                      "class_probabilities_of_lowest": chances[values[i].argmin()].tolist()}
                     for i, level in enumerate(DESIGN["levels"])]
    return row


def judge(rows):
    failures = {f"M{i}": [] for i in range(1, 7)}
    toys = [row for row in rows if row["kind"] == "toys"]
    for i, level in enumerate(DESIGN["levels"]):
        floor = level - DESIGN["tolerance"]
        for row in toys:
            tag = {"index": row["index"], "name": row["name"], "events": row["events"], "level": level}
            for key, factor in (("M1", "declared x1"), ("M2", "declared x3")):
                if row[factor][i]["coverage"] < floor:
                    failures[key].append(dict(tag, coverage=row[factor][i]["coverage"]))
            if row["group"] == "unit":
                exact = earlier.exact_binomial_coverage(row["events"], row["efficiency"], level)
                row.setdefault("exact_coverage", []).append(exact)
                error = math.sqrt(exact * (1 - exact) / row["toys"])
                if abs(row["declared x1"][i]["coverage"] - exact) > DESIGN["exact_sigma"] * error + 1e-12:
                    failures["M5"].append(dict(tag, coverage=row["declared x1"][i]["coverage"], exact=exact))
        ratios = [row["declared x1"][i]["mean_width"] / row["default"][i]["mean_width"] for row in toys
                  if row["events"] >= DESIGN["width_events"] and row["group"] != "unit"]
        if np.median(ratios) > DESIGN["width_ratio"]:
            failures["M4"].append({"level": level, "median_ratio": float(np.median(ratios))})
        low = sum(row["default"][i]["coverage"] < level - DESIGN["control_gap"] for row in toys if row["group"] == "rare")
        if low < DESIGN["control_points"]:
            failures["M6"].append({"level": level, "points_with_low_default": int(low)})
        for row in rows:
            if row["kind"] == "exact" and (row["declared x1"][i]["lowest"] < floor or row["largest_error_of_total"] > 1e-9):
                failures["M3"].append({"index": row["index"], "level": level, "lowest": row["declared x1"][i]["lowest"]})
    return failures


def provenance():
    head = subprocess.run(["git", "-C", str(PLUGIN), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    return {"commit": head, "sha256": {p.name: earlier.digest(p) for p in (TOOL, PLAN, EARLIER, HERE)},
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
        tool, started, rows = load(TOOL, "efficiency_tool"), time.time(), []
        for point in points():
            if point["index"] % options.parts != options.part:
                continue
            began = time.time()
            rows.append(run_exact(point, tool, options.seed) if point["kind"] == "exact" else
                        run_toys(point, tool, options.toys, options.seed))
            rows[-1]["seconds"] = round(time.time() - began, 2)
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
    (folder / "max_weight_result.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"registered_run": registered, "criteria": record["criteria"], "core_seconds": record["core_seconds"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
