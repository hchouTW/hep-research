"""Efficiency lost when a cut is fixed on bf16 scores and applied to fp32 scores of the same events.

python3 efficiency_at_bf16_cuts.py PLUGIN_ROOT RESULT.json
Trains with --precision bf16 on 24,000 events with three Gaussian features (SYNTHETIC, seed 5), then scores 400,000 new events
per class (seed 20268001) with inference.py --precision bf16 and fp32. The cut is the bf16 score of the event at the wanted rank.
"""
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SHIFT = np.array([2.2, 1.8, 1.0])


def write_table(path, seed, n, first_id):
    label = np.arange(n) % 2
    x = np.random.default_rng(seed).normal(size=(n, 3)) + label[:, None] * SHIFT
    np.savez(path, id=first_id + np.arange(n), label=label, a=x[:, 0], b=x[:, 1], c=x[:, 2])
    return label


def run(*command):
    done = subprocess.run([sys.executable, *map(str, command)], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stdout[-1500:] + done.stderr[-1500:])


def main():
    assets, result = Path(sys.argv[1]) / "skills/hep-ml/assets", {"seeds": [5, 20268001], "distinct_scores": {}, "cuts": []}
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        write_table(work / "table.npz", 5, 48000, 1000000)
        ids = [str(i) for i in range(1000000, 1048000)]
        parts = {"train": ids[:24000], "val": ids[24000:36000], "test": ids[36000:], "groups": {i: f"g{i}" for i in ids}}
        (work / "splits.json").write_text(json.dumps(parts), encoding="utf-8")
        run(assets / "train_classifier.py", "--data", work / "table.npz", "--split-manifest", work / "splits.json", "--id-col", "id", "--label-col", "label",
            "--features", "a,b,c", "--precision", "bf16", "--epochs", "2", "--output-dir", work / "run")
        label = write_table(work / "many.npz", 20268001, 800000, 0)
        scores = {}
        for precision in ("bf16", "fp32"):
            run(assets / "inference.py", work / "run/best.pt", "--input", work / "many.npz", "--id-col", "id", "--precision", precision, "--output", work / "many.csv")
            with open(work / "many.csv", encoding="utf-8", newline="") as handle:
                scores[precision] = np.array([float(row["score"]) for row in csv.DictReader(handle)])
            result["distinct_scores"][precision] = len(np.unique(scores[precision]))
    for name, value, targets in (("signal", 1, (.05, .2, .3, .5, .7, .9)), ("background", 0, (1e-4, 1e-3, 1e-2))):
        coarse, fine = scores["bf16"][label == value], scores["fp32"][label == value]
        for target in targets:
            cut = np.sort(coarse)[::-1][round(target * len(coarse)) - 1]
            passed = [int((part >= cut).sum()) for part in (coarse, fine)]
            result["cuts"].append({"class": name, "wanted": target, "events": len(coarse), "passed_bf16": passed[0], "passed_fp32": passed[1],
                                   "relative_change_percent": round(100 * (passed[1] / passed[0] - 1), 2)})
    Path(sys.argv[2]).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
