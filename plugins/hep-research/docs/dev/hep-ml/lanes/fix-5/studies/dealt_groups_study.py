"""Error rate and power of split_test with one_population (unit FIX-5, card.md). SYNTHETIC. Run in plugins/hep-research.
  dealt_groups_study.py run --out DIR --task I --tasks N [--pilot] [--only TEXT] [--toys N]
  dealt_groups_study.py sum --out DIR
Toy j of case c draws from [20262001, j, c]. "present": without the option. "none": without any condition for few groups."""
import argparse, collections, contextlib, io, json, math, os, sys, tempfile, time
from pathlib import Path
import numpy as np

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
import domain_shift_report as shift  # noqa: E402
import check_training_inputs as checks  # noqa: E402

BASE, PILOT = 20262001, 20261951


def part(rng, runs, first, rows=100, offset=0.1, flag=None, larger=1, spread=0.0, weights=False, move=0.0, scale=1.0, events=False):
    """One part of a sample: runs groups with a feature, and a flag shared by whole runs or a second feature."""
    held = rng.random(runs) < flag if flag is not None else np.zeros(runs, dtype=bool)
    size = rng.integers(1, 4, runs) if events else np.maximum(1, np.round(np.where(held, larger, 1) * rows * np.exp(spread * rng.normal(size=runs)))).astype(int)
    code = np.repeat(np.arange(runs), size)
    X = rng.normal(size=(len(code), 2)) + offset * rng.normal(size=(runs, 2))[code]
    X[:, 0] = X[:, 0] * scale + move
    if flag is not None:
        X[:, 1] = held[code]
    w = np.exp(0.5 * rng.normal(size=len(code)) + 0.5 * rng.normal(size=runs)[code]) if weights else np.ones(len(code))
    return X, w, code + first


def pair(few, many, few_only=None, many_only=None, classifier="logistic", level=0.05, **options):
    def toy(rng):
        target = part(rng, few, 0, **{**options, **(few_only or {})})
        return (*part(rng, many, few, **{**options, **(many_only or {})}), *target), {"alpha": level, "classifier": classifier}
    return toy


def whole_check(rng):
    X, w, run = part(rng, 60, 0, flag=0.1)
    return X, rng.integers(0, 2, len(X)), run, np.array(["train", "val", "test"])[np.repeat([0, 1, 2], [40, 10, 10])[run]]


SIZE = (2000, 135, "max")
CASES = {
    "S1 | 10 beside 50": (*SIZE, pair(10, 50)), "S2 | 20 beside 40": (*SIZE, pair(20, 40)),
    "S3 | 5 beside 25": (2000, 0, "ran", pair(5, 25)), "S3b | 8 beside 40": (*SIZE, pair(8, 40)),
    "S4 | 10 beside 50, flag 10%": (*SIZE, pair(10, 50, flag=0.1)), "S5 | 20 beside 40, flag 5%": (*SIZE, pair(20, 40, flag=0.05)),
    "S6 | 20 beside 100, flag 5% in runs 5 times larger": (*SIZE, pair(20, 100, flag=0.05, larger=5)),
    "S7 | 10 beside 50, offsets 1.0": (*SIZE, pair(10, 50, offset=1.0)), "S8 | 20 beside 40, offsets 1.0": (*SIZE, pair(20, 40, offset=1.0)),
    "S9 | 20 beside 80, unequal sizes, flag 20%": (*SIZE, pair(20, 80, spread=0.7, flag=0.2)),
    "S10 | 20 beside 80, weights, flag 10%": (*SIZE, pair(20, 80, weights=True, flag=0.1)),
    "S11 | 20 beside 40, trees, flag 10%": (500, 42, "max", pair(20, 40, classifier="bdt", flag=0.1)),
    "S12 | 50 beside 10, flag 10%": (*SIZE, pair(50, 10, flag=0.1)),
    "S13 | 200 beside 1,000 events": (*SIZE, pair(200, 1000, events=True)),
    "S14 | the whole check, 40, 10 and 10 runs, flag 10%": (400, 35, "max", None),
    "S15 | 20 runs of 30 rows beside 60 of 120, offsets 1.0": (2000, None, "max", pair(20, 60, dict(rows=30), dict(rows=120), offset=1.0)),
    "S15 | 20 runs of 120 rows beside 60 of 30, offsets 1.0": (2000, None, "max", pair(20, 60, dict(rows=120), dict(rows=30), offset=1.0))}
for few, many in ((10, 50), (20, 40)):
    for row, name, change in (("P1", "move 1", dict(move=1.0)), ("P2", "move 0.3", dict(move=0.3)), ("P2", "scale 1.3", dict(scale=1.3))):
        CASES[f"{row} | {few} beside {many}, {name}"] = (100, 95 if row == "P1" else 10, "min" if row == "P1" else "lost", pair(few, many, change, level=0.01))
for few, many in ((10, 20), (20, 100), (30, 150), (40, 200)):  # for the page
    for name, change in (("move 1", dict(move=1.0)), ("move 0.3", dict(move=0.3)), ("scale 1.3", dict(scale=1.3))):
        CASES[f"page | {few} beside {many}, {name}"] = (100, None, "min", pair(few, many, change, level=0.01))


def finding(rng, folder):
    """Exit code and split findings of the tool on one table."""
    X, label, run, split = whole_check(rng)
    path = Path(folder) / "table.npz"
    np.savez(path, a=X[:, 0], b=X[:, 1], label=label, run=run, part=split)
    text = io.StringIO()
    with contextlib.redirect_stdout(text), contextlib.redirect_stderr(io.StringIO()):
        code = checks.main(["--events", str(path), "--label-column", "label", "--features", "a,b", "--group-column", "run", "--split-column", "part",
                            "--skip", "permuted,duplicates,features,keys,sentinels,source"])
    out = json.loads(text.getvalue())
    return code, bool(out["checks"]["split"]["findings"]), out["checks"]["split"]["tests_not_run"]


def run(args):
    began, counts = time.time(), {}
    condition = shift.side_with_few_groups
    for number, (name, (toys, _, _, make)) in enumerate(CASES.items()):
        if args.only and args.only not in name:
            continue
        found, started = collections.Counter(), time.time()
        for j in range(args.task, args.toys or (100 if args.pilot else toys), args.tasks):
            rng = np.random.default_rng([PILOT if args.pilot else BASE, j, number])
            found["toys"] += 1
            if make is None:
                with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
                    code, hit, open_tests = finding(rng, folder)
                found.update({"rejects": hit, "not-run": bool(open_tests), "exit 0": code == 0})
                continue
            samples, options = make(rng)
            result = shift.split_test(*samples, seed=j, one_population=True, **options)
            found.update([result["status"], str(result["condition_for_few_groups"])] + ["rejects"] * bool(result["rejects"]))
            if options["classifier"] == "logistic":
                found["present: rejects"] += bool(shift.split_test(*samples, seed=j, **options)["rejects"])
                shift.side_with_few_groups = lambda *_: None
                found["none: rejects"] += bool(shift.split_test(*samples, seed=j, **options)["rejects"])
                shift.side_with_few_groups = condition
        counts[name] = {**found, "seconds": round(time.time() - started, 1)}
        print(name, counts[name], flush=True)
    (args.out / f"dealt.{args.task}.json").write_text(json.dumps({"cases": counts, "seconds": time.time() - began}))


def total(args):
    parts, rows = [json.loads(p.read_text()) for p in sorted(args.out.glob("dealt.*.json"))], []
    for name, (toys, limit, side, _) in CASES.items():
        found = collections.Counter()
        for one in parts:
            found.update(one["cases"].get(name, {}))
        n, hits = found["toys"], found["rejects"]
        met = {"max": lambda: hits <= limit, "min": lambda: hits >= limit, "lost": lambda: hits >= found["none: rejects"] - limit, "ran": lambda: found["ok"] == 0}
        rows.append({"case": name, "limit": limit, "side": side, "met": None if limit is None else n == toys and met[side](),
                     "rate": hits / n if n else None, "error": math.sqrt(hits * (n - hits) / n ** 3) if n else None, **{k: v for k, v in found.items() if k != "seconds"}})
        print(rows[-1])
    (args.out / "dealt-groups-results.json").write_text(json.dumps({"synthetic": True, "seed": BASE, "core_seconds": sum(p["seconds"] for p in parts), "rows": rows}, indent=1) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("run", "sum"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--tasks", type=int, default=1)
    parser.add_argument("--toys", type=int)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--only")
    arguments = parser.parse_args()
    arguments.out.mkdir(parents=True, exist_ok=True)
    {"run": run, "sum": total}[arguments.what](arguments)
