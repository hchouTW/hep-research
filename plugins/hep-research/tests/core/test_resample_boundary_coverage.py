"""Coverage near a declared parameter bound: clipped percentile bootstrap vs the m-out-of-n bootstrap (hep-statistics
INF-2, step-8 review decision). Slow tier (HEP_SLOW_TESTS=1; about 8000 resampling runs, run as a Slurm modules
campaign).

Criterion, fixed before the first run (spec Part B section 6, coverage acceptance without its own tolerance: the
CMB-2 pattern, delta = min(0.03, 0.3 (1 - C)) = 0.015 at 95% CL):
- setting: x_1..x_400 ~ N(theta0, 1), declared bound theta >= 0 (parameter_bounds lower 0), statistic the mean,
  95% CL, B = 1000; standard error SE = 1/sqrt(400) = 0.05; theta0 in {0.5, 1, 2, 3} SE.
- tested (m = 3): for theta0 in {1, 2, 3} SE the clipped percentile interval of `resample.py bootstrap --method
  percentile` (which warns interior-parameter near the bound) covers theta0 with point estimate >= 0.95 - 0.015 =
  0.935; toys N = 1000 per point >= z_(1 - 0.05/3)^2 * 0.95 * 0.05 / 0.015^2 = 956; binomial error 0.0069 <= 0.01.
- recorded, not asserted: theta0 = 0.5 SE for the clipped percentile interval, and the coverage of `resample.py
  m-out-of-n` (auto m = ceil(400^(2/3)) = 55) at all four points (its undercoverage is the reason the route was
  removed). The measured numbers are printed to stderr as one JSON line and recorded in VALIDATION.md.
Toy j of point k draws its sample from random.Random(toy_ensemble.toy_seed(20261209 + k, j)); each run gets seed j.
"""
import contextlib
import io
import json
import math
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

from core.stats import resample as rs
from core.stats.toy_ensemble import toy_seed

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
N, STANDARD_ERROR, CL, B, TOYS, SEED = 400, 0.05, 0.95, 1000, 1000, 20261209
POINTS = (0.5, 1.0, 2.0, 3.0)
TESTED = (1.0, 2.0, 3.0)
LINE = 0.95 - 0.015


def run_json(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = rs.main(argv)
    return code, json.loads(buf.getvalue())


@unittest.skipUnless(SLOW, "slow (about 8000 resampling runs, several minutes): set HEP_SLOW_TESTS=1")
class BoundaryCoverage(unittest.TestCase):
    def test_clipped_percentile_covers_and_m_out_of_n_is_recorded(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        path = str(Path(work.name) / "x.json")
        result = {}
        for k, units in enumerate(POINTS):
            theta0 = units * STANDARD_ERROR
            covered = {"percentile": 0, "m-out-of-n": 0}
            for j in range(TOYS):
                rng = random.Random(toy_seed(SEED + k, j))
                x = [rng.gauss(theta0, 1.0) for _ in range(N)]
                Path(path).write_text(json.dumps({"sample": x, "order": "exchangeable",
                                                  "parameter_bounds": {"lower": 0.0}}))
                common = ["--input", path, "--statistic", "mean", "--cl", str(CL), "--resamples", str(B),
                          "--seed", str(j)]
                for name, argv in (("percentile", ["bootstrap", *common, "--method", "percentile"]),
                                   ("m-out-of-n", ["m-out-of-n", *common])):
                    code, out = run_json(argv)
                    self.assertEqual((code, out["operation"]), (0, name if name != "percentile" else "bootstrap"))
                    covered[name] += int(out["interval"]["low"] <= theta0 <= out["interval"]["high"])
            result[str(units)] = {m: {"coverage": c / TOYS, "binomial_error": math.sqrt(c / TOYS * (1 - c / TOYS) / TOYS)}
                                  for m, c in covered.items()}
        print(json.dumps({"boundary_coverage": result, "toys": TOYS, "n": N, "cl": CL, "resamples": B}),
              file=sys.stderr)
        for units in TESTED:
            self.assertGreaterEqual(result[str(units)]["percentile"]["coverage"], LINE, (units, result))


if __name__ == "__main__":
    unittest.main()
