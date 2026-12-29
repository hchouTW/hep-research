"""Groups of different kinds in both samples (two names of the group columns): rates of the domain-shift report (unit FIX-2, round 3). SYNTHETIC. Run in plugins/hep-research.
  two_kinds_study.py run --out DIR --task I --tasks N --released SCRIPT [--pilot] [--only TEXT]     SCRIPT: domain_shift_report.py of 0.93.0
  two_kinds_study.py sum --out DIR
Toy block j of case c draws from [20262101 + j, c]. "one name" is the verdict of the same toy with same_group_kind=True."""
import argparse, collections, importlib.util, json, sys, time
from pathlib import Path
import numpy as np
import one_sided_study as single_rows

BASE, BLOCK = 20262101, 20
CASES = {}  # name -> (toys, limit, "max" or "min", options)
SIZE, POWER, OPEN = (240, 22, "max"), (200, 180, "min"), (100, None, "min")


def add(row, name, rule, **options):
    CASES[f"{row} | {name}"] = (*rule, options)


for files, runs, p in ((40, 40, 0.02), (40, 40, 0.05), (40, 40, 0.1), (100, 100, 0.02), (20, 20, 0.05), (28, 20, 0.05), (20, 40, 0.05), (100, 40, 0.02)):
    add("size", f"{files} files beside {runs} runs, flag {p:.0%}", SIZE, first=files, second=runs, p=p)
add("size", "runs as reference, 40 beside 40 files, flag 5%", SIZE, first=40, second=40, p=0.05, turned=True)
for name, options in (("two flags", dict(flags=2)), ("spike", dict(shape="spike")), ("weights", dict(weights=0.5)), ("unequal groups 0.5", dict(width=0.5)), ("BDT", dict(classifier="bdt"))):
    add("size", f"{name}, 40 files beside 40 runs, 3%", SIZE, first=40, second=40, p=0.03, **options)
add("size", "40 beside 40 runs, both share a flag of 5%", SIZE, first=40, second=40, p=0.05, files=False)
add("size", "40 beside 40 runs, offsets 0.3", SIZE, first=40, second=40, shape="rows", offset=0.3)
RUNS = dict(shape="rows", first=40, second=40)
add("power", "40 beside 40, shift 0.5, offsets 0.3", POWER, **RUNS, move=0.5, offset=0.3)
add("power", "40 beside 40, loss of a flag of 30%", POWER, **RUNS, rate=(0.3, 0.0))
add("power", "40 beside 40, correlation 0.8", POWER, **RUNS, correlation=0.8)
for name, options in (("shift 0.3", dict(move=0.3)), ("shift 0.3, offsets 0.3", dict(move=0.3, offset=0.3)), ("correlation 0.5", dict(correlation=0.5)), ("flag 1% to 4%", dict(rate=(0.01, 0.04))),
                      ("flag 4% to 1%", dict(rate=(0.04, 0.01)))):
    add("price", f"40 beside 40, {name}", OPEN, **RUNS, **options)
for move in (0.5, 1.0):
    add("price", f"20 beside 20, shift {move}, offsets 0.3", OPEN, shape="rows", first=20, second=20, move=move, offset=0.3)
add("price", "100 beside 100, shift 0.3, offsets 0.3", OPEN, shape="rows", first=100, second=100, move=0.3, offset=0.3)
add("price", "100 beside 100, flag 1% to 4%", OPEN, shape="rows", first=100, second=100, rate=(0.01, 0.04))


def samples(rng, first, second, p=0.0, shape="flag", flags=1, width=0.0, weights=0.0, files=True, turned=False, rate=None, move=0.0, offset=0.0, correlation=0.0, classifier=None):
    """(x, weights, groups) of both samples; a change is in the second."""
    if shape == "rows":
        g, h = np.arange(first).repeat(50), np.arange(second).repeat(50)
        before, after = rate or (None, None)
        a, b = single_rows.in_rows(rng, len(g), before, 2, 0.0, 0.0, offset, g), single_rows.in_rows(rng, len(h), after, 2, correlation, move, offset, h)
    else:
        b, h = single_rows.in_groups(rng, p, second, 50, shape, flags, 1.0, width)
        if files:
            g = np.arange(first).repeat(125)
            a = np.column_stack([single_rows.shaped(rng, rng.random(len(g)) < p, shape) for _ in range(flags)] + [rng.normal(size=len(g))])
        else:
            a, g = single_rows.in_groups(rng, p, first, 50, shape, flags, 1.0, width)
    out = [(x, rng.lognormal(0, weights, len(x)) if weights else np.ones(len(x)), k) for x, k in ((a, g), (b, h))]
    return out[::-1] if turned else out


def run(a):
    sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
    import domain_shift_report as report
    spec = importlib.util.spec_from_file_location("released_report", a.released)
    older = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(older)
    blocks = [(c, name, j) for c, name in enumerate(CASES) for j in range(1 if a.pilot else CASES[name][0] // BLOCK) if a.only in name]
    counts, seconds = collections.defaultdict(collections.Counter), collections.Counter()
    for c, name, j in blocks[a.task::a.tasks]:
        options, start = CASES[name][3], time.process_time()
        rng = np.random.default_rng([BASE + j + (100000 if a.pilot else 0), c])
        for _ in range(a.pilot or BLOCK):
            pair, seed = samples(rng, **options), int(rng.integers(2 ** 31))
            two, one = (report.compare_samples(*pair[0], *pair[1], [f"x{k}" for k in range(pair[0][0].shape[1])], alpha=0.05, seed=seed,
                                               classifier=options.get("classifier", "logistic"), same_group_kind=same) for same in (False, True))
            counts[name].update({"toys": 1, two["verdict"]: 1, f"one name {one['verdict']}": 1})
            if options.get("classifier") != "bdt":
                counts[name]["released shift"] += single_rows.released_verdict(older, *pair)
        seconds[name] += time.process_time() - start
    Path(a.out, f"counts.{a.task}.json").write_text(json.dumps({"counts": counts, "seconds": seconds}, indent=1))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("run", "sum")); parser.add_argument("--out", required=True); parser.add_argument("--released")
    parser.add_argument("--task", type=int, default=0); parser.add_argument("--tasks", type=int, default=1)
    parser.add_argument("--pilot", type=int, default=0, help="toys per case, not counted"); parser.add_argument("--only", default="")
    arguments = parser.parse_args()
    single_rows.CASES = CASES  # for the table
    sys.exit(run(arguments) if arguments.what == "run" else single_rows.total(arguments))
