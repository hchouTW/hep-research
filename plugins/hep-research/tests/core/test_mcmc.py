"""INF-3: the general sampler and the moved convergence diagnostics (core/stats/mcmc.py). SYNTHETIC targets with
analytic posteriors. Fast tier: oracles, negative benchmarks, determinism and one property test; the calibration of
the sampler (SBC) is the pre-registered study sbc_general (development record; source repository only)."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

from core.stats import applicability, extension_points as xp, mcmc  # noqa: E402

try:
    from hypothesis import given, settings, strategies as st
    HAVE_HYPOTHESIS = True
except ImportError:  # pragma: no cover
    HAVE_HYPOTHESIS = False

ENTRY = "skills/hep-statistics/scripts/bayes_diagnostics.py"
COV = np.array([[1.0, 0.8], [0.8, 2.0]])
PREC = np.linalg.inv(COV)
MEAN = np.array([1.0, -2.0])


def gauss_logp(x):
    r = np.asarray(x) - MEAN
    return -0.5 * float(r @ PREC @ r)


def ctx():
    return applicability.Context(applicability.load(ENTRY, "posterior"), None, error=ValueError)


class MovedDiagnostics(unittest.TestCase):
    def test_script_reexports_the_core_functions(self):
        import bayes_diagnostics as bd
        for name in ("_ess", "_rhat", "_rank_normalize", "_split", "diagnose_param", "classify", "weighted_quantile",
                     "MIN_CHAINS", "MIN_DRAWS"):
            self.assertIs(getattr(bd, name), getattr(mcmc, name), name)


class GaussianOracle(unittest.TestCase):
    def test_quantiles_match_the_analytic_posterior(self):
        draws, info = mcmc.sample_chains(gauss_logp, [0.0, 0.0], 4000, chains=4, seed=5)
        summ = mcmc.summarize(draws, ["a", "b"], (0.05, 0.5, 0.95))
        for j, name in enumerate(("a", "b")):
            sd = math.sqrt(COV[j, j])
            for p, q in summ[name]["quantiles"].items():
                exact = MEAN[j] + sd * math.sqrt(2) * _erfinv(2 * float(p) - 1)
                self.assertLess(abs(q["value"] - exact), 4 * q["mcse"], (name, p, q, exact))
            self.assertLess(summ[name]["rhat"], 1.01)
            self.assertGreater(min(summ[name]["ess_bulk"], summ[name]["ess_tail"]), 400)
        self.assertTrue(all(0.1 < a < 0.5 for a in info["acceptance"]), info)

    def test_hard_wall_counting_model(self):
        # n = 0, b = 0, flat prior on s >= 0: posterior Exp(1), 95% quantile -ln 0.05
        draws, _ = mcmc.sample_chains(lambda x: -x[0] if x[0] >= 0 else -math.inf, [1.0], 10000, chains=4, seed=11)
        q = mcmc.diagnose_param(draws[:, :, 0], (0.95,))["quantiles"]["0.95"]
        self.assertLess(abs(q["value"] + math.log(0.05)), 4 * q["mcse"], q)
        self.assertTrue(np.all(draws >= 0))


class Determinism(unittest.TestCase):
    def test_seeded_and_independent_of_the_chain_count(self):
        a, _ = mcmc.sample_chains(gauss_logp, [0.0, 0.0], 300, chains=2, seed=9)
        b, _ = mcmc.sample_chains(gauss_logp, [0.0, 0.0], 300, chains=2, seed=9)
        c, _ = mcmc.sample_chains(gauss_logp, [0.0, 0.0], 300, chains=4, seed=9)
        np.testing.assert_array_equal(a, b)
        np.testing.assert_array_equal(a, c[:2])

    def test_no_adaptation_without_burn_in(self):
        _, info = mcmc.metropolis_chain(gauss_logp, [0.0, 0.0], 200, 1, burn=0)
        self.assertEqual(info["proposal_scale"], 1.0)

    def test_r8_builtin_sampler(self):
        sel = xp.select(xp.registry(), "sampler-optimizer", "core-metropolis", params={"burn": 500})
        draws = sel.sample(lambda x: -0.5 * x[0] * x[0], [0.0], 4000, 20261207)
        xs = [d[0] for d in draws]
        mean = sum(xs) / len(xs)
        var = sum((x - mean) ** 2 for x in xs) / (len(xs) - 1)
        # the R8 oracle-comparison tolerances for a user sampler hold for the built-in too
        self.assertLessEqual(abs(mean), xp.SAMPLER_MEAN_TOL)
        self.assertLessEqual(abs(var - 1), xp.SAMPLER_VAR_TOL)
        rec = sel.record()
        self.assertEqual((rec["id"], rec["closure"]), ("core-metropolis", "builtin"))


class Negative(unittest.TestCase):
    def test_zero_density_start(self):
        with self.assertRaises(mcmc.BayesError):
            mcmc.metropolis_chain(lambda x: -math.inf, [0.0], 10, 1)

    def test_nan_density(self):
        with self.assertRaises(mcmc.SamplerError):
            mcmc.metropolis_chain(lambda x: math.nan, [0.0], 10, 1)

    def test_bad_scales_and_cov(self):
        with self.assertRaises(mcmc.BayesError):
            mcmc.metropolis_chain(gauss_logp, [0.0, 0.0], 10, 1, scales=[1.0, -1.0])
        with self.assertRaises(mcmc.BayesError):
            mcmc.metropolis_chain(gauss_logp, [0.0, 0.0], 10, 1, cov=[[1.0, 2.0], [2.0, 1.0]])

    def test_sampler_returning_garbage(self):
        with self.assertRaises(mcmc.SamplerError):
            mcmc.sample_chains(gauss_logp, [0.0, 0.0], 5, chains=1, seed=1, sample=lambda *a: [[0.0]] * 5)

    def test_stuck_chains_fail_the_convergence_conditions(self):
        c = ctx()
        draws = np.concatenate([np.random.default_rng(1).normal(-3, 1, (2, 500, 1)),
                                np.random.default_rng(2).normal(3, 1, (2, 500, 1))])
        summ = mcmc.summarize(draws, ["x"], (0.5,))
        mcmc.convergence(summ, c, 4, 500)
        self.assertEqual(c.status(), "failed")
        self.assertEqual(c.fired.get("rhat-max"), "fail")

    def test_constant_chains_never_pass(self):
        c = ctx()
        summ = mcmc.summarize(np.ones((4, 100, 1)), ["x"], (0.5,))
        mcmc.convergence(summ, c, 4, 100)
        self.assertEqual(c.fired.get("rhat-max"), "fail")
        self.assertEqual(c.fired.get("quantile-mcse"), "fail")

    def test_one_chain_is_rejected(self):
        c = ctx()
        summ = mcmc.summarize(np.random.default_rng(1).normal(size=(1, 100, 1)), ["x"], (0.5,))
        with self.assertRaises(ValueError):
            mcmc.convergence(summ, c, 1, 100)


class PriorSensitivity(unittest.TestCase):
    def setUp(self):
        self.x = np.random.default_rng(3).uniform(0, 10, (20000, 1))
        self.base = {"s": (lambda v: -math.log(10) if 0 <= v <= 10 else -math.inf, (0.0, 10.0))}

    def test_narrower_prior_is_representable(self):
        alt = {"s": [("uniform[0,5]", lambda v: -math.log(5) if 0 <= v <= 5 else -math.inf, (0.0, 5.0))]}
        rep = mcmc.prior_sensitivity(self.x, ["s"], self.base, alt, (0.5,))
        row = rep["alternatives"][0]
        self.assertTrue(rep["representable"])
        self.assertAlmostEqual(row["quantiles"]["0.5"]["alternative"], 2.5, delta=0.1)
        self.assertAlmostEqual(row["weight_ess_fraction"], 0.5, delta=0.02)

    def test_wider_prior_needs_a_rerun(self):
        alt = {"s": [("uniform[0,20]", lambda v: -math.log(20) if 0 <= v <= 20 else -math.inf, (0.0, 20.0))]}
        rep = mcmc.prior_sensitivity(self.x, ["s"], self.base, alt, (0.5,))
        self.assertFalse(rep["representable"])
        self.assertIn("rerun", rep["alternatives"][0]["reason"])

    def test_low_weight_ess_needs_a_rerun(self):
        alt = {"s": [("narrow", lambda v: -0.5 * ((v - 9.9) / 0.01) ** 2, (0.0, 10.0))]}
        rep = mcmc.prior_sensitivity(self.x, ["s"], self.base, alt, (0.5,))
        self.assertFalse(rep["representable"])


@unittest.skipUnless(HAVE_HYPOTHESIS, "hypothesis not installed: property test skipped")
class AffineInvariance(unittest.TestCase):
    """Property (T1 style): R-hat and bulk/tail ESS are rank based, so a common increasing affine map of every chain
    leaves them unchanged."""
    if HAVE_HYPOTHESIS:
        @settings(max_examples=25, deadline=None)
        @given(st.integers(-6, 6), st.integers(-1000, 1000), st.integers(0, 2 ** 31 - 1))
        def test_affine_map(self, e, b, seed):
            # exact arithmetic: draws on the grid 2^-20 (|x| < 2^4), a = 2^e and integer b, so a x + b is computed
            # without rounding and no near-tie of the folded draws |x - median| can flip (a rounded map such as
            # x + 2.0 changed R-hat by 1e-4 that way)
            a = 2.0 ** e
            x = np.round(np.random.default_rng(seed).normal(size=(4, 200)) * 2 ** 20) / 2 ** 20
            x[3] += 0.3125
            r1, r2 = mcmc.diagnose_param(x, (0.5,)), mcmc.diagnose_param(a * x + b, (0.5,))
            for k in ("rhat", "ess_bulk", "ess_tail"):
                self.assertAlmostEqual(r1[k], r2[k], delta=1e-9 * max(1.0, abs(r1[k])), msg=k)


def _erfinv(y):
    # Newton on erf; |y| < 1
    x = 0.0
    for _ in range(100):
        x -= (math.erf(x) - y) / (2 / math.sqrt(math.pi) * math.exp(-x * x))
    return x


if __name__ == "__main__":
    unittest.main()
