"""Why the interval covers less than declared for the network classifier: made AFTER the result of interval_coverage.py, no condition.
Usage: replica_shape.py PLUGIN_ROOT PART PARTS OUT.json [toys]      (6 parts: 3 tables, 2 references; with toys 3 parts)
With `toys`: 5,000 toys of interval_coverage.py for each table; its first 500 are those of the study, so only the 4,500 after them are new.
The same searched tables, populations and 40 trainings of each arm. With the whole population as test sample only the trainings vary, so the
interval is that of Student for paired differences, written here without the product. Its coverage of the pool mean is counted over all
658,008 choices of 5 trainings and over 200,000 random choices of 10 and 20. Second reference: a network that is trained further. SYNTHETIC."""
import itertools
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy import stats

import interval_coverage as study


def coverage(difference, chosen):
    drawn = difference[chosen]
    size = chosen.shape[1]
    half = stats.t.ppf(0.975, size - 1) * drawn.std(axis=1, ddof=1) / math.sqrt(size)
    distance = drawn.mean(axis=1) - difference.mean()
    return {"inside": round(float(np.mean(abs(distance) <= half)), 4), "interval_above": round(float(np.mean(distance > half)), 4),
            "interval_below": round(float(np.mean(-distance > half)), 4)}


root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root / "skills/hep-ml/scripts"), str(root)]
import compare_model_runs as compare  # noqa: E402
import search_hyperparameters as search  # noqa: E402

study.search, study.compare, study.stats = search, compare, stats
if "toys" in sys.argv[5:]:
    number = int(sys.argv[2])
    Path(sys.argv[4]).write_text(json.dumps([study.study("train_classifier", "classification", number, 40, 5000)], indent=1))
    sys.exit()
part, parts, rows = int(sys.argv[2]), int(sys.argv[3]), []
for number, rate in [(n, r) for r in (0.001, 0.003) for n in range(study.TABLES)][part::parts]:
    study.SETTINGS["train_classifier"]["reference"] = {"lr": rate}
    rng = np.random.default_rng([study.SEED, study.CELLS.index(("train_classifier", "classification")), number])
    with tempfile.TemporaryDirectory() as folder:
        winner, population, scores = study.pools(Path(folder), rng, "train_classifier", "classification", 40)
    weight = population["w"][None, :]
    value = {arm: np.array([compare.weighted_metric("auc", population["y"], s, weight)[0] for s in found]) for arm, found in scores.items()}
    difference = value["winner"] - value["reference"]
    draw = np.random.default_rng([study.SEED, 99, number])
    found = {"5": coverage(difference, np.array(list(itertools.combinations(range(40), 5))))}
    for size in (10, 20):
        found[str(size)] = coverage(difference, np.argsort(draw.random((200000, 40)), axis=1)[:, :size])
    normal = draw.normal(size=40)
    found["5, control: 40 normal numbers"] = coverage(normal, np.array(list(itertools.combinations(range(40), 5))))
    rows.append({"table": number, "reference_lr": rate, "winner": winner, "mean": float(difference.mean()), "standard_deviation": float(difference.std(ddof=1)),
                 "skewness": float(stats.skew(difference)), "coverage_by_replicas": found,
                 "auc_of_the_reference": sorted(round(float(v), 4) for v in value["reference"]), "auc_of_the_winner": sorted(round(float(v), 4) for v in value["winner"])})
Path(sys.argv[4]).write_text(json.dumps(rows, indent=1))
