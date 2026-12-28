"""Features with few distinct values in domain_shift_report.py (lane N1, round 4). SYNTHETIC. Run in plugins/hep-research.
  tied_study.py run --out DIR --task I --tasks N [--pilot] [--other NAME=SCRIPT ...]   counts of the blocks of this task
  tied_study.py sum --out DIR                                                         add the counts, apply the limits of the card
The other scripts (earlier versions) get the same toys and seeds. x0 is the feature named in the case, x1 a flag in 30% of the rows.
Block j holds 25 toys and draws from [base + j, case] (pilot: base + 100000 + j, 1/20 of the toys, blocks of 5); --only TEXT: the cases whose name contains it."""
import argparse, collections, importlib.util, json, sys, time
from pathlib import Path
import numpy as np

BASE, SIZE_TOYS, POWER_TOYS = 20261229, 500, 300
KINDS = {"flag 1%": (0.01, 0.04), "flag 10%": (0.10, 0.16), "count": (0.5, 0.65), "zeros and tail": (0.30, 0.38), "code and count": (0.02, 0.05)}
RUNS, ROWS = dict(runs=20, rows=100), dict(rows=2000)
LAYOUTS = {  # reference, target
    "20 runs of 100 both": (RUNS, RUNS),
    "20 runs of 100 both, runs differ": (dict(RUNS, spread=0.3), dict(RUNS, spread=0.3)),
    "5000 rows, 20 runs of 100": (dict(rows=5000), RUNS),
    "20 runs of 100, 2000 rows": (RUNS, ROWS),
    "5000 rows, 8 runs of 10": (dict(rows=5000), dict(runs=8, rows=10)),
    "8 runs of 100 both": (dict(runs=8, rows=100),) * 2,
    "20 unequal runs both": (dict(RUNS, unequal=0.5),) * 2,
    "2000 rows both": (ROWS, ROWS),
    "5000 rows, 100 rows": (dict(rows=5000), dict(rows=100)),
    "spread weights, 20 runs of 100 both": (dict(RUNS, weights="spread"),) * 2,
    "spread weights, 2000 rows both": (dict(ROWS, weights="spread"),) * 2,
    "weights of the feature, 20 runs of 100 both": (dict(RUNS, weights="feature"),) * 2,
    "weights of the feature 5000 rows, unit 20 runs of 100": (dict(rows=5000, weights="feature"), RUNS),
    "weights of the feature, 2000 rows both": (dict(ROWS, weights="feature"),) * 2,
    "one row with 20% of 3000, 20 runs of 100": (dict(rows=3000, weights="20%"), RUNS),
    "one row with 20% of 3000, 2000 rows": (dict(rows=3000, weights="20%"), ROWS),
}
CASES = {}  # name -> (toys, kind of feature, layout, changed)
for kind in KINDS:
    for layout in LAYOUTS:
        for changed in (False, True):
            CASES[f"{'power' if changed else 'size'} | {kind} | {layout}"] = (POWER_TOYS if changed else SIZE_TOYS, kind, layout, changed)
HEAVY = {  # a flag that weighs 20 times the others: 5% of the weight in 0.26% of the rows; the target often has none of them
    "20000 rows, 20 runs of 40": (dict(rows=20000, weights="heavy"), dict(runs=20, rows=40, weights="heavy")),
    "20000 rows, 800 rows": (dict(rows=20000, weights="heavy"), dict(rows=800, weights="heavy")),
    "20000 unit rows, 20 runs of 40": (dict(rows=20000), dict(runs=20, rows=40, weights="heavy"))}
for layout, pair in HEAVY.items():
    LAYOUTS[layout] = pair
    CASES[f"{'report' if 'unit' in layout else 'size'} | heavy flag | {layout}"] = (SIZE_TOYS, "heavy flag", layout, False)


def values(rng, kind, p, n):
    if kind.startswith("flag"):
        return (rng.random(n) < p).astype(float)
    if kind == "count":
        return rng.poisson(p, n).astype(float)
    if kind == "zeros and tail":
        return np.where(rng.random(n) < p, rng.exponential(1.0, n), 0.0)
    return np.where(rng.random(n) < p, -999.0, rng.poisson(3.0, n))  # code and count


def one_side(rng, kind, p, rows, runs=None, spread=0.0, unequal=0.0, weights=None):
    """Rows, weights and run numbers. The weighted distribution has the parameter p, also with weights of the feature."""
    if runs:
        sizes = np.full(runs, rows)
        if unequal:
            sizes = rng.lognormal(0, unequal, runs)
            sizes = np.maximum((sizes / sizes.mean() * rows).astype(int), 2)
        k = np.repeat(np.arange(runs), sizes)
        n, p = len(k), (p * rng.lognormal(-spread ** 2 / 2, spread, runs))[k] if spread else p
    else:
        n, k = rows, None
    if kind == "heavy flag":
        p = 0.05 if weights is None else 0.05 / 20 / (0.95 + 0.05 / 20)
        x0 = (rng.random(n) < p).astype(float)
        w = np.ones(n) if weights is None else np.where(x0 > 0, 20.0, 1.0) * rng.lognormal(0, 0.1, n)
    else:
        x0, w = values(rng, kind, p, n), np.ones(n)
        if weights == "spread":
            w = rng.lognormal(0, 0.5, n)
        elif weights == "feature":  # sampled 3 times too often at values that are not 0, and weighted back
            pool = values(rng, kind, p, 8 * n)
            x0 = pool[rng.random(8 * n) < np.where(pool != 0, 1.0, 1 / 3)][:n]
            w = np.where(x0 != 0, 1 / 3, 1.0)
        elif weights:
            share = float(weights[:-1]) / 100
            w[0] = (n - 1) * share / (1 - share)
    return np.c_[x0, (rng.random(n) < 0.3).astype(float)], w, k


def run(a):
    sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
    import domain_shift_report
    scripts = {"head": domain_shift_report}
    for name, path in (o.split("=") for o in a.other):
        spec = importlib.util.spec_from_file_location(f"report_{name}", path)
        scripts[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(scripts[name])
    size, scale = (5, 20) if a.pilot else (25, 1)
    blocks = [(c, name, j) for c, name in enumerate(CASES) for j in range(CASES[name][0] // scale // size) if a.only in name]
    counts, seconds = collections.defaultdict(collections.Counter), collections.Counter()
    for c, name, j in blocks[a.task::a.tasks]:
        rng = np.random.default_rng([BASE + j + (100000 if a.pilot else 0), c])
        _, kind, layout, changed = CASES[name]
        for _ in range(size):
            before, after = KINDS.get(kind, (0.05, 0.05))
            pair = [one_side(rng, kind, p, **side) for p, side in zip((before, after if changed else before), LAYOUTS[layout])]
            seed = int(rng.integers(2 ** 31))
            counts[name]["toys"] += 1
            for script, module in scripts.items():
                start = time.process_time()
                out = module.compare_samples(*pair[0], *pair[1], ["x0", "x1"], alpha=0.05, seed=seed, same_group_kind=False)
                seconds[script] += time.process_time() - start
                counts[name].update({f"{script} {k}": bool(v) for k, v in {
                    "true": out["shift_detected"] is True, "false": out["shift_detected"] is False, "null": out["shift_detected"] is None,
                    "distances": out["drivers"], "classifier": out["classifier_test"]["rejects"]}.items()})
    Path(a.out, f"tied.{a.task}.json").write_text(json.dumps({"counts": counts, "cpu_seconds": seconds}, indent=1))
    return 0


def total(a):
    counts, seconds = collections.defaultdict(collections.Counter), collections.Counter()
    for f in sorted(Path(a.out).glob("tied.*.json")):
        d = json.loads(f.read_text())
        seconds.update(d["cpu_seconds"])
        for name, c in d["counts"].items():
            counts[name].update(c)
    rows, good = [], True
    for name, (toys, *_rest) in CASES.items():
        c, passed, limit = counts[name], None, None
        what, kind, layout = name.split(" | ")
        if what == "size":
            limit = f"at most {toys // 10} true"
            passed = c["toys"] == toys and c["head true"] <= toys // 10
        elif what == "power":
            size = counts[f"size | {kind} | {layout}"]
            if size["c674a00d4 true"] <= SIZE_TOYS // 10:  # an earlier power bought with false alarms is no measure
                limit = f"at least {c['c674a00d4 true'] - toys // 20} true"
                passed = c["toys"] == toys and c["head true"] >= c["c674a00d4 true"] - toys // 20
        if name in ("power | flag 1% | 20 runs of 100 both", "power | flag 1% | 2000 rows both"):
            limit, passed = f"{limit}; at least {toys * 9 // 10} true", passed is not False and c["toys"] == toys and c["head true"] >= toys * 9 // 10
        good &= passed is not False
        rows.append({"case": name, "limit": limit, "passed": passed, **c})
    print(json.dumps({"cpu_hours": {k: v / 3600 for k, v in seconds.items()}, "all_passed": good, "rows": rows}, indent=1))
    return 0 if good else 1


parser = argparse.ArgumentParser()
parser.add_argument("what", choices=("run", "sum")); parser.add_argument("--out", required=True)
parser.add_argument("--task", type=int, default=0); parser.add_argument("--tasks", type=int, default=1)
parser.add_argument("--pilot", action="store_true"); parser.add_argument("--only", default=""); parser.add_argument("--other", action="append", default=[])
arguments = parser.parse_args()
sys.exit(run(arguments) if arguments.what == "run" else total(arguments))
