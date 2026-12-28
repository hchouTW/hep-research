"""Fraction of new events that a stored domain model flags, against the recorded bound and limit. SYNTHETIC data.

Usage: flagged_fraction.py PLUGIN_ROOT OUT_FOLDER TASK TASKS     one part of the study: counts, no verdict
       flagged_fraction.py --judge OUT_FOLDER REPORT.json        adds the counts and applies the limits of the card

200 trainings per setting, 4,000 new events each. Training i of setting s uses the seed [20261228, s, i]. The training table is stored in
double and in single precision, and the new events are given in both.
"""
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

TRAININGS, FRESH, SIZES = 200, 4000, (400, 600, 2000, 10_000)


def gaussian(rng, n):
    return rng.normal(size=(n, 5))


def correlated(rng, n):
    common = rng.normal(size=(n, 1))
    return common + 0.1 * rng.normal(size=(n, 5))


def heavy_tails(rng, n):
    return np.column_stack([rng.standard_t(1.5, size=(n, 3)), rng.pareto(1.0, size=(n, 2))])


def discrete(rng, n):
    return np.column_stack([rng.poisson(1.2, (n, 2)), rng.integers(0, 2, (n, 2)), rng.integers(0, 40, n)]).astype(float)


def rare_and_constant(rng, n):
    return np.column_stack([rng.normal(size=(n, 2)), rng.random(n) < 0.002, rng.random(n) < 0.0002, np.full(n, 0.1)])


def units(rng, n):
    return rng.normal(size=(n, 5)) * [1e-9, 1e-4, 1, 1e5, 1e9] + [0, 1, 0, 3e6, 0]


def linear_relation(rng, n):
    parts = rng.normal(size=(n, 3)) * [30, 20, 1] + [500, 300, 0]
    return np.column_stack([parts, parts[:, 0] + parts[:, 1], parts[:, 0] - parts[:, 1]])


def rare_flags(rng, n):
    return np.column_stack([rng.normal(size=(n, 2)), rng.random((n, 10)) < 0.0017, rng.random((n, 10)) < 0.005]).astype(float)


def time_and_sum(rng, n):
    a, b = rng.normal(5000, 3, n), rng.normal(2000, 2, n)
    return np.column_stack([a, b, a + b, rng.normal(1.7e9, 60, n), rng.normal(size=n)])


POPULATIONS = (gaussian, correlated, heavy_tails, discrete, rare_and_constant, units, linear_relation, rare_flags, time_and_sum)
SETTINGS = [(population, n, kind) for kind in (np.float64, np.float32) for n in SIZES for population in POPULATIONS]


def part(root, out, task, tasks):
    sys.path.insert(0, str(root / "skills/hep-ml/assets"))
    import bdt_records
    from check_surrogate_domain import DomainModel
    rows = []
    for number, (population, n, kind) in enumerate(SETTINGS):
        for training in range(task, TRAININGS, tasks):
            rng = np.random.default_rng([20261228, number, training])
            x = population(rng, n).astype(kind).astype(float)
            with tempfile.TemporaryDirectory() as folder:
                fields = bdt_records.write_domain_models({
                    "np": np, "cfg": {"features": [f"f{j}" for j in range(x.shape[1])], "seed": training, **bdt_records.DEFAULTS}, "x": x, "n": n,
                    "split_groups": [str(i) for i in range(n)], "out_dir": Path(folder)})
                entry, = fields["domain_models"]
                model = DomainModel.from_dict(json.loads(Path(folder, entry["file"]).read_text()))
            fresh = population(rng, FRESH)
            flagged = [sum(s != "inside" for s in model.classify(sample)[0]) for sample in (fresh, fresh.astype(np.float32))]
            rows.append({"setting": number, "training": training, "flagged": flagged[0], "flagged_single_precision": flagged[1],
                         "statistics": 3 if model.white.dropped else 2, "constant": entry["constant_features"], "allowance": entry["rounding_allowance"], **entry["flagged_fraction"]})
    (out / f"part_{task}.json").write_text(json.dumps(rows))


def judge(out, report):
    rows = [r for path in sorted(out.glob("part_*.json")) for r in json.loads(path.read_text())]
    results = []
    for number, (population, n, kind) in enumerate(SETTINGS):
        mine = [r for r in rows if r["setting"] == number]
        assert sorted(r["training"] for r in mine) == list(range(TRAININGS)), number
        line = {"population": population.__name__, "rows": n, "training": kind.__name__, "largest_allowance": max(r["allowance"] for r in mine),
                **{k: float(np.mean([r[k] for r in mine])) for k in ("expected_at_most", "limit_95")}}
        for name in ("flagged", "flagged_single_precision"):
            seen = np.array([r[name] for r in mine]) / FRESH
            above = np.mean([s > r["limit_95"] for s, r in zip(seen, mine)])
            line[name] = {"mean": seen.mean(), "error": seen.std(ddof=1) / math.sqrt(TRAININGS), "largest": seen.max(), "above_limit": above}
            line[name]["ok"] = bool(seen.mean() <= np.mean([r["expected_at_most"] for r in mine]) + 3 * line[name]["error"]
                                    and above <= 0.05 + 3 * math.sqrt(0.05 * 0.95 / TRAININGS))
        line["ok"] = line["flagged"]["ok"] and line["flagged_single_precision"]["ok"] and all(
            r["statistics"] == 3 or r["constant"] or r["expected_at_most"] <= 0.01 for r in mine)
        results.append(line)
    good = all(r["ok"] for r in results)
    report.write_text(json.dumps({"ok": good, "settings": results}, indent=1))
    for r in results:
        print(f"{r['population']:18s} {r['training']} {r['rows']:6d}  bound {r['expected_at_most']:.4f} limit {r['limit_95']:.4f}  mean {r['flagged']['mean']:.4f} "
              f"+- {r['flagged']['error']:.4f}  above {r['flagged']['above_limit']:.3f}  float32 {r['flagged_single_precision']['mean']:.4f}  {r['ok']}")
    return 0 if good else 1


if __name__ == "__main__":
    if sys.argv[1] == "--judge":
        sys.exit(judge(Path(sys.argv[2]), Path(sys.argv[3])))
    part(Path(sys.argv[1]).resolve(), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
