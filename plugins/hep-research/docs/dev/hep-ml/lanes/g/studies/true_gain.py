"""How often a known true gain is called better, or no better, at several levels (C1a to C1d of the card).
Usage: true_gain.py run PLUGIN_ROOT LEVEL TOYS OUT.json      true_gain.py add OUT_FOLDER
Two scores with a correlation of 0.9 and AUC 0.80 and 0.80 + gain, five replicas each, independent events, compared by
compare_model_runs.py and judged by search_hyperparameters.py with smallest_effect = 0.02. "one" is the number of events at which this
gain is seen with 80% probability, found with a pilot of other seeds; "four" is four times that number. SYNTHETIC."""
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

import numpy as np

SMALLEST, BASE_AUC, CORRELATION, REPLICAS, SEED = 0.02, 0.80, 0.9, 5, 20261229
LEVELS = (0.9, 0.95, 0.99, 0.999)
GAINS = {"smallest_effect": SMALLEST, "half": SMALLEST / 2, "zero": 0.0}


def one_verdict(rng, events, gain, level):
    y = np.repeat([0.0, 1.0], events // 2)
    shared, *own = rng.normal(size=(3, len(y)))

    def arm(noise, auc):
        score = math.sqrt(CORRELATION) * shared + math.sqrt(1 - CORRELATION) * noise + math.sqrt(2) * statistics.NormalDist().inv_cdf(auc) * y
        return {"id": np.arange(len(y)).astype(str), "label": y, "weight": None, "group": None, "ignored_columns": [],
                "scores": {str(r): score + 0.05 * rng.normal(size=len(y)) for r in range(REPLICAS)}}
    found = comparer.compare_events(arm(own[0], BASE_AUC), arm(own[1], BASE_AUC + gain), "auc", level, resamples=400, seed=1)
    cfg = {"confirm": {"smallest_effect": SMALLEST, "level": level, "vary": "split"}}
    outcome, comparison = search.judge(cfg, "auc", found, 1.0, events / 2, None, False)
    return outcome["verdict"].split("-than")[0], comparison


def study(level, toys):
    rng = np.random.default_rng([SEED, round(1000 * level), 0])
    pilot = [one_verdict(rng, 1000, SMALLEST, level)[1]["detectable_effect"] for _ in range(100)]
    size = 2 * round(500 * (statistics.fmean(pilot) / SMALLEST) ** 2)
    rows = []
    for number, (name, gain) in enumerate(GAINS.items()):
        for factor, label in ((1, "one"), (4, "four")):
            rng = np.random.default_rng([SEED, round(1000 * level), 1 + number, factor])
            found = [one_verdict(rng, factor * size, gain, level) for _ in range(toys)]
            rows.append({"level": level, "true_gain": name, "size": label, "events": factor * size, "toys": toys, "verdicts": Counter(v for v, _ in found),
                         "no_better_but_not_excluded": sum(v == "no-better" and c["interval"][1] >= SMALLEST for v, c in found),
                         "no_better_by_the_former_rule": sum(c["interval"][0] <= 0 <= c["interval"][1] and c["detectable_effect"] <= SMALLEST
                                                             for _, c in found),
                         "mean_detectable_effect": statistics.fmean(c["detectable_effect"] for _, c in found)})
    return rows


def add(folder):
    rows = [r for path in sorted(folder.rglob("gain-*.json")) for r in json.loads(path.read_text())]
    passed = {}
    for r in rows:
        level, toys = r["level"], r["toys"]
        rate = {v: r["verdicts"].get(v, 0) / toys for v in ("better", "no-better")}
        checks = {}
        if r["true_gain"] == "smallest_effect":
            p = (1 - level) / 2
            checks["C1a"] = rate["no-better"] <= min(0.20, p + 3 * math.sqrt(p * (1 - p) / toys) + 0.005)
            if r["size"] == "one":
                checks["C1b"] = abs(rate["better"] - 0.80) <= 0.08
        elif r["true_gain"] == "half":
            checks["C1d"] = r["no_better_but_not_excluded"] == 0
        elif r["size"] == "four":
            checks["C1c"] = rate["no-better"] >= 0.80
        r["pass"] = checks
        for name, good in checks.items():
            passed.setdefault(name, []).append(bool(good))
        print(level, r["true_gain"], r["size"], r["events"], dict(r["verdicts"]), "former rule", r["no_better_by_the_former_rule"],
              f"detectable {r['mean_detectable_effect']:.4f}", checks)
    complete = len(rows) == len(LEVELS) * len(GAINS) * 2 and all(r["toys"] >= 1000 for r in rows)
    print(json.dumps({"complete": complete, **{k: all(v) for k, v in sorted(passed.items())}}))
    return 0 if complete and all(map(all, passed.values())) else 1


if __name__ == "__main__":
    if sys.argv[1] == "add":
        sys.exit(add(Path(sys.argv[2])))
    root = Path(sys.argv[2]).resolve()
    sys.path[:0] = [str(root / "skills" / "hep-ml" / "scripts"), str(root)]
    import compare_model_runs as comparer
    import search_hyperparameters as search
    Path(sys.argv[5]).write_text(json.dumps(study(float(sys.argv[3]), int(sys.argv[4])), indent=1))
