"""Coverage of the interval of a confirmation, with the real trainers (C1 to C4 of the card).
Usage: interval_coverage.py run PLUGIN_ROOT PART PARTS OUT.json [pilot]      interval_coverage.py add OUT_FOLDER
For each trainer and task, three searched tables: a search chooses the winner, then winner and reference are trained POOL times each with the
replica rule of `confirm` (other validation groups) and score a population of 10,000 groups. The true difference is that of the pool on the
population. A toy draws 300 groups and 5 replicas and asks compare_model_runs.py for the interval. SYNTHETIC."""
import contextlib
import io
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

SEED, SEARCHED, POPULATION, ROWS, TEST_GROUPS, REPLICAS, RESAMPLES = 20261231, 300, 10000, 3, 300, 5, 500
CELLS = [(trainer, task) for trainer in ("train_bdt", "train_classifier") for task in ("classification", "regression")]
TABLES = 3
LOWEST = {"0.95": 0.93, "0.8": 0.77}
SETTINGS = {
    "train_bdt": {"ranges": {"max_depth": [2, 3], "learning_rate": [0.1, 0.3]}, "fixed": {"n_estimators": 20}, "reference": {"max_depth": 1, "learning_rate": 0.1}},
    "train_classifier": {"ranges": {"lr": [0.003, 0.02]}, "fixed": {"epochs": 4}, "reference": {"lr": 0.001},
                         "trainer_options": {"hidden_dim": 16, "batch_size": 64, "num_workers": 0}}}


def write_table(path, rng, groups, first, task):
    """The rows of a group share most of their features and their label: 3 rows are worth little more than one."""
    index = np.repeat(np.arange(groups), ROWS)
    a, b, c = 0.95 * rng.normal(size=(3, groups))[:, index] + 0.3 * rng.normal(size=(3, len(index)))
    noise = rng.normal(size=groups)[index]
    value = a + 0.7 * a * b + 0.3 * c + 0.6 * noise
    weight = np.where(rng.random(len(index)) < 0.1, -0.5, 1.0)
    np.savez(path, a=a, b=b, c=c, kind=(value > 0).astype(int) if task == "classification" else value, weight=weight, run=first + index,
             event=np.arange(len(index)) + ROWS * first)


def call(*arguments):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = search.main([str(a) for a in arguments])
    report = json.loads(out.getvalue())
    assert code == 0, report
    return report


def pools(folder, rng, trainer, task, pool):
    """The scores of `pool` trainings of each arm on the population."""
    write_table(folder / "events.npz", rng, SEARCHED, 0, task)
    write_table(folder / "population.npz", rng, POPULATION, 10 ** 6, task)
    settings = dict(SETTINGS[trainer])
    if trainer == "train_bdt":
        settings["trainer_options"] = {"negative_weights": "resample", "resample_scale": "std"} if task == "classification" else \
            {"negative_weights": "abs-train-signed-eval"}
    config = {"trainer": trainer, "events": "events.npz", "features": ["a", "b", "c"], "label": "kind", "weight": "weight", "group": "run",
              "id": "event", "folds": 2, "method": "grid", "objective": "auc" if task == "classification" else "rmse", "task": task, **settings}
    (folder / "config.json").write_text(json.dumps(config))
    call("plan", "--config", folder / "config.json", "--out-dir", folder / "out")
    call("run", "--manifest", folder / "out" / "search.json")
    winner = call("collect", "--manifest", folder / "out" / "search.json")["searches"]["all"]["winner"]["params"]
    cfg = search.load_plan(folder / "out" / "search.json")["config"]
    searched, population = (search.read_events(cfg, folder / name) for name in ("events.npz", "population.npz"))
    arms = {"reference": {**cfg["fixed"], **cfg["reference"]}, "winner": winner}
    scores = {arm: np.array([search.replica_scores(cfg, folder / "pool", "all", searched, population, params, r)["s"] for r in range(pool)])
              for arm, params in arms.items()}
    return winner, population, scores


def study(trainer, task, number, pool, toys):
    rng = np.random.default_rng([SEED, CELLS.index((trainer, task)), number])
    metric = "auc" if task == "classification" else "rmse"
    sign = 1.0 if metric == "auc" else -1.0
    begun = time.monotonic()
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        winner, population, scores = pools(folder, rng, trainer, task, pool)
        trained = time.monotonic() - begun
        one = population["w"][None, :]
        value = {arm: [float(compare.weighted_metric(metric, population["y"], s, one)[0]) for s in found] for arm, found in scores.items()}
        true = sign * (math.fsum(value["winner"]) - math.fsum(value["reference"])) / pool
        names, group = np.unique(population["group"], return_inverse=True)
        inside = dict.fromkeys((*LOWEST, "seeds alone", "test sample alone", "rows taken as independent"), 0)
        parts, zero = [], 0
        for toy in range(toys):
            chosen = np.zeros(len(names), bool)
            chosen[rng.choice(len(names), TEST_GROUPS, replace=False)] = True
            rows, replicas = chosen[group], rng.choice(pool, REPLICAS, replace=False)
            unused = {k: v[rows] for k, v in population.items()}
            files = []
            for arm in ("reference", "winner"):
                search.write_event_scores(folder / f"{arm}.npz", {"all": (None, unused, None)}, {"all": [{"s": scores[arm][r][rows]} for r in replicas]}, False)
                files.append(compare.check_events(compare.read_events(folder / f"{arm}.npz"), arm, metric))
            found = compare.compare_events(*files, metric, 0.95, resamples=RESAMPLES, seed=toy)
            for f in files:
                f["group"] = None
            by_rows = compare.compare_events(*files, metric, 0.95, resamples=RESAMPLES, seed=toy)
            middle, uncertainty = found["mean_difference"], found["uncertainty"]
            events_part, seeds = uncertainty["test_sample_variance"], uncertainty["seed_variance"]
            inside["0.95"] += bool(found["interval"][0] <= true <= found["interval"][1])
            inside["0.8"] += bool(abs(middle - true) <= stats.t.ppf(0.9, uncertainty["dof"]) * math.sqrt(events_part + seeds))
            inside["seeds alone"] += bool(abs(middle - true) <= stats.t.ppf(0.975, REPLICAS - 1) * math.sqrt(seeds))
            inside["test sample alone"] += bool(abs(middle - true) <= stats.norm.ppf(0.975) * math.sqrt(events_part))
            inside["rows taken as independent"] += bool(by_rows["interval"][0] <= true <= by_rows["interval"][1])
            zero += found["interval_excludes_zero"]
            parts.append((events_part, seeds, (middle - true) ** 2))
    events_part, seeds, scatter = np.mean(parts, axis=0)
    return {"trainer": trainer, "task": task, "table": number, "toys": toys, "pool": pool, "winner": winner, "true_difference": float(true), "inside": inside,
            "excludes_zero": zero, "test_variance": float(events_part), "seed_variance": float(seeds), "mean_square_error": float(scatter),
            "seconds": [round(trained, 1), round(time.monotonic() - begun, 1)]}


def add(folder):
    rows = [r for path in sorted(folder.rglob("coverage-*.json")) for r in json.loads(path.read_text())]
    summary, met = [], len(rows) == len(CELLS) * TABLES
    for trainer, task in CELLS:
        mine = [r for r in rows if (r["trainer"], r["task"]) == (trainer, task)]
        toys = sum(r["toys"] for r in mine)
        rate = {k: round(sum(r["inside"][k] for r in mine) / toys, 4) for k in mine[0]["inside"]} if toys else {}
        good = toys == 1500 and all(rate[level] >= low for level, low in LOWEST.items())
        met = met and good
        summary.append({"trainer": trainer, "task": task, "toys": toys, "inside": rate, "met": good, "tables": mine})
    controls = {name: min(s["inside"].get(name, 1.0) for s in summary) for name in ("seeds alone", "rows taken as independent")}
    met = met and all(v < 0.90 for v in controls.values())
    print(json.dumps({"met": bool(met), "controls_lowest": controls, "cells": summary}, indent=1))
    return 0 if met else 1


if __name__ == "__main__":
    if sys.argv[1] == "add":
        sys.exit(add(Path(sys.argv[2])))
    root = Path(sys.argv[2]).resolve()
    sys.path[:0] = [str(root / "skills/hep-ml/scripts"), str(root)]
    import compare_model_runs as compare
    import search_hyperparameters as search
    from scipy import stats
    part, parts, pilot = int(sys.argv[3]), int(sys.argv[4]), "pilot" in sys.argv[6:]
    todo = [(*cell, number) for number in ([TABLES] if pilot else range(TABLES)) for cell in CELLS]  # the pilot has a table of its own
    results = [study(*item, *((6, 20) if pilot else (40, 500))) for item in todo[part::parts]]
    Path(sys.argv[5]).write_text(json.dumps(results, indent=1))
