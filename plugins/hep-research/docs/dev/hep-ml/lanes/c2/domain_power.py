"""Power of the stored domain model beside the unchanged DomainModel, for features tied by an exact relation. SYNTHETIC data.

Usage: domain_power.py PLUGIN_ROOT OUT_FOLDER TASK TASKS     one part: flagged fractions, no verdict
       domain_power.py --judge OUT_FOLDER REPORT.json        applies the limits of the card

Training i of setting s uses the seed [20261229, s, i]. New events have the precision of the training table, or the other one.
"""
import itertools
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

TRAININGS, FRESH = 20, 2000
SETTINGS = list(itertools.product(("sum", "difference"), (1, 10, 100, 1000, 10_000), (600, 10_000), ("float64", "float32"), ("float64", "float32")))
ROOT = np.linalg.cholesky([[1, 0.95], [0.95, 1]]).T


def population(rng, n, relation, ratio, change="none"):
    a, b, others = rng.normal(ratio, 1, n), rng.normal(ratio, 1, n), rng.normal(size=(n, 2)) @ ROOT
    third = a + b if relation == "sum" else a - b
    if change == "reversed correlation":
        others[:, 1] *= -1
    if change == "shift":
        others[:, 0] += 4
    if change == "broken relation":
        third += 20 * 2.0 ** -24 * (ratio + 4) * 2
    return np.column_stack([a, b, third, others])


CHANGES = ("none", "reversed correlation", "shift", "broken relation")


def part(root, out, task, tasks):
    sys.path.insert(0, str(root / "skills/hep-ml/assets"))
    import bdt_records
    from check_surrogate_domain import DomainModel
    rows = []
    for number, (relation, ratio, n, stored, given) in enumerate(SETTINGS):
        for training in range(task, TRAININGS, tasks):
            rng = np.random.default_rng([20261229, number, training])
            x = population(rng, n, relation, ratio).astype(stored).astype(float)
            with tempfile.TemporaryDirectory() as folder:
                entry, = bdt_records.write_domain_models({
                    "np": np, "cfg": {"features": list("abcde"), "seed": training, **bdt_records.DEFAULTS}, "x": x, "n": n,
                    "split_groups": [str(i) for i in range(n)], "out_dir": Path(folder)})["domain_models"]
                model = DomainModel.from_dict(json.loads(Path(folder, entry["file"]).read_text()))
            unchanged = DomainModel.fit(x, seed=training)
            row = {"setting": number, "training": training, "bound": entry["flagged_fraction"]["expected_at_most"],
                   "allowance": entry["rounding_allowance"], "dropped": entry["dropped_directions"]}
            for change in CHANGES:
                fresh = population(rng, FRESH, relation, ratio, change).astype(given).astype(float)
                row[change] = [float(np.mean([s != "inside" for s in m.classify(fresh)[0]])) for m in (model, unchanged)]
            rows.append(row)
    (out / f"power_{task}.json").write_text(json.dumps(rows))


def judge(out, report):
    rows = [r for path in sorted(out.glob("power_*.json")) for r in json.loads(path.read_text())]
    results = []
    for number, setting in enumerate(SETTINGS):
        mine = [r for r in rows if r["setting"] == number]
        assert sorted(r["training"] for r in mine) == list(range(TRAININGS)), number
        seen = {change: np.array([r[change] for r in mine]) for change in CHANGES}
        error = {change: (v.std(axis=0, ddof=1) / math.sqrt(TRAININGS)).tolist() for change, v in seen.items()}
        mean = {change: v.mean(axis=0).tolist() for change, v in seen.items()}
        bound = float(np.mean([r["bound"] for r in mine]))
        limit = max(bound, 0.015 if setting[2] >= 10_000 else 3 / 121)  # DomainModel holds out 120 of 600 rows
        comparable = mean["none"][1] <= limit + 3 * error["none"][1]
        weaker = [c for c in CHANGES[1:] if comparable and np.mean(seen[c][:, 0] - seen[c][:, 1])
                  < -0.02 - 3 * np.std(seen[c][:, 0] - seen[c][:, 1], ddof=1) / math.sqrt(TRAININGS)]
        results.append({"setting": setting, "bound": bound, "mean": mean, "error": error, "comparable": comparable, "weaker": weaker,
                        "largest_allowance": max(r["allowance"] for r in mine), "dropped": sorted({r["dropped"] for r in mine}),
                        "ok": not weaker and mean["none"][0] <= bound + 3 * error["none"][0]})
    good = all(r["ok"] for r in results)
    report.write_text(json.dumps({"ok": good, "settings": results}, indent=1))
    for r in results:
        print(*r["setting"], "bound %.4f" % r["bound"], *(f"{c}: {m[0]:.3f}/{m[1]:.3f}" for c, m in r["mean"].items()), "" if r["comparable"] else
              "(not comparable)", r["ok"])
    return 0 if good else 1


if __name__ == "__main__":
    if sys.argv[1] == "--judge":
        sys.exit(judge(Path(sys.argv[2]), Path(sys.argv[3])))
    part(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
