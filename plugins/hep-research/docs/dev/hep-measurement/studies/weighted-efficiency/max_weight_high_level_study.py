#!/usr/bin/env python3
"""Coverage of efficiency.py `weighted --max-weight` above the level 0.95 (wider of two gamma limits), synthetic events.

Design, points and criteria H1 to H5: docs/dev/hep-measurement/tasks/weighted-efficiency-max-weight-high-level.md, repeated in
DESIGN. An end misses the truth where the tool's own probability at the truth is below the tail; the limit itself is computed at
every crossing as a check.

Run one part:   max_weight_high_level_study.py run --part I --parts N --out DIR [--toys T --seed S --sets ABCD --stride K]
Join and judge: max_weight_high_level_study.py judge --parts N --out DIR
"""
import argparse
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
HERE = Path(__file__).resolve()
PLUGIN = HERE.parents[5]
TOOL = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
PLAN = PLUGIN / "docs" / "dev" / "hep-measurement" / "tasks" / "weighted-efficiency-max-weight-high-level.md"
FIRST = HERE.with_name("max_weight_study.py")

DESIGN = {"seed": 20261229, "toys": 200000, "judged": [0.97, 0.99, 0.9973], "control": [0.6827, 0.95], "excess": 1.02,
          "allowance_sigma": 3.0, "events": [30, 150, 700, 3000], "large_events": [10 ** 4, 10 ** 5, 10 ** 6, 10 ** 7, 10 ** 8],
          "weight_powers": [0.4, 0.5, 0.6, 0.7], "rare_means": [0.5, 1, 2, 3, 3.7, 4.2, 4.7, 5.3, 6.6, 8, 10, 15],
          "light_efficiencies": [0.1, 0.5, 0.9, 0.99], "left_out": 1e-10, "sum_tolerance": 1e-8, "control_points": 20,
          "rise_checks": 5, "bit_checks": 200}
LEVELS = DESIGN["control"] + DESIGN["judged"]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


first = load(FIRST, "first_max_weight_study")
tool = load(TOOL, "efficiency_tool")


# Cells of a population: (probability, weight, passes).
def cells_of_first_models():
    """The 26 models of the first study with one or two weights, by name, as cells."""
    found = {f"unit weights, efficiency {e}": [(e, 1, True), (1 - e, 1, False)] for e in (0.03, 0.4, 0.9)}

    def by_outcome(fail_weight, pass_weight, heavy_share, share):
        return [(share, pass_weight, True), ((1 - share) * (1 - heavy_share), 1, False), ((1 - share) * heavy_share, fail_weight, False)]
    found.update({"failing x10": by_outcome(10, 1, 1.0, 0.97), "half of failing x10": by_outcome(10, 1, 0.5, 0.97),
                  "10% of failing x30": by_outcome(30, 1, 0.1, 0.9), "passing x10": [(0.05, 10, True), (0.95, 1, False)],
                  "5% of failing x100": by_outcome(100, 1, 0.05, 0.8)})

    def two(rare, heavy, light_pass, heavy_pass):
        return [((1 - rare) * light_pass, 1, True), ((1 - rare) * (1 - light_pass), 1, False),
                (rare * heavy_pass, heavy, True), (rare * (1 - heavy_pass), heavy, False)]
    for rare in (0.002, 0.007, 0.03):
        for heavy in (20, 60, 250):
            found[f"class {rare} x{heavy} always fails, others pass 0.9"] = two(rare, heavy, 0.9, 0.0)
        for heavy in (20, 250):
            found[f"class {rare} x{heavy} passes 0.8, others 0.05"] = two(rare, heavy, 0.05, 0.8)
    for e in (0.1, 0.5, 0.95):
        found[f"class 0.01 x40, efficiency {e} in both"] = two(0.01, 40, e, e)
    return found


def large_populations(n, power, mean):
    heavy, rare = float(n) ** power, mean / n
    for e in DESIGN["light_efficiencies"]:
        yield f"light pass {e}, rare fail", [((1 - rare) * e, 1.0, True), ((1 - rare) * (1 - e), 1.0, False), (rare, heavy, False)]
        yield f"light pass {e}, rare pass 0.5", [((1 - rare) * e, 1.0, True), ((1 - rare) * (1 - e), 1.0, False),
                                                 (rare / 2, heavy, True), (rare / 2, heavy, False)]
    yield "heavy pass 0.8, light fail 0.2, rare heavy fail", [((1 - rare) * 0.8, heavy, True), ((1 - rare) * 0.2, 1.0, False), (rare, heavy, False)]


def points():
    listed, cells = [], cells_of_first_models()
    for model in first.models():
        for n in DESIGN["events"]:
            known = cells.get(model["name"])
            listed.append({"set": "A" if known else "B", "name": model["name"], "events": n, "top": model["top"],
                           **({"cells": known} if known else {"model": model})})
    for old in first.points():
        if old["kind"] == "exact":
            listed.append({"set": "C", "name": f"weights {old['weights']}", "events": old["events"], "weights": old["weights"]})
    for n in DESIGN["large_events"]:
        for power in DESIGN["weight_powers"]:
            for mean in DESIGN["rare_means"]:
                for name, cells_here in large_populations(n, power, mean):
                    listed.append({"set": "D", "name": f"{name}, W = n^{power}, mean {mean}", "events": n, "top": float(n) ** power,
                                   "cells": cells_here})
    return [dict(point, index=i) for i, point in enumerate(listed)]


def end_probabilities(own, other, truth):
    """(plain, shifted) probability that the share of `own` is below `truth`; own and other are (sum of weights, sum of squares)
    in units of the largest weight. The end misses where both are below the tail. The shifted one is left out (None) where the
    plain one is above every judged tail, because it cannot matter there."""
    (y1, v1), (y2, v2) = own, other
    if y1 <= 0:
        return 1.0, 1.0
    shape1, ratio = y1 * y1 / v1, truth / (1 - truth) / y1
    plain = float(stats.f.cdf(ratio * (y2 + 1), 2 * shape1, 2 * (y2 + 1) ** 2 / (v2 + 1)))
    if plain >= (1 - min(LEVELS)) / 2 or y2 - v2 <= 1e-12 * y2:
        return plain, plain
    return plain, tool._shifted_below(shape1, max(y2 - v2, 0.0), v2 + 1)(ratio)


def misses(probabilities, level, shifted):
    plain, wider = probabilities
    return plain < (1 - level) / 2 and (not shifted or wider < (1 - level) / 2)


def variants():
    """(level, with the shifted gamma): every level with both, so that the control level 0.95 can be reported with both."""
    return [(level, shifted) for level in LEVELS for shifted in (False, True)]


def rare_numbers(n, chances):
    """Numbers of the rare cells and their multinomial probability; outcomes outside a central range are left out."""
    ranges = []
    for q in chances:
        ranges.append(range(int(stats.binom.ppf(1e-13, n, q)), int(stats.binom.isf(1e-13, n, q)) + 1))
    if not chances:
        yield (), 1.0
        return
    for a in ranges[0]:
        pa = float(stats.binom.pmf(a, n, chances[0]))
        if len(chances) == 1:
            yield (a,), pa
            continue
        for b in ranges[1]:
            if a + b <= n:
                yield (a, b), pa * float(stats.binom.pmf(b, n - a, chances[1] / (1 - chances[0])))


def run_cells(point, rng):
    n, top = point["events"], point["top"]
    cells = [(q, w / top, passes) for q, w, passes in point["cells"] if q > 0]
    truth = sum(q * u for q, u, passes in cells if passes) / sum(q * u for q, u, _ in cells)
    # The bulk: the largest passing and the largest failing cell; their split is summed by a binomial tail.
    up = max((c for c in cells if c[2]), key=lambda c: c[0])
    down = max((c for c in cells if not c[2]), key=lambda c: c[0])
    rare = [c for c in cells if c is not up and c is not down]
    split = up[0] / (up[0] + down[0])
    below, above = {v: 0.0 for v in variants()}, {v: 0.0 for v in variants()}
    total = left_out = 0.0
    falls = wrong_side = 0
    for numbers, chance in rare_numbers(n, [c[0] for c in rare]):
        total += chance
        if chance < DESIGN["left_out"] / 1000:
            left_out += chance
            continue
        light = n - sum(numbers)
        base = {side: (sum(m * c[1] for m, c in zip(numbers, rare) if c[2] is side),
                       sum(m * c[1] ** 2 for m, c in zip(numbers, rare) if c[2] is side)) for side in (True, False)}

        def sums(k):
            return ((base[True][0] + k * up[1], base[True][1] + k * up[1] ** 2),
                    (base[False][0] + (light - k) * down[1], base[False][1] + (light - k) * down[1] ** 2))
        store = {}

        def probabilities(k, lower):
            if (k, lower) not in store:
                passing, failing = sums(k)
                store[k, lower] = (end_probabilities(passing, failing, truth) if lower else
                                   end_probabilities(failing, passing, 1 - truth))
            return store[k, lower]
        start = int(stats.binom.ppf(1e-13, light, split)), int(stats.binom.isf(1e-13, light, split))
        for variant in variants():
            for lower in (True, False):
                # The lower end misses from some number of passing events on, the upper end up to some number.
                a, b = start[0] - 1, start[1] + 1
                while b - a > 1:
                    k = (a + b) // 2
                    if misses(probabilities(k, lower), *variant) == lower:
                        b = k
                    else:
                        a = k
                if lower:
                    below[variant] += chance * float(stats.binom.sf(b - 1, light, split))
                else:
                    above[variant] += chance * float(stats.binom.cdf(a, light, split))
                if chance > 1e-3:
                    for k in (a, b):
                        if start[0] <= k <= start[1]:
                            wrong_side += not limit_agrees(sums(k), truth, lower, variant, misses(probabilities(k, lower), *variant))
        if chance > 1e-3:
            for k in rng.integers(start[0], start[1] + 1, DESIGN["rise_checks"]):
                k = int(k)
                if k < light:
                    tail = (1 - DESIGN["judged"][1]) / 2
                    now, then = (limits(sums(j), tail, True) for j in (k, k + 1))
                    falls += then[0] < now[0] * (1 - 1e-9) or then[1] < now[1] - 1e-9 * (1 - now[1] + 1e-300) - 1e-15
    rows = [{"level": level, "wider": shifted, "below": below[level, shifted] + left_out, "above": above[level, shifted] + left_out,
             "two_sided": below[level, shifted] + above[level, shifted] + left_out} for level, shifted in variants()]
    return {"truth": truth, "misses": rows, "error_of_total": abs(total - 1), "left_out": left_out, "falls": int(falls),
            "wrong_side": int(wrong_side)}


def limits(sums, tail, shifted):
    (y_pass, v_pass), (y_fail, v_fail) = sums

    def shape(y, v):
        return y * y / v if v > 0 else 0.0
    return (tool._max_weight_low(y_pass, shape(y_pass, v_pass), y_fail, v_fail, tail, shifted),
            1 - tool._max_weight_low(y_fail, shape(y_fail, v_fail), y_pass, v_pass, tail, shifted))


def limit_agrees(sums, truth, lower, variant, missed):
    """The limit from the solver is beyond the truth exactly where the probability says so, within the rounding of the limit."""
    end = limits(sums, (1 - variant[0]) / 2, variant[1])[0 if lower else 1]
    gap = (end - truth) if lower else (truth - end)
    return (gap > 0) == missed or abs(gap) < 1e-9 * min(truth, 1 - truth)


def run_toys(point, toys, seed):
    model, n = point["model"], point["events"]
    rng = np.random.default_rng(np.random.SeedSequence([seed, point["index"]]))
    truth, top = model["efficiency"], point["top"]
    below, above, both = ({v: 0 for v in variants()} for _ in range(3))
    differing = wrong_side = 0
    widths = {level: [0.0, 0.0] for level in DESIGN["judged"]}
    for toy in range(toys):
        passed, weights = model["draw"](rng, n)
        u = weights / top
        square = u * u
        passing, failing = (float(u[passed].sum()), float(square[passed].sum())), (float(u[~passed].sum()), float(square[~passed].sum()))
        low, high = end_probabilities(passing, failing, truth), end_probabilities(failing, passing, 1 - truth)
        for variant in variants():
            a, b = misses(low, *variant), misses(high, *variant)
            below[variant] += a
            above[variant] += b
            both[variant] += a or b
        if toy < DESIGN["bit_checks"]:
            for level in DESIGN["control"]:
                differing += (tool.gamma_max_weight(passed, weights, level, top) !=
                              tool.gamma_max_weight(passed, weights, level, top, shifted=False))
            for level in DESIGN["judged"]:
                ends = {s: tool.gamma_max_weight(passed, weights, level, top, shifted=s) for s in (False, True)}
                wrong_side += (ends[True][0] > truth) != misses(low, level, True) or (ends[True][1] < truth) != misses(high, level, True)
                for i, s in enumerate((False, True)):
                    widths[level][i] += ends[s][1] - ends[s][0]
    rows = [{"level": level, "wider": s, "below": below[level, s] / toys, "above": above[level, s] / toys,
             "two_sided": both[level, s] / toys} for level, s in variants()]
    return {"truth": truth, "misses": rows, "toys": toys, "differing": int(differing), "wrong_side": int(wrong_side),
            "width_ratio": {str(level): w[1] / w[0] for level, w in widths.items()}}


def run_enumeration(point, seed):
    """All outcomes of few events, for seeded sets of class probabilities (as in the first study, another seed)."""
    rng = np.random.default_rng(np.random.SeedSequence([seed, point["index"]]))
    weights, n, sets = np.array(point["weights"]), point["events"], first.DESIGN["exact_sets"]
    cells, top = 2 * len(weights), float(weights.max())
    chances = np.vstack([rng.dirichlet(np.full(cells, 0.25), sets // 2), rng.dirichlet(np.ones(cells), sets - sets // 2)])
    chances = np.maximum(chances, 1e-12)
    chances /= chances.sum(axis=1, keepdims=True)
    cell_weights, cell_passes = np.repeat(weights, 2), np.tile([True, False], len(weights))
    truth = (chances * cell_weights * cell_passes).sum(axis=1) / (chances * cell_weights).sum(axis=1)
    total, differing = np.zeros(sets), 0
    below, above = ({v: np.zeros(sets) for v in variants()} for _ in range(2))
    for numbers in first.outcomes(n, cells):
        ways = math.lgamma(n + 1) - sum(math.lgamma(m + 1) for m in numbers)
        chance = np.exp(ways + np.log(chances) @ np.array(numbers, dtype=float))
        total += chance
        passed, events = np.repeat(cell_passes, numbers), np.repeat(cell_weights, numbers)
        for level, s in variants():
            low, high = tool.gamma_max_weight(passed, events, level, top, shifted=s)
            below[level, s] += chance * (truth < low - 1e-12)
            above[level, s] += chance * (truth > high + 1e-12)
            if level in DESIGN["control"] and not s:
                differing += (low, high) != tool.gamma_max_weight(passed, events, level, top)
    rows = []
    for level, s in variants():
        both = below[level, s] + above[level, s]
        rows.append({"level": level, "wider": s, "below": float(below[level, s].max()), "above": float(above[level, s].max()),
                     "two_sided": float(both.max())})
    return {"sets": sets, "misses": rows, "error_of_total": float(np.abs(total - 1).max()), "differing": int(differing)}


def typical_width(point):
    """Width ratio of the wider to the present interval at the expected numbers of events (sets A and D)."""
    top = point["top"]
    numbers = [(q * point["events"], w / top, passes) for q, w, passes in point["cells"]]
    sums = tuple((sum(m * u for m, u, p in numbers if p is side), sum(m * u * u for m, u, p in numbers if p is side)) for side in (True, False))
    found = {}
    for level in DESIGN["judged"]:
        plain, wider = (limits(sums, (1 - level) / 2, s) for s in (False, True))
        found[str(level)] = (wider[1] - wider[0]) / (plain[1] - plain[0])
    return found


def allowance(limit, row):
    return DESIGN["allowance_sigma"] * math.sqrt(limit * (1 - limit) / row["toys"]) if "toys" in row else 0.0


def judge(rows):
    failures = {key: [] for key in ("H1", "H2", "H3", "H4", "H5")}
    between = {str(level): 0 for level in DESIGN["judged"]}
    low_present = {level: 0 for level in DESIGN["judged"]}
    for row in rows:
        tag = {key: row[key] for key in ("index", "set", "name", "events")}
        for m in row["misses"]:
            level = m["level"]
            if level not in DESIGN["judged"]:
                continue
            nominal = 1 - level
            limit = DESIGN["excess"] * nominal
            if not m["wider"]:
                low_present[level] += row["set"] == "D" and m["two_sided"] > limit
                continue
            if m["two_sided"] > limit + allowance(limit, row):
                failures["H1"].append(dict(tag, **m))
            between[str(level)] += nominal < m["two_sided"] <= limit
            for end in ("below", "above"):
                if m[end] > limit / 2 + allowance(limit / 2, row):
                    failures["H2"].append(dict(tag, end=end, **m))
        if row.get("differing", 0):
            failures["H3"].append(dict(tag, differing=row["differing"]))
        if row.get("error_of_total", 0.0) > DESIGN["sum_tolerance"] or row.get("falls", 0) or row.get("wrong_side", 0):
            failures["H4"].append(dict(tag, **{k: row.get(k) for k in ("error_of_total", "falls", "wrong_side")}))
    for level in (0.99, 0.9973):
        if low_present[level] < DESIGN["control_points"]:
            failures["H5"].append({"level": level, "points": int(low_present[level])})
    valid = not (failures["H3"] or failures["H4"] or failures["H5"])
    opened = 0.95
    for level in DESIGN["judged"]:
        if not valid or any(f["level"] == level for f in failures["H1"]):
            break
        opened = level
    summary = {"valid": valid, "highest_level_opened": opened, "points_between_nominal_and_factor": between,
               "points_where_the_present_method_fails": {str(k): int(v) for k, v in low_present.items()}}
    largest = []
    for level, s in variants():
        for end in ("two_sided", "below", "above"):
            for sets in ("AC", "B", "D"):
                chosen = [(m[end], row["index"]) for row in rows if row["set"] in sets for m in row["misses"] if (m["level"], m["wider"]) == (level, s)]
                if chosen:
                    worst = max(chosen)
                    largest.append({"level": level, "wider": s, "miss": end, "sets": sets, "largest": worst[0], "index": worst[1]})
    summary["largest_misses"] = largest
    ratios = {}
    for row in rows:
        for level, value in row.get("width_ratio", {}).items():
            ratios.setdefault((level, row["events"]), []).append(value)
    summary["width_ratio"] = [{"level": level, "events": n, "median": float(np.median(v)), "largest": float(max(v))} for (level, n), v in sorted(ratios.items())]
    return failures, summary


def provenance():
    head = subprocess.run(["git", "-C", str(PLUGIN), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    return {"commit": head, "sha256": {p.name: first.earlier.digest(p) for p in (TOOL, PLAN, FIRST, HERE)},
            "versions": {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": scipy.__version__}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "judge"))
    parser.add_argument("--part", type=int, default=0)
    parser.add_argument("--parts", type=int, default=1)
    parser.add_argument("--out", required=True)
    parser.add_argument("--toys", type=int, default=DESIGN["toys"])
    parser.add_argument("--seed", type=int, default=DESIGN["seed"])
    parser.add_argument("--sets", default="ABCD", help="smoke tests: only these sets")
    parser.add_argument("--stride", type=int, default=1, help="smoke tests: only every K-th of the chosen points")
    options = parser.parse_args()
    folder = Path(options.out)
    settings = {"seed": options.seed, "toys": options.toys, "parts": options.parts, "sets": options.sets, "stride": options.stride}
    if options.action == "run":
        folder.mkdir(parents=True, exist_ok=True)
        started, rows = time.time(), []
        chosen = [p for p in points() if p["set"] in options.sets][::options.stride]
        for point in chosen[options.part::options.parts]:
            began = time.time()
            row = {key: point[key] for key in ("index", "set", "name", "events")}
            if point["set"] == "B":
                row.update(run_toys(point, options.toys, options.seed))
            elif point["set"] == "C":
                row.update(run_enumeration(point, options.seed))
            else:
                row.update(run_cells(point, np.random.default_rng([options.seed, point["index"]])), width_ratio=typical_width(point))
            rows.append(dict(row, seconds=round(time.time() - began, 2)))
        record = dict(provenance(), settings=settings, part=options.part, seconds=round(time.time() - started, 1), rows=rows)
        (folder / f"part-{options.part:03d}.json").write_text(json.dumps(record) + "\n", encoding="utf-8")
        print(f"part {options.part}: {len(rows)} points, {record['seconds']} s, longest {max((r['seconds'] for r in rows), default=0)} s")
        return 0
    parts = [json.loads((folder / f"part-{i:03d}.json").read_text(encoding="utf-8")) for i in range(options.parts)]
    same = ("commit", "sha256", "versions", "settings")
    if any(part[key] != parts[0][key] for part in parts for key in same):
        raise SystemExit("the parts differ in code, versions or settings")
    rows = sorted((row for part in parts for row in part["rows"]), key=lambda row: row["index"])
    registered = parts[0]["settings"] == {"seed": DESIGN["seed"], "toys": DESIGN["toys"], "parts": options.parts, "sets": "ABCD", "stride": 1}
    if registered and [row["index"] for row in rows] != list(range(len(points()))):
        raise SystemExit("points are missing or repeated")
    failures, summary = judge(rows)
    record = {"label": "synthetic coverage study, no physics result", "registered_run": registered, "design": DESIGN,
              **{key: parts[0][key] for key in same}, "core_seconds": round(sum(p["seconds"] for p in parts), 1),
              "criteria": {key: "failed" if found else "passed" for key, found in failures.items()}, "summary": summary,
              "failures": failures, "points": rows}
    (folder / "max_weight_high_level_result.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: record[key] for key in ("registered_run", "criteria", "core_seconds")} |
                     {key: summary[key] for key in ("valid", "highest_level_opened")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
