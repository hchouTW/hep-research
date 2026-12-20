"""core/stats/matrix_element.py (hep-statistics MOD-8): the matrix element method likelihood.

Four-part set (spec Part B section 7.1; the command line and the ledger are in
tests/skills/hep_statistics/test_matrix_element_likelihood.py):
- oracle: a flat matrix element with a constant-width Gaussian transfer function has the closed-form per-event
  probability (Phi((y_hi - x + d) / s) - Phi((y_lo - x + d) / s)) / sigma with sigma = integral of the acceptance,
  itself closed form (integral of Phi is x Phi + phi); every per-event probability and normalization of a
  Breit-Wigner plus exponential mixture and of an angular model with a relative width and an efficiency slope agrees
  with adaptive quadrature (scipy quad, an independent construction) within its declared integration error; the
  per-event probability integrates to 1 over the reconstruction window (the acceptance normalization); the
  integration-noise bias B = (1/2) sum (sigma_i / P_i)^2 agrees with the bias measured against the quadrature oracle;
  profiling the transfer-function shift adds its constraint width in quadrature to the mass error;
- coverage: recovery of the parameters (closure) and its bias are measured by the preregistered study (batch jobs,
  docs/dev/hep-statistics-plan/studies/MOD-8/, development record; source repository only); here only one large
  sample per model, never claimed as the acceptance;
- negative benchmarks: ignoring the acceptance correction (normalizing by the total integral) biases the
  forward-backward asymmetry and the mass by many standard errors on a large sample, while the acceptance-corrected
  fit recovers them; outside the family domains -ln L is +inf; malformed models are rejected; the generator refuses an
  envelope violation instead of truncating (and closure counts such a toy as failed); closure_outcome follows the R1
  approximation rule at a forced bias (holds inside tau + z sigma_comb even when the bias is significant, fails
  outside, undecided when the power condition is unmet); the Brent profile interval equals intervals.profile_interval
  within 2 xtol sigma (oracle);
- label and ledger: in the command-line tests.
All inputs SYNTHETIC.
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy.integrate import quad
    from scipy.special import ndtr
    from scipy.stats import kstest, norm
except ImportError:  # pragma: no cover
    np = None

if np is not None:
    from core.stats import matrix_element as me

TOP = {"parton_range": [150.0, 200.0], "reco_window": [160.0, 190.0],
       "processes": [{"name": "signal", "family": "breit-wigner"}, {"name": "background", "family": "exponential"}],
       "transfer_function": {"sigma_abs": 3.0, "sigma_rel": 0.0, "scale_uncertainty": 0.05, "shift_uncertainty": 0.5},
       "parameters": [{"name": "signal.mass", "init": 172.5, "lower": 165.0, "upper": 180.0, "role": "poi"},
                      {"name": "signal.width", "init": 1.4, "role": "fixed"},
                      {"name": "background.slope", "init": 0.03, "role": "fixed"},
                      {"name": "fraction.signal", "init": 0.7, "lower": 0.0, "upper": 1.0, "role": "nuisance"}]}
AFB = {"parton_range": [-1.0, 1.0], "reco_window": [-0.6, 0.9], "efficiency_slope": 0.3,
       "processes": [{"name": "dy", "family": "angular-afb"}],
       "transfer_function": {"sigma_abs": 0.05, "sigma_rel": 0.1, "scale_uncertainty": 0.0, "shift_uncertainty": 0.0},
       "parameters": [{"name": "dy.afb", "init": 0.2, "lower": -0.7, "upper": 0.7, "role": "poi"}]}
FLAT = {"parton_range": [0.0, 10.0], "reco_window": [2.0, 9.0], "processes": [{"name": "s", "family": "flat"}],
        "transfer_function": {"sigma_abs": 0.8, "sigma_rel": 0.0, "scale_uncertainty": 0.1, "shift_uncertainty": 0.2},
        "parameters": [{"name": "tf.shift", "init": 0.0, "lower": -1.0, "upper": 1.0, "role": "poi"}]}


def doc(base, **changes):
    out = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in base.items()}
    out.update(changes)
    return out


def quad_probability(spec, th, x):
    """P(x | theta) by adaptive quadrature over y, normalized by spec.normalizations (checked separately)."""
    s, d = spec.tf(th)
    norms = spec.normalizations(th)
    fr = spec.fractions(th)
    out = 0.0
    for k in range(len(spec.processes)):
        def integrand(y, k=k):
            sig = s * float(spec.sigma0(np.array(y)))
            return float(spec.matrix_element(k, np.array([y]), th)[0] * spec.efficiency(y)) * norm.pdf(x, y + d, sig)
        brk = [b for b in spec.breaks(th, d) if spec.y_lo < b < spec.y_hi][:50]
        val = quad(integrand, spec.y_lo, spec.y_hi, points=brk or None, limit=400, epsabs=0, epsrel=1e-11)[0]
        out += fr[k] * val / norms[k]
    return out


def quad_normalization(spec, th, k):
    s, d = spec.tf(th)

    def integrand(y):
        sig = s * float(spec.sigma0(np.array(y)))
        acc = ndtr((spec.x_hi - y - d) / sig) - ndtr((spec.x_lo - y - d) / sig)
        return float(spec.matrix_element(k, np.array([y]), th)[0] * spec.efficiency(y)) * acc
    brk = [b for b in spec.breaks(th, d) if spec.y_lo < b < spec.y_hi]
    return quad(integrand, spec.y_lo, spec.y_hi, points=brk or None, limit=400, epsabs=0, epsrel=1e-12)[0]


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Oracle(unittest.TestCase):
    def test_flat_matrix_element_is_closed_form(self):
        spec = me.Spec(FLAT)
        th = spec.init()
        th[spec.index["tf.scale"]], th[spec.index["tf.shift"]] = 1.1, 0.3
        s, d = 0.8 * 1.1, 0.3
        x = np.linspace(2.0, 9.0, 41)

        def big_phi(t):
            return t * ndtr(t) + norm.pdf(t)
        # integral over y in [0, 10] of Phi((b - y - d) / s): s [G((b - d) / s) - G((b - d - 10) / s)], G = big_phi
        def acc(b):
            return s * (big_phi((b - d) / s) - big_phi((b - d - 10.0) / s))
        sigma = acc(9.0) - acc(2.0)
        exact = (ndtr((10.0 - x + d) / s) - ndtr((0.0 - x + d) / s)) / sigma
        self.assertAlmostEqual(spec.normalizations(th)[0], sigma, delta=1e-10 * sigma)
        lik = me.Likelihood(spec, x, points=8, replicas=2, seed=3)
        p, se = lik.per_event(th)
        np.testing.assert_allclose(p, exact, rtol=1e-11)   # the proposal is the integrand: zero variance
        np.testing.assert_allclose(se, 0.0, atol=1e-12)

    def test_mixture_and_relative_width_agree_with_quadrature(self):
        for model, n in ((TOP, 30), (AFB, 30)):
            spec = me.Spec(model)
            th = spec.init()
            if "tf.scale" in spec.index and model is TOP:
                th[spec.index["tf.scale"]], th[spec.index["tf.shift"]] = 1.04, -0.3
            events = me.generate(spec, th, n, np.random.default_rng(11))
            lik = me.Likelihood(spec, events, points=32, replicas=8, seed=5)
            p, se = lik.per_event(th)
            exact = np.array([quad_probability(spec, th, x) for x in events])
            dev = (p - exact) / se
            self.assertLess(float(np.sqrt(np.mean(dev * dev))), 2.5, model["processes"])
            self.assertLess(float(np.max(np.abs(p - exact) / exact)), 0.05)   # 32 x 8 points per channel
            for k in range(len(spec.processes)):
                ref = quad_normalization(spec, th, k)
                self.assertAlmostEqual(spec.normalizations(th)[k] / ref, 1.0, delta=1e-9)

    def test_probability_integrates_to_one_over_the_window(self):
        for model in (TOP, AFB):
            spec = me.Spec(model)
            th = spec.init()
            total = quad(lambda x: quad_probability(spec, th, x), spec.x_lo, spec.x_hi, limit=200, epsrel=1e-8,
                         points=[172.5] if model is TOP else None)[0]
            self.assertAlmostEqual(total, 1.0, delta=1e-6)

    def test_integration_bias_estimate_matches_the_oracle(self):
        spec = me.Spec(TOP)
        th = spec.init()
        events = me.generate(spec, th, 120, np.random.default_rng(2))
        exact = np.array([quad_probability(spec, th, x) for x in events])
        lik = me.Likelihood(spec, events, points=8, replicas=8, seed=9)
        p, _se = lik.per_event(th)
        measured = 0.5 * float(np.sum(((p - exact) / exact) ** 2))
        estimate = lik.precision(th)["nll_bias"]
        self.assertGreater(estimate, 0.3 * measured)
        self.assertLess(estimate, 3.0 * measured)

    def test_shift_nuisance_adds_its_width_to_the_mass_error(self):
        spec_free = me.Spec(doc(TOP, transfer_function={"sigma_abs": 3.0, "sigma_rel": 0.0, "scale_uncertainty": 0.0,
                                                         "shift_uncertainty": 0.4}))
        spec_fixed = me.Spec(doc(TOP, transfer_function={"sigma_abs": 3.0, "sigma_rel": 0.0, "scale_uncertainty": 0.0,
                                                          "shift_uncertainty": 0.0}))
        events = me.generate(spec_fixed, spec_fixed.init(), 600, np.random.default_rng(4))
        free = me.fit(me.Likelihood(spec_free, events, points=16), interval=False)
        fixed = me.fit(me.Likelihood(spec_fixed, events, points=16), interval=False)
        s_free, s_fixed = free["wald"]["sigma"], fixed["wald"]["sigma"]
        self.assertAlmostEqual(s_free, math.hypot(s_fixed, 0.4), delta=0.05 * s_free)

    def test_generator_follows_the_model(self):
        spec = me.Spec(AFB)
        th = spec.init()
        events = me.generate(spec, th, 3000, np.random.default_rng(7))
        self.assertTrue(np.all((events >= spec.x_lo) & (events <= spec.x_hi)))
        grid = np.linspace(spec.x_lo, spec.x_hi, 151)
        dens = np.array([quad_probability(spec, th, x) for x in grid])
        cdf = np.concatenate([[0.0], np.cumsum(0.5 * (dens[1:] + dens[:-1]) * np.diff(grid))])
        cdf /= cdf[-1]
        self.assertGreater(kstest(events, lambda v: np.interp(v, grid, cdf)).pvalue, 1e-3)
        spec2 = me.Spec(TOP)
        ev2 = me.generate(spec2, spec2.init(), 4000, np.random.default_rng(8))
        near = np.mean(np.abs(ev2 - 172.5) < 6.0)
        self.assertGreater(near, 0.6)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class AcceptanceCorrection(unittest.TestCase):
    def check(self, model, truth_name, n, seed):
        spec = me.Spec(model)
        th = spec.init()
        events = me.generate(spec, th, n, np.random.default_rng(seed))
        out = {}
        for acc in (True, False):
            res = me.fit(me.Likelihood(spec, events, points=16, replicas=4, seed=1, acceptance=acc), interval=False)
            self.assertTrue(res["ok"])
            p = spec.index[truth_name]
            out[acc] = (res["theta"][p] - th[p]) / res["wald"]["sigma"]
        return out

    def test_ignoring_the_acceptance_biases_afb(self):
        pulls = self.check(AFB, "dy.afb", 3000, 21)
        self.assertLess(abs(pulls[True]), 3.0)
        self.assertGreater(abs(pulls[False]), 8.0)

    def test_ignoring_the_acceptance_biases_the_mass(self):
        # transfer function exact and the fraction fixed: with the nuisances free the uncorrected fit runs to the
        # bounds (scale, shift and fraction absorb the missing acceptance) and fails, a negative result as well
        pars = [dict(r, role="fixed") if r["name"] == "fraction.signal" else dict(r) for r in TOP["parameters"]]
        model = doc(TOP, reco_window=[168.0, 190.0], parameters=pars,
                    transfer_function={"sigma_abs": 3.0, "sigma_rel": 0.0, "scale_uncertainty": 0.0,
                                       "shift_uncertainty": 0.0})
        pulls = self.check(model, "signal.mass", 2000, 22)
        self.assertLess(abs(pulls[True]), 3.0)
        self.assertGreater(abs(pulls[False]), 5.0)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Negative(unittest.TestCase):
    def test_outside_the_domain_is_infinite(self):
        spec = me.Spec(AFB)
        lik = me.Likelihood(spec, [0.1, 0.2, 0.3], points=4, replicas=2)
        th = spec.init()
        th[spec.index["dy.afb"]] = 0.8
        self.assertEqual(lik.nll(th), math.inf)
        spec2 = me.Spec(TOP)
        lik2 = me.Likelihood(spec2, [170.0, 175.0], points=4, replicas=2)
        th = spec2.init()
        th[spec2.index["signal.width"]] = -1.0
        self.assertEqual(lik2.nll(th), math.inf)
        th = spec2.init()
        th[spec2.index["fraction.signal"]] = 1.2
        self.assertEqual(lik2.nll(th), math.inf)

    def test_malformed_models_are_rejected(self):
        tf = dict(TOP["transfer_function"])
        del tf["shift_uncertainty"]
        bad = [doc(TOP, transfer_function=tf),
               doc(TOP, parameters=TOP["parameters"] + [{"name": "signal.spin", "init": 0, "role": "fixed"}]),
               doc(TOP, parameters=[dict(r, role="poi") for r in TOP["parameters"]]),
               doc(TOP, parameters=TOP["parameters"][:2]),
               doc(AFB, parton_range=[-2.0, 2.0]),
               doc(TOP, reco_window=[190.0, 160.0]),
               doc(TOP, efficiency_slope=1.5),
               doc(TOP, processes=[{"name": "tf", "family": "flat"}]),
               doc(TOP, transfer_function=dict(TOP["transfer_function"], sigma_abs=0.0)),
               doc(TOP, extra=1)]
        for b in bad:
            with self.assertRaises(me.MatrixElementError):
                me.Spec(b)

    def test_envelope_violation_is_refused(self):
        spec = me.Spec(TOP)
        saved = me.ENVELOPE_SAFETY
        me.ENVELOPE_SAFETY = 0.5      # an envelope below the density: refused, never a silent truncation
        try:
            with self.assertRaises(me.MatrixElementError):
                me.generate(spec, spec.init(), 500, np.random.default_rng(1))
        finally:
            me.ENVELOPE_SAFETY = saved
        me.generate(spec, spec.init(), 500, np.random.default_rng(1))

    def test_closure_outcome(self):
        self.assertEqual(me.closure_outcome({"bias": 0.5, "bias_error": 0.1, "toy_sd": 2.0})["outcome"], "fails")
        self.assertEqual(me.closure_outcome({"bias": 0.0, "bias_error": 0.2, "toy_sd": 2.0})["outcome"], "undecided")
        self.assertEqual(me.closure_outcome({"bias": 0.01, "bias_error": 0.05, "toy_sd": 2.0})["outcome"], "holds")
        self.assertEqual(me.closure_outcome({"bias": None, "bias_error": None, "toy_sd": None})["outcome"],
                         "undecided")

    def test_closure_outcome_is_the_r1_rule_at_a_forced_bias(self):
        # toy sd 1, 1000 toys (sigma_comb 0.0316, power (1.96 + 0.84) 0.0316 = 0.089 <= tau 0.1): the bound is
        # tau + 1.96 sigma_comb = 0.162. A bias of 0.15 sd is 4.7 standard errors from 0 but inside the tolerance:
        # it holds (a pure significance test would fail it); 0.17 sd is outside: it fails.
        err = 1 / math.sqrt(1000)
        inside = me.closure_outcome({"bias": 0.15, "bias_error": err, "toy_sd": 1.0}, 0.1)
        self.assertEqual(inside["outcome"], "holds", inside)
        self.assertAlmostEqual(inside["bound"], 0.1 + me.CLOSURE_Z * err, places=12)
        self.assertTrue(inside["power_condition"])
        self.assertEqual(me.closure_outcome({"bias": -0.17, "bias_error": err, "toy_sd": 1.0}, 0.1)["outcome"],
                         "fails")
        # 100 toys: the power condition fails (0.28 > 0.1), so a small bias is undecided, never a pass; a bias beyond
        # the bound still fails
        err = 0.1
        self.assertEqual(me.closure_outcome({"bias": 0.0, "bias_error": err, "toy_sd": 1.0}, 0.1)["outcome"],
                         "undecided")
        self.assertEqual(me.closure_outcome({"bias": 0.5, "bias_error": err, "toy_sd": 1.0}, 0.1)["outcome"], "fails")

    def test_closure_counts_a_generation_failure(self):
        spec = me.Spec(TOP)
        saved = me.ENVELOPE_SAFETY
        me.ENVELOPE_SAFETY = 0.5      # every toy's generation raises: counted as failed toys, never a traceback
        try:
            recs = me.closure(spec, spec.init(), 300, 0, 2, 11, points=8, replicas=2)
        finally:
            me.ENVELOPE_SAFETY = saved
        self.assertEqual([r["ok"] for r in recs], [False, False])
        self.assertTrue(all("envelope" in r["error"] for r in recs), recs)
        summ = me.summarize_closure(recs, 172.5)
        self.assertEqual((summ["n_failed"], summ["failure_fraction"], summ["bias"]), (2, 1.0, None))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ProfileInterval(unittest.TestCase):
    def test_brent_interval_equals_the_shared_engine(self):
        """Oracle: matrix_element.profile_interval (Brent on conditional fits) against intervals.profile_interval
        (the shared engine's bracketing and bisection) on the same Problem and global fit, with a profiled
        transfer-function nuisance: both endpoints agree within 2 xtol sigma."""
        from core.stats import intervals
        model = doc(AFB, transfer_function=dict(AFB["transfer_function"], scale_uncertainty=0.1,
                                                shift_uncertainty=0.02))
        spec = me.Spec(model)
        ev = me.generate(spec, spec.init(), 300, np.random.default_rng(21))
        lik = me.Likelihood(spec, ev, points=8, replicas=4, seed=6)
        prob = me.problem(lik)
        glob = prob.fit(None, None, [spec.init()])
        self.assertTrue(glob.ok, glob.reasons)
        sigma = intervals.wald_interval(prob, glob, 0.6827, "unified")["sigma"]
        ours = me.profile_interval(prob, glob, 0.6827, sigma)
        ref = intervals.profile_interval(prob, glob, 0.6827, "unified", sigma)
        for key in ("lower", "upper"):
            self.assertTrue(ours[f"{key}_bracketed"] and ref[f"{key}_bracketed"], (ours, ref))
            self.assertLess(abs(ours[key] - ref[key]), 2 * me.PROFILE_XTOL * sigma, (key, ours[key], ref[key]))
        self.assertLess(ours["lower"], glob.x[prob.p])
        self.assertGreater(ours["upper"], glob.x[prob.p])

    def test_brent_interval_equals_the_shared_engine_over_levels(self):
        """FUP4-REUSE (gate-4 G4-3): the same oracle over confidence levels (68.27, 90, 95 %) and with and without a
        profiled nuisance; the reason for keeping Brent is the count of conditional fits, at most a third of the
        shared engine's (each is a full MEM fit: about 10 against 52 measured at the CLI default integration)."""
        from core.stats import intervals
        tf = dict(AFB["transfer_function"], scale_uncertainty=0.1, shift_uncertainty=0.02)
        for model, cls in ((doc(AFB), (0.6827, 0.9, 0.95)), (doc(AFB, transfer_function=tf), (0.95,))):
            spec = me.Spec(model)
            ev = me.generate(spec, spec.init(), 300, np.random.default_rng(21))
            prob = me.problem(me.Likelihood(spec, ev, points=8, replicas=4, seed=6))
            glob = prob.fit(None, None, [spec.init()])
            self.assertTrue(glob.ok, glob.reasons)
            sigma = intervals.wald_interval(prob, glob, 0.6827, "unified")["sigma"]
            for cl in cls:
                ours = me.profile_interval(prob, glob, cl, sigma)
                calls = []
                real = prob.profile
                prob.profile = lambda *a, _r=real, **k: calls.append(1) or _r(*a, **k)
                try:
                    ref = intervals.profile_interval(prob, glob, cl, "unified", sigma)
                finally:
                    del prob.profile
                for key in ("lower", "upper"):
                    self.assertTrue(ours[f"{key}_bracketed"] and ref[f"{key}_bracketed"], (cl, ours, ref))
                    self.assertLess(abs(ours[key] - ref[key]), 2 * me.PROFILE_XTOL * sigma, (cl, key, ours, ref))
                self.assertLessEqual(3 * ours["conditional_fits"], len(calls), (cl, ours["conditional_fits"], len(calls)))

    def test_same_seed_same_likelihood(self):
        spec = me.Spec(TOP)
        ev = me.generate(spec, spec.init(), 50, np.random.default_rng(1))
        a = me.Likelihood(spec, ev, points=8, replicas=2, seed=4).nll(spec.init())
        b = me.Likelihood(spec, ev, points=8, replicas=2, seed=4).nll(spec.init())
        c = me.Likelihood(spec, ev, points=8, replicas=2, seed=5).nll(spec.init())
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SobolPointsWithoutTheEngine(unittest.TestCase):
    """FUP4-LAYER N4: integration_points no longer imports core.simcal.design (L4); its own scrambled Sobol points
    are the engine's numbers bit for bit (oracle: design.sobol_points on the unit box), so no fit changes."""

    def test_unit_points_equal_the_engine_design_bitwise(self):
        import warnings
        from core.simcal import design
        from core.stats import matrix_element as me
        for points, seed in [(1, 0), (8, 1), (32, 1), (64, 20261219), (100, 12345), (33, 2**31 - 1), (0, 7), (256, 99)]:
            with self.subTest(points=points, seed=seed), warnings.catch_warnings():
                warnings.simplefilter("ignore")   # scipy warns for a point count that is not a power of two
                engine = np.array([p["u"] for p in design.sobol_points({"u": [0.0, 1.0]}, points, seed)])
                mine = me._sobol_unit(points, seed)
                self.assertEqual(mine.shape, (points,))
                self.assertEqual(mine.tobytes(), engine.astype(float).tobytes())

    def test_integration_points_shape_and_rotation(self):
        from core.stats import matrix_element as me
        u = me.integration_points(5, 8, 4, 1)
        base = me._sobol_unit(8, 1)
        shifts = np.random.default_rng(1).random((5, 4))
        self.assertEqual(u.shape, (5, 4, 8))
        self.assertEqual(u.tobytes(), np.clip((base[None, None, :] + shifts[:, :, None]) % 1.0, 1e-15,
                                              1.0 - 1e-15).tobytes())

    def test_module_does_not_import_the_engine(self):
        import ast
        tree = ast.parse((ROOT / "core" / "stats" / "matrix_element.py").read_text(encoding="utf-8"))
        mods = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module] + \
               [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        self.assertFalse([m for m in mods if m.startswith(("core.simcal", "core.simulator_inference"))], mods)


if __name__ == "__main__":
    unittest.main()
