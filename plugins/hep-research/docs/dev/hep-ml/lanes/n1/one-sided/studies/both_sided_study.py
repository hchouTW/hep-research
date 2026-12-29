"""Groups in both samples, clearly more in one: rates of the domain-shift report (unit FIX-2, round 2). SYNTHETIC. Run in plugins/hep-research.
  both_sided_study.py run --out DIR --task I --tasks N --released SCRIPT [--pilot] [--only TEXT]     SCRIPT: domain_shift_report.py of 0.93.0
  both_sided_study.py sum --out DIR
Toy block j of case c draws from [20261701 + j, c]. "present" is 6ddf54874: the same tests without the condition, so its verdict is `shift`
whenever the condition alone stopped a rejection (checked directly by same_output.py)."""
import argparse, collections, importlib.util, json, sys, time
from pathlib import Path
import numpy as np
import one_sided_study as single_rows

BASE, BLOCK = 20261701, 20
CASES = {}  # name -> (toys, limit, "max" or "min", options)
SIZE, POWER = (240, 22, "max"), (100, 90, "min")


def add(row, name, rule, **options):
    CASES[f"{row} | {name}"] = (*rule, options)


for few in (10, 20, 40, 100):
    for ratio, held in ((1.4, (3,)), (1.6, (1, 3)), (3, (1, 3)), (12, (1, 3)), (60, (1,))):
        for k in held:
            add("size", f"{few} beside {round(few * ratio)} groups, flag {k / few:.1%}", SIZE, p=k / few, few=few, ratio=ratio)
for few, ratio, k in ((20, 1.6, 3), (20, 12, 1), (40, 3, 3), (40, 62.5, 1), (100, 12, 3)):
    add("size", f"few as reference, {few} beside {round(few * ratio)} groups, flag {k / few:.1%}", SIZE, p=k / few, few=few, ratio=ratio, first=True)
add("size", "100 beside 5000 groups, flag 0.5%", SIZE, p=0.005, few=100, ratio=50)
add("size", "40 beside 40 groups, flag 5.0%", SIZE, p=0.05, few=40, ratio=1)
for shape, options in (("rare value of a continuous feature", dict(shape="sentinel")), ("spike in the middle", dict(shape="spike")), ("rare category", dict(shape="category")), ("two flags", dict(flags=2)),
                       ("five flags", dict(flags=5)), ("unequal groups 0.5", dict(width=0.5)), ("unequal groups 1", dict(width=1.0)), ("80% of the rows", dict(inside=0.8)), ("weights", dict(weights=0.5)),
                       ("BDT", dict(classifier="bdt"))):
    for ratio, p in ((3, 0.06), (62.5, 0.03)):
        add("shape", f"{shape}, 40 beside {round(40 * ratio)} groups", SIZE, p=p, few=40, ratio=ratio, **options)
for flags in (2, 5):
    add("shape", f"{flags} flags, 40 beside 56 groups", SIZE, p=0.08, few=40, ratio=1.4, flags=flags)
for ratio in (3, 62.5):
    for offset in (0.3, 1.0):
        add("shape", f"offsets {offset}, 40 beside {round(40 * ratio)} groups", SIZE, shape="rows", few=40, ratio=ratio, offset=offset)
    add("shape", f"heavy-tailed tight groups, 40 beside {round(40 * ratio)} groups", SIZE, shape="tight", few=40, ratio=ratio)
add("shape", "event weights that depend on the content, 40 beside 2500 groups", SIZE, shape="rows", few=40, ratio=62.5, tilt=0.5, move=0.5)

RUNS = dict(shape="rows", few=40, ratio=62.5)
for first in (False, True):
    where = "few as reference, " * first
    add("power", where + "shift 0.5, offsets 0.3, 40 beside 2500 groups", POWER, **RUNS, move=0.5, offset=0.3, first=first)
    add("power", where + "flag 1% to 4%, 40 beside 2500 groups", POWER, **RUNS, rate=(0.01, 0.04), first=first)
add("power", "loss of a flag of 30%, 40 beside 2500 groups", POWER, **RUNS, rate=(0.3, 0.0))
add("power", "correlation 0.5, 40 beside 2500 groups", POWER, **RUNS, correlation=0.5)
add("power", "loss of a flag of 10%, 100 beside 5000 groups", POWER, shape="rows", few=100, ratio=50, rate=(0.1, 0.0))
add("power", "shift 0.5 by weights that depend on the content, 40 beside 2500 groups", POWER, **RUNS, tilt=0.5)
for ratio in (1.6, 3):
    add("power", f"shift 0.5, offsets 0.3, 40 beside {round(40 * ratio)} groups", POWER, shape="rows", few=40, ratio=ratio, move=0.5, offset=0.3)
    add("power", f"correlation 0.5, 40 beside {round(40 * ratio)} groups", POWER, shape="rows", few=40, ratio=ratio, correlation=0.5)
OPEN, WIDE = (100, None, "min"), (240, None, "max")
for ratio in (1.4, 1.6, 2, 3, 62.5):
    add("reported power", f"shift 0.3, offsets 0.3, 40 beside {round(40 * ratio)} groups", OPEN, shape="rows", few=40, ratio=ratio, move=0.3, offset=0.3)
add("reported power", "shift 0.5, offsets 0.3, 20 beside 2500 groups", OPEN, shape="rows", few=20, ratio=125, move=0.5, offset=0.3)
add("reported power", "flag 4% to 1%, 40 beside 2500 groups", OPEN, **RUNS, rate=(0.04, 0.01))
for size in (3, 5, 10):
    add("outside", f"groups with the flag {size} times larger, 5% of the rows, 40 groups beside 5,000 single rows", WIDE, p=0.05, few=40, ratio=None, larger=size)
    add("outside", f"groups with the flag {size} times larger, 5% of the rows, 40 beside 2500 groups", WIDE, p=0.05, few=40, ratio=62.5, larger=size)
for few in (40, 100):
    add("outside", f"{few} files with the flag in 2% of the rows beside {few} groups that share it", WIDE, p=0.02, few=few, ratio=1, files=True)

for size in (3, 5, 10):  # added after the counted run: here 5% of the groups have the flag, so more of the rows
    for ratio, beside in ((None, "5,000 single rows"), (62.5, "2500 groups")):
        add("outside", f"5% of 40 groups have the flag and are {size} times larger, beside {beside}", (120, None, "max"), p=0.05 * size / (1 + 0.05 * (size - 1)), few=40, ratio=ratio, larger=size)


def larger_groups(rng, p, groups, rows, factor):
    """Groups with the flag have factor times the rows, and p is the share of the rows with it."""
    chosen = rng.random(groups) < p / (factor - p * (factor - 1))
    g = np.repeat(np.arange(groups), np.where(chosen, factor * rows, rows))
    return np.column_stack([chosen[g], rng.normal(size=len(g))]).astype(float), g


def one_sample(rng, groups, rows, shape="flag", p=0.0, flags=1, inside=1.0, width=0.0, larger=1, rate=None, move=0.0, offset=0.0, correlation=0.0):
    if larger > 1:
        return larger_groups(rng, p, groups, rows, larger)
    if shape not in ("rows", "tight"):
        return single_rows.in_groups(rng, p, groups, rows, shape, flags, inside, width)
    g = np.repeat(np.arange(groups), rows)
    if shape == "tight":
        return np.column_stack([rng.standard_t(2, groups)[g] + rng.normal(0, 0.05, len(g)), rng.normal(size=len(g))]), g
    return single_rows.in_rows(rng, len(g), rate, 2, correlation, move, offset, g), g


def samples(rng, few, ratio, first=False, weights=0.0, tilt=0.0, files=False, rate=None, move=0.0, correlation=0.0, classifier=None, **law):
    """(x, weights, groups) of the sample with many groups and of the one with few; a change is in the few."""
    many = None if ratio is None else round(few * ratio)
    before, after = rate or (None, None)
    if many is None:
        a, g = np.column_stack([rng.random(5000) < law["p"], rng.normal(size=5000)]).astype(float), None
    elif files:
        g = np.repeat(np.arange(many), 125)
        a = np.column_stack([rng.random(len(g)) < law["p"], rng.normal(size=len(g))]).astype(float)
    else:
        a, g = one_sample(rng, many, max(4000 // many, 2), rate=before, **law)
    b, h = one_sample(rng, few, 50, rate=after, move=move, correlation=correlation, **law)
    out = []
    for x, k in ((a, g), (b, h)):
        out.append((x, rng.lognormal(0, weights, len(x)) if weights else np.ones(len(x)), k))
    if tilt:  # exp(tilt x) moves the mean of a normal law by tilt
        out[0] = a, np.exp(tilt * a[:, 0]), g
    return out[::-1] if first else out


def run(a):
    sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
    import domain_shift_report as report
    spec = importlib.util.spec_from_file_location("released_report", a.released)
    older = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(older)
    size, scale = (3, 100) if a.pilot else (BLOCK, 1)
    blocks = [(c, name, j) for c, name in enumerate(CASES) for j in range(max(CASES[name][0] // scale // size, 1)) if a.only in name]
    counts, seconds = collections.defaultdict(collections.Counter), collections.Counter()
    for c, name, j in blocks[a.task::a.tasks]:
        options, start = CASES[name][3], time.process_time()
        rng = np.random.default_rng([BASE + j + (100000 if a.pilot else 0), c])
        for _ in range(size):
            pair = samples(rng, **options)
            out = report.compare_samples(*pair[0], *pair[1], [f"x{k}" for k in range(pair[0][0].shape[1])], alpha=0.05, seed=int(rng.integers(2 ** 31)),
                                         classifier=options.get("classifier", "logistic"), same_group_kind=False)
            stopped = {t["test"]: "may miss a value" in t.get("detail", "") for t in out["not_run"]}
            counts[name].update({"toys": 1, out["verdict"]: 1, "distances stopped": stopped.get("feature-distances", False), "classifier stopped": stopped.get("classifier", False),
                                 "present shift": out["verdict"] == "shift" or any(stopped.values())})
            if options.get("classifier") != "bdt":
                counts[name]["released shift"] += single_rows.released_verdict(older, *pair)
        seconds[name] += time.process_time() - start
    Path(a.out, f"counts.{a.task}.json").write_text(json.dumps({"counts": counts, "seconds": seconds}, indent=1))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("run", "sum")); parser.add_argument("--out", required=True); parser.add_argument("--released")
    parser.add_argument("--task", type=int, default=0); parser.add_argument("--tasks", type=int, default=1)
    parser.add_argument("--pilot", action="store_true"); parser.add_argument("--only", default="")
    arguments = parser.parse_args()
    single_rows.CASES = CASES  # for the table
    sys.exit(run(arguments) if arguments.what == "run" else single_rows.total(arguments))
