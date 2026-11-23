"""T-RESFIT: toy ensembles of calorimeter_resolution.py --shape-fit (resolution-shape-models.md, Tool hooks).

Slow tier (about 75 s on the login host): set HEP_SLOW_TESTS=1.

Toys are binned: per-bin Poisson draws (a sampler written here) around expectations computed here, by Simpson
quadrature of the printed definitions (Crystal Ball: Das, arXiv:1603.08591, eq. 1; double-sided Crystal Ball:
arXiv:2012.06888, eq. 4), never from the module under test.

1. Positive control: 1000 toys of 10,000 entries of a Crystal Ball with alpha = 1.5, n = 5, fitted with cb_low and n
   fixed at its generated (sourced) value, default thresholds: shape_mismatch in at most gof_p_min plus binomial
   3 sigma of the toys (0.071 at 0.05), tail_unconstrained and fit_failed each in under 1%, and the alpha pulls with
   |mean| <= 0.15 and width in [0.9, 1.1].
2. Negative control: 1000 toys of 10,000 entries of a DSCB with alpha_L = alpha_R = 1, n_L = n_R = 5, fitted with
   gauss: shape_mismatch in at least 99% of the toys.
Seeds 20261123 (CB) and 20261124 (DSCB), fixed and recorded before the first run, as were the tolerances above.

Run from the plugin root: HEP_SLOW_TESTS=1 python3 -B -m unittest tests.skills.hep_detector.test_t_resfit_shape_toys
"""
import math
import os
import random
import statistics
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-detector" / "scripts"))
import calorimeter_resolution as cr  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
TOYS, ENTRIES = 1000, 10000


def oracle_cb(t, alpha, n):
    """Das eq. 1."""
    if t > -alpha:
        return math.exp(-0.5 * t * t)
    return (n / abs(alpha)) ** n * math.exp(-abs(alpha) ** 2 / 2) * (n / abs(alpha) - abs(alpha) - t) ** (-n)


def oracle_double_sided_cb(xi, al, nl, ar, nr):
    """arXiv:2012.06888 eq. 4 (N = 1)."""
    if -al <= xi <= ar:
        return math.exp(-xi * xi / 2)
    if xi < -al:
        return math.exp(-al * al / 2) * (al / nl * (nl / al - al - xi)) ** (-nl)
    return math.exp(-ar * ar / 2) * (ar / nr * (nr / ar - ar + xi)) ** (-nr)


def simpson(f, a, b, n=400):
    h = (b - a) / n
    return (f(a) + f(b) + sum((4 if i % 2 else 2) * f(a + i * h) for i in range(1, n))) * h / 3


def expectations(f, edges):
    pts = [-2000.0, -100.0, -20.0, 20.0, 100.0, 2000.0]
    total = sum(simpson(f, a, b, 20000) for a, b in zip(pts, pts[1:]))
    return [ENTRIES * simpson(f, a, b) / total for a, b in zip(edges, edges[1:])]


def poisson(rng, mu):
    """Knuth's multiplication method on chunks of mean at most 30."""
    k_total = 0
    chunks = int(math.ceil(mu / 30.0)) if mu > 0 else 0
    for _ in range(chunks):
        limit, k, p = math.exp(-mu / chunks), 0, 1.0
        while True:
            p *= rng.random()
            if p <= limit:
                break
            k += 1
        k_total += k
    return k_total


@unittest.skipUnless(SLOW, "slow (about 75 s): set HEP_SLOW_TESTS=1")
class ToyEnsembles(unittest.TestCase):
    def test_cb_positive_control_rates_and_pulls(self):
        edges = [-10.0 + 0.25 * i for i in range(65)]
        nu = expectations(lambda t: oracle_cb(t, 1.5, 5.0), edges)
        rng = random.Random(20261123)
        counts = {"shape_mismatch": 0, "tail_unconstrained": 0, "fit_failed": 0, "ok": 0}
        pulls = []
        for _ in range(TOYS):
            hist = [poisson(rng, m) for m in nu]
            r = cr.shape_fit({"unit": "1", "histogram": {"edges": edges, "counts": hist}, "model": "cb_low",
                              "fixed": {"n": 5.0},
                              "fixed_sources": {"n": {"source": "generated value of the toy", "uncertainty": 0.0}},
                              "bootstrap": {"replicas": 0}})
            for key in counts:
                counts[key] += key in r["statuses"]
            if r["parameters"]:
                a = r["parameters"]["alpha"]
                pulls.append((a["value"] - 1.5) / a["uncertainty"])
        print(f"\nCB toys: {counts}, alpha pulls mean {statistics.mean(pulls):.4f} width {statistics.stdev(pulls):.4f}")
        self.assertLessEqual(counts["shape_mismatch"] / TOYS, 0.071)
        self.assertLess(counts["tail_unconstrained"] / TOYS, 0.01)
        self.assertLess(counts["fit_failed"] / TOYS, 0.01)
        self.assertLessEqual(abs(statistics.mean(pulls)), 0.15)
        self.assertTrue(0.9 <= statistics.stdev(pulls) <= 1.1, statistics.stdev(pulls))

    def test_double_sided_cb_fitted_with_gauss_is_shape_mismatch(self):
        edges = [-8.0 + 0.25 * i for i in range(65)]
        nu = expectations(lambda t: oracle_double_sided_cb(t, 1.0, 5.0, 1.0, 5.0), edges)
        rng = random.Random(20261124)
        mismatch = 0
        for _ in range(TOYS):
            hist = [poisson(rng, m) for m in nu]
            r = cr.shape_fit({"unit": "1", "histogram": {"edges": edges, "counts": hist}, "model": "gauss",
                              "bootstrap": {"replicas": 0}})
            mismatch += "shape_mismatch" in r["statuses"]
        print(f"\nDSCB toys fitted with gauss: shape_mismatch in {mismatch} of {TOYS}")
        self.assertGreaterEqual(mismatch / TOYS, 0.99)


if __name__ == "__main__":
    unittest.main()
