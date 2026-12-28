"""A value with large weights that one sample does not contain: rate of `true`, and how often the remark marks it (lane N1, round 5). SYNTHETIC.
  absent_value.py run --out DIR --task I --tasks N [--toys 400] [--released SCRIPT]    in plugins/hep-research; SCRIPT: the version of 33407bfa9
  absent_value.py sum --out DIR
x0 is a flag that holds the fraction q of the weight in both samples, x1 a Gaussian. In a weighted sample the flagged rows weigh W times the others
(all weights with a log-normal spread of 0.1), so they are W times rarer there. Toy j of case c draws from [20261230 + j, c]. Cases "shift": real changes."""
import argparse, collections, importlib.util, json, sys
from pathlib import Path
import numpy as np

CASES = {}
for weight in (5, 20, 50, 100, 200):
    CASES[f"absent | 5%, weight {weight}: 20,000 unit rows, 20 weighted runs of 40"] = (dict(rows=20000), dict(runs=20, rows=40, weight=weight))
    CASES[f"absent | 5%, weight {weight}: 20,000 unit rows, 800 weighted rows"] = (dict(rows=20000), dict(rows=800, weight=weight))
    CASES[f"absent | 2%, weight {weight}: 5,000 weighted rows, 20 unit runs of 100"] = (dict(rows=5000, weight=weight, q=0.02), dict(runs=20, rows=100, q=0.02))
for weight in (5, 20, 50, 100):
    CASES[f"alike | 5%, weight {weight}: 20,000 and 800 weighted rows"] = (dict(rows=20000, weight=weight), dict(rows=800, weight=weight))
    CASES[f"alike | 5%, weight {weight}: 20,000 weighted rows, 20 weighted runs of 40"] = (dict(rows=20000, weight=weight), dict(runs=20, rows=40, weight=weight))
CASES["shift | flag 1% to 4%, weights of spread 0.5, 2,000 rows both"] = (dict(rows=2000, q=0.01, spread=0.5), dict(rows=2000, q=0.04, spread=0.5))
CASES["shift | flag 5% to 12%, weight 5, 5,000 rows, 20 unit runs of 100"] = (dict(rows=5000, weight=5), dict(runs=20, rows=100, q=0.12))
CASES["shift | Gaussian by 0.3, weights of spread 0.5, 2,000 rows both"] = (dict(rows=2000, spread=0.5), dict(rows=2000, spread=0.5, move=0.3))
CASES["shift | Gaussian by 1, weights of spread 1, 5,000 rows, 100 rows"] = (dict(rows=5000, spread=1.0), dict(rows=100, spread=1.0, move=1.0))
CASES["shift | Gaussian by 0.5, weights of spread 0.5, 2,000 rows, 200 rows"] = (dict(rows=2000, spread=0.5), dict(rows=200, spread=0.5, move=0.5))
CASES["loss | flag 5% lost in 2,000 rows with weights of spread 0.5, 5,000 unit rows"] = (dict(rows=5000), dict(rows=2000, q=0.0, spread=0.5))
CASES["loss | flag 5% lost in 2,000 unit rows, 5,000 unit rows"] = (dict(rows=5000), dict(rows=2000, q=0.0))


def one_side(rng, rows, runs=None, weight=None, q=0.05, spread=0.1, move=0.0):
    n, k = rows * (runs or 1), np.repeat(np.arange(runs), rows) if runs else None
    p = q if not weight else q / weight / (1 - q + q / weight)
    flag = rng.random(n) < p
    w = np.where(flag, weight or 1, 1) * rng.lognormal(0, spread, n) if weight or spread != 0.1 else np.ones(n)
    return np.c_[flag.astype(float), rng.normal(move, 1, n)], w, k


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(a):
    sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
    import domain_shift_report as dsr
    older = load("released_report", a.released) if a.released else None
    counts = collections.defaultdict(collections.Counter)
    for j in range(a.task, a.toys, a.tasks):
        for c, (name, sides) in enumerate(CASES.items()):
            rng = np.random.default_rng([20261230 + j, c])
            pair = [one_side(rng, **side) for side in sides]
            seed = int(rng.integers(2 ** 31))
            out = dsr.compare_samples(*pair[0], *pair[1], ["x0", "x1"], alpha=0.05, seed=seed, same_group_kind=False)
            absent = any(len(np.unique(x[:, 0])) == 1 for x, _, _ in pair)
            true, marked = out["shift_detected"] is True, "remark" in out
            counts[name].update({"toys": 1, "true": true, "distances": bool(out["drivers"]), "classifier": bool(out["classifier_test"]["rejects"]),
                                 "absent": absent, "true and absent": true and absent, "marked": marked, "true, absent, not marked": true and absent and not marked})
            if older and not name.startswith(("shift", "loss")):
                groups = [[f"{side}{v}" for v in (k if k is not None else range(len(x)))] for side, (x, _, k) in zip("rt", pair)]
                (x, w, _), (y, v, _) = pair
                counts[name]["released true"] += (any(older.ks_test(x[:, i], w, y[:, i], v)["p"] < 0.025 for i in (0, 1))
                                                  or older.classifier_test(x, w, groups[0], y, v, groups[1], 5)["p"] < 0.05)
    Path(a.out, f"absent.{a.task}.json").write_text(json.dumps(counts, indent=1))


def total(a):
    counts = collections.defaultdict(collections.Counter)
    for f in sorted(Path(a.out).glob("absent.*.json")):
        for name, c in json.loads(f.read_text()).items():
            counts[name].update(c)
    print(json.dumps([{"case": name, **counts[name]} for name in CASES], indent=1))


parser = argparse.ArgumentParser()
parser.add_argument("what", choices=("run", "sum")); parser.add_argument("--out", required=True); parser.add_argument("--toys", type=int, default=400)
parser.add_argument("--task", type=int, default=0); parser.add_argument("--tasks", type=int, default=1); parser.add_argument("--released")
arguments = parser.parse_args()
run(arguments) if arguments.what == "run" else total(arguments)
