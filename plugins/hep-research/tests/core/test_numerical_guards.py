"""Numerical-guard layer of core/stats/fit_diagnostics.py (hep-statistics R7a): Hessian rules, first- and second-order
boundary conditions, multistart, identifiability profile scan, and the `identified` result field (contracts 3.31.0).

Four-part set (plan section 7.1):
- oracles: analytic eigenvalues and null vectors of small matrices; the global minimum of a tilted double well found
  by bisection on its derivative (an independent construction); closed-form quadratics at a bound, where the
  second-order condition is decided by hand;
- coverage: not applicable (no estimator with a sampling distribution is added; the verdicts are deterministic);
- negative benchmarks: a single start trapped in the shallower well, a weakly active bound whose two Hessian blocks
  are positive definite but whose full Hessian is indefinite (boundary_kkt alone accepts it), a saddle start, an
  exactly degenerate pair of parameters, identified: false without its method;
- label and propagation: FitLog counts warnings per context; result_artifact.py copies identified and identifiability
  into the statistical-result, which validates, and the rule is gated by the contract version.
Property (hypothesis, skipped without it): a positive-definite quadratic whose unconstrained minimum lies below a
lower bound is a valid strict boundary minimum there; one whose minimum lies inside is refused by the first-order
test. Metamorphic: the Hessian class does not change under a rescaling of the parameters, and the boundary verdict
does not change under a permutation of the free coordinates or a mirror of a lower into an upper bound.
All inputs SYNTHETIC.
"""
import copy
import io
import json
import math
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

try:
    from hypothesis import given, settings
    from hypothesis import strategies as st
    HAVE_HYPOTHESIS = True
except ImportError:  # pragma: no cover - the skip below reports it
    HAVE_HYPOTHESIS = False

from contracts.validate import validate_artifact  # noqa: E402
from core.stats import fit_diagnostics as fd  # noqa: E402

ART = ROOT / "contracts" / "fixtures" / "artifacts" / "valid"


def tilted_well(x):
    return (x[0] ** 2 - 1.0) ** 2 + 0.1 * x[0] + x[1] ** 2


def tilted_well_global_x() -> float:
    """Independent oracle: the root of d/dx [(x^2 - 1)^2 + 0.1 x] = 4x(x^2 - 1) + 0.1 in [-1.5, -0.5], by bisection."""
    a, b = -1.5, -0.5
    g = lambda x: 4 * x * (x * x - 1) + 0.1  # noqa: E731
    for _ in range(200):
        c = 0.5 * (a + b)
        if g(a) * g(c) <= 0:
            b = c
        else:
            a = c
    return 0.5 * (a + b)


class HessianRules(unittest.TestCase):
    def test_classes_and_null_vectors(self):
        r = fd.hessian_report([[1e6, 0.0], [0.0, 1e-6]])
        self.assertEqual(r["class"], "positive-definite")      # units do not make a matrix ill-conditioned
        self.assertAlmostEqual(r["condition_number"], 1.0, places=9)
        r = fd.hessian_report([[1.0, 1.0], [1.0, 1.0]])
        self.assertEqual(r["class"], "singular")
        self.assertEqual(len(r["null_vectors"]), 1)
        v = r["null_vectors"][0]
        self.assertAlmostEqual(abs(v[0]), 1 / math.sqrt(2), places=9)
        self.assertAlmostEqual(v[0] + v[1], 0.0, places=9)      # the flat direction (1, -1) / sqrt(2)
        r = fd.hessian_report([[1.0, 2.0], [2.0, 1.0]])
        self.assertEqual(r["class"], "indefinite")
        self.assertAlmostEqual(r["min_eigenvalue"], -1.0, places=9)
        r = fd.hessian_report([[1.0, 1.0 - 1e-8], [1.0 - 1e-8, 1.0]])
        self.assertEqual(r["class"], "ill-conditioned")         # cond = (2 - 1e-8) / 1e-8 > COND_MAX
        self.assertGreater(r["condition_number"], fd.COND_MAX)
        self.assertEqual(fd.hessian_report([[-1.0, 0.0], [0.0, 2.0]])["class"], "indefinite")

    def test_rounding_noise_counts_as_zero(self):
        h = [[1.0, 1.0 - 1e-5], [1.0 - 1e-5, 1.0]]
        self.assertEqual(fd.hessian_report(h)["class"], "positive-definite")
        self.assertEqual(fd.hessian_report(h, [[1e-5, 1e-5], [1e-5, 1e-5]])["class"], "singular")

    def test_noise_is_measured_not_a_worst_case(self):
        # step-8 finding 1: a large constant in the NLL (|f| = 1e6) must not make a well-conditioned Hessian look
        # singular; the noise is measured from the h and 2h estimates, not taken as 4 eps |f| / h^2 times a factor
        for rho in (0.5, 0.9):
            r = fd.newton_fit(lambda x, rho=rho: 1e6 + 0.5 * (x[0] ** 2 + x[1] ** 2 + 2 * rho * x[0] * x[1]),
                              [0.3, -0.2])
            self.assertEqual((r.status, r.warnings, r.hessian["class"]), ("converged", [], "positive-definite"), rho)
        # an eigenvalue 0.01 against the rounding of one evaluation, eps 1e6 / h^2 = 0.022 (re-review A, decided):
        # not resolved by the finite differences, so the converged fit carries the warning
        r = fd.newton_fit(lambda x: 1e6 + 0.5 * (x[0] ** 2 + x[1] ** 2 + 1.98 * x[0] * x[1]), [0.3, -0.2])
        self.assertEqual((r.status, r.warnings), ("converged", ["hessian_ill_conditioned"]))

    def test_flat_direction_is_never_positive_definite(self):
        # re-review A: one draw of |H(h) - H(2h)| can be small by chance; with the noise floored at one evaluation's
        # rounding an exactly flat direction (rank 2 in 3 dimensions, random scales and point) is never classed
        # positive definite without a warning, at any offset of f
        rng = random.Random(1)   # the reviewer's probe q4: without the floor 1 of 200 at 1e3 and 3 of 200 at 1e6 failed
        for c in (1e3, 1e6):
            for _ in range(200):
                a = [rng.uniform(0.1, 10) for _ in range(3)]
                x = [rng.uniform(-3, 3) for _ in range(3)]
                s0 = sum(ai * xi for ai, xi in zip(a, x))
                def f(z, c=c, a=a, s0=s0, x=x):
                    return c + 0.5 * (sum(ai * zi for ai, zi in zip(a, z)) - s0) ** 2 + 0.5 * (z[0] - x[0]) ** 2
                r = fd._verdict(f, x, [0, 1, 2], f(x), "step_small", 1, fd.EDM_TOL)
                self.assertEqual(r.hessian["class"], "singular", (c, a, x))
                self.assertTrue(r.status == "failed" or r.warnings == ["hessian_ill_conditioned"], (c, a, x))

    def test_non_finite_noise_falls_back_to_the_a_priori_bound(self):
        # re-review D: f undefined at the doubled step (domain edge) must not give an infinite tolerance and a
        # spurious warning; the a-priori bound 4 eps |f| / h^2 stands in
        x0 = 1.5e-4
        for bad in (math.inf, math.nan):
            f = lambda z, bad=bad: bad if z[0] <= 0 else z[0] - x0 * math.log(z[0]) + z[1] ** 2  # noqa: E731
            r = fd._verdict(f, [x0, 0.0], [0, 1], f([x0, 0.0]), "step_small", 1, fd.EDM_TOL)
            self.assertEqual((r.status, r.warnings, r.hessian["class"]), ("converged", [], "positive-definite"), bad)
            self.assertTrue(math.isfinite(r.hessian["zero_tolerance"]))

    def test_ill_conditioned_is_reachable_from_a_numerical_hessian(self):
        r = fd.newton_fit(lambda x: (x[0] - x[1]) ** 2 + 1e-6 * (x[0] + x[1]) ** 2, [0.3, 0.1])
        self.assertEqual((r.status, r.hessian["class"], r.warnings), ("converged", "ill-conditioned",
                                                                      ["hessian_ill_conditioned"]))

    def test_newton_verdict_reasons(self):
        r = fd.newton_fit(lambda x: (x[0] + x[1] - 1.0) ** 2, [0.3, 0.1])
        self.assertEqual(r.status, "failed")
        self.assertIn("hessian_not_positive_definite", r.reasons)
        self.assertIn("hessian_singular", r.reasons)
        r = fd.newton_fit(lambda x: x[0] ** 2 - x[1] ** 2 + x[1] ** 4, [0.0, 0.0])   # started on the saddle
        self.assertEqual(r.status, "failed")
        self.assertIn("hessian_negative_eigenvalue", r.reasons)
        r = fd.newton_fit(lambda x: 1e6 * (x[0] - 1) ** 2 + 1e-6 * (x[1] - 2) ** 2, [0.0, 0.0])
        self.assertEqual((r.status, r.warnings, r.hessian["class"]), ("converged", [], "positive-definite"))
        self.assertEqual(r.as_dict()["hessian"]["class"], "positive-definite")

    def test_degenerate_pair_converges_only_with_a_warning(self):
        # an exactly flat direction: the finite-difference Hessian factorizes on rounding noise, so the fit
        # converges (status unchanged) but carries hessian_ill_conditioned and the class singular
        from core.stats import likelihood_limits as ll
        doc = {"bins": [{"n": 92, "b": 60.0, "s1": 10.0, "s2": 10.0}, {"n": 64, "b": 50.0, "s1": 10.0, "s2": 10.0}]}
        b1, b2, nuis, chol = ll._load_two_poi(doc)
        m = ll._TwoPoiModel(b1, b2, nuis, chol)
        aux = m.m1.aux_obs()
        r = fd.newton_fit(lambda v: m.nll(v[0], v[1], v[2:], m.n, aux), [1.0, 1.0])
        self.assertEqual(r.status, "converged")
        self.assertEqual(r.hessian["class"], "singular")
        self.assertIn("hessian_ill_conditioned", r.warnings)
        log = fd.FitLog()
        log.record(r)
        self.assertEqual(log.summary()["observed"]["warnings"], {"hessian_ill_conditioned": 1})
        self.assertNotIn("warnings", log.summary()["toy"])


class BoundaryMinimum(unittest.TestCase):
    def test_strict_and_first_order(self):
        r = fd.boundary_minimum(lambda x: (x[0] + 1) ** 2 + x[1] ** 2, [0.0, 0.0], 0, 0.0)
        self.assertEqual((r.ok, r.regime), (True, "strict"))
        self.assertAlmostEqual(r.derivative, 2.0, places=4)
        r = fd.boundary_minimum(lambda x: (x[0] - 1) ** 2, [0.0], 0, 0.0)
        self.assertEqual((r.ok, r.regime, r.reasons), (False, "not-a-minimum", ["boundary_kkt_violated"]))

    def test_weakly_active_needs_the_full_hessian(self):
        # f = x0^2 + x1^2 - 3 x0 x1 at (0, 0), x0 >= 0: the outward derivative is 0, both diagonal blocks are positive,
        # the full Hessian [[2, -3], [-3, 2]] has eigenvalue -1: not a minimum (x0 = x1 = t lowers f by t^2)
        f = lambda x: x[0] ** 2 + x[1] ** 2 - 3 * x[0] * x[1]  # noqa: E731
        self.assertTrue(fd.boundary_kkt(f, [0.0, 0.0], 0, 0.0)[0])      # first order alone accepts it
        r = fd.boundary_minimum(f, [0.0, 0.0], 0, 0.0)
        self.assertEqual((r.ok, r.regime, r.reasons), (False, "weakly-active", ["boundary_second_order_violated"]))
        self.assertLess(r.hessian["min_eigenvalue"], 0)
        self.assertGreater(f([0.1, 0.1]), -1e300)
        self.assertLess(f([0.1, 0.1]), f([0.0, 0.0]))                   # the oracle: a feasible descent direction
        r = fd.boundary_minimum(lambda x: x[0] ** 2 + x[1] ** 2 + 0.5 * x[0] * x[1], [0.0, 0.0], 0, 0.0)
        self.assertEqual((r.ok, r.regime), (True, "weakly-active"))

    def test_weakly_active_bounds_are_checked_jointly(self):
        # step-8 finding 2: f = x0^2 + x1^2 - 3 x0 x1 with x0, x1 >= 0 at (0, 0): each bound alone (the other
        # coordinate held) passes, the pair does not (x0 = x1 = t lowers f); with + 3 x0 x1 the negative curvature
        # points out of the feasible cone (x0 = -x1) and (0, 0) is the minimum (copositive Schur complement)
        f = lambda x: x[0] ** 2 + x[1] ** 2 - 3 * x[0] * x[1]  # noqa: E731
        self.assertTrue(fd.boundary_minimum(lambda u: f([u[0], 0.0]), [0.0], 0, 0.0).ok)
        r = fd.boundary_minimum(f, [0.0, 0.0], [0, 1], [0.0, 0.0])
        self.assertEqual((r.ok, r.regime, r.reasons), (False, "weakly-active", ["boundary_second_order_violated"]))
        r = fd.boundary_minimum(lambda x: x[0] ** 2 + x[1] ** 2 + 3 * x[0] * x[1], [0.0, 0.0], [0, 1], [0.0, 0.0])
        self.assertEqual((r.ok, r.regime), (True, "weakly-active"))
        # the same with a free third coordinate and the second bound an upper one (mirrored)
        g = lambda x: x[0] ** 2 + x[1] ** 2 + 3 * x[0] * x[1] + x[2] ** 2 + 0.2 * x[0] * x[2]  # noqa: E731
        r = fd.boundary_minimum(lambda z: g([z[0], -z[1], z[2]]), [0.0, 0.0, 0.0], [0, 1], [0.0, 0.0],
                                upper=[False, True])
        self.assertEqual((r.ok, r.regime), (True, "weakly-active"))
        r = fd.boundary_minimum(lambda z: f([z[0], -z[1]]) + z[2] ** 2, [0.0, 0.0, 0.0], [0, 1], [0.0, 0.0],
                                upper=[False, True])
        self.assertFalse(r.ok)
        with self.assertRaises(ValueError):
            fd.boundary_minimum(f, [0.0, 0.0], [0, 1], [0.0])

    def test_bound_step_follows_a_small_scale(self):
        # step-8 finding 6: a bounded coordinate whose natural unit is large (scale 1e-3: the derivative is small)
        # gets a step 1e-4 / scale; the quadratic in x0 / 1000 is then resolved. With the plain step 1e-4 (scale 1)
        # its curvature 1e-6 changes f by 1e-14, below the rounding of f = 1e3: flat within noise (re-review E)
        f = lambda x: 1e3 + ((x[0] / 1000.0) ** 2 + x[1] ** 2 + 0.5 * (x[0] / 1000.0) * x[1])  # noqa: E731
        r = fd.boundary_minimum(f, [0.0, 0.0], 0, 0.0, scale=1e-3)
        self.assertEqual((r.ok, r.regime, r.warnings, r.needs_profile_scan), (True, "weakly-active", [], False))
        plain = fd.boundary_minimum(f, [0.0, 0.0], 0, 0.0, scale=1.0)
        self.assertTrue(plain.needs_profile_scan, plain.as_dict())

    def test_schur_noise_is_measured_on_the_complement(self):
        # re-review F (seeded, verification review probe v4): two free and two weakly active coordinates whose Schur
        # complement is exactly singular with its null direction (1, 1) inside the cone: undecided (profile scan),
        # never a violation. With the W-block noise alone as the tolerance, 56-62 of 300 draws at |f| = 1e3 were
        # falsely violated
        rnd = random.Random(7)
        for rho in (0.0, 0.9, 0.999):
            for _ in range(300):
                x0 = [rnd.uniform(-3, 3), rnd.uniform(-3, 3)]
                cc = [rnd.uniform(0.2, 5), rnd.uniform(0.2, 5)]
                sw = rnd.uniform(0.1, 10)

                def f(z, x0=x0, cc=cc, sw=sw, rho=rho):
                    u, v = z[0] - x0[0] + cc[0] * z[2], z[1] - x0[1] + cc[1] * z[3]
                    return 1e3 + 0.5 * (u * u + v * v + 2 * rho * u * v) + 0.5 * sw * (z[2] - z[3]) ** 2
                r = fd.boundary_minimum(f, [x0[0], x0[1], 0.0, 0.0], [2, 3], [0.0, 0.0], free=[0, 1],
                                        scale=[1.0, 1.0])
                self.assertNotIn("boundary_second_order_violated", r.reasons, (rho, x0, cc, sw))

    def test_copositivity_is_capped_and_guarded(self):
        # re-review C, D: above COPOSITIVE_MAX weakly active bounds (2^k subsets) and with a non-finite tolerance or
        # entry the copositivity test does not decide; boundary_minimum then sends the case to the profile scan
        m = [[1.0, -0.4], [-0.4, 1.0]]
        self.assertEqual(fd._copositive(m, 1e-9), "copositive")
        self.assertEqual(fd._copositive(m, math.nan), "singular")
        self.assertEqual(fd._copositive([[1.0, math.nan], [math.nan, 1.0]], 1e-9), "singular")
        self.assertEqual(fd._copositive([[1.0, -0.6], [-0.6, -0.1]], 1e-9), "violated")
        k = fd.COPOSITIVE_MAX + 1
        big = [[1.0 if i == j else -0.6 / k for j in range(k)] for i in range(k)]
        self.assertEqual(fd._copositive(big, 1e-9), "singular")
        # k + 1 weak bounds at 0 with a copositive, not positive-definite Hessian (sum x)^2 / 2 + sum x^2 / 2 - 1.2 sum
        # x_i x_{i+1}: undecided, not accepted
        g = lambda z: (0.5 * sum(z) ** 2 + 0.5 * sum(v * v for v in z)  # noqa: E731
                       - 1.2 * sum(z[i] * z[i + 1] for i in range(len(z) - 1)))
        r = fd.boundary_minimum(g, [0.0] * k, list(range(k)), [0.0] * k)
        self.assertEqual((r.ok, r.reasons, r.needs_profile_scan), (False, ["boundary_hessian_singular"], True))
        small = fd.boundary_minimum(g, [0.0] * 4, list(range(4)), [0.0] * 4)
        self.assertTrue(small.ok, small.as_dict())

    def test_zero_eigenvalue_goes_to_the_profile_scan(self):
        r = fd.boundary_minimum(lambda x: (x[0] + x[1]) ** 2, [0.0, 0.0], 0, 0.0)
        self.assertTrue(r.needs_profile_scan, r.as_dict())
        self.assertTrue(r.reasons == ["boundary_hessian_singular"] or r.warnings == ["boundary_hessian_singular"])

    def test_upper_bound_mirrors_lower(self):
        lo = fd.boundary_minimum(lambda x: (x[0] + 1) ** 2 + 0.3 * x[0] * x[1] + x[1] ** 2, [0.0, 0.0], 0, 0.0)
        up = fd.boundary_minimum(lambda x: (1 - x[0]) ** 2 - 0.3 * x[0] * x[1] + x[1] ** 2, [0.0, 0.0], 0, 0.0,
                                 upper=True)
        self.assertEqual((lo.ok, lo.regime), (up.ok, up.regime))
        self.assertAlmostEqual(lo.derivative, up.derivative, places=6)
        bad = fd.boundary_minimum(lambda x: (x[0] - 2) ** 2, [3.0], 0, 3.0, upper=True)
        self.assertFalse(bad.ok)

    def test_free_coordinate_permutation(self):
        f = lambda x: x[0] ** 2 + x[1] ** 2 + x[2] ** 2 - 1.5 * x[0] * x[2] + 0.2 * x[1] * x[2]  # noqa: E731
        g = lambda x: f([x[0], x[2], x[1]])  # noqa: E731
        a = fd.boundary_minimum(f, [0.0, 0.0, 0.0], 0, 0.0)
        b = fd.boundary_minimum(g, [0.0, 0.0, 0.0], 0, 0.0)
        self.assertEqual((a.ok, a.regime), (b.ok, b.regime))
        self.assertAlmostEqual(a.hessian["min_eigenvalue"], b.hessian["min_eigenvalue"], places=6)


class Multistart(unittest.TestCase):
    def test_global_minimum_and_basins(self):
        trapped = fd.newton_fit(tilted_well, [0.9, 0.1])
        self.assertTrue(trapped.ok)
        self.assertGreater(trapped.x[0], 0)                             # one start: converged, in the wrong well
        ms = fd.multistart(tilted_well, fd.start_points([(-2.0, 2.0), (-1.0, 1.0)], fd.n_starts(2), seed=1))
        self.assertTrue(ms.best.ok)
        self.assertAlmostEqual(ms.best.x[0], tilted_well_global_x(), places=5)
        self.assertIn("multimodal", ms.flags)
        self.assertEqual(len(ms.basins), 2)
        self.assertAlmostEqual(ms.basins[1]["delta_nll"], tilted_well(trapped.x) - tilted_well(ms.best.x), places=6)
        self.assertEqual(ms.as_dict()["n_starts"], 16)

    def test_tie_broken_lexicographically(self):
        ms = fd.multistart(lambda x: (x[0] ** 2 - 1.0) ** 2, fd.start_points([(-2.0, 2.0)], 16, seed=3))
        self.assertEqual(ms.flags, ["multimodal", "tie"])
        self.assertLess(ms.best.x[0], 0)

    def test_no_start_converges(self):
        ms = fd.multistart(lambda x: -x[0] ** 2, [[0.0], [0.5]])
        self.assertFalse(ms.best.ok)
        self.assertIn("no_start_converged", ms.best.reasons)
        self.assertEqual(ms.n_converged, 0)

    def test_start_points(self):
        a = fd.start_points([(0.0, 1.0), (10.0, 20.0)], 32, seed=7)
        self.assertEqual(a, fd.start_points([(0.0, 1.0), (10.0, 20.0)], 32, seed=7))
        self.assertNotEqual(a, fd.start_points([(0.0, 1.0), (10.0, 20.0)], 32, seed=8))
        self.assertTrue(all(0 <= p[0] < 1 and 10 <= p[1] < 20 for p in a))
        xs = sorted(p[0] for p in a)
        self.assertLess(max(b - c for b, c in zip(xs[1:] + [xs[0] + 1], xs)), 3.0 / 32)   # low discrepancy
        self.assertEqual((fd.n_starts(1), fd.n_starts(10)), (16, 20))


class ProfileScan(unittest.TestCase):
    def test_identified_and_not(self):
        r = fd.profile_scan(lambda x: 10 * (x[0] - 0.5) ** 2 + (x[1] - 1) ** 2, [0.5, 1.0], 0, 0.0, 1.0, points=5)
        self.assertIs(r["identified"], True)
        r = fd.profile_scan(lambda x: (x[1] - 1) ** 2 + 1e-3 * x[0], [0.0, 1.0], 0, 0.0, 1.0, points=5)
        self.assertIs(r["identified"], False)                           # rises by 1e-3 < FLAT_DELTA_NLL over the range
        self.assertIn("unconstrained over the whole range", r["note"])
        r = fd.profile_scan(lambda x: (x[1] - 1) ** 2 if x[0] < 0.6 else math.inf, [0.0, 1.0], 0, 0.0, 1.0, points=5)
        self.assertIsNone(r["identified"])                              # undefined at part of the range: not decided
        with self.assertRaises(ValueError):
            fd.profile_scan(lambda x: x[0] ** 2, [0.0], 0, 1.0, 0.0)

    def test_failed_points_and_the_profile_minimum(self):
        # step-8 finding 3: an inner fit that fails is not a rise (its point is None, identified undecided), and the
        # rise is measured from the lowest converged point, not from f(x_hat)
        c = lambda x0: 0.0 if x0 < 0.5 else 1 / math.sqrt(2)  # noqa: E731
        f = lambda x: 4 * ((x[1] - c(x[0])) ** 4 - (x[1] - c(x[0])) ** 2)  # noqa: E731
        r = fd.profile_scan(f, [0.0, 1 / math.sqrt(2)], 0, 0.0, 1.0, points=5)
        self.assertGreater(r["failed_points"], 0)
        self.assertIsNone(r["identified"])
        self.assertTrue(all(v is None for v, x in zip(r["dnll"], r["grid"]) if x >= 0.5))
        r = fd.profile_scan(lambda x: 0.3 * x[0] + x[1] ** 2, [1.0, 0.0], 0, 0.0, 1.0, points=5)
        self.assertEqual(min(r["dnll"]), 0.0)
        self.assertAlmostEqual(r["below_x_hat"], 0.3, places=6)
        self.assertIn("x_hat is not the minimum", r["note"])
        self.assertIs(r["identified"], False)

    def test_engine_inner_fit(self):
        # hep-statistics R7b: fit(g, start) replaces newton_fit (an engine with its own minimizer); the verdict rule is
        # unchanged, and a failed inner fit is an undecided point exactly as with newton_fit
        from types import SimpleNamespace
        calls = []

        def fit(g, start):
            calls.append(list(start))
            return SimpleNamespace(ok=True, x=[1.0], fval=g([1.0]))
        f = lambda x: 10 * (x[0] - 0.5) ** 2 + (x[1] - 1) ** 2  # noqa: E731
        r = fd.profile_scan(f, [0.5, 1.0], 0, 0.0, 1.0, points=5, fit=fit)
        self.assertEqual(len(calls), 5)
        self.assertEqual(r["dnll"], fd.profile_scan(f, [0.5, 1.0], 0, 0.0, 1.0, points=5)["dnll"])
        self.assertIs(r["identified"], True)
        r = fd.profile_scan(f, [0.5, 1.0], 0, 0.0, 1.0, points=5,
                            fit=lambda g, start: SimpleNamespace(ok=False, x=list(start), fval=math.nan))
        self.assertEqual((r["failed_points"], r["identified"]), (5, None))

    def test_explicit_grid(self):
        # hep-statistics R7b rework: grid= replaces the equally spaced points (for example with the best fit added);
        # the profile at the best-fit value reproduces f(x_hat) (dnll 0), and a bad grid is refused
        f = lambda x: 10 * (x[0] - 0.37) ** 2 + (x[1] - 1) ** 2  # noqa: E731
        grid = [0.0, 0.25, 0.37, 0.5, 0.75, 1.0]
        r = fd.profile_scan(f, [0.37, 1.0], 0, 0.0, 1.0, grid=grid)
        self.assertEqual(r["grid"], grid)
        self.assertAlmostEqual(r["dnll"][2], 0.0, delta=1e-9)
        self.assertAlmostEqual(r["dnll"][0], 10 * 0.37 ** 2, delta=1e-6)
        for bad in ([0.5], [0.5, 0.2], [-0.1, 0.5]):
            with self.assertRaises(ValueError):
                fd.profile_scan(f, [0.37, 1.0], 0, 0.0, 1.0, grid=bad)

    def test_fitlog_counts_boundary_minima_by_context(self):
        log = fd.FitLog()
        log.boundary_minimum("strict")
        log.context = "toy"
        log.boundary_minimum("weakly-active")
        s = log.summary()
        self.assertEqual(s["observed"]["boundary_minima"], {"strict": 1})
        self.assertEqual(s["toy"]["boundary_minima"], {"weakly-active": 1})
        self.assertNotIn("boundary_minima", fd.FitLog().summary()["observed"])   # absent when none
        item = fd.boundary_ledger_item(["mu"], s["observed"]["boundary_minima"])
        self.assertEqual((item["name"], item["source"], item["result"], item["action"], item["summary"]),
                         ("boundary-minimum", "numerical-guard", "pass", "none", True))


class FixedCaps(unittest.TestCase):
    def test_refuse_ignores_the_override_and_names_the_kind(self):
        from core.stats import _caps
        from core.stats import likelihood_limits as ll
        with _caps.outside_validated_range():
            with self.assertRaisesRegex(ValueError, "not lifted by --allow-outside-validated-range: it protects"):
                _caps.refuse("Poisson mean", 2e5, 1e5, ValueError, "too large", "numerical-accuracy")
            with self.assertRaisesRegex(ValueError, "partition the run"):
                _caps.refuse("toys", 10 ** 7, 10 ** 5, ValueError, "too many toys", "partitioning")
            self.assertEqual(_caps.report(), {})                        # nothing recorded as exceeded-and-run
        with self.assertRaises(ValueError):
            _caps.refuse("x", 2, 1, RuntimeError, "m", "convenience")   # unknown kind
        # the Poisson mean cap of likelihood_limits goes through refuse (lowered here so small inputs reach it)
        orig = ll.MAX_MEAN
        ll.MAX_MEAN = 10.0
        try:
            with _caps.outside_validated_range():
                with self.assertRaisesRegex(ll.LikelihoodError, "above the script's range .*numerical accuracy"):
                    ll.profile_limit(5, 1.0, 0.0, 0.95, 100, 1)
        finally:
            ll.MAX_MEAN = orig


@unittest.skipUnless(HAVE_HYPOTHESIS, "hypothesis not installed (test-only dependency)")
class Properties(unittest.TestCase):
    if HAVE_HYPOTHESIS:
        @settings(max_examples=40, deadline=None, derandomize=True)
        @given(st.floats(0.5, 3.0), st.floats(0.5, 3.0), st.floats(-0.4, 0.4), st.floats(0.2, 2.0), st.floats(-2, 2))
        def test_quadratic_at_a_lower_bound(self, a, b, rho, c, y0):
            # f = a u^2 + b v^2 + 2 rho sqrt(ab) u v with u = x0 - x0*, v = x1 - y0: positive definite (|rho| < 1)
            def make(x0_star):
                return lambda x: (a * (x[0] - x0_star) ** 2 + b * (x[1] - y0) ** 2
                                  + 2 * rho * math.sqrt(a * b) * (x[0] - x0_star) * (x[1] - y0))
            # minimum below the bound: the conditional minimum in x1 at x0 = 0, then the verdict
            f = make(-c)
            x1 = y0 - rho * math.sqrt(a / b) * (0.0 + c)
            r = fd.boundary_minimum(f, [0.0, x1], 0, 0.0)
            self.assertTrue(r.ok, r.as_dict())
            self.assertEqual(r.regime, "strict")
            f = make(c)                                                 # minimum inside: x0 = 0 is not a minimum
            x1 = y0 + rho * math.sqrt(a / b) * c
            self.assertFalse(fd.boundary_minimum(f, [0.0, x1], 0, 0.0).ok)

        @settings(max_examples=30, deadline=None, derandomize=True)
        @given(st.floats(1e-4, 1e4), st.floats(1e-4, 1e4), st.floats(-0.99, 0.99))
        def test_hessian_class_is_unit_invariant(self, s1, s2, rho):
            h = [[1.0, rho], [rho, 1.0]]
            scaled = [[h[i][j] * (s1, s2)[i] * (s1, s2)[j] for j in range(2)] for i in range(2)]
            self.assertEqual(fd.hessian_report(h)["class"], fd.hessian_report(scaled)["class"])


class IdentifiedField(unittest.TestCase):
    def base(self):
        return json.loads((ART / "statres_v26.json").read_text())

    def codes(self, doc, strict=False):
        return {(f.severity, f.code) for f in validate_artifact(doc, strict=strict).findings}

    def test_identified_false_needs_its_method(self):
        doc = self.base()
        self.assertEqual(doc["contract_version"], "3.37.0")  # the fixtures moved with CONTRACTS_VERSION (R6b, R1b, R10b, TST-5)
        doc["extension"]["identified"] = False
        self.assertIn(("unresolved", "stats.identifiability_untyped"), self.codes(doc))
        doc["extension"]["identifiability"] = {"method": "profile-scan", "flat_dnll": 0.5, "parameters": ["mu"],
                                               "note": "unconstrained over the whole range"}
        self.assertEqual({c for c in self.codes(doc) if c[1].startswith("stats.ident")}, set())
        self.assertTrue(validate_artifact(doc).ok)
        for key in ("mu", "mu_hat", "best_fit_mu", "mu_err"):   # a point estimate or its error beside it
            bad = copy.deepcopy(doc)
            bad["extension"]["results"][key] = 0.4
            self.assertIn(("unresolved", "stats.unidentified_point_estimate"), self.codes(bad), key)
        for key in ("bkg_hat", "theta_err", "mu_95", "sigma_hat_note"):   # other parameters, limits: not refused
            fine = copy.deepcopy(doc)
            fine["extension"]["results"][key] = 0.4
            self.assertNotIn(("unresolved", "stats.unidentified_point_estimate"), self.codes(fine), key)
        listed = copy.deepcopy(doc)   # a parameter named in identifiability.parameters counts as well
        listed["extension"]["identifiability"]["parameters"] = ["mu", "theta"]
        listed["extension"]["results"]["theta_err"] = 0.1
        self.assertIn(("unresolved", "stats.unidentified_point_estimate"), self.codes(listed))

    def test_types_and_version_gate(self):
        doc = self.base()
        doc["extension"]["identified"] = "no"
        self.assertFalse(validate_artifact(doc).ok)
        doc = self.base()
        doc["extension"]["identifiability"] = {"method": "eyeballed"}
        self.assertFalse(validate_artifact(doc).ok)
        old = self.base()
        old["contract_version"] = old["versions"]["contracts"] = "3.30.0"
        old["extension"]["identified"] = False
        self.assertNotIn(("unresolved", "stats.identifiability_untyped"), self.codes(old))
        self.assertIn(("unresolved", "stats.identifiability_untyped"), self.codes(old, strict=True))

    def test_result_artifact_carries_identified(self):
        import result_artifact as ra
        cli = {"status": "ok", "label": "[General method]", "method": "profile scan", "upper_limit": 3.2,
               "identified": False, "identifiability": {"method": "profile-scan", "flat_dnll": 0.5}}
        with tempfile.TemporaryDirectory() as workdir:
            src, out = Path(workdir) / "cli.json", Path(workdir) / "res.json"
            src.write_text(json.dumps(cli))
            with redirect_stdout(io.StringIO()):
                code = ra.main(["--cli-output", str(src), "--poi", "mu", "--construction", "asymptotic",
                                "--test-statistic", "q_mu_tilde", "--label", "synthetic", "--artifact-id",
                                "synthetic-r7a", "--out", str(out)])
            art = json.loads(out.read_text())
        self.assertEqual(code, 0)
        self.assertIs(art["extension"]["identified"], False)
        self.assertEqual(art["extension"]["identifiability"]["method"], "profile-scan")
        self.assertTrue(validate_artifact(art).ok)
        art2 = copy.deepcopy(art)
        del art2["extension"]["identifiability"]
        self.assertIn(("unresolved", "stats.identifiability_untyped"), self.codes(art2))


if __name__ == "__main__":
    unittest.main()
