"""Toys of the intervals and verdicts of compare_quantized_scores.py (card, rows U1 to U9, V1, V2).
Usage: interval_toys.py PLUGIN_ROOT OUT.json BASE_SEED TASK TASKS SCALE [PART...]   (task i: seed BASE_SEED + i; SCALE 1 = the numbers
       of the card; parts: see PARTS, default all; held-out = the models of U8, for the frozen code only)
       interval_toys.py --add OUT.json...   adds the counts of all tasks and applies the limits of the card"""
import json
import math
import sys
import time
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
            cell = tool.Cell(tool.Members(table, np.arange(len(before))), before, after)
            value = cell.values()["efficiency_change"]
            low, high = cell.limits("efficiency_change", LEVEL)
            row = counts[case]
            one = table["weight"] if table["unit"] is None else np.bincount(table["unit"], weights=table["weight"])
            b, a = (np.average(v, weights=table["weight"]) for v in (before, after))
            separate = math.sqrt((b * (1 - b) + a * (1 - a)) * (one ** 2).sum()) / abs(one.sum())
            for name, add in (("toys", 1), ("sum", value), ("squares", value ** 2), ("half", (high - low) / 2 / Z), ("separate", separate),
                              ("covers", low <= shift <= high), ("below", high < shift), ("above", low > shift)):
                row[name] += float(add)


def chosen_cuts(tool, rng, toys, counts):
    """Background uniform, signal squeezed to high scores; each model's cut accepts 10% of the background or 60% of the signal."""
    config = {"classes": {"signal": ["1"], "background": ["0"]}, "bins": None}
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
        _, before, after = threshold.decisions()
        own = large["class"] == number
        truth = float(after[own].mean() - before[own].mean())
        row = counts[f"target on the {target['class']}"]
        for _ in range(toys):
            table = table_of(rng, size)
            threshold = tool.Threshold(entry, table, config)
            _, before, after = threshold.decisions()
            rows = np.flatnonzero(table["class"] == number)
            cell = tool.Cell(tool.Members(table, rows), before[rows], after[rows])
            low, high = threshold.limits(cell, None, LEVEL)["efficiency_change"]
            fixed = cell.limits("efficiency_change", LEVEL)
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
                cell = tool.Cell(tool.Members(table, np.arange(size)), reference >= 0.5, quantized >= 0.5)
                level = strict if cells > 1 else LEVEL
                found.append(tool.judge(cell.values()["efficiency_change"], cell.limits("efficiency_change", LEVEL),
                                        cell.limits("efficiency_change", level), -limit, limit))
            row = counts[name]
            row["toys"] += 1
            row["fail"] += "fail" in found
            row["pass"] += set(found) == {"pass"}


# ---------------------------------------------------------------- unequal weights (U5, U6)

def share(value, chance):
    return lambda rng, n: np.where(rng.random(n) < chance, float(value), 1.0)


def lognormal(rng, n):
    return np.exp(rng.normal(0, 1.8, n))


HEAVY = {  # events, weights, shift, score noise of the light and of the heavy events (weight above 1.5)
    "2% weight 50": (2000, share(50, 0.02), 0.0, 0.02, 0.02), "2% weight 50, shift": (2000, share(50, 0.02), 0.03, 0.02, 0.02),
    "0.2% weight 500": (20_000, share(500, 0.002), 0.0, 0.02, 0.02), "10% weight 10": (2000, share(10, 0.1), 0.0, 0.02, 0.02),
    "lognormal 1.8": (2000, lognormal, 0.0, 0.02, 0.02), "lognormal 1.8, 300 events": (300, lognormal, 0.0, 0.02, 0.02),
    "1% weight 200": (5000, share(200, 0.01), 0.0, 0.02, 0.02), "heavy events migrate 3 times": (5000, share(20, 0.02), 0.0, 0.02, 0.06),
    "only heavy events migrate": (5000, share(20, 0.02), 0.0, 0.0, 0.06), "0.12% weight 50": (80_000, share(50, 0.00125), 0.0, 0.02, 0.02),
    "whole groups": (4000, None, 0.0, 0.0, 0.0)}


def heavy_sample(rng, case, events):
    n, weights, shift, light, heavy = HEAVY[case]
    if case == "whole groups":  # groups of 10: single events change with 1%; in 2% of the groups every event changes
        groups = events // 10
        moved = (rng.random(events) < 0.01) | np.repeat(rng.random(groups) < 0.02, 10)
        before = rng.random(events) < 0.5
        return np.ones(events), before, before ^ moved, np.repeat(np.arange(groups), 10)
    weight, reference = weights(rng, events), rng.random(events)
    quantized = reference + shift + rng.normal(0, 1, events) * np.where(weight > 1.5, heavy, light)
    return weight, reference >= 0.5, quantized >= 0.5, None


def heavy_truth(case):
    """Large sample in parts; the class of light and heavy events by its expected share of the weight."""
    if case == "whole groups":
        return 1 - 0.99 * 0.98, 0.0
    n, weights, shift, light, heavy = HEAVY[case]
    found = {}
    for noise in {light, heavy}:
        rng = np.random.default_rng(2)
        reference = (np.arange(4_000_000) + 0.5) / 4_000_000
        quantized = reference + shift + rng.normal(0, 1, len(reference)) * noise
        found[noise] = (((reference >= 0.5) != (quantized >= 0.5)).mean(), (quantized >= 0.5).mean() - (reference >= 0.5).mean())
    if light == heavy:
        return found[light]
    part = 0.02 * 20 / (0.02 * 20 + 0.98)
    return tuple(part * h + (1 - part) * k for h, k in zip(found[heavy], found[light]))


def heavy_weights(tool, rng, toys, counts):
    for case, (events, *_) in HEAVY.items():
        moved, change = heavy_truth(case)
        for _ in range(toys):
            weight, before, after, unit = heavy_sample(rng, case, events)
            cell = tool.Cell(tool.Members({"weight": weight, "unit": unit}, np.arange(events)), before, after)
            row, row["toys"] = counts[f"weights: {case}"], counts[f"weights: {case}"]["toys"] + 1
            fraction, other = cell.limits("migrated_fraction", LEVEL), cell.limits("efficiency_change", LEVEL)
            if fraction is None or other is None:
                row["none"] += 1
                continue
            for name, add in (("moved_upper", fraction[1] < moved), ("moved_lower", fraction[0] > moved), ("upper", other[1] < change),
                              ("lower", other[0] > change), ("false_pass", fraction[1] <= moved), ("width", fraction[1] / moved)):
                row[name] += float(add)
    weights, chance = share(50, 0.02), 0.03  # clipped_fraction is the same limit with "beyond the range" as the decision
    for _ in range(toys):
        cell = tool.Cell(tool.Members({"weight": weights(rng, 2000), "unit": None}, np.arange(2000)), np.zeros(2000, bool), rng.random(2000) < chance)
        found = cell.limits("migrated_fraction", LEVEL)
        row = counts["weights: beyond the range"]
        row["toys"] += 1
        for name in ("moved_upper", "false_pass"):
            row[name] += found[1] <= chance


# ---------------------------------------------------------------- targets (U7 to U9)

def grid(values, step):
    return np.round(values / step) * step


def hidden_scores(shape, label, rng):
    n = len(label)
    draws = {
        "logits": lambda: rng.normal(label * 2.0, 1.0), "peaked": lambda: np.where(label == 1, rng.beta(30, 3, n), rng.beta(20, 6, n)),
        "u-shaped": lambda: 1 / (1 + np.exp(-rng.normal(label * 5 - 2.5, 3.0, n))),
        "uniform": lambda: np.where(label == 1, rng.random(n) ** 0.4, rng.random(n)), "heavy-tailed": lambda: label + rng.standard_t(2, n),
        # held out (U8): not used while the method was developed
        "triangular": lambda: np.where(label == 1, np.sqrt(rng.random(n)), 1 - np.sqrt(rng.random(n))),
        "exponential": lambda: rng.exponential(1 + 1.5 * label),
        "two peaks": lambda: np.where(label == 1, rng.normal(3, 0.7, n), np.where(rng.random(n) < 0.1, rng.normal(3, 0.5, n), rng.normal(0, 1, n)))}
    return draws[shape]()


SCALES = {"logits": 1.0, "peaked": 0.07, "u-shaped": 0.3, "uniform": 0.3, "heavy-tailed": 1.0, "triangular": 0.25, "exponential": 1.0, "two peaks": 1.0}
TARGETS = {  # shape, quantization, weights, class of the target, efficiency, events
    "development": [
        ("peaked", "coarse", "one", "background", 0.01, 6000), ("peaked", "coarse", "negative", "background", 0.01, 6000),
        ("peaked", "coarse", "one", "background", 0.1, 2000), ("u-shaped", "coarse", "one", "signal", 0.9, 2000),
        ("uniform", "middle", "one", "background", 0.1, 2000), ("heavy-tailed", "middle", "one", "background", 0.01, 6000),
        ("logits", "fine", "one", "signal", 0.9, 2000), ("logits", "both", "one", "background", 0.1, 2000),
        ("peaked", "coarse", "one", "background", 0.001, 2000)],
    "held-out": [
        ("triangular", "coarse", "one", "background", 0.05, 4000), ("triangular", "middle", "exponential", "signal", 0.75, 3000),
        ("exponential", "coarse", "one", "background", 0.02, 6000), ("exponential", "both", "negative", "signal", 0.6, 3000),
        ("two peaks", "coarse", "one", "background", 0.08, 3000), ("two peaks", "levels", "one", "background", 0.05, 4000),
        ("two peaks", "middle", "one", "all", 0.3, 3000), ("exponential", "fine", "negative", "background", 0.03, 8000)]}


def scored(rng, shape, quantization, weights, events):
    label, step = np.arange(events) % 2, SCALES[shape]
    reference = hidden_scores(shape, label, rng)

    def noisy(size):
        return reference + rng.normal(0, size * step, events)
    quantized = {"fine": lambda: grid(noisy(0.002), step / 1024), "middle": lambda: grid(noisy(0.05), step / 16),
                 "coarse": lambda: grid(noisy(0.2), step / 2), "both": lambda: grid(noisy(0.2), step / 2), "levels": lambda: grid(reference, step)}[quantization]()
    weight = {"one": lambda: np.ones(events), "negative": lambda: np.where(rng.random(events) < 0.2, -1.0, 1.0),
              "exponential": lambda: rng.exponential(1.0, events)}[weights]()
    return {"class": 1 - label, "weight": weight, "bin": np.zeros(events, dtype=int), "unit": None,
            "reference": grid(reference, step / 3) if quantization == "both" else reference, "quantized": quantized}


def judge_target(tool, table, entry, number, truth, row):
    threshold = tool.Threshold(entry, table, {"classes": {"signal": ["1"], "background": ["0"]}, "bins": None})
    _, before, after = threshold.decisions()
    rows = np.flatnonzero(table["class"] == number)
    cell = tool.Cell(tool.Members(table, rows), before[rows], after[rows])
    found = threshold.limits(cell, None, LEVEL)["efficiency_change"]
    row["toys"] += 1
    if found is None:
        row["none"] += 1
        return
    value = cell.values()["efficiency_change"]
    for name, add in (("sum", value), ("squares", value ** 2), ("half", (found[1] - found[0]) / 2 / Z), ("covers", found[0] <= truth <= found[1]),
                      ("below", found[1] < truth), ("above", found[0] > truth), ("truth", truth),
                      ("false_pass", truth != 0 and tool.judge(value, found, found, -abs(truth), abs(truth)) == "pass")):
        row[name] += float(add)


def targets(tool, rng, toys, counts, group):
    for case in TARGETS[group]:
        shape, quantization, weights, name, efficiency, events = case
        entry = {"name": "t", "per_bin": False, "target": {"class": name, "efficiency": efficiency, "reach": "at-least" if name == "signal" else "at-most"}}
        large = scored(np.random.default_rng(5), shape, quantization, "one", 4_000_000)  # the weights do not depend on the scores
        _, before, after = tool.Threshold(entry, large, {"classes": {"signal": ["1"], "background": ["0"]}, "bins": None}).decisions()
        truth = [float(after[large["class"] == k].mean() - before[large["class"] == k].mean()) for k in (0, 1)]
        for _ in range(toys):
            table = scored(rng, shape, quantization, weights, events)
            for number, cell in enumerate(("signal", "background")):
                judge_target(tool, table, entry, number, truth[number], counts[f"target, {group}: {', '.join(map(str, case))}; {cell}"])


def edge_targets(tool, rng, toys, counts):
    """A reachable efficiency lies `distance` standard deviations above the target of 10%: the choice jumps between two levels."""
    entry, signal = {"name": "t", "per_bin": False, "target": {"class": "background", "efficiency": 0.1, "reach": "at-most"}}, (0.35, 0.75)
    for size, distance, kind in ((1000, 0.05, "continuous"), (5000, 0.05, "continuous"), (1000, 0.5, "continuous"), (2000, -0.5, "continuous"),
                                 (2000, 0.05, "both")):
        level = 0.1 + distance * math.sqrt(0.09 / size)

        def levels(label, value):
            return np.where(value < np.where(label == 1, signal[0], 0.03), 3.0, np.where(value < np.where(label == 1, signal[1], level), 2.0, 0.0))
        right = signal[0] if distance > 0 else signal[1]
        truth = right - (0.7 if kind == "continuous" else right)
        for _ in range(toys):
            label = np.repeat([0, 1], size)
            first = rng.random(2 * size)
            second = np.where(rng.random(2 * size) < 0.7, first, rng.random(2 * size))
            reference = np.where(label == 1, -first * 0.1 / 0.7, -first) if kind == "continuous" else levels(label, first)
            table = {"class": 1 - label, "weight": np.ones(2 * size), "bin": np.zeros(2 * size, dtype=int), "unit": None,
                     "reference": reference, "quantized": levels(label, second)}
            judge_target(tool, table, entry, 0, truth, counts[f"target, edge: {size} events, {distance} sd, {kind}"])


def usefulness(tool, rng, toys, counts):
    entry = {"name": "t", "per_bin": False, "target": {"class": "background", "efficiency": 0.01, "reach": "at-most"}}
    for _ in range(toys):
        table = scored(rng, "logits", "fine", "one", 20_000)
        table["quantized"] = table["reference"]
        row = counts["identical models, target 1%"]
        before = row["half"]
        judge_target(tool, table, entry, 0, 0.0, row)
        row["pass"] += (row["half"] - before) * Z <= 0.03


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
        if case.startswith("weights"):
            entry.update({k: row[k] / n for k in ("none", "moved_upper", "moved_lower", "upper", "lower", "false_pass", "width")})
            entry["met"] = max(entry[k] for k in ("moved_upper", "moved_lower", "upper", "lower", "false_pass")) <= 0.07
        elif case.startswith("target,"):
            shown = n - row["none"]
            entry["none"] = row["none"] / n
            if shown:
                spread = math.sqrt(max(row["squares"] / shown - (row["sum"] / shown) ** 2, 0))
                entry.update({k: row[k] / shown for k in ("covers", "below", "above", "false_pass", "truth")})
                entry["half_width_over_spread"] = row["half"] / shown / spread if spread else None
            entry["met"] = not shown or (entry["covers"] >= 0.88 and entry["false_pass"] <= 0.08)
        elif case.startswith("identical"):
            entry.update({"pass": row["pass"] / n, "half_width": row["half"] * Z / n, "met": row["pass"] / n >= 0.9})
        elif "covers" in row:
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

source, share_of_task, found = np.random.default_rng(seed + task), scale / tasks, defaultdict(lambda: defaultdict(float))
PARTS = {"fixed": lambda *a: fixed_cuts(*a[:2], round(1000 * share_of_task), a[2]),
         "chosen": lambda *a: chosen_cuts(*a[:2], round(300 * share_of_task), a[2]),
         "verdicts": lambda *a: verdicts(*a[:2], round(1000 * share_of_task), a[2]),
         "weights": lambda *a: heavy_weights(*a[:2], round(1000 * share_of_task), a[2]),
         "development": lambda *a: targets(*a[:2], round(400 * share_of_task), a[2], "development"),
         "edge": lambda *a: edge_targets(*a[:2], round(400 * share_of_task), a[2]),
         "useful": lambda *a: usefulness(*a[:2], max(round(100 * share_of_task), 1), a[2]),
         "held-out": lambda *a: targets(*a[:2], round(400 * share_of_task), a[2], "held-out")}
for part in sys.argv[7:] or PARTS:
    start = time.time()
    PARTS[part](comparison, source, found)
    print(part, round(time.time() - start, 1), "s", file=sys.stderr)
out.write_text(json.dumps({"seed": seed + task, "scale": scale, "counts": found}, indent=1))
