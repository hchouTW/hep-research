"""Paired differences that trigger_selection_optimize.py reports in examples/trigger-space-spectrometer, for 240 pairs of samples with the seeds
[90210020, i]. No gate seed. SYNTHETIC. About half a minute with 8 processes; OMP_NUM_THREADS=1.
Usage: python3 trigger-space-spectrometer_optimizer_runs.py > trigger-space-spectrometer_optimizer_runs.json"""
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from tests.examples.test_trigger_space_spectrometer_closure import PRESCALES, load_example  # noqa: E402

THRESHOLDS = {"efficiency_only": 0.0, "binned": 1.25, "mean_rate": 2.5}
RUNS = 240


def reported(i: int) -> list:
    example = load_example()
    with tempfile.TemporaryDirectory() as folder:
        files = example.draw_samples([90210020, i], Path(folder))
        points = {objective: {"threshold": threshold, "planes": 3} for objective, threshold in THRESHOLDS.items()}
        differences = example.paired_differences(example.optimize(example.comparison_problem(files, PRESCALES, points), Path(folder)))
    return [[differences[THRESHOLDS[objective]][key] for key in ("relative_difference", "paired_uncertainty", "sigma")]
            for objective in ("efficiency_only", "mean_rate")]


if __name__ == "__main__":
    with ProcessPoolExecutor(8) as pool:
        values = np.array(list(pool.map(reported, range(RUNS))))
    print(json.dumps({"seeds": f"[90210020, 0 to {RUNS - 1}]", **{objective: {
        "mean_relative_difference": rows[:, 0].mean(), "spread_of_the_difference": rows[:, 0].std(ddof=1), "mean_reported_uncertainty": rows[:, 1].mean(),
        "mean_sigma": rows[:, 2].mean(), "spread_of_sigma": rows[:, 2].std(ddof=1), "smallest_sigma": rows[:, 2].min()}
        for objective, rows in (("efficiency_only", values[:, 0]), ("mean_rate", values[:, 1]))}}, indent=1))
