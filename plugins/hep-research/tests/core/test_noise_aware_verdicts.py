"""Noise-aware verdicts of core/stats/fit_diagnostics.py (hep-statistics R7c): the noise floor, the noise-sized steps
and threshold of optimizer.noise (VALIDATION.md CRPROP-K1), the stencil derivatives, the iterated verdict in whitened
coordinates with damped Newton trials and the response surface (CRFLUX-F1C), moved from propagation_fit.py so that
any engine can use them.

Four-part set (plan section 7.1):
- oracles: a quadratic plus a deterministic perturbation orthogonal to every quadratic on the 5-point stencil (the
  noise floor is then known in closed form); exact gradient, Hessian and EDM of a quadratic from the stencil; the step
  rule and the threshold by hand; the quadratic regression's EDM of a known quadratic;
- coverage: not applicable (no estimator with a sampling distribution is added; the rule's coverage consequences were
  validated with it in CRPROP-K1 and CRFLUX-F1C and the code is moved unchanged);
- negative benchmarks: on a noisy quadratic newton_fit's 1e-5 verdict refuses the true minimum while the noise-aware
  verdict accepts it, yet a point 3 sigma away is refused by both; a saddle, a Fisher matrix that is not positive
  definite, a non-finite value, a bound whose KKT sign test fails, a stencil with no room;
- label and propagation: propagation_fit.py's old names are these functions (the examples and fixtures that call them
  keep working); its _campaign_verdict passes its own _response_surface names, so a fixture that replaces one there
  still reaches the verdict; its constants are fit_diagnostics', and importing fit_diagnostics still loads no NumPy;
- properties: the threshold is monotone in the noise and never below EDM_TOL; the step factor stays in
  NOISE_STEP_RANGE.
The response surfaces themselves are tested here only through their names: their behaviour is covered by the F1C
tests (tests/adapters/test_cr_propagation.py and its F1C fixtures, VALIDATION.md CRFLUX-F1C).
All inputs SYNTHETIC; the pseudo-noise is a fixed function of the evaluated point (a deterministic provider), not drawn
from a study seed stream.
"""
import hashlib
import math
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from core.stats import fit_diagnostics as fd  # noqa: E402

PATTERN = (1.0, -4.0, 6.0, -4.0, 1.0)   # the 4th difference: orthogonal to 1, j, j^2 (and j^3) on j = -2..2


def _hash_noise(t, sigma):
    """A deterministic pseudo-noise of standard deviation about sigma: a fixed function of the evaluated point (the
    same point always gives the same value, as a provider that prints rounded tables)."""
    h = hashlib.sha256(b"".join(struct.pack("<d", float(v)) for v in t)).digest()
    u = [int.from_bytes(h[k:k + 8], "little") / 2 ** 64 for k in (0, 8)]
    return sigma * math.sqrt(-2.0 * math.log(max(u[0], 1e-300))) * math.cos(2.0 * math.pi * u[1])


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class Oracles(unittest.TestCase):
    def test_threshold_is_never_below_edm_tol(self):
        self.assertEqual(fd.noise_edm_threshold(0.0), fd.EDM_TOL)
        self.assertEqual(fd.noise_edm_threshold(1e-7), fd.EDM_TOL)
        self.assertEqual(fd.noise_edm_threshold(4e-3), 2e-3)
        self.assertEqual(fd.NOISE_EDM_FACTOR, 0.5)

    def test_stencil_derivatives_of_a_quadratic_are_exact(self):
        A = np.array([[4.0, 1.0, 0.5], [1.0, 3.0, 0.2], [0.5, 0.2, 2.0]])
        b = np.array([0.3, -0.2, 0.1])
        f = lambda d: 0.5 * float(d @ A @ d) + float(b @ d)  # noqa: E731
        h = np.array([0.1, 0.2, 0.05])
        pts = fd.stencil_offsets(3, h)
        self.assertEqual(len(pts), 2 * 3 ** 2 + 1)
        g, H = fd.stencil_derivatives([f(p) for p in pts], h)
        np.testing.assert_allclose(g, b, atol=1e-12)
        np.testing.assert_allclose(H, A, atol=1e-11)
        edm, pd, eig = fd.stencil_edm(g, H)
        self.assertTrue(pd)
        self.assertAlmostEqual(edm, 0.5 * float(b @ np.linalg.solve(A, b)), places=12)
        np.testing.assert_allclose(eig, np.linalg.eigvalsh(A), atol=1e-11)

    def test_noise_floor_of_a_known_perturbation(self):
        # f = a quadratic plus eps x PATTERN[j] at the j-th stencil point of every coordinate (the centre, shared, gets
        # PATTERN[2]): PATTERN is orthogonal to every quadratic in j, so the fitted quadratic leaves exactly eps x
        # PATTERN, RSS = 70 eps^2 per coordinate, and sigma_m2lnl = 2 sqrt(3 x 70 eps^2 / 6) = 2 eps sqrt(35)
        eps, F = 1e-3, np.diag([4.0, 1.0, 0.25])
        x0 = np.array([0.5, -1.0, 2.0])
        s = [float(f"{fd.NOISE_STENCIL / math.sqrt(F[i, i]):.3g}") for i in range(3)]

        def f(t):
            d = np.asarray(t, dtype=float) - x0
            val = 0.5 * float(d @ F @ d) + 0.1 * float(d.sum())
            moved = [i for i in range(3) if abs(d[i]) > 1e-12]
            if not moved:
                return val + eps * PATTERN[2]
            i = moved[0]
            j = round(d[i] / s[i])
            if len(moved) == 1 and abs(d[i] - j * s[i]) < 1e-9 and abs(j) <= 2:
                val += eps * PATTERN[j + 2]
            return val
        bounds = [(-10.0, 10.0)] * 3
        rec = fd.noise_floor(f, list(x0), F, set(), bounds, {"mode": "measure", "max_evaluations": 40})
        self.assertEqual((rec["dof"], rec["evaluations"]), (6, 12))
        self.assertEqual([c["spacing"] for c in rec["coordinates"]], s)
        self.assertAlmostEqual(rec["sigma_m2lnl"] / (2.0 * eps * math.sqrt(35.0)), 1.0, places=8)
        budget = fd.noise_floor(f, list(x0), F, set(), bounds, {"mode": "measure", "max_evaluations": 8})
        self.assertEqual(budget["evaluations"], 8)            # max_evaluations / 4 coordinates, in order
        declared = fd.noise_floor(f, list(x0), F, set(), bounds, {"mode": "declared", "sigma_m2lnl": 0.01})
        self.assertEqual(declared, {"mode": "declared", "sigma_m2lnl": 0.01, "evaluations": 0})

    def test_step_rule_by_hand(self):
        F = np.diag([4.0, 1.0])
        sig = 0.002
        rec = fd.noise_steps(sig, F, [0.0, 0.0], [(-5.0, 5.0)] * 2, set(), None)
        a = min(max(2.0 * math.sqrt(0.5 * sig * 2.0), 0.1), 1.0)
        self.assertEqual(rec["step_factor"], a)
        self.assertEqual(rec["variance_inflation_sum"], 2.0)
        self.assertEqual(rec["steps"], [float(f"{a / 2.0:.3g}"), float(f"{a:.3g}")])
        near = fd.noise_steps(sig, F, [4.99, 0.0], [(-5.0, 5.0)] * 2, set(), None)   # half the room to the bound
        self.assertEqual(near["steps"][0], float(f"{0.005:.3g}"))

    def test_quadratic_regression_recovers_the_edm(self):
        rng = np.random.default_rng(7)
        A = np.array([[2.0, 0.3], [0.3, 1.0]])
        b = np.array([0.2, -0.1])
        U = rng.uniform(-1, 1, (12, 2))
        y = np.array([1.5 + b @ u + 0.5 * u @ A @ u for u in U])
        beta, *_ = np.linalg.lstsq(fd.quadratic_features(U), y, rcond=None)
        bb, AA = fd.quadratic_parts(beta, 2)
        np.testing.assert_allclose(AA, A, atol=1e-10)
        self.assertAlmostEqual(fd.quadratic_edm(beta, 2), float(b @ np.linalg.solve(A, b) / 4.0), places=10)


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class NoiseAwareVerdictForAnyEngine(unittest.TestCase):
    """A noisy objective that is not a propagation fit: newton_fit's 1e-5 rule refuses its true minimum, the
    noise-aware rule (noise floor measured, steps sized from it, threshold max(1e-5, 0.5 sigma)) accepts it; a point
    3 sigma away is refused by both."""

    def setUp(self):
        self.F = np.array([[2.0, 0.6], [0.6, 1.0]])
        self.sigma_f = 2e-3
        F, sig = self.F, self.sigma_f
        self.f = lambda t: 0.5 * float(np.asarray(t) @ F @ np.asarray(t)) + _hash_noise(t, sig)  # noqa: E731
        self.bounds = [(-10.0, 10.0)] * 2

    def judge(self, t):
        floor = fd.noise_floor(self.f, t, self.F, set(), self.bounds, {"mode": "measure", "max_evaluations": 40})
        sized = fd.noise_steps(floor["sigma_m2lnl"], self.F, t, self.bounds, set(), None)
        thr = fd.noise_edm_threshold(floor["sigma_m2lnl"])
        return floor, sized, fd.bounded_verdict(self.f, t, self.bounds, set(), sized["steps"], 0, edm_tol=thr, grid=True)

    def test_minimum_accepted_only_by_the_noise_aware_rule(self):
        plain = fd.newton_fit(self.f, [0.0, 0.0], max_iter=0)
        self.assertEqual(plain.status, "failed")
        floor, sized, v = self.judge([0.0, 0.0])
        # 4 residual degrees of freedom: sqrt(chi2_4 / 4) lies in [0.15, 2.15] with probability 99.8%
        self.assertGreater(floor["sigma_m2lnl"], 0.15 * 2 * self.sigma_f)
        self.assertLess(floor["sigma_m2lnl"], 2.15 * 2 * self.sigma_f)
        self.assertEqual(v["status"], "converged", v["reasons"])
        self.assertEqual(v["edm_threshold"], fd.noise_edm_threshold(floor["sigma_m2lnl"]))

    def test_a_point_three_sigma_away_is_refused(self):
        w, V = np.linalg.eigh(self.F)
        far = list(3.0 * V[:, 0] / math.sqrt(w[0]))
        _, _, v = self.judge(far)
        self.assertEqual(v["status"], "failed")
        self.assertIn("gradient_not_small", v["reasons"])
        self.assertEqual(fd.newton_fit(self.f, far, max_iter=0).status, "failed")

    def test_iterated_verdict_from_an_offset_start(self):
        w, V = np.linalg.eigh(self.F)
        start = 0.3 * V[:, 0] / math.sqrt(w[0])
        floor = fd.noise_floor(self.f, list(start), self.F, set(), self.bounds, {"mode": "declared",
                                                                                  "sigma_m2lnl": 2 * self.sigma_f})
        sized = fd.noise_steps(floor["sigma_m2lnl"], self.F, start, self.bounds, set(), None)
        v = fd.iterated_verdict(self.f, start, self.F, self.bounds, set(), floor["sigma_m2lnl"], sized["steps"],
                                {"coordinates": "whitened", "verdict_iterations": 3})
        self.assertEqual(v["status"], "converged", v["reasons"])
        self.assertLessEqual(v["iterations"][-1]["edm"], v["edm_threshold"])
        self.assertLessEqual(len(v["iterations"]), 3)
        self.assertEqual(v["coordinates"], "whitened")


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class NegativeBenchmarks(unittest.TestCase):
    def test_saddle_is_not_positive_definite(self):
        S = np.diag([1.0, -1.0])
        f = lambda t: 0.5 * float(np.asarray(t) @ S @ np.asarray(t))  # noqa: E731
        F = np.eye(2)
        v = fd.iterated_verdict(f, [0.0, 0.0], F, [(-5.0, 5.0)] * 2, set(), 1e-6, [0.1, 0.1],
                                {"coordinates": "axis", "verdict_iterations": 1})
        self.assertEqual(v["status"], "failed")
        self.assertIn("hessian_not_positive_definite", v["reasons"])
        self.assertFalse(v["iterations"][0]["hessian_positive_definite"])

    def test_whitened_needs_a_positive_definite_fisher_matrix(self):
        f = lambda t: float(np.sum(np.asarray(t) ** 2))  # noqa: E731
        v = fd.iterated_verdict(f, [0.0, 0.0], np.array([[1.0, 1.0], [1.0, 1.0]]), [(-5.0, 5.0)] * 2, set(), 1e-3,
                                [0.1, 0.1], {"coordinates": "whitened"})
        self.assertEqual((v["status"], v["reasons"]), ("failed", ["fisher_not_positive_definite"]))

    def test_non_finite_values_stop_the_iterations(self):
        f = lambda t: math.inf if t[0] > 0.05 else float(np.sum(np.asarray(t) ** 2))  # noqa: E731
        v = fd.iterated_verdict(f, [0.0, 0.0], np.eye(2) * 2, [(-5.0, 5.0)] * 2, set(), 1e-3, [0.1, 0.1],
                                {"coordinates": "axis", "verdict_iterations": 3})
        self.assertEqual(v["status"], "failed")
        self.assertIn("invalid_values", v["reasons"])

    def test_kkt_sign_test_at_a_bound(self):
        # minimum of (x - 1)^2 + y^2 lies above the upper bound x <= 0.5: a valid boundary minimum; with the lower
        # bound x >= 0.5 instead it is pushed into the region and the sign test fails
        f = lambda t: float((t[0] - 1.0) ** 2 + t[1] ** 2)  # noqa: E731
        ok = fd.bounded_verdict(f, [0.5, 0.0], [(-1.0, 0.5), (-1.0, 1.0)], set())
        self.assertEqual((ok["status"], ok["at_bound"], ok["kkt"][0]["bound"]), ("converged", [0], "upper"))
        bad = fd.bounded_verdict(f, [0.5, 0.0], [(0.5, 2.0), (-1.0, 1.0)], set())
        self.assertEqual(bad["status"], "failed")
        self.assertIn("kkt_lower_0", bad["reasons"])

    def test_iterated_verdict_kkt_at_a_bound(self):
        # (x - 1)^2 + y^2 started on the bound x = 0.5: a valid boundary minimum when the bound is the upper one (or the
        # lower one of (x - 0.2)^2 + y^2); with the lower bound x >= 0.5 the minimum is inside and the sign test fails
        F = 2.0 * np.eye(2)
        opt = {"coordinates": "whitened", "verdict_iterations": 3}
        cases = ((1.0, [(-1.0, 0.5), (-1.0, 1.0)], "converged", "upper"),
                 (0.2, [(0.5, 2.0), (-1.0, 1.0)], "converged", "lower"),
                 (1.0, [(0.5, 2.0), (-1.0, 1.0)], "failed", "lower"))
        for centre, bounds, status, side in cases:
            with self.subTest(centre=centre, bounds=bounds):
                f = lambda t, c=centre: float((t[0] - c) ** 2 + t[1] ** 2)  # noqa: E731
                v = fd.iterated_verdict(f, [0.5, 0.0], F, bounds, set(), 1e-4, [0.1, 0.1], opt)
                self.assertEqual((v["status"], v["at_bound"], v["judged"]), (status, [0], [1]), v["reasons"])
                self.assertEqual((v["kkt"][0]["index"], v["kkt"][0]["bound"]), (0, side))
                self.assertEqual(f"kkt_{side}_0" in v["reasons"], status == "failed")

    def test_non_finite_or_negative_noise_is_refused(self):
        F = np.eye(2)
        for bad in (math.inf, -math.inf, math.nan, -1e-3):
            with self.subTest(sigma=bad):
                with self.assertRaises(ValueError):
                    fd.noise_edm_threshold(bad)
                with self.assertRaises(ValueError):
                    fd.noise_steps(bad, F, [0.0, 0.0], [(-1.0, 1.0)] * 2, set(), None)
                with self.assertRaises(ValueError):
                    fd.iterated_verdict(lambda t: 0.0, [0.0, 0.0], F, [(-1.0, 1.0)] * 2, set(), bad, [0.1, 0.1],
                                        {"coordinates": "axis"})
        self.assertEqual(fd.noise_edm_threshold(0.0), fd.EDM_TOL)   # zero noise is allowed: EDM_TOL

    def test_no_room_for_the_noise_stencil(self):
        rec = fd.noise_floor(lambda t: 0.0, [0.0], np.eye(1), set(), [(0.0, 1.0)], {"mode": "measure",
                                                                                     "max_evaluations": 40})
        self.assertIsNone(rec["sigma_m2lnl"])
        self.assertIn("no interior coordinate has room", rec["reason"])


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class Properties(unittest.TestCase):
    def test_threshold_is_monotone_and_step_factor_in_range(self):
        sigmas = [0.0] + [10.0 ** e for e in range(-9, 2)] + [3e-5, 7e-3]
        thr = [fd.noise_edm_threshold(s) for s in sorted(sigmas)]
        self.assertTrue(all(a <= b for a, b in zip(thr, thr[1:])))
        self.assertTrue(all(t >= fd.EDM_TOL for t in thr))
        lo_a, hi_a = fd.NOISE_STEP_RANGE
        for s in sigmas:
            for F in (np.eye(2), np.array([[2.0, 0.6], [0.6, 1.0]]), np.array([[1.0, 0.999], [0.999, 1.0]])):
                with self.subTest(sigma=s, F=F.tolist()):
                    a = fd.noise_steps(s, F, [0.0, 0.0], [(-10.0, 10.0)] * 2, set(), None)["step_factor"]
                    self.assertTrue(lo_a <= a <= hi_a, a)


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class Propagation(unittest.TestCase):
    def test_propagation_fit_names_are_the_fit_diagnostics_functions(self):
        import propagation_fit as pf
        pairs = {"_offset": "grid_offset", "_verdict": "bounded_verdict", "_interior": "interior_coordinates",
                 "_noise_floor": "noise_floor", "_noise_steps": "noise_steps", "_stencil_offsets": "stencil_offsets",
                 "_stencil_derivatives": "stencil_derivatives", "_edm": "stencil_edm",
                 "_response_surface": "response_surface",
                 "_response_surface_truncated": "response_surface_truncated"}
        for alias, target in pairs.items():
            with self.subTest(alias=alias):
                self.assertIs(getattr(pf, alias), getattr(fd, target))
        for name in ("NOISE_EDM_FACTOR", "NOISE_STENCIL", "NOISE_STEP_RANGE", "NOISE_BUDGET",
                     "RESPONSE_SURFACE_MAHALANOBIS_MAX", "RESPONSE_SURFACE_CHECK_QUANTILE",
                     "RESPONSE_SURFACE_CHECK_OFFSET", "RESPONSE_SURFACE_CANDIDATES"):
            with self.subTest(name=name):
                self.assertEqual(getattr(pf, name), getattr(fd, name))
        self.assertEqual(pf.EDM_TOL_BASE, fd.EDM_TOL)

    def test_patched_response_surfaces_reach_the_campaign_verdict(self):
        # the F1C fixtures replace pf._response_surface_truncated by a probe (f1c_campaign.py pool and scan): the
        # wrapper must look the names up at call time, as _campaign_verdict did before R7c
        import propagation_fit as pf
        from unittest import mock
        self.assertIsNot(pf._campaign_verdict, fd.iterated_verdict)
        f = lambda t: float(np.sum(np.asarray(t) ** 2))  # noqa: E731
        for name, truncate in (("_response_surface_truncated", True), ("_response_surface", False)):
            calls = []

            def probe(*args, **kw):
                calls.append(len(args))
                return {"status": "failed", "reason": "probe"}
            with self.subTest(name=name), mock.patch.object(pf, name, probe):
                v = pf._campaign_verdict(f, [1.0, 1.0], 2.0 * np.eye(2), [(-5.0, 5.0)] * 2, set(), 1e-4, [0.1, 0.1],
                                         {"coordinates": "whitened", "verdict_iterations": 1,
                                          "response_surface": {"truncate": truncate}})
                self.assertEqual(len(calls), 1)
                self.assertIn("response_surface_probe", v["reasons"])
                self.assertEqual(v["status"], "failed")

    def test_engine_quadratic_helpers_are_fit_diagnostics(self):
        from core.simcal import engine
        for name in ("quadratic_features", "quadratic_parts", "quadratic_edm"):
            self.assertIs(getattr(engine, name), getattr(fd, name))

    def test_import_stays_standard_library_only(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import core.stats.fit_diagnostics; "
                "print('numpy' in sys.modules, 'scipy' in sys.modules)")
        out = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT)], capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.split(), ["False", "False"])


if __name__ == "__main__":
    unittest.main()
