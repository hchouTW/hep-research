"""Rows A2, A10 and R1 of the card: the default MLP against the parent commit, loader time, largest input.

python3 trainer_study.py --parent PLUGIN_FOLDER_OF_THE_PARENT --out FOLDER --part compatibility|loader|mlp|pfn|part-lite"""
import argparse
import csv
import json
import resource
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[6]
ASSETS = Path("skills/hep-ml/assets")


def train(plugin: Path, folder: Path, *options) -> dict:
    done = subprocess.run([sys.executable, "-B", str(plugin / ASSETS / "train_classifier.py"), "--device", "cpu", "--output-dir",
                           str(folder), *map(str, options)], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return json.loads((folder / "run_summary.json").read_text())


def signed_sample(folder: Path, classes: int) -> list:
    """A CSV file with negative weights and its manifest."""
    rng = np.random.default_rng(classes)
    label = rng.integers(0, classes, 3000)
    with open(folder / f"c{classes}.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "a", "b", "label", "w"])
        for i, c in enumerate(label):
            writer.writerow([f"Ev{i}", *map(repr, map(float, rng.normal(c, 1, 2))), c, -1.0 if i % 9 == 0 else 1.0])
    ids = [f"ev{i}" for i in range(3000)]
    (folder / f"c{classes}.json").write_text(json.dumps({"train": ids[:2000], "val": ids[2000:2500], "test": ids[2500:],
                                                         "groups": {i: f"g{i}" for i in ids}}))
    return ["--data", folder / f"c{classes}.csv", "--split-manifest", folder / f"c{classes}.json", "--weight-col", "w"]


def compatibility(parent: Path, folder: Path) -> dict:
    """Default options, seeds 1 to 5, and four other present command lines: the parent with its own defaults (two workers),
    then this code. With --num-workers 0 on both sides the results must be identical."""
    cases = {f"default, seed {seed}": ["--seed", seed] for seed in range(1, 6)}
    cases.update({"signed weights, two classes": signed_sample(folder, 2),
                  "signed weights, three classes": signed_sample(folder, 3),
                  "resampled weights": [*signed_sample(folder, 2), "--negative-weights", "resample"],
                  "balanced classes, bf16": [*signed_sample(folder, 2), "--class-balancing", "equal-sum", "--precision", "bf16"]})
    cases.update({f"{name}, no workers": [*options, "--num-workers", 0] for name, options in list(cases.items())[4:]})
    rows = {}
    for k, (name, options) in enumerate(cases.items()):
        pair = [train(plugin, folder / f"{k}-{side}", *options) for side, plugin in (("parent", parent), ("here", PLUGIN))]
        files = [(folder / f"{k}-{side}" / "test_scores.csv").read_bytes() for side in ("parent", "here")]
        for summary in pair:
            for key in ("split_manifest", "split_check", "checkpoint", "scores"):
                summary.pop(key)
        rows[name] = {"auc": [s["metrics"]["test"].get("auc_weighted", s["metrics"]["test"].get("auc_weighted_one_vs_rest"))
                              for s in pair],
                      "score_files_identical": files[0] == files[1], "model_hash_equal": pair[0]["model_hash"] == pair[1]["model_hash"],
                      "summary_differs_in": sorted(k for k in set(pair[0]) | set(pair[1]) if pair[0].get(k) != pair[1].get(k))}
    areas = np.array([rows[f"default, seed {seed}"]["auc"] for seed in range(1, 6)])
    spread, difference = float(areas[:, 0].std(ddof=1)), float(abs(areas[:, 0].mean() - areas[:, 1].mean()))
    same = all(row["score_files_identical"] and row["model_hash_equal"] for name, row in rows.items() if "no workers" in name)
    return {"cases": rows, "seed_spread": spread, "difference_of_means": difference, "identical_without_workers": same,
            "passed": difference < spread and same}


def loader() -> dict:
    """Seconds to go once through all batches of 200,000 rows, median of three; the first epoch is not counted."""
    sys.path.insert(0, str(PLUGIN / ASSETS))
    import torch
    import training_loop
    rng = np.random.default_rng(0)
    rows = (rng.normal(size=(200_000, 20)).astype("float32"), rng.integers(0, 2, 200_000), np.arange(200_000.0))
    seconds, orders = {}, {}
    for name, options in (("memory", {}), ("dataloader, 0 workers", {"loader": "dataloader"}),
                          ("dataloader, 2 workers", {"num_workers": 2})):
        batches, taken = training_loop.batch_loader(*rows, batch_size=128, seed=1, **options), []
        for _ in range(4):
            start = time.perf_counter()
            weights = [batch[2] for batch in batches]
            taken.append(time.perf_counter() - start)
        seconds[name], orders[name] = statistics.median(taken[1:]), torch.cat(weights)
    ratio = seconds["dataloader, 0 workers"] / seconds["memory"]
    same = all(torch.equal(order, orders["memory"]) for order in orders.values())
    return {"seconds_per_epoch": seconds, "ratio": ratio, "same_order_in_epoch_4": same, "threads": torch.get_num_threads(),
            "passed": ratio >= 5 and same}


def large(folder: Path, model: str) -> dict:
    """One epoch on 1,000,000 rows of 20 features, or on 200,000 sets of up to 50 particles with 4 features."""
    rng = np.random.default_rng(0)
    size = 1_000_000 if model == "mlp" else 200_000
    label = rng.integers(0, 2, size)
    if model == "mlp":
        columns = {f"x{j}": rng.normal(0.1 * label, 1).astype("float32") for j in range(20)}
        options = []
    else:
        real = np.arange(50) < rng.integers(0, 51, size)[:, None]
        columns = {f"p{j}": (rng.normal(0.1 * label[:, None], 1, (size, 50)) * real).astype("float32") for j in range(4)}
        columns["real"] = real
        options = ["--model", model, "--particle-columns", "p0,p1,p2,p3", "--mask-column", "real", "--hidden-dim", 64]
    np.savez(folder / "events.npz", id=np.arange(size), label=label, **columns)
    ids = list(map(str, range(size)))
    first, second = int(0.8 * size), int(0.9 * size)
    (folder / "splits.json").write_text(json.dumps({"train": ids[:first], "val": ids[first:second], "test": ids[second:],
                                                    "groups": {i: i for i in ids}}))
    start = time.perf_counter()
    summary = train(PLUGIN, folder / "out", "--data", folder / "events.npz", "--split-manifest", folder / "splits.json",
                    "--epochs", 1, "--batch-size", 1024, *options)
    return {"rows": size, "seconds": time.perf_counter() - start, "auc": summary["metrics"]["test"]["auc_weighted"],
            "peak_rss_gb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024**2}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--out", required=True)
    parser.add_argument("--part", required=True, choices=("compatibility", "loader", "mlp", "pfn", "part-lite"))
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        if options.part == "compatibility":
            result = compatibility(options.parent.resolve(), Path(folder))
        else:
            result = loader() if options.part == "loader" else large(Path(folder), options.part)
    Path(options.out, f"study_{options.part}.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    sys.exit(main())
