"""Toy study of domain_shift_report.py (lane N1). SYNTHETIC. Run in plugins/hep-research of the commit under test.
  toy_study.py run --out DIR --task I --tasks N [--pilot]     counts of the blocks of this task (one JSON file)
  toy_study.py sum --out DIR                                  add the counts and apply the gates of the card
Block j holds 25 toys and draws from seed base + j (pilot: base + 100000 + j, 1/20 of the toys, blocks of 5)."""
import argparse, collections, json, math, resource, sys, time
from pathlib import Path
import numpy as np

BASE = 20261228
CASES = {}  # name -> (toys, limit, kind of limit, keyword arguments of one toy)
for f, n in ((2, 2000), (5, 2000), (20, 5000)):
    CASES[f"n1-size f={f}"] = (400, 33, "max", dict(kind="plain", features=f, rows=n))
for f, limit in ((2, 95), (5, 95), (20, None)):
    CASES[f"n1-power f={f}"] = (100, limit, "min", dict(kind="plain", features=f, rows=20000, correlation=0.1))
for reference in ("runs", 2000, 20000):
    for offset in (0.0, 0.3, 1.0):
        for weights in (False, True):
            CASES[f"n2-size reference={reference} offset={offset} weights={'spread' if weights else 'unit'}"] = (
                1000, 100, "max", dict(kind="runs", reference=reference, offset=offset, weights=weights))
CASES["n2-power"] = (100, 90, "min", dict(kind="runs", reference="runs", offset=0.3, weights=False, shift=0.5))
for offset in (0.3, 1.0):
    CASES[f"report 8 groups offset={offset}"] = (400, None, "max", dict(kind="runs", reference="runs", offset=offset, weights=False, groups=8))
CASES["report bdt f=2"] = (400, None, "max", dict(kind="plain", features=2, rows=2000, classifier="bdt"))
CASES["report bdt power f=2 correlation=0.1"] = (100, None, "min", dict(kind="plain", features=2, rows=20000, correlation=0.1, classifier="bdt"))

for width in ("ln0.5", "ln1", "ln1.5", "one50%", "one80%"):
    for reference in ("runs", 20000):
        for offset in (0.3, 1.0):
            CASES[f"unequal runs sizes={width} reference={reference} offset={offset}"] = (
                1000, 100, "max", dict(kind="runs", reference=reference, offset=offset, sizes=width))
for offset in (0.3, 1.0):
    CASES[f"unequal runs sizes=ln1.5 reference=runs offset={offset} groups=60"] = (
        1000, 100, "max", dict(kind="runs", reference="runs", offset=offset, sizes="ln1.5", groups=60))
for offset in (0.3, 1.0):
    CASES[f"report 8 groups reference=20000 offset={offset}"] = (1000, None, "max", dict(kind="runs", reference=20000, offset=offset, groups=8))
CASES["report power unequal runs sizes=ln0.5"] = (100, None, "min", dict(kind="runs", reference="runs", offset=0.3, shift=0.5, sizes="ln0.5"))

SIZES = (None, "one18%", "one20%", "one25%", "one30%")
for width in SIZES[1:]:
    for reference in ("runs", 20000):
        for offset in (0.3, 1.0):
            CASES[f"large run sizes={width} reference={reference} offset={offset}"] = (
                1000, 100, "max", dict(kind="runs", reference=reference, offset=offset, sizes=width))
for label, limit, change in (("shift=1", 50, dict(shift=1.0)), ("correlation=0.8", 50, dict(correlation=0.8)), ("shift=0.5", None, dict(shift=0.5))):
    for width in SIZES:
        CASES[f"missed {label} sizes={width or 'equal'}"] = (1000, limit, "max false", dict(kind="runs", reference="runs", offset=0.3, sizes=width, **change))
for shift in (0.5, 1.0):
    CASES[f"report missed shift={shift} 8 equal runs"] = (1000, None, "max false", dict(kind="runs", reference="runs", offset=0.3, shift=shift, groups=8))
CASES["report missed shift=1 sizes=ln0.5"] = (1000, None, "max false", dict(kind="runs", reference="runs", offset=0.3, shift=1.0, sizes="ln0.5"))

for width in (1.0, 2.0, 3.0, 4.0, "20%", "30%", "60%"):
    heavy, equal = dict(rows=3000, width=width), dict(runs=20, rows=100)
    for label, pair in (("as reference beside runs", (heavy, equal)), ("as target beside runs", (equal, heavy)), ("beside unit rows", (heavy, dict(rows=2000)))):
        CASES[f"heavy weights={width} {label}"] = (1000, 100, "max", dict(kind="pair", pair=pair))
CASES["heavy weights=3.0 inside runs of both"] = (1000, 100, "max", dict(kind="pair", pair=(dict(runs=20, rows=100, width=3.0),) * 2))
for label, rare, more, pair in (("5000 rows, 100 rows", 0.01, {}, (dict(rows=5000), dict(rows=100))),
                                ("5000 rows, 8 runs of 10", 0.01, {}, (dict(rows=5000), dict(runs=8, rows=10))),
                                ("5000 rows, 8 runs of 10", 0.05, {}, (dict(rows=5000), dict(runs=8, rows=10))),
                                ("20 runs of 100, 8 runs of 10", 0.01, {}, (dict(runs=20, rows=100), dict(runs=8, rows=10))),
                                ("8 runs of 10, 8 runs of 10", 0.01, {}, (dict(runs=8, rows=10),) * 2),
                                ("alone, 5000 rows, 100 rows", 0.01, dict(features=1), (dict(rows=5000), dict(rows=100)))):
    CASES[f"rare value {rare:.0%} {label}"] = (1000, 100, "max", dict(kind="pair", pair=pair, rare=rare, **more))
for correlation in (0.8, 0.95):
    CASES[f"report missed correlation={correlation} 8 equal runs"] = (1000, None, "max false", dict(kind="runs", reference="runs", offset=0.3, correlation=correlation, groups=8))
CASES["report missed shift=0.5 weights=2.0 beside unit rows"] = (1000, None, "max false", dict(kind="pair", shift=0.5, pair=(dict(rows=3000, width=2.0), dict(rows=2000))))


def one_side(rng, features, rare, rows, runs=None, width=None):
    """Rows, weights and run numbers of one sample; without runs every row has its own offset, the same distribution."""
    n = rows * (runs or 1)
    k = np.repeat(np.arange(runs), rows) if runs else None
    x = rng.normal(size=(n, features)) + (rng.normal(0, 0.3, (runs, features))[k] if runs else rng.normal(0, 0.3, (n, features)))
    if rare:
        x[:, 0] = rng.random(n) < rare
    w = np.ones(n)
    if isinstance(width, float):
        w = rng.lognormal(0, width, n)
    elif width:
        share = float(width[:-1]) / 100
        w[0] = (n - 1) * share / (1 - share)
    return x, w, k


def grouped(rng, groups, offset, weights, rows=100, features=2, sizes=None, correlation=0.0):
    if sizes and sizes.startswith("ln"):  # log-normal numbers of rows, 100 on average
        n = rng.lognormal(0, float(sizes[2:]), groups)
        rows = np.maximum((n / n.mean() * rows).astype(int), 2)
    elif sizes:  # one run holds this share of all rows
        share = float(sizes[3:-1]) / 100
        rows = np.r_[int(rows * (groups - 1) * share / (1 - share)), np.full(groups - 1, rows)]
    k = np.repeat(np.arange(groups), rows)
    x = rng.normal(size=(len(k), features))
    if correlation:
        x[:, 1] = correlation * x[:, 0] + math.sqrt(1 - correlation ** 2) * x[:, 1]
    x += rng.normal(0, offset, (groups, features))[k]
    return x, rng.lognormal(0, 0.5, len(k)) if weights else np.ones(len(k)), k


def toy(dsr, rng, kind, features=2, rows=2000, correlation=0.0, reference="runs", offset=0.0, weights=False, shift=0.0,
        groups=20, classifier="logistic", sizes=None, pair=None, rare=None):
    seed = int(rng.integers(2 ** 31))
    names = [f"x{i}" for i in range(features)]
    if kind == "plain":
        xr, xt = rng.normal(size=(2, rows, features))
        xt[:, 1] = correlation * xt[:, 0] + math.sqrt(1 - correlation ** 2) * xt[:, 1]
        return dsr.compare_samples(xr, np.ones(rows), None, xt, np.ones(rows), None, names, alpha=0.05, seed=seed,
                                   classifier=classifier)
    if kind == "pair":
        (xr, wr, gr), (xt, wt, gt) = (one_side(rng, features, rare, **side) for side in pair)
        xt[:, 0] += shift
        return dsr.compare_samples(xr, wr, gr, xt, wt, gt, names, alpha=0.05, seed=seed, same_group_kind=False)
    xt, wt, gt = grouped(rng, groups, offset, weights, sizes=sizes, correlation=correlation)
    xt[:, 0] += shift
    if reference == "runs":
        xr, wr, gr = grouped(rng, groups, offset, weights, sizes=sizes)
        gr = gr + 1000  # the runs of the two samples are different runs
    else:  # simulation: rows of the same marginal distribution, each with its own offset
        xr = rng.normal(0, math.sqrt(1 + offset ** 2), (reference, features))
        wr, gr = rng.lognormal(0, 0.5, reference) if weights else np.ones(reference), None
    return dsr.compare_samples(xr, wr, gr, xt, wt, gt, names, alpha=0.05, seed=seed)


def run(a):
    sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
    import domain_shift_report as dsr
    size, scale = (5, 20) if a.pilot else (25, 1)
    blocks = [(c, name, j) for c, name in enumerate(CASES) for j in range(CASES[name][0] // scale // size) if name.startswith(tuple(a.only.split(",")))]
    counts, seconds, critical = collections.defaultdict(collections.Counter), collections.Counter(), collections.defaultdict(lambda: ([], []))
    for c, name, j in blocks[a.task::a.tasks]:
        rng = np.random.default_rng([BASE + j + (100000 if a.pilot else 0), c])
        start = time.process_time()
        for _ in range(size):
            out = toy(dsr, rng, **CASES[name][3])
            clf = out["classifier_test"]
            counts[name].update(toys=1, shift=out["shift_detected"] is True, undecided=out["shift_detected"] is None,
                                missed=out["shift_detected"] is False, distances=bool(out["drivers"]), classifier=bool(clf["rejects"]),
                                distances_not_run=any(t["test"] == "feature-distances" for t in out["not_run"]),
                                classifier_not_run=clf["status"] == "not-run")
            for values, value in zip(critical[name], (out["features"]["x0"]["ks"].get("critical_d"), clf["critical_auc"])):
                if value is not None:
                    values.append(round(value, 4))
        seconds[name] += time.process_time() - start
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    Path(a.out, f"counts.{a.task}.json").write_text(json.dumps({"counts": counts, "cpu_seconds": seconds, "critical": critical, "peak_mb": peak}, indent=1))


def total(a):
    counts, seconds, critical = collections.defaultdict(collections.Counter), collections.Counter(), collections.defaultdict(lambda: ([], []))
    files = sorted(Path(a.out).glob("counts.*.json"))
    for f in files:
        d = json.loads(f.read_text())
        for name, c in d["counts"].items():
            counts[name].update(c)
            for values, more in zip(critical[name], d["critical"].get(name, ())):
                values.extend(more)
        seconds.update(d["cpu_seconds"])
    rows, good = [], True
    for name, (toys, limit, kind, _) in CASES.items():
        c = counts[name]
        counted = c["missed"] if kind == "max false" else c["shift"]
        passed = None if limit is None else bool(c["toys"] == toys and (counted >= limit if kind == "min" else counted <= limit))
        good &= passed is not False
        rows.append({"case": name, **c, "limit": None if limit is None else f"{kind} {limit}", "passed": passed,
                     "median_critical_distance_and_auc": [round(float(np.median(v)), 3) if v else None for v in critical[name]],
                     "rate_among_decided": round(c["shift"] / max(c["toys"] - c["undecided"], 1), 4),
                     "cpu_ms_per_toy": round(1000 * seconds[name] / max(c["toys"], 1))})
    print(json.dumps({"files": len(files), "cpu_hours": sum(seconds.values()) / 3600, "all_passed": good, "rows": rows}, indent=1))
    return 0 if good else 1


p = argparse.ArgumentParser()
p.add_argument("what", choices=("run", "sum")); p.add_argument("--out", required=True)
p.add_argument("--task", type=int, default=0); p.add_argument("--tasks", type=int, default=1); p.add_argument("--pilot", action="store_true"); p.add_argument("--only", default="")
a = p.parse_args()
sys.exit(run(a) if a.what == "run" else total(a))
