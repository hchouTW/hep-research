"""hep-statistics UNC-4 acceptance (spec Part B section 6.5), slow tier: set HEP_SLOW_TESTS=1 (runs as a Slurm
modules campaign with --slow, task spec A9.3/A9.6).

Criterion (spec, verbatim): "the difference between asymptotic and toy bands at low counts, including the collapse of
the lower bands onto the n = 0 limit, is written as a test; the two agree at high counts by the R1 approximation rule
(tau_approx pre-registered)."

Pre-registered before the first run (record docs/dev/hep-statistics-plan/UNC-4.md, Design). The rule, the negative
control and the bound on tau_approx are the spec's (section 4 R2, R1 approximation rule; its UNC-4 control); nothing
here is tuned after seeing results.
  Quantity: the expected 95% CL CLs upper limit on the signal mean s of a counting experiment with a known background
     b, bands -2, -1, 0 (median), +1, +2 sigma. Asymptotic: expected_bands.asymptotic_bands (the background-only Asimov
     bands of likelihood_limits.py multibin-limit, one bin). Toys: expected_bands.counting_toy_bands (n ~ Pois(b), the
     exact CLs limit of each n, lower empirical quantile Hyndman-Fan type 1).
  H1-H15 (approximation rule): b in {50, 100, 200} x the five bands, m = 15 comparisons, alpha = 0.05 family-wise,
     z = z_{1 - alpha/(2m)} = 2.935, beta = 0.2 (z_beta = 0.8416); tau_approx = 0.15 relative to the toy value (within
     the spec's bound tau_approx <= 0.23 for m >= 10). Pass: |Delta| <= tau + z sigma_comb with Delta = asymptotic /
     toy - 1. sigma_comb = the toy quantile's Monte Carlo spread relative to the toy value (the asymptotic band has
     none): half the difference of the order statistics at ranks ceil(N q -+ sqrt(N) / 2), the distribution-free
     interval with the worst-case binomial variance N / 4 (boundary-safe, R2 record follow-up O1: it never uses an
     estimated fraction and does not shrink at q near 0 or 1). Power requirement, asserted with the measured sigma:
     (z + z_beta) sigma_comb <= tau.
  Negative control (spec): the asymptotic -2 sigma band at b = 0.5, against the toy value 2.996 (an atom); error about
     -0.62. It must be rejected at the same tau and toy count (|Delta_nc| > tau + z sigma_nc), and the control
     requirement |Delta_nc| >= tau + (z + 3.1) sigma_nc is asserted with the measured sigma_nc.
  L1-L2 (the low-count difference, exact statements): b = 0.5: the toy -2 sigma, -1 sigma and median bands equal the
     n = 0 limit -ln(0.05) = 2.9957 to 1e-9, the asymptotic ones do not, and the asymptotic -2 sigma and -1 sigma bands
     lie 0.616 and 0.416 (+-0.005) below the toy value; b = 3: only the toy -2 sigma band is on the n = 0 limit
     (P(n = 0 | 3) = 0.0498 lies between Phi(-2) and Phi(-1)).
  Toys: N = 100,000 per setting (one ensemble per b gives its five bands; the control and L1 share the b = 0.5
     ensemble). Seeds: 64001, 64002, 64003 for b = 50, 100, 200; 64004 for b = 0.5; 64005 for b = 3.
"""
import importlib.util
import math
import os
import sys
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
M_FAMILY, ALPHA, BETA, TAU = 15, 0.05, 0.2, 0.15
TOYS = 100_000
HIGH = ((50.0, 64001), (100.0, 64002), (200.0, 64003))
CONTROL_B, CONTROL_SEED, LOW3_SEED = 0.5, 64004, 64005
BANDS = (("-2sigma", -2), ("-1sigma", -1), ("median", 0), ("+1sigma", 1), ("+2sigma", 2))
N0 = -math.log(0.05)


def load():
    spec = importlib.util.spec_from_file_location("unc4_acc_expected_bands",
                                                  ROOT / "skills" / "hep-statistics" / "scripts" / "expected_bands.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def worst_case_sigma(sorted_values, q):
    """Half the spread of the order statistics at ranks ceil(N q -+ sqrt(N)/2) (worst-case binomial variance N/4)."""
    n = len(sorted_values)
    half = math.sqrt(n) / 2.0
    lo = max(0, min(n - 1, math.ceil(n * q - half) - 1))
    hi = max(0, min(n - 1, math.ceil(n * q + half) - 1))
    return 0.5 * (sorted_values[hi] - sorted_values[lo])


def toy_values(E, b, seed):
    """The sorted toy limits of counting_toy_bands (same generator: CDF inversion of random.Random(seed))."""
    import random
    from core.stats import _poisson
    rng, cache, vals = random.Random(seed), {}, []
    for _ in range(TOYS):
        m = _poisson.ppf(rng.random(), b)
        if m not in cache:
            cache[m] = E.cls_counting_limit(m, b, 0.95)
        vals.append(cache[m])
    vals.sort()
    return vals


@unittest.skipUnless(SLOW, "slow (about a minute): set HEP_SLOW_TESTS=1")
class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.E = load()
        nd = NormalDist()
        cls.z = nd.inv_cdf(1.0 - ALPHA / (2 * M_FAMILY))
        cls.zb = nd.inv_cdf(1.0 - BETA)
        cls.nd = nd

    def band_rows(self, b, seed):
        E = self.E
        toy = E.counting_toy_bands(b, 0.95, TOYS, seed)
        vals = toy_values(E, b, seed)
        asym = E.asymptotic_bands(b=b)["bands"]
        rows = {}
        for name, k in BANDS:
            t = toy["bands"][name]
            self.assertEqual(vals[max(0, math.ceil(self.nd.cdf(k) * TOYS - 1e-9) - 1)], t)  # same ensemble
            rows[name] = (asym[name], t, worst_case_sigma(vals, self.nd.cdf(k)) / t, toy)
        return rows

    def test_high_counts_agree_by_the_approximation_rule(self):
        self.assertAlmostEqual(self.z, 2.935, places=3)
        results = []
        for b, seed in HIGH:
            for name, (a, t, sig, _) in self.band_rows(b, seed).items():
                delta = a / t - 1.0
                bound = TAU + self.z * sig
                results.append((b, name, delta, sig, bound))
                print(f"UNC-4 H b={b:g} {name}: asymptotic {a:.5g} toy {t:.5g} delta {delta:+.4f} sigma {sig:.4f} "
                      f"bound {bound:.4f} power-ok {(self.z + self.zb) * sig <= TAU}", file=sys.stderr)
        self.assertEqual(len(results), M_FAMILY)
        for b, name, delta, sig, bound in results:
            self.assertLessEqual((self.z + self.zb) * sig, TAU, f"power requirement b={b} {name}")
            self.assertLessEqual(abs(delta), bound, f"b={b} {name}")

    def test_negative_control_is_rejected(self):
        a, t, sig, _ = self.band_rows(CONTROL_B, CONTROL_SEED)["-2sigma"]
        delta = a / t - 1.0
        print(f"UNC-4 control b=0.5 -2sigma: asymptotic {a:.5g} toy {t:.5g} delta {delta:+.4f} sigma {sig:.4f} "
              f"bound {TAU + self.z * sig:.4f}", file=sys.stderr)
        self.assertAlmostEqual(t, N0, places=9)
        self.assertGreaterEqual(abs(delta), TAU + (self.z + 3.1) * sig, "control requirement")
        self.assertGreater(abs(delta), TAU + self.z * sig, "the control must be rejected")

    def test_low_count_difference_and_collapse(self):
        rows = self.band_rows(CONTROL_B, CONTROL_SEED)
        toy = rows["median"][3]
        self.assertEqual(toy["bands_at_n0_limit"], ["-2sigma", "-1sigma", "median"])
        for name in ("-2sigma", "-1sigma", "median"):
            a, t, _, _ = rows[name]
            self.assertAlmostEqual(t, N0, delta=1e-9)
            self.assertGreater(abs(a - N0), 1e-3)
        self.assertAlmostEqual(rows["-2sigma"][0] / rows["-2sigma"][1] - 1.0, -0.616, delta=0.005)
        self.assertAlmostEqual(rows["-1sigma"][0] / rows["-1sigma"][1] - 1.0, -0.416, delta=0.005)
        low3 = self.E.counting_toy_bands(3.0, 0.95, TOYS, LOW3_SEED)
        self.assertEqual(low3["bands_at_n0_limit"], ["-2sigma"])
        print(f"UNC-4 L b=0.5 toy {[rows[n][1] for n, _ in BANDS]} asymptotic {[rows[n][0] for n, _ in BANDS]}; "
              f"b=3 at n0: {low3['bands_at_n0_limit']}", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
