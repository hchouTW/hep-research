"""Toys of the intervals and verdicts of compare_quantized_scores.py (card, rows U1 to U4, V1, V2).
Usage: interval_toys.py PLUGIN_ROOT OUT.json BASE_SEED TASK TASKS SCALE   (task i: seed BASE_SEED + i; SCALE 1 = the numbers of the card)
       interval_toys.py --add OUT.json...   adds the counts of all tasks and applies the limits of the card"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

LEVEL, Z = 0.95, 1.6448536269514722
CASES = {  # events, standard deviation of the score noise, spread of the weights, rows per group
    "about 200 migrated": (5000, 0.05, False, 1), "about 200 migrated, weights": (5000, 0.05, True, 1),
    "about 200 migrated, weights, groups": (5000, 0.05, True, 3), "about 5 migrated": (500, 0.0125, False, 1),
    "about 2 migrated": (500, 0.005, False, 1), "about 0.5 migrated": (500, 0.00125, False, 1), "about 5 migrated, weights": (500, 0.0125, True, 1)}


def model_scores(rng, events, noise, shift):
    """Reference uniform; quantized = reference + Gaussian noise + shift: the true change at the cut 0.5 is the shift."""
    reference = rng.random(events)
    return reference, reference + rng.normal(shift, noise, events)


def event_table(tool, rng, case, shift):
    events, noise, spread, rows = CASES[case]
    reference, quantized = model_scores(rng, events, noise, shift)
    weight = rng.exponential(1.0, events) * rng.choice([1.0, 1.0, 1.0, 1.0, -0.5], events) if spread else np.ones(events)
    table = {"class": np.zeros(events * rows, dtype=int), "weight": np.repeat(weight, rows), "bin": np.zeros(events * rows, dtype=int),
             "unit": np.repeat(np.arange(events), rows) if rows > 1 else None,
             "reference": np.repeat(reference, rows), "quantized": np.repeat(quantized, rows)}
    return table


def fixed_cuts(tool, rng, toys, counts):
    for case, (events, noise, _, _) in CASES.items():
        shift = noise / 5
        for _ in range(toys):
            table = event_table(tool, rng, case, shift)
            before, after = table["reference"] >= 0.5, table["quantized"] >= 0.5
            cell = tool.Cell(table, np.arange(len(before)), before, after)
            value = cell.values()["efficiency_change"]
            low, high = cell.limits("efficiency_change", LEVEL, None)
            row = counts[case]
            one = table["weight"] if table["unit"] is None else np.bincount(table["unit"], weights=table["weight"])
            b, a = (np.average(v, weights=table["weight"]) for v in (before, after))
            separate = math.sqrt((b * (1 - b) + a * (1 - a)) * (one ** 2).sum()) / abs(one.sum())
            for name, add in (("toys", 1), ("sum", value), ("squares", value ** 2), ("half", (high - low) / 2 / Z), ("separate", separate),
                              ("covers", low <= shift <= high), ("below", high < shift), ("above", low > shift)):
                row[name] += float(add)


def chosen_cuts(tool, rng, toys, counts):
    """Background uniform, signal squeezed to high scores; each model's cut accepts 10% of the background or 60% of the signal."""
    config = {"classes": {"signal": ["1"], "background": ["0"]}, "bins": None, "replicas": 200}
    noise, size = 0.05, 3000
    truth_rng = np.random.default_rng(1)

    def draw(source, events):
        label = np.arange(events) % 2
        hidden = source.normal(label * 1.5, 1.0)
        return label, hidden, np.round((hidden + source.normal(0, 4 * noise, events)) * 8) / 8
    for target in ({"class": "background", "efficiency": 0.1, "reach": "at-most"}, {"class": "signal", "efficiency": 0.6, "reach": "at-least"}):
        entry, other = {"name": "t", "target": target, "per_bin": False}, "signal" if target["class"] == "background" else "background"
        number = 0 if other == "signal" else 1

        def table_of(source, events):
            label, reference, quantized = draw(source, events)
            return {"class": np.where(label == 1, 0, 1), "weight": np.ones(events), "bin": np.zeros(events, dtype=int), "unit": None,
                    "reference": reference, "quantized": quantized}
        large = table_of(truth_rng, 4_000_000)
        threshold = tool.Threshold(entry, large, config)
        _, before, after = threshold.decisions(threshold.cuts)
        own = large["class"] == number
        truth = float(after[own].mean() - before[own].mean())
        row = counts[f"target on the {target['class']}"]
        for _ in range(toys):
            table = table_of(rng, size)
            threshold = tool.Threshold(entry, table, {**config, "seed": int(rng.integers(2 ** 31))})
            _, before, after = threshold.decisions(threshold.cuts)
            rows = np.flatnonzero(table["class"] == number)
            cell = tool.Cell(table, rows, before, after)
            spread = threshold.spreads({(other, None): rows}, {**config, "seed": int(rng.integers(2 ** 31))})[other, None]
            low, high = cell.limits("efficiency_change", LEVEL, spread)
            fixed = cell.limits("efficiency_change", LEVEL, None)
            value = cell.values()["efficiency_change"]
            for name, add in (("toys", 1), ("sum", value), ("squares", value ** 2), ("half", (high - low) / 2 / Z),
                              ("covers", low <= truth <= high), ("fixed_covers", fixed[0] <= truth <= fixed[1]), ("truth", truth)):
                row[name] += float(add)


def verdicts(tool, rng, toys, counts):
    bins, size, noise, limit = 10, 2000, 0.05, 0.02
    strict = 1 - (1 - LEVEL) / bins
    for name, shift, number in (("no change, ten bins", 0.0, max(toys // 10, 1)), ("change at the tolerance, ten bins", limit, toys),
                                ("change at the tolerance, one cell", limit, toys)):
        cells = 1 if name.endswith("cell") else bins
        for _ in range(number):
            found = []
            for _ in range(cells):
                reference, quantized = model_scores(rng, size, noise, shift)
                table = {"weight": np.ones(size), "unit": None}
                cell = tool.Cell(table, np.arange(size), reference >= 0.5, quantized >= 0.5)
                level = strict if cells > 1 else LEVEL
                found.append(tool.judge(cell.values()["efficiency_change"], cell.limits("efficiency_change", LEVEL, None),
                                        cell.limits("efficiency_change", level, None), -limit, limit))
            row = counts[name]
            row["toys"] += 1
            row["fail"] += "fail" in found
            row["pass"] += set(found) == {"pass"}


def add_up(paths):
    total = defaultdict(lambda: defaultdict(float))
    for path in paths:
        for case, row in json.loads(Path(path).read_text())["counts"].items():
            for name, value in row.items():
                total[case][name] += value
    good, rows = True, []
    for case, row in total.items():
        n = row["toys"]
        entry = {"case": case, "toys": int(n)}
        if "covers" in row:
            spread = math.sqrt(max(row["squares"] / n - (row["sum"] / n) ** 2, 0) * n / (n - 1))
            entry.update(coverage=row["covers"] / n, half_width_over_spread=row["half"] / n / spread if spread else None)
            for name in ("below", "above", "fixed_covers", "truth"):
                if name in row:
                    entry[name] = row[name] / n
            least = 0.86 if case.startswith("target") else 0.88
            entry["met"] = entry["coverage"] >= least
            if case.startswith("about 200"):
                entry["separate_over_spread"] = row["separate"] / n / spread
                entry["met"] &= 0.90 <= entry["half_width_over_spread"] <= 1.10 and entry["separate_over_spread"] > 2
        else:
            entry.update({"pass": row["pass"] / n, "fail": row["fail"] / n})
            entry["met"] = entry["fail"] == 0 if case.startswith("no change") else entry["pass"] <= 0.06 and entry["fail"] <= 0.06
        good &= bool(entry["met"])
        rows.append(entry)
        print(json.dumps(entry))
    print(json.dumps({"all_met": good}))
    return good


if sys.argv[1] == "--add":
    sys.exit(not add_up(sys.argv[2:]))
root, out, seed, task, tasks, scale = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), *map(int, sys.argv[3:6]), float(sys.argv[6])
sys.path.insert(0, str(root / "skills/hep-ml/scripts"))
import compare_quantized_scores as comparison  # noqa: E402

source, share, found = np.random.default_rng(seed + task), scale / tasks, defaultdict(lambda: defaultdict(float))
fixed_cuts(comparison, source, round(1000 * share), found)
chosen_cuts(comparison, source, round(300 * share), found)
verdicts(comparison, source, round(1000 * share), found)
out.write_text(json.dumps({"seed": seed + task, "scale": scale, "counts": found}, indent=1))
