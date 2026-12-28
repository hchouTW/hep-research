"""Groups in one sample only: rates of the domain-shift report (unit FIX-2). SYNTHETIC. Run in plugins/hep-research.
  one_sided_study.py run --out DIR --task I --tasks N --released SCRIPT [--pilot] [--only TEXT]     SCRIPT: domain_shift_report.py of 0.93.0
  one_sided_study.py sum --out DIR
Toy i of block j of case c draws from [20261301 + j, c]; the reviewer's cases from [91, i]. "present" is 9f94bc441: the same tests without hidden_groups_test, so
its verdict is `shift` whenever that test alone stopped a rejection (checked directly by same_output.py)."""
import argparse, collections, importlib.util, json, sys, time
from pathlib import Path
import numpy as np

BASE, BLOCK = 20261301, 20
CASES = {}  # name -> (toys, limit, "max" or "min", options of samples())


def add(row, name, toys, limit, kind, **options):
    CASES[f"{row} | {name}"] = (toys, limit, kind, options)


for groups in (20, 40, 100, 200):
    for p in (0.005, 0.01, 0.02, 0.05, 0.1, 0.3):
        if groups in (40, 100) or p in (0.01, 0.02, 0.05, 0.1):
            add("size", f"flag {p:.1%}, target {groups} groups", 400, 33, "max", p=p, groups=groups)
for groups, p in ((20, 0.02), (20, 0.05), (40, 0.01), (40, 0.05), (40, 0.1), (100, 0.01), (100, 0.02), (100, 0.05)):
    add("size", f"flag {p:.1%}, reference {groups} groups", 400, 33, "max", p=p, groups=groups, side="reference")
for shape, options in (("rare value of a continuous feature", dict(shape="sentinel")), ("spike in the middle", dict(shape="spike")), ("rare category", dict(shape="category")),
                       ("two flags", dict(flags=2)), ("five flags", dict(flags=5)), ("unequal groups 0.5", dict(width=0.5)), ("unequal groups 1", dict(width=1.0)),
                       ("80% of the rows", dict(inside=0.8)), ("300 single rows", dict(single=300)), ("weights", dict(weights=0.5)), ("BDT", dict(classifier="bdt"))):
    for p, groups in ((0.05, 40), (0.02, 100)):
        add("shape", f"{shape}, {p:.0%} of {groups} groups", 400, 33, "max", p=p, groups=groups, **options)
for offset in (0.3, 1.0):
    add("shape", f"offsets {offset}, 40 groups", 400, 33, "max", shape="rows", offset=offset)
add("shape", "heavy-tailed tight groups, 40 groups", 400, 33, "max", shape="tight")
for p, groups in ((0.02, 40), (0.05, 40), (0.01, 100)):
    add("diagnosed", f"flag {p:.0%}, target {groups} groups", 120, 13, "max", p=p, groups=groups, reviewer=True)

ROWS = dict(shape="rows")
for side in ("target", "reference"):
    add("power", f"flag 1% to 4% of single rows, {side} 40 groups", 200, 180, "min", **ROWS, side=side, rate=(0.01, 0.04))
    add("power", f"shift 0.3, {side} 40 groups", 200, 180, "min", **ROWS, side=side, move=0.3)
add("power", "flag 1% of single rows, 4% in the reference of 40 groups", 200, 180, "min", **ROWS, side="reference", rate=(0.04, 0.01))
add("power", "loss of a flag of 30%, 40 groups", 200, 180, "min", **ROWS, rate=(0.3, 0.0))
add("power", "loss of a flag of 10%, 100 groups", 200, 180, "min", **ROWS, rate=(0.1, 0.0), groups=100)
RUNS = dict(shape="rows", groups=20, rows=100, single=20000, offset=0.3)
add("power", "shift 0.5, offsets 0.3, 20 runs of 100", 200, 180, "min", **RUNS, move=0.5)
add("power", "correlation 0.5, 40 groups", 200, 180, "min", **ROWS, correlation=0.5)
add("power", "correlation 0.8, offsets 0.3, 20 runs of 100", 200, 180, "min", **RUNS, correlation=0.8)
for groups in (40, 100, 200):
    add("reported power", f"loss of a flag of 5%, {groups} groups", 200, None, "min", **ROWS, rate=(0.05, 0.0), groups=groups)
for name, options in (("shift 0.2, 40 groups", dict(ROWS, move=0.2)), ("shift 0.3, offsets 0.3, 40 groups", dict(ROWS, move=0.3, offset=0.3)),
                      ("shift 0.1, 100 groups of 200, 20,000 rows", dict(ROWS, move=0.1, groups=100, rows=200, single=20000)),
                      ("shift 0.5, offsets 0.3, 20 unequal runs 0.5", dict(RUNS, move=0.5, width=0.5)), ("shift 0.5, offsets 0.3, 8 runs of 100", dict(RUNS, move=0.5, groups=8)),
                      ("shift 1, offsets 0.3, 8 runs of 100", dict(RUNS, move=1.0, groups=8)), ("correlation 0.3, 40 groups", dict(ROWS, correlation=0.3)),
                      ("correlation 0.1, 100 groups of 200, 20,000 rows", dict(ROWS, correlation=0.1, groups=100, rows=200, single=20000)),
                      ("shift 0.3 of one of 5 features, 40 groups", dict(ROWS, move=0.3, features=5)),
                      ("correlation 0.8, offsets 0.3, 20 runs, BDT", dict(RUNS, correlation=0.8, classifier="bdt")),
                      ("flag shared by 1% to 20% of 40 groups", dict(p=0.01, p_groups=0.2)), ("flag shared by 1% to 20% of 100 groups", dict(p=0.01, p_groups=0.2, groups=100))):
    add("reported power", name, 200, None, "min", **options)
for p in (0.02, 0.05):
    add("outside", f"groups with the flag twice as large, {p:.0%} of the rows, 40 groups", 300, None, "max", p=p, larger=True)
    add("outside", f"both in groups: 2,500 events of 2 rows, 40 groups, flag {p:.0%}", 300, None, "max", p=p, other=(2500, 2))
add("outside", "both in groups: 40 and 40, flag 2%", 300, None, "max", p=0.02, other=(40, 50))
add("outside", "both in groups: 100 and 40, flag 2%", 300, None, "max", p=0.02, other=(100, 50))


def shaped(rng, flag, shape):
    """The first feature from the flag: the flag, or another feature that takes one value where the flag is set."""
    if shape == "sentinel":
        return np.where(flag, -999.0, rng.normal(size=len(flag)))
    if shape == "spike":
        return np.where(flag, 0.1, rng.normal(size=len(flag)))
    if shape == "category":
        return np.where(flag, 17, rng.integers(0, 31, len(flag))).astype(float)
    return flag.astype(float)


def in_groups(rng, p, groups, rows, shape, flags, inside, width=0.0, larger=False):
    size = np.full(groups, rows)
    if width:
        size = rng.lognormal(0, width, groups)
        size = np.maximum((size / size.mean() * rows).astype(int), 2)
    k = p / (2 - p) if larger else p  # share of the groups that gives the share p of the rows when these groups are twice as large
    chosen = rng.random((flags, groups)) < k / (1 if larger else inside)
    if larger:
        size = size * (1 + chosen[0])
    g = np.repeat(np.arange(groups), size)
    held = [chosen[i][g] & (rng.random(len(g)) < inside) for i in range(flags)]
    return np.column_stack([shaped(rng, f, shape) for f in held] + [rng.normal(size=len(g))]), g


def in_rows(rng, n, rate, features, correlation, move, offset, groups=None):
    """Independent rows with an offset of each group (of each row without groups, the same law)."""
    x = rng.normal(size=(n, features))
    if correlation:
        x[:, 1] = correlation * x[:, 0] + np.sqrt(1 - correlation ** 2) * x[:, 1]
    if offset:
        x += rng.normal(0, offset, x.shape) if groups is None else rng.normal(0, offset, (groups.max() + 1, features))[groups]
    x[:, 0] += move
    if rate is not None:
        x[:, 0] = rng.random(n) < rate
    return x


def samples(rng, p=0.0, groups=40, rows=50, single=5000, side="target", shape="flag", flags=1, inside=1.0, width=0.0, weights=0.0, larger=False, other=None,
            p_groups=None, rate=None, features=2, correlation=0.0, move=0.0, offset=0.0, classifier="logistic", reviewer=False):
    """(x, weights, groups) of the single rows and of the grouped sample; a change is in the grouped one, a changed rate is (reference, target)."""
    if reviewer:  # the draws of the review, in its order
        g = np.repeat(np.arange(groups), rows)
        flag = (rng.random(groups) < p)[g] & (rng.random(len(g)) < 1.0)
        few = rng.random(single) < p
        a = np.column_stack([few, rng.normal(size=single)]).astype(float)
        b = np.column_stack([flag, rng.normal(size=len(g))]).astype(float)
        h = None
    elif shape == "rows":
        size = np.full(groups, rows)
        if width:
            size = rng.lognormal(0, width, groups)
            size = np.maximum((size / size.mean() * rows).astype(int), 2)
        g, h = np.repeat(np.arange(groups), size), None
        of_single, of_groups = (None, None) if rate is None else rate if side == "target" else rate[::-1]
        a = in_rows(rng, single, of_single, features, 0.0, 0.0, offset)
        b = in_rows(rng, len(g), of_groups, features, correlation, move, offset, g)
    elif shape == "tight":
        g, h = np.repeat(np.arange(groups), rows), None
        a = np.column_stack([rng.standard_t(2, single) + rng.normal(0, 0.05, single), rng.normal(size=single)])
        b = np.column_stack([rng.standard_t(2, groups)[g] + rng.normal(0, 0.05, len(g)), rng.normal(size=len(g))])
    else:
        b, g = in_groups(rng, p if p_groups is None else p_groups, groups, rows, shape, flags, inside, width, larger)
        if other:
            a, h = in_groups(rng, p, *other, shape, flags, inside)
        else:
            a, h = np.column_stack([shaped(rng, rng.random(single) < p, shape) for _ in range(flags)] + [rng.normal(size=single)]), None
    return [(x, rng.lognormal(0, weights, len(x)) if weights else np.ones(len(x)), k) for x, k in ((a, h), (b, g))]


def released_verdict(older, one, two):
    """`shift_detected` of 0.93.0: asymptotic distances of rows, folds by group; both at the full alpha."""
    (x, w, g), (y, v, h) = one, two
    if any(older.ks_test(x[:, i], w, y[:, i], v)["p"] < 0.05 / x.shape[1] for i in range(x.shape[1])):
        return True
    names = [[f"{s}{i}" for i in (range(len(z)) if k is None else k)] for s, z, k in (("r", x, g), ("t", y, h))]
    with np.errstate(over="ignore"):
        return bool(older.classifier_test(x, w, names[0], y, v, names[1], 5)["p"] < 0.05)


def run(a):
    sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
    import domain_shift_report as report
    spec = importlib.util.spec_from_file_location("released_report", a.released)
    older = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(older)
    size, scale = (5, 20) if a.pilot else (BLOCK, 1)
    blocks = [(c, name, j) for c, name in enumerate(CASES) for j in range(max(CASES[name][0] // scale // size, 1)) if a.only in name]
    counts, seconds = collections.defaultdict(collections.Counter), collections.Counter()
    for c, name, j in blocks[a.task::a.tasks]:
        options = CASES[name][3]
        shared = np.random.default_rng([BASE + j + (100000 if a.pilot else 0), c])
        start = time.process_time()
        for i in range(size):
            again = options.get("reviewer")
            rng = np.random.default_rng([91, j * size + i]) if again else shared
            pair = samples(rng, **options)
            if options.get("side") == "reference":
                pair = pair[::-1]
            seed = j * size + i if again else int(rng.integers(2 ** 31))
            out = report.compare_samples(*pair[0], *pair[1], [f"x{k}" for k in range(pair[0][0].shape[1])], alpha=0.05, seed=seed,
                                         classifier=options.get("classifier", "logistic"), same_group_kind=False)
            stopped = {t["test"]: "may miss a value" in t.get("detail", "") for t in out["not_run"]}
            counts[name].update({"toys": 1, out["verdict"]: 1, "by distances": bool(out["drivers"]), "by classifier": bool(out["classifier_test"]["rejects"]),
                                 "distances stopped": stopped.get("feature-distances", False), "classifier stopped": stopped.get("classifier", False),
                                 "present shift": out["verdict"] == "shift" or any(stopped.values())})
            if options.get("classifier") != "bdt":
                counts[name]["released shift"] += released_verdict(older, *pair)
        seconds[name] += time.process_time() - start
    Path(a.out, f"counts.{a.task}.json").write_text(json.dumps({"counts": counts, "seconds": seconds}, indent=1))
    return 0


def total(a):
    counts, seconds = collections.defaultdict(collections.Counter), 0.0
    for f in sorted(Path(a.out).glob("counts.*.json")):
        part = json.loads(f.read_text())
        seconds += sum(part["seconds"].values())
        for name, c in part["counts"].items():
            counts[name].update(c)
    rows, good = [], True
    for name, (toys, limit, kind, _) in CASES.items():
        c, passed = counts[name], None
        if limit is not None:
            passed = c["toys"] == toys and (c["shift"] <= limit if kind == "max" else c["shift"] >= limit)
        good &= passed is not False
        rows.append({"case": name, "limit": limit and f"{kind} {limit}", "passed": passed, **c})
    print(json.dumps({"cpu_hours": seconds / 3600, "all_passed": good, "rows": rows}, indent=1))
    return 0 if good else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("run", "sum")); parser.add_argument("--out", required=True); parser.add_argument("--released")
    parser.add_argument("--task", type=int, default=0); parser.add_argument("--tasks", type=int, default=1)
    parser.add_argument("--pilot", action="store_true"); parser.add_argument("--only", default="")
    arguments = parser.parse_args()
    sys.exit(run(arguments) if arguments.what == "run" else total(arguments))
