"""Toy searches of lane G. Usage: toy_searches.py run PLUGIN_ROOT null|even|gain FIRST COUNT OUT.json [JOBS]
                                  toy_searches.py add OUT_FOLDER   (counts and limits of the card)
null: nothing can be learned, nested search. even: the searched parameter has no use, but the classes separate. gain: the
reference cannot learn the problem. Toy i uses the seed 20261228 + i. All numbers are SYNTHETIC."""
import json
import math
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

BASE_SEED = 20261228
COMMON = {"trainer": "train_bdt", "events": "events.npz", "features": ["a", "b", "c"], "label": "kind", "group": "run", "folds": 2,
          "method": "random", "objective": "auc", "trainer_options": {"negative_weights": "reject"}}


def null_events(rng, groups):
    """The label of a group is a coin; its rows share the features up to a small noise. Folds of rows would leak."""
    x = np.repeat(rng.normal(size=(groups, 3)), 4, axis=0) + 0.05 * rng.normal(size=(4 * groups, 3))
    return x, np.repeat(rng.integers(0, 2, groups), 4), np.repeat(np.arange(groups), 4)


def separated_events(rng, groups, product):
    x = rng.normal(size=(2 * groups, 3))
    y = (x[:, 0] * x[:, 1] if product else x[:, 0] + 0.5 * x[:, 1]) + rng.normal(size=2 * groups) > 0
    return x, y.astype(int), np.repeat(np.arange(groups), 2)


def save(path, x, y, group):
    np.savez(path, a=x[:, 0], b=x[:, 1], c=x[:, 2], kind=y, run=group)


def configuration(kind, seed):
    if kind == "null":
        ranges = {"max_depth": {"kind": "integer", "low": 1, "high": 6}, "learning_rate": {"kind": "log", "low": 0.02, "high": 0.5},
                  "min_child_weight": {"kind": "log", "low": 0.5, "high": 20.0}, "subsample": {"kind": "linear", "low": 0.5, "high": 1.0},
                  "n_estimators": {"kind": "integer", "low": 10, "high": 60}}
        return {**COMMON, "seed": seed, "trials": 50, "ranges": ranges, "nested": True, "outer_folds": 3}
    if kind == "even":
        return {**COMMON, "seed": seed, "trials": 20, "ranges": {"subsample": {"kind": "linear", "low": 0.7, "high": 0.9}},
                "fixed": {"max_depth": 3, "n_estimators": 50, "learning_rate": 0.1}, "reference": {"subsample": 0.8}}
    return {**COMMON, "seed": seed, "trials": 10, "ranges": {"max_depth": {"kind": "integer", "low": 1, "high": 5}},
            "fixed": {"n_estimators": 50, "learning_rate": 0.1}, "reference": {"max_depth": 1}}


def one_toy(root, kind, number, jobs):
    seed = BASE_SEED + number
    rng = np.random.default_rng([seed, 99])
    script = root / "skills" / "hep-ml" / "scripts" / "search_hyperparameters.py"
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)

        def step(*arguments):
            done = subprocess.run([sys.executable, "-B", str(script), *map(str, arguments)], capture_output=True, text=True)
            return done.returncode, json.loads(done.stdout)
        more = []
        if kind == "null":
            save(folder / "events.npz", *null_events(rng, 300))
        else:
            save(folder / "events.npz", *separated_events(rng, 500, kind == "gain"))
            x, y, group = separated_events(rng, 500, kind == "gain")
            save(folder / "unused.npz", x, y, group + 500)
            more = ["--confirm-data", folder / "unused.npz"]
        (folder / "config.json").write_text(json.dumps(configuration(kind, seed)))
        manifest = folder / "out" / "search.json"
        codes = [step("plan", "--config", folder / "config.json", "--out-dir", folder / "out")[0],
                 step("run", "--manifest", manifest, "--jobs", jobs)[0]]
        code, found = step("collect", "--manifest", manifest)
        codes.append(code)
        code, judged = step("confirm", "--manifest", manifest, *more, "--jobs", jobs)
        codes.append(code)
        comparison = judged.get("comparison") or {}
        return {"toy": number, "kind": kind, "exit_codes": codes, "counts": found["counts"], "verdict": judged.get("verdict"),
                "best_objective": found["searches"]["all"]["winner"]["objective"],
                "performance": judged["performance"]["value"], "performance_error": judged["performance"]["standard_error"],
                "reference": judged["performance"]["reference"]["value"],
                **{k: comparison.get(k) for k in ("difference", "interval", "widened_by", "detectable_effect")}}


def add(folder):
    toys = [t for path in sorted(folder.rglob("toys*.json")) for t in json.loads(path.read_text())]
    report = {}
    for kind, planned in (("null", 60), ("even", 40), ("gain", 20)):
        mine = sorted((t for t in toys if t["kind"] == kind), key=lambda t: t["toy"])
        if not mine:
            continue
        better, worse = (sum(t["verdict"] == f"{v}-than-reference" for t in mine) for v in ("better", "worse"))
        row = {"toys": len(mine), "complete": [t["toy"] for t in mine] == list(range(planned)), "better": better, "worse": worse,
               "inconclusive": sum(t["verdict"] == "inconclusive" for t in mine), "bad_exits": sum(max(t["exit_codes"][:3]) > 0 for t in mine),
               "failed_trials": sum(t["counts"]["planned"] - t["counts"]["ok"] for t in mine)}

        def mean_and_error(values):
            return statistics.fmean(values), statistics.stdev(values) / math.sqrt(len(values))
        if kind == "null":
            performance = [t["performance"] for t in mine]
            row["performance"], row["best_objective"] = mean_and_error(performance), mean_and_error([t["best_objective"] for t in mine])
            row["reference"] = mean_and_error([t["reference"] for t in mine])
            row["best_minus_performance"] = mean_and_error([t["best_objective"] - t["performance"] for t in mine])
            row["scatter_over_quoted_error"] = statistics.stdev(performance) / math.sqrt(statistics.fmean(t["performance_error"] ** 2 for t in mine))
            narrow = [abs(t["difference"]) > (t["interval"][1] - t["difference"]) / t["widened_by"] for t in mine]
            row["excluding_zero_if_not_widened"] = sum(narrow)
            value, error = row["performance"]
            gap, gap_error = row["best_minus_performance"]
            top, top_error = row["best_objective"]
            row["pass"] = {"N1": abs(value - 0.5) <= 3 * error, "N2": gap > 5 * gap_error and top - 0.5 > 5 * top_error,
                           "N3": better + worse <= 7 and better <= 5}
        elif kind == "even":
            row["pass"] = {"E1": better + worse <= 6}
        else:
            row["pass"] = {"P1": better >= 18}
        report[kind] = row
    print(json.dumps(report, indent=1))
    return 0 if len(report) == 3 and all(r["complete"] and not r["bad_exits"] and all(r["pass"].values()) for r in report.values()) else 1


if __name__ == "__main__":
    if sys.argv[1] == "add":
        sys.exit(add(Path(sys.argv[2])))
    plugin, kind, first, count, target = Path(sys.argv[2]).resolve(), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), Path(sys.argv[6])
    jobs = int(sys.argv[7]) if len(sys.argv) > 7 else 1
    target.write_text(json.dumps([one_toy(plugin, kind, i, jobs) for i in range(first, first + count)], indent=1))
