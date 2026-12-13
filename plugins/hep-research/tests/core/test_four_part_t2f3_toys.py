"""T2-F3 (hep-statistics T2 follow-up F3, p-value size and calibration; Part B section 7.1 item 2, plan section
T2-F3): default-tier size test of skills/hep-statistics/scripts/split_consistency.py (Gaussian mode) with seeded toys.
Every threshold, configuration and seed below was fixed in this docstring before the module's first run.

Rule (TST-1 rule of section 7.1, two-sided, since the chi2 of Gaussian splits is a continuous statistic): for each of
the m = 6 tests (2 configurations x alpha in {0.01, 0.05, 0.1}) the rejection rate P(p <= alpha) of the overall
p-value (overall.p_asymptotic) lies within z_{1-0.05/6} sigma_binom of alpha, sigma_binom = sqrt(alpha (1 - alpha) /
N), z = 2.394. N = 6400 per configuration (plan: the size count at alpha = 0.01, delta 0.003, m = 6 is 6305).
Configurations (3 bins per split, common value 0):
- k2: two splits with covariances C1, C2 and the shared block SHARED of tests/skills/hep_statistics/
  test_split_consistency.py, declared as cross_covariance.
- k4: four splits x_i = c + e_i with a common systematic c ~ N(0, SHARED) and independent e_i ~ N(0, V_i), V = (C1, C2,
  (C1 + C2) / 2, diag(0.06, 0.07, 0.08)); split covariance V_i + SHARED, every pair's cross block SHARED (declared).
Toy j of configuration c: numpy.random.default_rng(toy_ensemble.toy_seed(202662001 + c, j)) draws the standard normal
vector, mapped through the Cholesky factor of the joint covariance. The function graded is split_consistency.analyse
(what the CLI calls; the CLI adds input checks and the applicability ledger), and the CLI's p-value is checked equal to
analyse's on the first toy of each configuration.
Negative control: the k2 toys analysed without the declared cross_covariance (the shared block not subtracted, the
tool's warned case) have a rejection rate at alpha = 0.05 below alpha - z sigma_binom (miscalibrated, conservative,
and detected by the rule).
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SCRIPT = ROOT / "skills" / "hep-statistics" / "scripts" / "split_consistency.py"
sys.path.insert(1, str(SCRIPT.parent))

from core.stats.toy_ensemble import toy_seed  # noqa: E402

try:
    import numpy as np
    import split_consistency as sc
except ImportError:  # pragma: no cover - the declared environment has NumPy and SciPy
    np = None

C1 = [[0.04, 0.01, 0.0], [0.01, 0.09, 0.02], [0.0, 0.02, 0.16]]
C2 = [[0.05, 0.0, 0.0], [0.0, 0.08, 0.01], [0.0, 0.01, 0.10]]
SHARED = [[0.02, 0.0, 0.0], [0.0, 0.03, 0.0], [0.0, 0.0, 0.04]]
N_TOYS = 6400
M = 6
ALPHAS = (0.01, 0.05, 0.1)
SEED = 202662001


def tolerance(alpha):
    return NormalDist().inv_cdf(1.0 - 0.05 / M) * math.sqrt(alpha * (1.0 - alpha) / N_TOYS)


def configuration(name):
    shared = np.array(SHARED)
    if name == "k2":
        own = [np.array(C1), np.array(C2)]
    else:
        own = [np.array(C1) + shared, np.array(C2) + shared, (np.array(C1) + np.array(C2)) / 2 + shared,
               np.diag([0.06, 0.07, 0.08]) + shared]
    k = len(own)
    joint = np.zeros((3 * k, 3 * k))
    for i in range(k):
        for j in range(k):
            joint[3 * i:3 * i + 3, 3 * j:3 * j + 3] = own[i] if i == j else shared
    ids = [f"s{i}" for i in range(k)]
    cross = [{"a": ids[i], "b": ids[j], "block": SHARED} for i in range(k) for j in range(i + 1, k)]
    return ids, own, joint, cross


def splits_of(ids, own, y):
    return [{"id": s, "values": y[3 * i:3 * i + 3].tolist(), "covariance": own[i].tolist()} for i, s in enumerate(ids)]


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class SplitConsistencySize(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rates, cls.control, cls.first = {}, None, {}
        for c, name in enumerate(("k2", "k4")):
            ids, own, joint, cross = configuration(name)
            chol = np.linalg.cholesky(joint)
            hits = dict.fromkeys(ALPHAS, 0)
            control = 0
            for j in range(N_TOYS):
                y = chol @ np.random.default_rng(toy_seed(SEED + c, j)).standard_normal(len(joint))
                splits = splits_of(ids, own, y)
                p = sc.analyse(splits, cross)["overall"]["p_asymptotic"]
                if j == 0:
                    cls.first[name] = (splits, cross, p)
                for a in ALPHAS:
                    hits[a] += p <= a
                if name == "k2":
                    control += sc.analyse(splits, [])["overall"]["p_asymptotic"] <= 0.05
            cls.rates[name] = {a: hits[a] / N_TOYS for a in ALPHAS}
            if name == "k2":
                cls.control = control / N_TOYS

    def test_overall_p_value_size(self):
        for name, rates in self.rates.items():
            for a in ALPHAS:
                print(f"\nsplit_consistency {name} alpha={a}: rate {rates[a]:.5f} (tolerance {tolerance(a):.5f})")
                with self.subTest(configuration=name, alpha=a):
                    self.assertLessEqual(abs(rates[a] - a), tolerance(a))

    def test_shared_block_not_subtracted_is_detected(self):
        print(f"\nsplit_consistency negative control (no cross_covariance) alpha=0.05: rate {self.control:.5f}")
        self.assertLess(self.control, 0.05 - tolerance(0.05))

    def test_cli_reports_the_same_p_value(self):
        for name, (splits, cross, p) in self.first.items():
            with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp_dir:
                path = Path(tmp_dir) / "splits.json"
                path.write_text(json.dumps({"splits": splits, "cross_covariance": cross}), encoding="utf-8")
                run = subprocess.run([sys.executable, str(SCRIPT), "--input", str(path)], capture_output=True,
                                     text=True, timeout=300)
            self.assertEqual(run.returncode, 0, run.stderr)
            out = json.loads(run.stdout)
            with self.subTest(configuration=name):
                self.assertEqual(out["status"], "ok")
                self.assertAlmostEqual(out["overall"]["p_asymptotic"], p, delta=1e-12)
                self.assertFalse(out["warnings"])


if __name__ == "__main__":
    unittest.main()
