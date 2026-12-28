"""Why the row "closed form, kernel" failed; made after its result, no condition of the card. Usage: kernel_error.py OUT.json
Separates a bias of the estimate from an error that follows the estimate, with toys of other seeds."""
import json
import math
import sys
from pathlib import Path

import numpy as np

import acceptance_study as study

TOYS = 1500


def main():
    exact = study.normal_kernel(0, 1, 0, 1) + study.normal_kernel(0.3, 1.2, 0.3, 1.2) - 2 * study.normal_kernel(0, 1, 0.3, 1.2)
    estimates, errors = np.empty(TOYS), np.empty(TOYS)
    for toy in range(TOYS):
        rng = np.random.default_rng([77, toy])
        found = study.report.distances(rng.normal(size=(2000, 1)), 0.3 + math.sqrt(1.2) * rng.normal(size=(2000, 1)), None, None, "none", rng)["kernel"]
        estimates[toy], errors[toy] = found["estimate"], found["error"]
    spread, pull = estimates.std(), (estimates - exact) / errors
    summary = {"toys": TOYS, "exact": exact, "mean_estimate": estimates.mean(), "error_of_the_mean": spread / math.sqrt(TOYS), "spread": spread,
               "root_mean_square_error": math.sqrt((errors ** 2).mean()), "median_error": float(np.median(errors)), "skewness": ((estimates - estimates.mean()) ** 3).mean() / spread ** 3,
               "correlation_of_estimate_and_error": np.corrcoef(estimates, errors)[0, 1], "mean_pull": pull.mean(), "inside_one_error": (abs(pull) <= 1).mean(),
               "exact_above_two_errors": (pull < -2).mean(), "exact_below_two_errors": (pull > 2).mean()}
    Path(sys.argv[1]).write_text(json.dumps({k: float(v) for k, v in summary.items()}, indent=1))


if __name__ == "__main__":
    main()
