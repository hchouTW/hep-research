"""False alarms and power of generative_report.py with groups in one sample or in unequal numbers (port of FIX-2, port-card.md). SYNTHETIC.
Run in plugins/hep-research.   port_study.py run --out DIR --task I --tasks N [--pilot] [--only TEXT] [--toys N]
                               port_study.py same --out DIR --parent generative_report.py of the parent commit
                               port_study.py sum --out DIR
Toy j of case c draws from [20261901, j, c]. "without" is the same report without the condition for missed groups in the feature tests."""
import argparse, collections, importlib.util, json, sys, time
from pathlib import Path
import numpy as np

sys.dont_write_bytecode = True
ROOT = Path.cwd()
sys.path[:0] = [str(ROOT), str(ROOT / "skills/hep-ml/scripts"), str(ROOT / "docs/dev/hep-ml/lanes/i/studies")]
import generative_report as report  # noqa: E402
import acceptance_study as lane_i  # noqa: E402

BASE, PILOT = 20261901, 20261801
SIZE, POWER = (240, 22, "max"), (100, 90, "min")
CASES = {}


def flags(few, other, p, first=False, kinds=False, rows=25, offset=0.5, move=0.0, rate=None, number=1):
    """few groups of 25 rows beside other single rows (None) or other groups. number flags are shared by whole groups, each with probability p."""
    names = ["flag", *(f"flag_{k}" for k in range(2, number + 1))]

    def side(rng, groups, single, shifted):
        n = groups * rows if groups else single
        code = np.repeat(np.arange(groups), rows) if groups else np.arange(n)
        units = groups or n
        p_here = rate if shifted and rate is not None else p
        X = np.column_stack([rng.normal(size=n) + offset * rng.normal(size=units)[code] + move * shifted,
                             np.exp(rng.normal(size=n) + offset * rng.normal(size=units)[code]), rng.random((units, number))[code] < p_here])
        return lane_i.sample(X, None, code if groups else None)

    def toy(rng):
        small, large = side(rng, few, None, True), side(rng, other, 5000, False)
        columns = {"reference": "run", "generated": "file"} if kinds else {"reference": "run" if first or other else None, "generated": "run" if not first or other else None}
        config = lane_i.configuration(["a", "b", *names], conditions=[], group_column=columns, same_group_kind=not kinds, pairs=[["a", "b"]])
        return config, *((small, large) if first else (large, small))
    return toy


def energy_bins(toy):
    def pair(rng):
        config = lane_i.configuration(lane_i.features_of(toy), group_column={"generated": "particle"})
        return config, lane_i.ungrouped(rng, toy, 1000), lane_i.grouped(rng, toy, 40, 25)
    return pair


def shifted_groups(kind):
    def pair(rng):
        config = lane_i.configuration(lane_i.features_of("A"), group_column="particle", same_group_kind=kind)
        first, second = (lane_i.grouped(rng, "A", 40, 25) for _ in range(2))
        second["X"][:, 3] += 0.5
        return config, first, second
    return pair


for few, shares in ((40, (0.025, 0.1, 0.25, 0.4)), (100, (0.03, 0.1, 0.25))):
    for p in shares:
        CASES[f"{'P1' if few == 40 else 'P2'} | {few} groups beside 5,000 rows, flag {p:.1%}"] = (*SIZE, flags(few, None, p))
CASES["P1 | full simulation in 40 groups, 5,000 generated rows, flag 25.0%"] = (*SIZE, flags(40, None, 0.25, first=True))
for other in (64, 120, 2500):
    for p in (0.05, 0.25):
        CASES[f"P3 | 40 beside {other} groups, flag {p:.1%}"] = (*SIZE, flags(40, other, p))
for p in (0.05, 0.25):
    CASES[f"P4 | two kinds, 40 beside 40 groups, flag {p:.1%}"] = (*SIZE, flags(40, 40, p, kinds=True))
for other in (None, 64, 2500):
    CASES[f"P9 | 20 flags of 30.0%, 40 groups beside {'5,000 rows' if other is None else f'{other} groups'}"] = (*SIZE, flags(40, other, 0.3, number=20))
CASES["P9 | two kinds, 20 flags of 30.0%, 40 beside 40 groups"] = (*SIZE, flags(40, 40, 0.3, kinds=True, number=20))
CASES["P5 | groups-in-one of lane I, toy A in 5 bins"] = (400, 33, "max", energy_bins("A"))
CASES["P5 | toy B (zeros, counts) in 5 bins"] = (*SIZE, energy_bins("B"))
for other in (None, 2500):
    where = "5,000 rows" if other is None else f"{other} groups"
    CASES[f"P6 | shift 1.0, offsets 0.3, 40 groups beside {where}"] = (*POWER, flags(40, other, 0.25, offset=0.3, move=1.0))
    CASES[f"P8 | shift 0.5, offsets 0.3, 40 groups beside {where}"] = (100, None, "min", flags(40, other, 0.25, offset=0.3, move=0.5))
    CASES[f"P8 | flag 25% to 50% of the groups, 40 groups beside {where}"] = (100, None, "min", flags(40, other, 0.25, rate=0.5))
for kind in (True, False):
    CASES[f"P8 | toy A, shift 0.5, 40 beside 40 groups per bin, {'one kind' if kind else 'two kinds'}"] = (100, None, "min", shifted_groups(kind))


def verdict(config, reference, generated):
    out = report.compare(config, reference, generated, with_power=False, descriptive=False)[1]
    return {"verdict": out["verdict"], "features": sum(f["feature"] is not None for f in out["findings"]), "split": sum(f["feature"] is None for f in out["findings"]),
            "by_chance": any("not decided" in r for r in out["reasons"])}


def run(args):
    counts, began = {}, time.time()
    hidden = report.hidden_groups_p
    for number, (name, (toys, _, _, make)) in enumerate(CASES.items()):
        if args.only and args.only not in name:
            continue
        found = collections.Counter()
        started = time.time()
        for j in range(args.task, args.toys or (20 if args.pilot else toys), args.tasks):
            config, *pair = make(np.random.default_rng([PILOT if args.pilot else BASE, j, number]))
            result = verdict(config, *pair)
            report.hidden_groups_p = lambda *_: None
            without = verdict(config, *pair)
            report.hidden_groups_p = hidden
            found.update({"toys": 1, result["verdict"]: 1, "by_feature": result["features"] > 0, "by_split_test": result["split"] > 0, "by_chance": result["by_chance"],
                          "without: difference-found": without["verdict"] == "difference-found", "without: by_feature": without["features"] > 0})
        counts[name] = {**found, "seconds": time.time() - started}
        print(name, dict(found), f"{counts[name]['seconds']:.0f} s", flush=True)
    (args.out / f"port.{args.task}.json").write_text(json.dumps({"cases": counts, "seconds": time.time() - began}))


def same(args):
    """Reports that the port must not change: no groups, and groups of one kind in equal numbers."""
    spec = importlib.util.spec_from_file_location("parent_report", args.parent)
    parent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parent)
    equal, total = 0, 0
    for j in range(20):
        rng = np.random.default_rng([BASE, 1000 + j])
        kinds = [(lane_i.configuration(lane_i.features_of("A")), lane_i.pair_of_samples("A", rng, 300)),
                 (lane_i.configuration(lane_i.features_of("B")), lane_i.pair_of_samples("B", rng, 300)),
                 (lane_i.configuration(lane_i.features_of("B"), group_column="particle"), [lane_i.grouped(rng, "B", 40, 10) for _ in range(2)])]
        for config, pair in kinds:
            config["power_repeats"] = 20
            texts = [json.dumps(tool.compare(config, *pair), sort_keys=True, default=str) for tool in (report, parent)]
            equal, total = equal + (texts[0] == texts[1]), total + 1
    (args.out / "same.json").write_text(json.dumps({"P7 | reports equal to the parent": [equal, total]}))
    print(equal, "of", total)


def total(args):
    parts = [json.loads(p.read_text()) for p in sorted(args.out.glob("port.*.json"))]
    rows = []
    for name, (toys, limit, side, _) in CASES.items():
        found = collections.Counter()
        for part in parts:
            found.update(part["cases"].get(name, {}))
        value = found["difference-found"]
        met = None if limit is None else found["toys"] == toys and (value <= limit if side == "max" else value >= limit)
        rows.append({"case": name, "limit": limit, "side": side, "met": met, **{k: v for k, v in found.items() if k != "seconds"}})
    same_file = args.out / "same.json"
    out = {"synthetic": True, "seed": BASE, "core_seconds": sum(p["seconds"] for p in parts), "rows": rows, **(json.loads(same_file.read_text()) if same_file.exists() else {})}
    (args.out / "port-results.json").write_text(json.dumps(out, indent=1) + "\n")
    for row in rows:
        print(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("run", "same", "sum"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--tasks", type=int, default=1)
    parser.add_argument("--toys", type=int)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--only")
    arguments = parser.parse_args()
    arguments.out.mkdir(parents=True, exist_ok=True)
    {"run": run, "same": same, "sum": total}[arguments.what](arguments)
