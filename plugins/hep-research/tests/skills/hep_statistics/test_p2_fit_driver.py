"""cr-flux-fits P2: the fit driver's bindings (examples/pbar-dm-search/p2_fit_driver.py), with mock providers and
linear forward models only (no provider run).

- P2-1: the transport prior is checked in the constructor, before any likelihood; a refused prior raises and the
  provider is never called; a likelihood from an unchecked driver is refused.
- P2-5: template scans go through scan_limits with the run-cap.json cap; a projected total above it raises before
  any run; every run made is charged.
- P2-4: the mass scan uses scan_masses (restart-cap after 6 attempts) and the toys run_toys (2% stop).
- Statistics: route-M covariance C_data + J Sigma_T J^T; s_hat and the 95% upper limit of a linear model agree with
  the closed form.
- Gaussian constraints (DRIVER_VERSION 3, the rigidity scale of rule P2-R9 as made concrete 2026-12-04): one
  pseudo-row per constraint; the fit of a linear model with a constraint matches the closed form with the
  auxiliary row; toys draw the auxiliaries around theta_hat_0 from a second generator without changing the y draws;
  the global toys refuse a grid whose constraints differ.
"""
import copy
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
EXAMPLE = PLUGIN / "examples" / "pbar-dm-search"
HERE = Path(__file__).resolve().parent
for p in (EXAMPLE, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_DEPS = True
except ImportError:  # pragma: no cover
    HAVE_DEPS = False

if HAVE_DEPS:
    import p2_fit_driver as drv  # noqa: E402
    import scan_limits as sl  # noqa: E402
    import transport_prior_check as tpc  # noqa: E402
    from test_pbar_dm_controls import SIGMA_T  # noqa: E402

CAP_RECORD = {"format": "pbar-dm-run-cap/1", "provisional_cap": 5000,
              "approved_cap": {"runs": 5000, "approved_by": "maintainer",
                               "source": "decisions.md, maintainer answer to escalation 76"}}


def prior(family="SLIM"):
    return {"kind": "covariance", "family": family, "coordinates": list(tpc.FAMILIES[family]["constrained"]),
            "matrix": copy.deepcopy(SIGMA_T[family]), "source": "test"}


def fisher_full(family="SLIM"):
    coords = list(tpc.FAMILIES[family]["constrained"])
    return {"coordinates": coords, "matrix": np.linalg.inv(np.array(SIGMA_T[family])).tolist()}


class CountingProvider:
    """Fallback-branch mock: counts every call (each is one run)."""

    def __init__(self):
        self.calls = 0

    def background(self, point):
        self.calls += 1
        return 1.0

    def dm_off(self, point, halo):
        self.calls += 1
        return 1.0

    def dm_on(self, point, halo, mass):
        self.calls += 1
        return 2.0


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class TransportPriorFirst(unittest.TestCase):
    def test_full_block_accepted_against_reference(self):
        for fam in ("BIG", "SLIM"):
            d = drv.P2FitDriver(fam, prior(fam), runs_used=144, f1c_fisher_full=fisher_full(fam),
                                run_cap_record=CAP_RECORD)
            self.assertEqual(d.prior_check["status"], "passed")
            self.assertTrue(d.prior_check["reference_compared"])

    def test_refused_priors_raise_before_any_run(self):
        bad = []
        p = prior("SLIM")
        p["matrix"] = np.diag(np.diag(np.array(p["matrix"]))).tolist()
        bad.append(p)                                                   # off-diagonal terms dropped
        bad.append({"kind": "gaussian", "family": "SLIM", "parameter": "delta", "mean": 0.5, "sigma": 0.01})
        p = prior("BIG")
        p["coordinates"], p["matrix"] = p["coordinates"][:4], [r[:4] for r in p["matrix"][:4]]
        bad.append(p)                                                   # lacks delta_below
        for b in bad:
            prov = CountingProvider()
            with self.assertRaises(tpc.TransportPriorRefused):
                d = drv.P2FitDriver(b["family"], b, runs_used=144, run_cap_record=CAP_RECORD)
                d.scan_templates(prov, [0], ["NFW"], [100.0], "fallback")
            self.assertEqual(prov.calls, 0)

    def test_altered_element_refused_against_reference(self):
        p = prior("BIG")
        p["matrix"][0][1] *= 1.01
        p["matrix"][1][0] *= 1.01
        with self.assertRaises(tpc.TransportPriorRefused):
            drv.P2FitDriver("BIG", p, runs_used=0, f1c_fisher_full=fisher_full("BIG"), run_cap_record=CAP_RECORD)

    def test_unchecked_driver_builds_no_likelihood(self):
        d = object.__new__(drv.P2FitDriver)
        d.prior = prior("SLIM")
        with self.assertRaises(drv.DriverError):
            d.likelihood([1.0], [[1.0]], [[0.0] * 4], lambda t, s: [1.0])

    def test_no_approved_cap_no_driver(self):
        rec = {"format": "pbar-dm-run-cap/1", "provisional_cap": 5000}
        with self.assertRaises(drv.DriverError):
            drv.P2FitDriver("SLIM", prior(), runs_used=0, run_cap_record=rec)

    def test_default_cap_record_is_the_committed_one(self):
        d = drv.P2FitDriver("SLIM", prior(), runs_used=144)
        self.assertEqual(d.budget.cap, 5000)
        self.assertEqual(d.budget.used, 144)


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class RunCapThroughScanLimits(unittest.TestCase):
    def test_projected_total_above_cap_raises_before_any_run(self):
        prov = CountingProvider()
        d = drv.P2FitDriver("SLIM", prior(), runs_used=4991, run_cap_record=CAP_RECORD)
        with self.assertRaises(sl.BudgetRefused):
            d.scan_templates(prov, [0, 1], ["NFW"], [10.0, 100.0, 1000.0], "fallback")   # 4991 + 2 x 5 > 5000
        self.assertEqual(prov.calls, 0)

    def test_inside_cap_every_run_charged(self):
        prov = CountingProvider()
        d = drv.P2FitDriver("SLIM", prior(), runs_used=144, run_cap_record=CAP_RECORD)
        rep = d.scan_templates(prov, [0, 1, 2], ["NFW", "Einasto"], [10.0, 100.0], "fallback")
        self.assertEqual(rep["status"], "completed")
        self.assertEqual(prov.calls, 3 * (1 + 2 * 3))
        self.assertEqual(d.budget.used, 144 + prov.calls)
        self.assertEqual(sum(r for _, r in d.budget.charges), prov.calls)

    def test_exactly_at_cap_completes(self):
        prov = CountingProvider()
        d = drv.P2FitDriver("SLIM", prior(), runs_used=5000 - 7, run_cap_record=CAP_RECORD)
        rep = d.scan_templates(prov, [0], ["NFW", "Einasto"], [10.0, 100.0], "fallback")
        self.assertEqual(rep["status"], "completed")
        self.assertEqual(d.budget.used, 5000)


def linear_problem(n=12, s_true=0.0, seed=1):
    rng = np.random.default_rng(seed)
    b = np.linspace(1.0, 2.0, n)
    e = np.exp(-np.linspace(0, 3, n))
    cd = np.diag((0.02 * b) ** 2)
    jac = 0.01 * rng.standard_normal((n, 4))
    y = 1.3 * b + s_true * e + 0.02 * b * rng.standard_normal(n)
    return b, e, cd, jac, y


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class RouteMStatistics(unittest.TestCase):
    def setUp(self):
        self.d = drv.P2FitDriver("SLIM", prior(), runs_used=144, f1c_fisher_full=fisher_full(),
                                 run_cap_record=CAP_RECORD)

    def test_route_m_likelihood_needs_the_reference(self):
        """Preverify S6: without f1c_fisher_full the driver is only the P2-1 gate and the cap; no route-M likelihood."""
        gate = drv.P2FitDriver("SLIM", prior(), runs_used=144, run_cap_record=CAP_RECORD)
        self.assertFalse(gate.prior_check["reference_compared"])
        b, e, cd, jac, y = linear_problem()
        with self.assertRaisesRegex(drv.DriverError, "F1C reference block"):
            gate.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e)
        self.assertTrue(self.d.prior_check["reference_compared"])
        self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e)

    def test_covariance_is_data_plus_j_sigma_j_transpose(self):
        b, e, cd, jac, y = linear_problem()
        lik = self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e)
        np.testing.assert_allclose(lik.cov, cd + jac @ np.array(SIGMA_T["SLIM"]) @ jac.T, rtol=1e-14)

    def test_extra_member_and_log_det(self):
        """Rule P2-R9: C = C_data + J Sigma_T J^T + C_xs, and the family statistic chi2 + ln det C."""
        b, e, cd, jac, y = linear_problem()
        cx = 1e-4 * np.outer(b, b)
        lik = self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e, extra_covariance=cx)
        np.testing.assert_allclose(lik.cov, cd + jac @ np.array(SIGMA_T["SLIM"]) @ jac.T + cx, rtol=1e-14)
        self.assertAlmostEqual(lik.log_det, float(np.linalg.slogdet(lik.cov)[1]), places=9)
        self.assertAlmostEqual(lik.minus_two_log_likelihood([1.3], 0.0), lik.chi2([1.3], 0.0) + lik.log_det, places=12)
        with self.assertRaises(drv.DriverError):
            self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e, extra_covariance=cx[:-1, :-1])
        bad = cx.copy()
        bad[0, 1] += 1.0
        with self.assertRaises(drv.DriverError):
            self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e, extra_covariance=bad)

    def test_jacobian_shape_checked(self):
        b, e, cd, jac, y = linear_problem()
        with self.assertRaises(drv.DriverError):
            self.d.likelihood(y, cd, jac[:, :3], lambda t, s: t[0] * b + s * e)

    def test_linear_model_limit_matches_closed_form(self):
        b, e, cd, jac, y = linear_problem(s_true=0.05)
        lik = self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e)
        best = lik.fit([1.0])
        self.assertTrue(best["converged"])
        # closed form: GLS with design [b, e]
        ci = np.linalg.inv(lik.cov)
        x = np.column_stack([b, e])
        f = x.T @ ci @ x
        beta = np.linalg.solve(f, x.T @ ci @ y)
        sig_s = math.sqrt(np.linalg.inv(f)[1, 1])
        self.assertAlmostEqual(best["s"], beta[1], delta=1e-4 * max(1, abs(beta[1])) + 1e-4 * sig_s)
        ul = lik.upper_limit(best, [1.0])
        self.assertAlmostEqual(ul, beta[1] + math.sqrt(drv.DELTA_CHI2_95_ONE_SIDED) * sig_s, delta=2e-3 * sig_s + 1e-6)

    def test_mass_scan_through_scan_masses(self):
        b, e, cd, jac, y = linear_problem(s_true=0.0)
        rep = self.d.mass_scan(lambda m: self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e * (100.0 / m)),
                               [50.0, 100.0], [1.0])
        self.assertEqual(rep["status"], "completed")
        for p in rep["points"]:
            self.assertEqual(p["status"], "ok")
            self.assertGreater(p["result"]["s_upper_95"], 0)

    def test_failing_fits_hit_restart_cap(self):
        b, e, cd, jac, y = linear_problem()
        calls = []

        def bad_forward(t, s):
            calls.append(1)
            raise ValueError("forced failure")
        rep = self.d.mass_scan(lambda m: self.d.likelihood(y, cd, jac, bad_forward), [10.0, 20.0], [1.0])
        self.assertEqual(rep["status"], "limit-reached")
        self.assertEqual(rep["restart_cap_hit"], [10.0, 20.0])
        self.assertTrue(all(p["attempts"] == sl.MAX_RESTARTS_PER_MASS + 1 for p in rep["points"]))

    def test_toys_through_run_toys(self):
        b, e, cd, jac, y = linear_problem(s_true=0.0)
        lik = self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e)
        rep = self.d.toys(lik, [1.0], n_toys=30, q0_observed=1e9, seed=7)
        self.assertEqual(rep["status"], "completed")
        self.assertEqual(rep["n_run"], 30)
        self.assertEqual(rep["n_exceeding"], 0)

    def test_toys_stop_at_two_percent(self):
        b, e, cd, jac, y = linear_problem(s_true=0.0)
        lik = self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e)
        original_with_data = lik.with_data

        def failing_with_data(yt):                       # the data fit succeeds; every toy fit fails
            t = original_with_data(yt)
            t.forward = lambda th, s: (_ for _ in ()).throw(ValueError("forced toy failure"))
            return t
        lik.with_data = failing_with_data
        rep = self.d.toys(lik, [1.0], n_toys=100, q0_observed=1.0, seed=3)
        self.assertEqual(rep["status"], "stopped")
        self.assertEqual(rep["reason"], "toy-failure-limit")
        self.assertEqual(rep["n_failed"], 3)            # more than 2% of 100
        self.assertEqual(rep["p_conservative"], 1.0)

    def test_shape_error_propagates_not_restart_cap(self):
        """Preverify S1: a forward model of the wrong shape is a configuration error, not a failed fit."""
        b, e, cd, jac, y = linear_problem()

        def lik_for_mass(mass):
            return self.d.likelihood(y, cd, jac, lambda t, s: np.append(t[0] * b + s * e, 0.0))
        with self.assertRaises(drv.DriverError):
            lik_for_mass(10.0).fit([1.0])
        with self.assertRaises(drv.DriverError):
            self.d.mass_scan(lik_for_mass, [10.0, 20.0], [1.0])

    def test_configuration_error_in_toys_propagates(self):
        b, e, cd, jac, y = linear_problem(s_true=0.0)
        lik = self.d.likelihood(y, cd, jac, lambda t, s: t[0] * b + s * e)
        original_with_data = lik.with_data

        def wrong_shape_with_data(yt):                   # the data fit succeeds; every toy has a shape error
            toy_likelihood = original_with_data(yt)
            toy_likelihood.forward = lambda th, s: np.zeros(3)
            return toy_likelihood
        lik.with_data = wrong_shape_with_data
        with self.assertRaises(drv.DriverError):
            self.d.toys(lik, [1.0], n_toys=100, q0_observed=1.0, seed=3)

    def test_loops_reraise_configuration_errors(self):
        def refused(*_):
            raise sl.BudgetRefused("cap")
        with self.assertRaises(sl.BudgetRefused):
            sl.fit_mass_point(refused, 10.0)
        with self.assertRaises(sl.BudgetRefused):
            sl.run_toys(refused, 10, 1.0)
        self.assertTrue(issubclass(drv.DriverError, ValueError))   # top-level callers catching ValueError unchanged


def template(n, k):
    return np.exp(-k * np.linspace(0, 3, n))


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class GlobalSignificance(unittest.TestCase):
    """Rule P2-R8 (preverify S2): global toys of max_m q0(m) on shared draws; Gross-Vitells only after the 2% stop."""

    def setUp(self):
        self.d = drv.P2FitDriver("SLIM", prior(), runs_used=144, f1c_fisher_full=fisher_full(),
                                 run_cap_record=CAP_RECORD)
        self.b, _, self.cd, self.jac, self.y = linear_problem(s_true=0.0, seed=4)
        self.n = self.b.size

    def lik_for(self, ks):
        def lik_for_mass(m):
            e = template(self.n, ks[m])
            return self.d.likelihood(self.y, self.cd, self.jac, lambda t, s, e=e: t[0] * self.b + s * e)
        return lik_for_mass

    def scan(self, ks, masses):
        return self.d.mass_scan(self.lik_for(ks), masses, [1.0])

    def test_one_mass_equals_local_toys(self):
        ks = {10.0: 1.0}
        obs = self.scan(ks, [10.0])
        g = self.d.global_toys(self.lik_for(ks), [10.0], [1.0], n_toys=60, observed_scan=obs, seed=11)
        loc = self.d.toys(self.lik_for(ks)(10.0), [1.0], n_toys=60, q0_observed=g["t_observed"], seed=11)
        self.assertEqual(g["status"], "completed")
        self.assertEqual(g["method"], "toys")
        self.assertEqual(g["n_exceeding"], loc["n_exceeding"])
        self.assertEqual(g["p_conservative"], loc["p_conservative"])

    def test_identical_templates_share_the_draw(self):
        """Every mass refits the same toy: identical templates give max_m q0 = q0 of one mass, toy by toy."""
        one = self.d.global_toys(self.lik_for({1.0: 1.0}), [1.0], [1.0], 40, self.scan({1.0: 1.0}, [1.0]), seed=5)
        ks = {1.0: 1.0, 2.0: 1.0, 3.0: 1.0}
        three = self.d.global_toys(self.lik_for(ks), [1.0, 2.0, 3.0], [1.0], 40, self.scan(ks, [1.0, 2.0, 3.0]),
                                   seed=5)
        np.testing.assert_allclose(three["toy_t_glob"], one["toy_t_glob"], rtol=1e-6, atol=1e-8)

    def test_global_between_local_and_bonferroni(self):
        ks = {m: k for m, k in zip([1.0, 2.0, 3.0, 4.0, 5.0], [0.2, 0.8, 1.6, 3.0, 6.0])}
        masses = sorted(ks)
        obs = self.scan(ks, masses)
        t = 2.0                                              # a fixed level: P(max_m q0 >= t) from the toys
        g = self.d.global_toys(self.lik_for(ks), masses, [1.0], 400, obs, seed=21)
        self.assertEqual(g["n_failed"], 0)
        p_glob = sum(1 for v in g["toy_t_glob"] if v >= t) / len(g["toy_t_glob"])
        p_loc = 0.5 * math.erfc(math.sqrt(t / 2))          # half-chi2_1 tail
        sd = math.sqrt(p_loc * (1 - p_loc) / 400)
        self.assertGreater(p_glob, p_loc)                    # look-elsewhere: more than one mass
        self.assertLessEqual(p_glob, len(masses) * p_loc + 3 * sd)

    def test_box_face_toy_is_kept(self):
        """Rule P2-R9 (review S1) amends P2-R8: a toy fit on a box face keeps its bounded statistic and is counted."""
        ks = {1.0: 1.0, 2.0: 2.0}
        null = self.lik_for(ks)(1.0).fit([1.0], s_fixed=0.0)["theta"][0]
        bounds = [(null - 0.008, null + 0.008)]            # the data fits are inside, many toy fits reach a face
        obs = self.d.mass_scan(self.lik_for(ks), [1.0, 2.0], [1.0], bounds=bounds)
        g = self.d.global_toys(self.lik_for(ks), [1.0, 2.0], [1.0], 100, obs, seed=2, bounds=bounds)
        self.assertEqual(g["status"], "completed")
        self.assertEqual(g["method"], "toys")
        self.assertEqual(g["n_failed"], 0)
        self.assertGreater(g["n_face"], 0)
        self.assertEqual(len(g["toy_t_glob"]), g["n_run"])     # face toys carry their statistic
        self.assertEqual(sum(g["toy_on_face"]), g["n_face"])
        self.assertAlmostEqual(g["face_fraction"], g["n_face"] / g["n_run"])
        free = self.d.global_toys(self.lik_for(ks), [1.0, 2.0], [1.0], 100, self.scan(ks, [1.0, 2.0]), seed=2)
        self.assertEqual(free["n_face"], 0)

    def test_data_fit_on_face_is_not_computed(self):
        """Rule P2-R9: a data fit on a face gives no significance for the set (not a failed toy, no toys run)."""
        ks = {1.0: 1.0, 2.0: 2.0}
        null = self.lik_for(ks)(1.0).fit([1.0], s_fixed=0.0)["theta"][0]
        bounds = [(null - 0.002, null + 0.002)]
        obs = self.d.mass_scan(self.lik_for(ks), [1.0, 2.0], [1.0], bounds=bounds)
        g = self.d.global_toys(self.lik_for(ks), [1.0, 2.0], [1.0], 100, obs, seed=2, bounds=bounds)
        self.assertEqual(g["status"], "not-computed")
        self.assertEqual(g["reason"], "data-fit-on-face")
        self.assertTrue(g["data_face_masses"])
        self.assertNotIn("n_run", g)

    def test_failed_mass_fails_the_toy_and_falls_back(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        obs = self.scan(ks, [1.0, 2.0])
        good = self.lik_for(ks)

        def lik_for_mass(m):
            lik = good(m)
            if m == 2.0:
                original = lik.with_data

                def failing(yt):
                    toy_likelihood = original(yt)
                    toy_likelihood.forward = lambda th, s: (_ for _ in ()).throw(ValueError("forced failure"))
                    return toy_likelihood
                lik.with_data = failing
            return lik
        g = self.d.global_toys(lik_for_mass, [1.0, 2.0], [1.0], 100, obs, seed=3)
        self.assertEqual(g["status"], "stopped")
        self.assertEqual(g["n_failed"], 3)
        self.assertEqual(g["p_conservative"], 1.0)
        self.assertEqual(g["method"], "gross-vitells")
        self.assertEqual(g["gross_vitells"]["t_observed"], g["t_observed"])

    def test_blocked_when_observed_scan_incomplete(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        obs = dict(self.scan(ks, [1.0, 2.0]), restart_cap_hit=[2.0])
        g = self.d.global_toys(self.lik_for(ks), [1.0, 2.0], [1.0], 10, obs, seed=1)
        self.assertEqual(g["status"], "blocked")
        self.assertEqual(g["reason"], "observed-scan-incomplete")

    def test_grid_must_share_background(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        obs = self.scan(ks, [1.0, 2.0])
        good = self.lik_for(ks)

        def lik_for_mass(m):
            if m == 2.0:
                return self.d.likelihood(self.y, self.cd, self.jac, lambda t, s: 1.01 * t[0] * self.b + s * self.b)
            return good(m)
        with self.assertRaises(drv.DriverError):
            self.d.global_toys(lik_for_mass, [1.0, 2.0], [1.0], 10, obs, seed=1)
        with self.assertRaises(drv.DriverError):
            self.d.global_toys(good, [1.0, 3.0], [1.0], 10, obs, seed=1)

    def test_gross_vitells_hand_values(self):
        gv = sl.gross_vitells([0.0, 1.0, 0.0, 2.0, 0.2, 3.0])
        self.assertEqual(gv["upcrossings_u0"], 3)
        p_loc = 0.5 * math.erfc(math.sqrt(1.5))
        self.assertAlmostEqual(gv["p_local"], p_loc, places=15)
        self.assertAlmostEqual(gv["p_global"], min(1.0, p_loc + 3 * math.exp(-1.25)), places=15)
        gv2 = sl.gross_vitells([0.0, 25.0, 0.0])
        self.assertAlmostEqual(gv2["p_global"], 0.5 * math.erfc(math.sqrt(12.5)) + math.exp(-12.25), places=18)
        with self.assertRaises(sl.ConfigurationError):
            sl.gross_vitells([])


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class GaussianConstraints(unittest.TestCase):
    """DRIVER_VERSION 3: Gaussian pseudo-rows on theta (the rigidity scale) and their auxiliaries in toys."""

    def setUp(self):
        self.d = drv.P2FitDriver("SLIM", prior(), runs_used=144, f1c_fisher_full=fisher_full(),
                                 run_cap_record=CAP_RECORD)
        self.b, self.e, self.cd, self.jac, self.y = linear_problem(s_true=0.0, seed=7)
        self.k = np.linspace(-1.0, 1.0, self.b.size) * 0.02 * self.b      # d mu / d nu

    def forward(self, t, s):
        return t[0] * self.b + t[1] * self.k + s * self.e

    def lik(self, centre=0.0, sigma=1.0):
        return self.d.likelihood(self.y, self.cd, self.jac, self.forward,
                                 constraints=[{"index": 1, "centre": centre, "sigma": sigma, "name": "nu"}])

    def test_pseudo_row_in_chi2(self):
        lik = self.lik(centre=0.3, sigma=2.0)
        free = self.d.likelihood(self.y, self.cd, self.jac, self.forward)
        t = [1.2, 0.9]
        self.assertAlmostEqual(lik.chi2(t, 0.0), free.chi2(t, 0.0) + ((0.9 - 0.3) / 2.0) ** 2, places=10)
        self.assertEqual(lik.whitened(t, 0.0).size, self.y.size + 1)

    def test_fit_matches_closed_form_with_auxiliary_row(self):
        lik = self.lik(centre=0.4, sigma=0.5)
        best = lik.fit([1.0, 0.0], s_fixed=0.0)
        self.assertTrue(best["converged"])
        self.assertEqual(best["rows"], self.y.size + 1)
        ci = np.linalg.inv(lik.cov)
        x = np.column_stack([self.b, self.k])
        f = x.T @ ci @ x + np.diag([0.0, 1.0 / 0.25])
        rhs = x.T @ ci @ self.y + np.array([0.0, 0.4 / 0.25])
        beta = np.linalg.solve(f, rhs)
        np.testing.assert_allclose(best["theta"], beta, rtol=1e-6, atol=1e-8)

    def test_with_data_sets_centres_and_checks_count(self):
        lik = self.lik()
        c = lik.with_data(self.y, [0.7])
        self.assertEqual(c.constraints[0]["centre"], 0.7)
        self.assertEqual(lik.constraints[0]["centre"], 0.0)
        with self.assertRaises(drv.DriverError):
            lik.with_data(self.y, [0.1, 0.2])

    def test_bad_constraint_refused(self):
        for bad in ({"index": 1, "centre": 0.0, "sigma": 0.0}, {"index": -1, "centre": 0.0, "sigma": 1.0},
                    {"index": 1, "centre": float("nan"), "sigma": 1.0}, {"index": True, "centre": 0.0, "sigma": 1.0}):
            with self.assertRaises(drv.DriverError):
                self.d.likelihood(self.y, self.cd, self.jac, self.forward, constraints=[bad])

    def test_toy_auxiliaries_around_the_generating_point(self):
        lik = self.lik(sigma=0.5)
        a = lik.toy_constraint_centres([1.0, 0.8], 4000, seed=9)
        self.assertEqual(a.shape, (4000, 1))
        self.assertAlmostEqual(float(a.mean()), 0.8, delta=4 * 0.5 / math.sqrt(4000))
        self.assertAlmostEqual(float(a.std()), 0.5, delta=0.03)
        np.testing.assert_array_equal(a, lik.toy_constraint_centres([1.0, 0.8], 4000, seed=9))
        # the y draws (P2-R8's generator) do not depend on the auxiliary generator
        self.assertFalse(np.allclose(a[:5, 0] - 0.8, 0.5 * np.random.default_rng(9).standard_normal(5)))

    def test_toys_use_the_auxiliaries(self):
        lik = self.lik()
        seen = []
        orig = lik.with_data

        def spy(y, centres=None):
            seen.append(None if centres is None else float(np.atleast_1d(centres)[0]))
            return orig(y, centres)
        lik.with_data = spy
        rep = self.d.toys(lik, [1.0, 0.0], n_toys=20, q0_observed=1.0, seed=3)
        self.assertEqual(rep["status"], "completed")
        null = lik.fit([1.0, 0.0], s_fixed=0.0)
        want = lik.toy_constraint_centres(null["theta"], 20, 3)[:, 0]
        np.testing.assert_allclose(seen, want, rtol=1e-9, atol=1e-12)

    def test_global_toys_with_constraints_and_grid_check(self):
        def lik_for(m):
            return self.lik()
        masses = [1.0, 2.0]
        obs = self.d.mass_scan(lik_for, masses, [1.0, 0.0])
        g = self.d.global_toys(lik_for, masses, [1.0, 0.0], n_toys=10, observed_scan=obs, seed=2)
        self.assertEqual(g["status"], "completed")

        def mixed(m):
            return self.lik(centre=0.0 if m == 1.0 else 0.5)
        with self.assertRaises(drv.DriverError):
            self.d.global_toys(mixed, masses, [1.0, 0.0], n_toys=10, observed_scan=obs, seed=2)



def _comparable(rep):
    return {k: v for k, v in rep.items() if k not in ("merged_from_blocks", "theta_null", "mu0_sha256",
                                                     "covariance_sha256")}


@unittest.skipUnless(HAVE_DEPS, "numpy and scipy are needed")
class GlobalToyBlocks(unittest.TestCase):
    """Escalation 97 (VALIDATION, lane dm): global toys split into batch chunks give the one-loop report."""

    def setUp(self):
        self.d = drv.P2FitDriver("SLIM", prior(), runs_used=144, f1c_fisher_full=fisher_full(),
                                 run_cap_record=CAP_RECORD)
        self.b, _, self.cd, self.jac, self.y = linear_problem(s_true=0.0, seed=4)
        self.n = self.b.size

    def lik_for(self, ks, fail_mass=None, fail_every=None):
        def lik_for_mass(m):
            e = template(self.n, ks[m])
            lik = self.d.likelihood(self.y, self.cd, self.jac, lambda t, s, e=e: t[0] * self.b + s * e)
            if m == fail_mass:
                original, count = lik.with_data, [0]

                def sometimes_failing(yt, *a):
                    count[0] += 1
                    toy = original(yt, *a)
                    if fail_every and abs(float(yt[0]) * 1e6) % fail_every < 1:
                        toy.forward = lambda th, s: (_ for _ in ()).throw(ValueError("forced failure"))
                    return toy
                lik.with_data = sometimes_failing
            return lik
        return lik_for_mass

    def blocks(self, lik_for_mass, masses, n, obs, seed, cuts, bounds=None):
        edges = [0] + cuts + [n]
        out = [self.d.global_toy_block(lik_for_mass, masses, [1.0], n, obs, seed, a, b, bounds=bounds)
               for a, b in zip(edges[:-1], edges[1:])]
        import random
        random.Random(1).shuffle(out)                     # the merge orders by toy index, not by block order
        return out

    def test_merge_equals_one_loop(self):
        ks = {1.0: 0.3, 2.0: 1.0, 3.0: 2.5}
        masses = sorted(ks)
        obs = self.d.mass_scan(self.lik_for(ks), masses, [1.0])
        one = self.d.global_toys(self.lik_for(ks), masses, [1.0], 60, obs, seed=13)
        for cuts in ([30], [7, 8, 41], list(range(1, 60))):
            merged = self.d.merge_global_toys(self.blocks(self.lik_for(ks), masses, 60, obs, 13, cuts), obs)
            self.assertEqual(_comparable(merged), one)
            self.assertEqual(merged["merged_from_blocks"], len(cuts) + 1)

    def test_merge_equals_one_loop_with_faces(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        null = self.lik_for(ks)(1.0).fit([1.0], s_fixed=0.0)["theta"][0]
        bounds = [(null - 0.008, null + 0.008)]
        obs = self.d.mass_scan(self.lik_for(ks), [1.0, 2.0], [1.0], bounds=bounds)
        one = self.d.global_toys(self.lik_for(ks), [1.0, 2.0], [1.0], 50, obs, seed=2, bounds=bounds)
        self.assertGreater(one["n_face"], 0)
        merged = self.d.merge_global_toys(self.blocks(self.lik_for(ks), [1.0, 2.0], 50, obs, 2, [17, 33],
                                                      bounds=bounds), obs)
        self.assertEqual(_comparable(merged), one)

    def test_merge_applies_the_two_percent_stop_in_toy_order(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        obs = self.d.mass_scan(self.lik_for(ks), [1.0, 2.0], [1.0])
        lf = lambda: self.lik_for(ks, fail_mass=2.0, fail_every=3)     # about a third of the toys fail
        one = self.d.global_toys(lf(), [1.0, 2.0], [1.0], 100, obs, seed=3)
        self.assertEqual(one["status"], "stopped")
        merged = self.d.merge_global_toys(self.blocks(lf(), [1.0, 2.0], 100, obs, 3, [25, 50, 75]), obs)
        self.assertEqual(_comparable(merged), one)
        self.assertEqual(merged["method"], "gross-vitells")

    def test_block_records_every_toy_and_failures(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        obs = self.d.mass_scan(self.lik_for(ks), [1.0, 2.0], [1.0])
        b = self.d.global_toy_block(self.lik_for(ks, fail_mass=2.0, fail_every=3), [1.0, 2.0], [1.0], 100, obs, 3,
                                    40, 60)
        self.assertEqual([t["i"] for t in b["toys"]], list(range(40, 60)))
        self.assertTrue(any(t["t_glob"] is None for t in b["toys"]))
        self.assertTrue(any(t["t_glob"] is not None for t in b["toys"]))

    def test_merge_refuses_missing_duplicate_or_mismatched_blocks(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        obs = self.d.mass_scan(self.lik_for(ks), [1.0, 2.0], [1.0])
        bl = self.blocks(self.lik_for(ks), [1.0, 2.0], 20, obs, 5, [10])
        bl.sort(key=lambda x: x["start"])
        with self.assertRaises(drv.DriverError):
            self.d.merge_global_toys(bl[:1], obs)                      # toys 10..19 missing
        with self.assertRaises(drv.DriverError):
            self.d.merge_global_toys(bl + bl[:1], obs)                 # toys 0..9 twice
        other = self.d.global_toy_block(self.lik_for(ks), [1.0, 2.0], [1.0], 20, obs, 6, 10, 20)
        with self.assertRaises(drv.DriverError):
            self.d.merge_global_toys([bl[0], other], obs)             # another seed
        with self.assertRaises(drv.DriverError):
            self.d.global_toy_block(self.lik_for(ks), [1.0, 2.0], [1.0], 20, obs, 5, 15, 25)

    def test_block_not_computed_when_the_data_fit_is_on_a_face(self):
        ks = {1.0: 1.0, 2.0: 2.0}
        null = self.lik_for(ks)(1.0).fit([1.0], s_fixed=0.0)["theta"][0]
        bounds = [(null - 0.002, null + 0.002)]
        obs = self.d.mass_scan(self.lik_for(ks), [1.0, 2.0], [1.0], bounds=bounds)
        b = self.d.global_toy_block(self.lik_for(ks), [1.0, 2.0], [1.0], 20, obs, 2, 0, 10, bounds=bounds)
        self.assertEqual(b["status"], "not-computed")
        self.assertNotIn("toys", b)
        with self.assertRaises(drv.DriverError):
            self.d.merge_global_toys([b], obs)

if __name__ == "__main__":
    unittest.main()
