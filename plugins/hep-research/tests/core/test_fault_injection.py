"""Fault injection on the existing tools (plan section 7.4): every class of the section, fed to the tools that fit,
combine or run toys. Each case must end correct (agreeing with its oracle), failed or incomplete, or carry the correct
warning; never a wrong ok without a warning.

hep-statistics R7a (phase 1 of R7) added the classes that need no toy harness: boundary, degeneracy,
non-positive-definite Hessian, multiple minima, near-singular covariance and extreme p-values. hep-statistics R7b
(phase 2) fixed R7a's escapes E1 and E2 and added the classes that need the toy harness (high toy failure rate, very
small effective sample size of weighted samples), the fully correlated copy (rho = 1) and the asymptotic reference
distribution outside its domain, plus the boundary-minimum ledger item.

Outcome classes of the records (docs/dev/hep-statistics-plan/R7a.md and R7b.md, development records; source
repository only):
- caught: the tool already handles the case (the test pins it);
- fixed in R7a / fixed in R7b / fixed in FIX-MULTISTART: an escape at that package's fork that the package fixed (the
  test fails on the fork's code);
- escape: still a wrong ok without a warning; the test states the wanted behaviour and is an expected failure until
  it is fixed (an unexpected success then fails the run, so the list cannot go stale).
ESCAPES below is the list of open escapes, in the records' order.

Oracles: the CHK-AT-08-01 profile scan of tests/skills/hep_detector/test_f_s12_chargeconf_template_maximum.py (it does
not import core/stats/template_fit.py) for the trapped Barlow-Beeston start; the exact Poisson tail summed in log space
with math.lgamma for the extreme p-value; the sign of the profile slope at mu = 0 for the boundary; template overlap 1
for the degenerate templates; the eigenvalues 1 +- rho of a two-by-two correlation matrix for the conditioning; the
exact profile symmetry of two identical templates for the unidentified fraction; the global chi2 minimum of sin(a x)
for the trapped plugin fit. All inputs SYNTHETIC.
"""
import contextlib
import copy
import importlib.util
import io
import json
import math
import sys
import tempfile
import random
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import template_fit as tf  # noqa: E402

ORACLE_FILE = ROOT / "tests" / "skills" / "hep_detector" / "test_f_s12_chargeconf_template_maximum.py"
ISOTOPE = ROOT / "skills" / "hep-measurement" / "scripts" / "isotope_fraction.py"
ISOTOPE_CONFIG = ROOT / "skills" / "hep-measurement" / "assets" / "isotope-fraction.example.json"

ESCAPES = {
    # E1 (combine_measurements.py near-singular joint covariance) and E2 (isotope_fraction.py indistinguishable
    # isotopes) of R7a: fixed in R7b. E3b (covariance_fit.py: a nonlinear model fitted from one user start stops in
    # a local minimum whose fit is still acceptable, with status ok and no warning) of R7b: fixed in FIX-MULTISTART
    # (multistart by default in a fully bounded box, a "single start" warning otherwise)
}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Boundary(unittest.TestCase):
    def test_shape_fit_deficit_stops_at_mu_zero(self):
        # n below b: the profile slope at mu = 0 is positive (oracle), so mu-hat = 0 is a valid boundary minimum
        doc = {"bins": [{"n": 2, "b": 5.0, "s": 2.0}, {"n": 1, "b": 3.0, "s": 1.0}],
               "nuisances": [{"name": "bkg", "kind": "background_norm", "sigma": 0.1}]}
        model = ll._ShapeModel(*ll._load_shape(doc))
        mu, th, val = model.glob(model.n, model.aux_obs())
        self.assertEqual(mu, 0.0)
        self.assertGreater(model.nll(1e-3, th, model.n, model.aux_obs()), val)
        self.assertGreaterEqual(model.log.events.get("boundary_kkt_ok", 0), 1)
        self.assertEqual(model.log.failures(), 0)

    def test_template_yield_at_zero_is_warned(self):
        t, b = [50, 120, 300, 120, 50], [100, 90, 80, 70, 60]
        r = tf.bb_fit({"data": [100, 90, 80, 70, 60], "templates": {"a": t, "c": b}})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["artifact_fit_status"], "converged-with-warnings")
        self.assertTrue(r["barlow_beeston"]["a"]["at_boundary"])


    def test_weak_bound_in_shape_limit(self):
        # n = b but for 1e-7 and a tiny signal (s = 1e-3): mu-hat = 0 with an outward derivative within the EDM tolerance of zero
        # (weakly active); the full Hessian with the nuisance is positive definite, and the bound step follows the
        # derivative's scale, so no spurious flat direction (step-8 findings 4 and 6). b is 1e-7 above n, so that the sign
        # of the free optimum does not depend on rounding
        doc = {"bins": [{"n": 5, "b": 5.0000001, "s": 1e-3}, {"n": 3, "b": 3.0000001, "s": 1e-3}],
               "nuisances": [{"name": "bkg", "kind": "background_norm", "sigma": 0.1}]}
        model = ll._ShapeModel(*ll._load_shape(doc))
        mu, th, val = model.glob(model.n, model.aux_obs())
        self.assertEqual(mu, 0.0)
        self.assertEqual(model.log.events.get("boundary_weakly_active"), 1)
        self.assertNotIn("boundary_hessian_singular", model.log.events)
        self.assertEqual(model.log.failures(), 0)

    def _plugin_fit(self, bounds, start=(0.0, 0.0)):
        try:
            import covariance_fit as cf
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("covariance_fit.py needs numpy and scipy")
        with tempfile.TemporaryDirectory() as workdir:
            plug = Path(workdir) / "plug.py"
            plug.write_text("import numpy as np\n\ndef saddle(th, x):\n    a, b = th\n"
                            "    return np.array([1 - 1.5 * a * b, a, b])\n", encoding="utf-8")
            doc = {"model": "plugin", "model_options": {"plugin": {"path": str(plug), "function": "saddle",
                                                                   "n_params": 2}},
                   "y": [0, 0, 0], "cov": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "bounds": bounds, "start": list(start)}
            return cf.fit_datasets(doc, allow_plugin=True), cf

    def test_covariance_fit_weak_bounds_with_a_descent_direction_are_refused(self):
        # chi2 = (1 - 1.5 a b)^2 + a^2 + b^2: at (0, 0) chi2 = 1 with zero gradient; along a = b = t it falls to
        # 8/9 at t^2 = 2/9 (the oracle). One bound a >= 0 (b free), and both a, b >= 0 (each bound alone passes):
        # both are refused by the joint second-order test (step-8 findings 2 and 4)
        for bounds in ([[0, None], None], [[0, None], [0, None]]):
            try:
                self._plugin_fit(bounds)
            except Exception as err:   # CovFitError of the module under test
                self.assertIn("second-order Karush-Kuhn-Tucker", str(err), bounds)
                self.assertIn("boundary_second_order_violated", str(err), bounds)
            else:
                self.fail(f"accepted a saddle on the bounds {bounds}")
        self.assertLess((1 - 1.5 * 2 / 9) ** 2 + 4 / 9, 1.0)

    def test_covariance_fit_strict_bound_is_accepted(self):
        r, _ = self._plugin_fit([[0.5, None], None], (0.6, 0.0))   # a held at 0.5 by a positive slope: strict
        self.assertEqual(r["at_bound"], [0])


class NonPositiveDefiniteHessian(unittest.TestCase):
    def test_contour_of_almost_proportional_signals_has_the_exact_best_fit(self):
        # s2 is about 2.03 s1 in both bins, so the best fit is thousands of units away along an almost flat direction. The search in
        # the parameters' own units stops there on a singular Hessian; the one in standard deviations reaches the minimum,
        # which is the solution of the two linear equations n - b = mu1 s1 + mu2 s2 (Cramer's rule)
        doc = {"bins": [{"n": 16, "b": 13.3, "s1": 6.5518, "s2": 13.3146},
                        {"n": 10, "b": 14.6, "s1": 0.3783, "s2": 0.7717}]}
        r = ll.profile_contour(doc)
        a, b = doc["bins"]
        det = a["s1"] * b["s2"] - a["s2"] * b["s1"]
        da, db = a["n"] - a["b"], b["n"] - b["b"]
        self.assertEqual(r["status"], "ok")
        self.assertLess(abs(r["best_fit"]["mu1"] * det / (da * b["s2"] - db * a["s2"]) - 1.0), 1e-5)
        self.assertLess(abs(r["best_fit"]["mu2"] * det / (a["s1"] * db - b["s1"] * da) - 1.0), 1e-5)

    def test_contour_fit_on_a_flat_direction_is_failed_with_its_reason(self):
        # identical signals: only mu1 + mu2 is known. The run is failed (exit 1), never ok, and the reason of a singular
        # Hessian names the zero eigenvalue (hessian_singular, R7a)
        from core.stats import fit_diagnostics as fd
        r = ll.profile_contour({"bins": [{"n": 92, "b": 60.0, "s1": 10.0, "s2": 10.0},
                                         {"n": 64, "b": 50.0, "s1": 10.0, "s2": 10.0}]}, (0.6827,), 8)
        self.assertEqual(r["status"], "failed")
        self.assertGreaterEqual(r["fit_diagnostics"]["observed"]["failed"], 1)
        r = fd.newton_fit(lambda x: 0.5 * (x[0] + x[1] - 1.0) ** 2, [0.0, 0.0])
        self.assertEqual(r.status, "failed")
        self.assertIn("hessian_singular", r.reasons)
        self.assertEqual(fd.resolved_fit(lambda x: 0.5 * (x[0] + x[1] - 1.0) ** 2, [0.0, 0.0]).status, "failed")

    def test_saddle_start_is_failed_with_a_negative_eigenvalue(self):
        from core.stats import fit_diagnostics as fd
        r = fd.newton_fit(lambda x: x[0] ** 2 - x[1] ** 2, [0.0, 0.0])
        self.assertEqual(r.status, "failed")
        self.assertIn("hessian_negative_eigenvalue", r.reasons)


class Degeneracy(unittest.TestCase):
    def test_identical_templates_are_warned(self):
        t, b = [50, 120, 300, 120, 50], [100, 90, 80, 70, 60]
        r = tf.bb_fit({"data": [150, 210, 380, 190, 110], "templates": {"a": t, "b": list(t), "c": b}})
        self.assertEqual(r["artifact_fit_status"], "converged-with-warnings")
        self.assertEqual(r["barlow_beeston"]["diagnostics"]["outcome"], "covariance-warning")
        self.assertIsNone(r["barlow_beeston"]["a"]["error"])

    def test_identical_signals_in_two_poi_contour(self):
        doc = {"bins": [{"n": 92, "b": 60.0, "s1": 10.0, "s2": 10.0}, {"n": 64, "b": 50.0, "s1": 10.0, "s2": 10.0}]}
        r = ll.profile_contour(doc, (0.6827,), 8)
        self.assertNotEqual(r["status"], "ok")                          # open contour along the flat direction
        self.assertIn("rays_not_closed", r)
        self.assertEqual(r["status"], "failed")                          # an exactly flat direction gives no certificate
        self.assertEqual(r["fit_diagnostics"]["observed"]["reasons"], {"no_certificate": 1})

    @unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py fit needs numpy")
    def test_indistinguishable_isotopes_are_warned(self):
        out = _isotope_degenerate()
        self.assertEqual(out["status"], "ok")
        self.assertTrue(any("bin 1: the fit is converged-at-boundary" in w for w in out["warnings"]), out["warnings"])

    @unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py fit needs numpy")
    def test_E2_indistinguishable_isotopes_get_a_profile_interval(self):
        # fixed in R7b (R7a's escape E2): the fraction sat at 1 with a Hessian error of 4e-4; the profile scan of the
        # fraction over [0, 1] rises by about 2.4 (the two MC templates differ by their statistics), so it is
        # identified, and the profile interval (Delta(-ln L) = 0.5, ends located on the profile) replaces the Hessian
        # error: [0.7840, 1.0] (the profile is nearly linear over the crossing step, so the grid interpolation gave
        # 0.7844)
        out = _isotope_degenerate()
        row = out["bins"][0]
        a = row["fractions"]["A"]
        # the defect first: the parent's Hessian error (4.4e-4) is far narrower than the profile (a key it writes)
        self.assertIsNone(a.get("error"), a)
        self.assertEqual(row.get("identifiability", {}).get("method"), "profile-scan")
        lo, hi = a["profile_interval_68"]
        self.assertGreater(hi - lo, 0.1, row)
        self.assertAlmostEqual(lo, 0.7840, delta=1e-3)
        self.assertEqual(hi, 1.0)
        self.assertLessEqual(lo, a["value"])
        self.assertLessEqual(a["value"], hi)

    def test_identical_isotope_templates_are_not_identified(self):
        # fixed in R7b: two identical templates make the profile of the fraction exactly symmetric about 1/2 (oracle);
        # with counts equal to the template it is flat: no point estimate, the scan is the result
        iso = _load("isotope_fraction_r7b_flat", ISOTOPE)
        t = [50, 120, 300, 120, 50, 20]
        for counts in (list(t), [60, 130, 310, 125, 48, 22]):
            res = iso.fit_bin([float(v) for v in counts], {"A": t, "B": list(t)}, {"A": 1000, "B": 1000}, {})
            self.assertEqual(res["fractions"]["A"], {"value": None, "error": None})   # no point estimate
            self.assertIs(res.get("identified"), False, res)
            self.assertEqual(res["identifiability"]["flat_parameters"], ["fraction:A", "fraction:B"])
            d = res["identifiability"]["scans"]["A"]["dnll"]
            for k in range(len(d)):        # the oracle: the profile is symmetric about f = 1/2
                self.assertAlmostEqual(d[k], d[-1 - k], delta=1e-6)
            self.assertLess(max(d), 0.5)

    def test_isotope_identifiability_is_invariant_under_swapping_the_isotopes(self):
        # metamorphic (R7b; step-8 review N5): an input that reaches the profile scan (covariance-warning: two
        # separated isotopes and a background whose yield goes to 0); naming the isotopes in the other order leaves
        # every fraction, verdict and profile interval of each named isotope unchanged
        iso = _load("isotope_fraction_r7b_swap", ISOTOPE)
        r1 = iso.fit_bin(*_separated_input())
        counts, t, g, bkg = _separated_input()
        r2 = iso.fit_bin(counts, {"B": t["B"], "A": t["A"]}, {"B": g["B"], "A": g["A"]}, bkg)
        for r in (r1, r2):
            self.assertEqual(r.get("identifiability", {}).get("method"), "profile-scan", r)   # the scan was reached
        self.assertEqual(r1["identified"], r2["identified"])
        for name in ("A", "B"):
            f1, f2 = r1["fractions"][name], r2["fractions"][name]
            self.assertAlmostEqual(f1["value"], f2["value"], delta=1e-3)
            for e1, e2 in zip(f1["profile_interval_68"], f2["profile_interval_68"]):
                self.assertAlmostEqual(e1, e2, delta=2e-3)
            self.assertEqual(r1["identifiability"]["scans"][name]["identified"],
                             r2["identifiability"]["scans"][name]["identified"])


def _separated_input():
    """Two well-separated isotopes, data = A + B, and a flat background template whose fitted yield goes to 0: the fit
    outcome is covariance-warning, so the profile scan runs (R7b step-8 review B1)."""
    a, b = [200, 100, 30, 5, 1, 1], [1, 1, 5, 30, 100, 200]
    return ([float(x + y) for x, y in zip(a, b)], {"A": a, "B": b}, {"A": 1000, "B": 1000}, {"flat": [10] * 6})


class ProfileScanOnAYieldPlateau(unittest.TestCase):
    """Fixed in R7b rework (step-8 review B1): the isotope profile scan floored the total isotope yield, so an inner
    fit that drove it negative sat on a flat plateau and the warm start carried it through the scan: a constant
    offset read as identified, an interval with lo > hi and a negative uncertainty. Now reflected coordinates, a
    second start from the best fit at every point, and an inconclusive verdict when the scan cannot be trusted."""

    @classmethod
    def setUpClass(cls):
        cls.iso = _load("isotope_fraction_r7b_plateau", ISOTOPE)
        cls.res = cls.iso.fit_bin(*_separated_input())

    def test_separated_isotopes_with_a_vanishing_background_get_a_valid_interval(self):
        res = self.res
        self.assertEqual(res["fit_outcome"], "covariance-warning")
        self.assertIs(res["identified"], True, res)
        for name in ("A", "B"):
            f = res["fractions"][name]
            lo, hi = f["profile_interval_68"]
            self.assertLessEqual(lo, f["value"])
            self.assertLessEqual(f["value"], hi)
            self.assertAlmostEqual(self.iso._uncertainty(f), 0.5 * (hi - lo), delta=1e-12)

    def test_profile_at_zero_fraction_matches_a_many_start_minimum(self):
        # oracle: the profile -ln L at f_A = 0, minimized from 30 random starts, equals the scan's value there
        d, t, g, bkg = _separated_input()
        m, mc = [t["A"], t["B"], bkg["flat"]], [g["A"], g["B"], max(sum(bkg["flat"]), 1e-300)]
        y = [self.res["yields"][k] for k in ("A", "B", "flat")]
        nll, point = self.iso._profile_point(d, m, mc, 2, 0)
        f_hat = nll(point(y))
        rng = random.Random(3)
        best = min(self.iso._simplex_fit(lambda z: nll([0.0] + list(z)),
                                         [rng.uniform(1, 3000), rng.uniform(0, 3000)]).fval for _ in range(30))
        scan = self.res["identifiability"]["scans"]["A"]
        self.assertEqual(scan["grid"][0], 0.0)
        self.assertAlmostEqual(scan["dnll"][0], best - f_hat, delta=1e-3)
        self.assertGreater(scan["dnll"][0], 0.5)

    def test_one_isotope_config_has_no_scan_and_no_interval(self):
        # a single isotope's fraction is 1 by definition: nothing to scan, never a profile interval
        d, t, g, bkg = _separated_input()
        res = self.iso.fit_bin([float(x) for x in t["A"]], {"A": t["A"]}, {"A": 1000}, bkg)
        f = res["fractions"]["A"]
        self.assertEqual(f["value"], 1.0)
        self.assertNotIn("profile_interval_68", f)
        self.assertIsNot(res.get("identified"), True)
        self.assertEqual(self.iso._uncertainty(f), 0.0)

    def test_a_scan_whose_inner_fits_miss_the_profile_is_inconclusive(self):
        # inject inner fits that stop 1 above the profile: the lowest profile point then lies above the best fit, so
        # the scan is inconclusive and the Hessian error is kept (no interval)
        plain = self.iso._simplex_fit

        def short(g, start):
            r = plain(g, start)
            return SimpleNamespace(ok=r.ok, x=r.x, fval=r.fval + 1.0)
        with mock.patch.object(self.iso, "_simplex_fit", short):
            res = self.iso.fit_bin(*_separated_input())
        self.assertIsNone(res["identified"], res)
        for name in ("A", "B"):
            self.assertIsNone(res["identifiability"]["scans"][name]["identified"])
            self.assertNotIn("profile_interval_68", res["fractions"][name])
            self.assertAlmostEqual(res["fractions"][name]["value"], self.res["fractions"][name]["value"], delta=1e-9)

    def test_an_interval_that_does_not_contain_the_fraction_is_inconclusive(self):
        with mock.patch.object(self.iso, "_profile_interval", lambda *a, **k: ([0.9, 0.95], None)):
            res = self.iso.fit_bin(*_separated_input())
        self.assertIsNone(res["identified"], res)
        self.assertNotIn("profile_interval_68", res["fractions"]["A"])

    def test_negative_or_inverted_uncertainties_are_never_written(self):
        for bad in ({"error": -0.1}, {"error": float("nan")}, {"error": None, "profile_interval_68": [0.6, 0.4]}):
            with self.assertRaises(ValueError):
                self.iso._uncertainty(dict(bad, value=0.5))


# The 68.27% profile intervals below come from an independent minimization (R7b step-8 re-review B1, probe fine.py):
# the profile -ln L of f_A in the natural yields y_A = f S, y_B = (1 - f) S (and a background >= 0), minimized by
# scipy L-BFGS-B from three starts then Nelder-Mead on a 201-point grid in f, each end by brentq on that profile.
# Neither the scan, its inner fit, nor its fraction parametrization is used. FORK's Hessian error for the separated
# input, 0.0283, agrees with the half-width.
ORACLE_SEPARATED_68 = (0.47171, 0.52829)
ORACLE_PURE_A_LOWER_68 = 0.99321


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py fit needs numpy")
class ProfileIntervalEnds(unittest.TestCase):
    """Fixed in R7b (step-8 re-review B1): the interval's ends were interpolated linearly in Delta(-ln L) between the
    0.05 grid points; near the minimum the profile is convex, so each end landed too close to the best fit ([0.484,
    0.516] for the separated input, 43% too narrow; a lower end of 0.99755 for pure A, 2.8 times too narrow). Now each
    end is located on the profile by bisection between the bracketing grid points."""

    @classmethod
    def setUpClass(cls):
        cls.iso = _load("isotope_fraction_r7b_ends", ISOTOPE)
        cls.sep = cls.iso.fit_bin(*_separated_input())
        a, b = _separated_input()[1]["A"], _separated_input()[1]["B"]
        cls.pure = cls.iso.fit_bin([float(x) for x in a], {"A": a, "B": b}, {"A": 1000, "B": 1000}, {})

    def test_separated_input_matches_the_independent_profile_interval(self):
        lo, hi = self.sep["fractions"]["A"]["profile_interval_68"]
        self.assertAlmostEqual(lo, ORACLE_SEPARATED_68[0], delta=1e-3)
        self.assertAlmostEqual(hi, ORACLE_SEPARATED_68[1], delta=1e-3)
        self.assertAlmostEqual(self.iso._uncertainty(self.sep["fractions"]["A"]), 0.0283, delta=1e-3)

    def test_fraction_at_its_boundary_matches_the_independent_lower_end(self):
        self.assertEqual(self.pure["fit_outcome"], "converged-at-boundary")
        lo, hi = self.pure["fractions"]["A"]["profile_interval_68"]
        self.assertAlmostEqual(lo, ORACLE_PURE_A_LOWER_68, delta=1e-3)
        self.assertEqual(hi, 1.0)

    def test_the_ends_lie_where_an_independent_minimizer_finds_a_rise_of_one_half(self):
        # independent of the scan: scipy minimizes -ln L in the natural yields at each reported end and at the best
        # fit; the profile there must rise by 0.5 (the ends are located to 1e-5 in f)
        try:
            from scipy.optimize import minimize
        except ImportError:
            self.skipTest("the independent minimizer needs scipy")
        d, t, g, bkg = _separated_input()
        m, mc = [t["A"], t["B"], bkg["flat"]], [g["A"], g["B"], float(sum(bkg["flat"]))]
        tot = sum(d)

        def nll(f, z):
            return -tf._ll_bb(d, m, mc, [max(v, 1e-9) for v in (f * z[0], (1 - f) * z[0], z[1])])

        def prof(f):
            return min(minimize(lambda z: nll(f, z), z0, method="L-BFGS-B",
                                bounds=[(1e-6, 10 * tot), (0.0, 10 * tot)]).fun
                       for z0 in ([tot, 1.0], [0.8 * tot, 0.1 * tot], [1.2 * tot, 0.0]))
        base = min(prof(f) for f in (0.499, 0.5, 0.501))
        for end in self.sep["fractions"]["A"]["profile_interval_68"]:
            self.assertAlmostEqual(prof(end) - base, 0.5, delta=0.01)

    def test_an_interval_end_that_cannot_be_located_is_inconclusive(self):
        with mock.patch.object(self.iso, "_profile_crossing", lambda *a, **k: None):
            res = self.iso.fit_bin(*_separated_input())
        self.assertIsNone(res["identified"], res)
        self.assertNotIn("profile_interval_68", res["fractions"]["A"])
        self.assertIn("locating the", res["identifiability"]["scans"]["A"]["note"])


_ISO_CACHE: dict = {}


def _isotope_degenerate():
    if "out" in _ISO_CACHE:
        return _ISO_CACHE["out"]
    mod = _load("isotope_fraction_r7a", ISOTOPE)
    cfg = json.loads(ISOTOPE_CONFIG.read_text())
    cfg["isotopes"] = [{"name": "A", "mass_gev": 8.39}, {"name": "B", "mass_gev": 8.39}]
    cfg.pop("nuisances")
    t = mod.build_templates(dict(cfg, mc_events_per_isotope=200000), seed=99)
    bins = [[round(0.05 * (a + b)) for a, b in zip(row["A"], row["B"])] for row in t["templates"]]
    with tempfile.TemporaryDirectory() as d:
        c, dd = Path(d) / "c.json", Path(d) / "d.json"
        c.write_text(json.dumps(cfg))
        dd.write_text(json.dumps({"bins": bins}))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mod.main(["fit", "--config", str(c), "--data", str(dd), "--seed", "3", "--no-nuisances",
                      "--boundary-toys", "0"])  # reads only profile_interval_68; the toy route is tested in test_isotope_fraction_boundary
    _ISO_CACHE["out"] = json.loads(buf.getvalue())
    return _ISO_CACHE["out"]


class MultipleMinima(unittest.TestCase):
    """The SFA-2026-063 trapped start: toy (5e5 events, rate 1e-2, seed 4) of tests/core/test_stats_bb_fit_maximum."""

    @classmethod
    def setUpClass(cls):
        cls.O = _load("bb_fit_maximum_oracle_r7a", ORACLE_FILE)
        cls.doc = cls.O.toy_bin(5e5, 1e-2, 4)
        cls.oracle = cls.O.oracle_scan(cls.doc)
        cls.sigma = 0.5 * (cls.oracle[3] - cls.oracle[2])

    def test_template_fit_three_starts(self):
        bb = tf.bb_fit(copy.deepcopy(self.doc))["barlow_beeston"]
        r = bb["wrong"]["yield"] / (bb["wrong"]["yield"] + bb["right"]["yield"])
        self.assertLess(abs(r - self.oracle[0]), 0.35 * self.sigma)

    def test_isotope_fraction_uses_the_three_starts(self):
        # fixed in R7a: isotope_fraction.fit_bin started the Barlow-Beeston fit once from the naive point and stopped
        # 4.2 sigma below the maximum with outcome covariance-warning and status ok
        iso = _load("isotope_fraction_r7a_mm", ISOTOPE)
        names = list(self.doc["templates"])
        gen = self.doc.get("mc_events") or {n: sum(self.doc["templates"][n]) for n in names}
        res = iso.fit_bin([float(v) for v in self.doc["data"]], self.doc["templates"], gen, {})
        y = res["yields"]
        r = y["wrong"] / (y["right"] + y["wrong"])
        self.assertLess(abs(r - self.oracle[0]), 0.35 * self.sigma, (r, self.oracle[0], self.sigma))


class NearSingularCovariance(unittest.TestCase):
    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_unresolved_smallest_eigenvalue_gives_a_finite_lower_bound(self):
        # step-8 review N8: three measurements correlated at 1 - 1e-15 pass Cholesky, but the smallest eigenvalue of the
        # correlation matrix is below double-precision resolution: a finite lower bound, flagged, never inf in JSON
        cm = _load("combine_measurements_r7b_n8", ROOT / "skills" / "hep-statistics" / "scripts" / "combine_measurements.py")
        c = [[1.0 if i == j else 1 - 1e-15 for j in range(3)] for i in range(3)]
        info = cm.conditioning(c)
        self.assertTrue(math.isfinite(info["condition_number"]))
        self.assertIs(info["lower_bound"], True)
        self.assertIs(info["near_singular"], True)
        self.assertIn("at least", cm.conditioning_warning(info))
        self.assertNotIn("lower_bound", cm.conditioning([[1.0, 0.5], [0.5, 1.0]]))

    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_exactly_singular_is_refused(self):
        r = _combine(1.0)
        self.assertEqual(r["status"], "refused")

    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_E1_near_singular_carries_a_warning(self):
        # fixed in R7b (R7a's escape E1): the correlation matrix [[1, rho], [rho, 1]] has eigenvalues 1 +- rho, so its
        # condition number is (1 + rho) / (1 - rho) (oracle); above 1e10 the combination is warned, not regularized
        rho = 1.0 - 1e-12
        r = _combine(rho)
        self.assertEqual(r["status"], "combined")
        # the verdict first (read with .get, so a parent without the guard fails by assertion, not by a missing key)
        self.assertEqual(len(r.get("warnings", [])), 1, r)
        self.assertIn("near-singular", r["warnings"][0])
        info = r["joint_covariance_conditioning"]
        self.assertTrue(info["near_singular"])
        self.assertAlmostEqual(info["condition_number"] / ((1 + rho) / (1 - rho)), 1.0, delta=1e-3)
        r = _combine(0.5)
        self.assertAlmostEqual(r["joint_covariance_conditioning"]["condition_number"], 3.0, places=9)
        self.assertNotIn("warnings", r)

    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_E1_ledger_item_and_one_warning_from_the_cli(self):
        import combine_measurements as cm
        doc = _combine_doc(1.0 - 1e-12)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps(doc))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cm.main([str(p)])
        out = json.loads(buf.getvalue())
        self.assertEqual((code, out["status"]), (0, "combined"))
        self.assertEqual(len(out.get("warnings", [])), 1, out)
        self.assertTrue(out["warnings"][0].startswith("joint-covariance-conditioning: "))
        items = [i for i in out["assumption_ledger"] if i["name"] == "joint-covariance-conditioning"]
        self.assertEqual(len(items), 1, out["assumption_ledger"])
        self.assertEqual((items[0]["result"], items[0]["action"]), ("fail", "warned"))

    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_conditioning_is_invariant_under_a_change_of_units(self):
        # metamorphic (R7b): values times c and the covariance times c^2 leave the condition number of the
        # correlation matrix, and so the verdict, unchanged
        import combine_measurements as cm
        # tolerance: the smallest eigenvalue 1e-12 of the near-singular case carries a rounding error of about
        # eps / 1e-12 = 2e-4 relative after the rescaling; 1e-9 for rho = 0.5
        for rho, tol in ((0.5, 1e-9), (1.0 - 1e-12, 1e-3)):
            base = cm.combine(_combine_doc(rho))["joint_covariance_conditioning"]
            doc = _combine_doc(rho)
            c = 1e-6
            for ds in doc["datasets"]:
                ds["values"] = [v * c for v in ds["values"]]
            doc["joint_covariance"] = [[v * c * c for v in row] for row in doc["joint_covariance"]]
            scaled = cm.combine(doc)["joint_covariance_conditioning"]
            self.assertEqual(scaled["near_singular"], base["near_singular"])
            self.assertAlmostEqual(scaled["condition_number"] / base["condition_number"], 1.0, delta=tol)

    @unittest.skipUnless(HAVE_NUMPY, "covariance_fit.py needs numpy")
    def test_covariance_fit_flags_near_singular(self):
        try:
            import numpy as np
            import covariance_fit as cf
        except ImportError:
            self.skipTest("covariance_fit.py needs numpy and scipy")
        ev = np.array([1.0, 0.5, 0.2, 1e-11])
        q = np.linalg.qr(np.random.default_rng(4).standard_normal((4, 4)))[0]
        r = cf.fit(np.array([1.0, 1.1, 0.9, 1.05]), q @ np.diag(ev) @ q.T, "constant")
        self.assertTrue(r["covariance"]["near_singular"])


def _combine(rho):
    import combine_measurements as cm
    return cm.combine(_combine_doc(rho))


def _combine_doc(rho):
    obs = {"quantity": "differential-cross-section", "variables": [{"name": "x", "unit": "1", "edges": [-1.0, -0.5]}],
           "phase_space": {"definition": "synthetic", "fiducial": False}, "level": "parton", "frame": "rest",
           "normalization": {"kind": "integrated-luminosity", "value": "not-applicable"},
           "bin_semantics": "bin-averaged", "unit": "pb", "conventions": {"energy_variable": "sqrt_s"}}
    ds = [{"id": i, "observable": obs, "covariance": "present", "auxiliary": [], "uncertainties": [], "values": [v]}
          for i, v in (("alpha:A", 10.0), ("beta:B", 10.5))]
    assume = {"justification": "synthetic test assumption", "scope": "this test only"}
    return {"datasets": ds, "correlations": [{"between": ["alpha:A", "beta:B"], "assumption": assume,
                                              "source": "alpha:norm"}],
            "joint_covariance": [[1.0, rho], [rho, 1.0]]}


class ExtremePValues(unittest.TestCase):
    def test_exact_poisson_tail_below_1e_15(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ll.main(["profile-significance", "--n", "100", "--b", "10", "--sigma-b", "0", "--toys", "100",
                            "--seed", "1"])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        terms = [-10.0 + k * math.log(10.0) - math.lgamma(k + 1) for k in range(100, 600)]
        top = max(terms)
        log_p = top + math.log(math.fsum(math.exp(t - top) for t in terms))      # oracle: 5.3986e-63
        self.assertAlmostEqual(out["log_p_value_exact_poisson"], log_p, delta=1e-9 * abs(log_p))
        self.assertGreater(out["p_value_exact_poisson"], 0.0)
        # the asymptotic value is far outside the toys' reach: not established, never silently ok
        self.assertEqual(out["asymptotic_calibration"]["verdict"], "unresolved")
        self.assertIsNone(out["p_value_toys"])



def _run_main(main, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(argv)
    return code, json.loads(buf.getvalue())


def _need_scipy(scipy_case):
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        scipy_case.skipTest("needs numpy and scipy")


class MultipleMinimaFromOneStart(unittest.TestCase):
    """R7a's not-exercised risks, exercised in R7b: single-start fits of covariance_fit.py and calorimeter_resolution.py."""

    def _wave(self, start, sigma=0.1, bounds=None, multistart=None):
        _need_scipy(self)
        import covariance_fit as cf
        import random
        rng = random.Random(2)
        x = [0.5 * k for k in range(1, 21)]
        y = [math.sin(1.3 * v) + sigma * rng.gauss(0, 1) for v in x]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "plug.py").write_text("import numpy as np\n\ndef wave(th, x):\n    return np.sin(th[0] * "
                                             "np.asarray(x))\n", encoding="utf-8")
            doc = {"model": "plugin", "model_options": {"plugin": {"path": "plug.py", "function": "wave", "n_params": 1}},
                   "x": x, "y": y, "cov": [[sigma ** 2 if i == j else 0.0 for j in range(20)] for i in range(20)],
                   "start": [start]}
            if bounds is not None:
                doc["bounds"] = bounds
            if multistart is not None:
                doc["multistart"] = multistart
            return cf.fit_datasets(doc, allow_plugin=True, base_dir=Path(d))

    def test_plugin_fit_from_the_global_basin(self):
        r = self._wave(1.3)
        self.assertAlmostEqual(r["theta"][0], 1.3, delta=0.01)
        self.assertLess(r["chi2"], 40.0)
        # a good fit is not warned as trapped; with open bounds it carries only the single-start note (FIX-MULTISTART)
        self.assertFalse(any("local minimum" in w for w in r.get("warnings", [])), r.get("warnings"))
        self.assertEqual([w for w in r["warnings"] if w.startswith("single start, open bounds")], r["warnings"])

    def test_E3_badly_fitting_trap_is_warned(self):
        # caught in the R7b rework (escape E3, option b, step-8 review N1): from start 2.5 the fit stops at a = 3.37
        # (chi2 about 2023, p 0) instead of the global minimum a = 1.30 (chi2 about 25.4, the oracle of the start 1.3);
        # a nonlinear model fitted from one start with p < 1e-3 now carries a warning
        r = self._wave(2.5)
        self.assertGreater(abs(r["theta"][0] - 1.3), 0.5)
        self.assertLess(r["p_value"], 1e-3)
        self.assertTrue(any("local minimum" in w for w in r.get("warnings", [])), r)

    def _wave_from_samples(self, start, hotelling_p):
        # the same wave fit with a covariance estimated from 400 replicas (fit --covariance-from-samples); the
        # Hotelling p-value it reports is replaced by hotelling_p, so the reported p and fit()'s chi2 p disagree
        _need_scipy(self)
        import covariance_fit as cf
        import numpy as np
        rng = np.random.default_rng(5)
        x = [0.5 * k for k in range(1, 21)]
        y = [math.sin(1.3 * v) for v in x]                   # the noiseless curve: the global minimum is a = 1.3
        samples = (np.array([math.sin(1.3 * v) for v in x]) + 0.1 * rng.standard_normal((400, 20))).tolist()
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "plug.py").write_text("import numpy as np\n\ndef wave(th, x):\n    return np.sin(th[0] * "
                                             "np.asarray(x))\n", encoding="utf-8")
            (Path(d) / "app.json").write_text(json.dumps({"declarations": [
                {"name": "data-independent-of-samples", "justification": "SYNTHETIC replicas, independent draws"}]}))
            doc = {"model": "plugin", "model_options": {"plugin": {"path": "plug.py", "function": "wave", "n_params": 1}},
                   "x": x, "y": y, "cov_samples": samples, "start": [start]}
            (Path(d) / "in.json").write_text(json.dumps(doc))
            buf = io.StringIO()
            with mock.patch("core.stats.sample_covariance.hotelling_sf", lambda *a: hotelling_p), \
                    contextlib.redirect_stdout(buf):
                cf.main(["fit", "--input", str(Path(d) / "in.json"), "--covariance-from-samples", "400",
                         "--allow-plugin", "--applicability", str(Path(d) / "app.json")])
        return json.loads(buf.getvalue())

    def test_trap_warning_judges_the_reported_hotelling_p(self):
        # fixed in R7b (step-8 re-review N2): with a sample covariance the reported p_value is the Hotelling value,
        # and the single-start warning is now judged on it, not on fit()'s chi2 p-value with the uncorrected S
        trapped = self._wave_from_samples(2.5, 0.5)          # chi2 p about 0, reported p 0.5: no warning
        self.assertEqual(trapped["p_value"], 0.5)
        self.assertFalse(any("local minimum" in w for w in trapped.get("warnings", [])), trapped.get("warnings"))
        good = self._wave_from_samples(1.3, 1e-6)            # chi2 p large, reported p 1e-6: warned, quoting it
        self.assertEqual(good["p_value"], 1e-6)
        self.assertTrue(any("local minimum" in w and "p = 1e-06" in w for w in good.get("warnings", [])),
                        good.get("warnings"))

    def test_poor_fit_of_a_linear_model_is_not_warned_as_trapped(self):
        # a linear model has one minimum: a poor fit there is the model, not the start (no trap warning)
        _need_scipy(self)
        import covariance_fit as cf
        y = [0.0, 3.0, 0.0, 3.0, 0.0, 3.0]
        r = cf.fit(y, [[0.01 if i == j else 0.0 for j in range(6)] for i in range(6)], "line")
        self.assertLess(r["p_value"], 1e-3)
        self.assertNotIn("warnings", r)

    def test_e3b_acceptable_local_minimum_is_not_a_silent_ok(self):
        # fixed in FIX-MULTISTART (R7b escape E3b, user decision 2026-12-10, option (a)): with sigma 1.5 the start 3.0
        # stops at a = 3.06 (chi2 33.9, p 0.019), 8.5 above the global minimum (a = 1.31, chi2 25.4, the oracle of the
        # start 1.3). Wanted a warning, a failure or the global minimum: with open bounds it is now warned (single
        # start), with finite bounds the multistart reaches the global minimum
        r = self._wave(3.0, sigma=1.5)
        self.assertTrue(r.get("warnings") or r.get("status") not in (None, "ok")
                        or abs(r["theta"][0] - 1.3) < 0.02, r)
        self.assertEqual(r.get("multistart", {}).get("reason"), "open-bounds")
        r = self._wave(3.0, sigma=1.5, bounds=[[0.1, 5.0]])
        self.assertTrue(abs(r["theta"][0] - 1.3) < 0.02, r)

    def test_multistart_reaches_the_global_minimum_of_e3_and_e3b(self):
        # the oracle: the global chi2 minimum of sin(a x) (start 1.3: a = 1.30 with sigma 0.1, 1.31 with sigma 1.5,
        # chi2 25.4 in both); E3 (start 2.5) and E3b (start 3.0) reach it from inside the box [0.1, 5]
        for start, sigma in ((2.5, 0.1), (3.0, 1.5)):
            oracle = self._wave(1.3, sigma=sigma, multistart=False)
            r = self._wave(start, sigma=sigma, bounds=[[0.1, 5.0]])
            self.assertGreaterEqual(r["theta"][0], 1.295)
            self.assertLessEqual(r["theta"][0], 1.31)
            self.assertAlmostEqual(r["theta"][0], oracle["theta"][0], delta=1e-4)
            self.assertAlmostEqual(r["chi2"], 25.4, delta=0.05)
            self.assertAlmostEqual(r["chi2"], oracle["chi2"], delta=1e-6)
            ms = r["multistart"]
            self.assertTrue(ms["ran"])
            self.assertEqual(ms["n_starts"], 16)          # max(2d, 16), d = 1
            self.assertTrue(ms["user_start_included"])
            self.assertGreaterEqual(ms["n_converged"], 1)
            self.assertGreaterEqual(ms["distinct_minima"], 2)   # the trap and the global minimum are both found
            self.assertIn("multimodal", ms["flags"])
            self.assertTrue(ms["user_start"]["converged"])
            self.assertFalse(ms["user_start"]["reported"])     # the user start's minimum lies above the global one
            self.assertGreater(ms["user_start"]["delta_chi2"], 5.0)
            self.assertEqual(ms["seed"], 20261210)
            self.assertNotIn("warnings", r)

    def test_e3b_multistart_matches_an_independent_brute_force_minimum(self):
        # independent oracle (third-party: scipy.optimize.brute): the chi2 of sin(a x) written here with NumPy, not
        # through covariance_fit, minimized on a 491-point grid over the box [0.1, 5] with a Nelder-Mead polish; the
        # E3b input (sigma 1.5, start 3.0, finite bounds) must reach that minimum (a = 1.3056, chi2 25.41)
        _need_scipy(self)
        import numpy as np
        from scipy import optimize
        import random
        rng = random.Random(2)
        x = np.array([0.5 * k for k in range(1, 21)])
        y = np.array([math.sin(1.3 * v) + 1.5 * rng.gauss(0, 1) for v in x])

        def chi2(a):
            return float(np.sum((y - np.sin(float(np.ravel(a)[0]) * x)) ** 2) / 1.5 ** 2)
        a_star = float(np.ravel(optimize.brute(chi2, [(0.1, 5.0)], Ns=491, finish=optimize.fmin))[0])
        r = self._wave(3.0, sigma=1.5, bounds=[[0.1, 5.0]])
        self.assertAlmostEqual(r["theta"][0], a_star, delta=1e-4)
        self.assertAlmostEqual(r["chi2"], chi2(a_star), delta=1e-5)

    def test_multistart_keeps_the_user_start_when_it_is_already_global(self):
        single = self._wave(1.3, sigma=1.5, bounds=[[0.1, 5.0]], multistart=False)
        r = self._wave(1.3, sigma=1.5, bounds=[[0.1, 5.0]])
        self.assertTrue(r["multistart"]["user_start"]["reported"])
        self.assertEqual(r["theta"], single["theta"])      # identical numbers: the user start's minimum is kept
        self.assertEqual(r["chi2"], single["chi2"])

    def test_poor_fit_after_multistart_is_still_warned(self):
        # review r1 N1: with the box [2, 5] (the global minimum a = 1.30 lies outside) the E3 input (sigma 0.1, start
        # 2.5) ends at a = 2.10 with p about 0 after 16 starts; it must carry the poor-fit warning (section 7.4)
        r = self._wave(2.5, bounds=[[2.0, 5.0]])
        self.assertTrue(r["multistart"]["ran"])
        self.assertLess(r["p_value"], 1e-3)
        self.assertTrue(any("fits poorly after 16 starts" in w for w in r.get("warnings", [])), r.get("warnings"))
        good = self._wave(2.5, bounds=[[0.1, 5.0]])     # the global minimum, p 0.15: no warning
        self.assertNotIn("warnings", good)

    def test_user_start_delta_is_measured_from_the_lowest_minimum(self):
        # review r1 N4: user_start.delta_chi2 is relative to the lowest basin and never negative
        for start, sigma in ((1.3, 1.5), (3.0, 1.5), (2.5, 0.1)):
            ms = self._wave(start, sigma=sigma, bounds=[[0.1, 5.0]])["multistart"]
            self.assertEqual(ms["basins"][0]["delta_chi2"], 0.0)
            self.assertGreaterEqual(ms["user_start"]["delta_chi2"], 0.0)

    def test_plain_form_opt_out_is_recorded(self):
        # review r1 N5: the plain form is always one start; "multistart": false records the reason opted-out
        _need_scipy(self)
        import covariance_fit as cf
        x = [0.5 * k for k in range(10)]
        w = [math.exp(-0.7 * v) for v in x]
        cov = [[1e-6 if i == j else 0.0 for j in range(10)] for i in range(10)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "e.json"
            p.write_text(json.dumps({"model": "exponential-normalized", "x": x, "y": [v / sum(w) for v in w],
                                     "cov": cov, "start": [0.5], "multistart": False}))
            code, out = _run_main(cf.main, ["fit", "--input", str(p)])
        self.assertEqual(code, 0, out)
        self.assertEqual(out["multistart"]["reason"], "opted-out")
        self.assertTrue(any(w.startswith("single start, multistart off") for w in out["warnings"]), out["warnings"])

    def test_multistart_is_deterministic(self):
        a = self._wave(3.0, sigma=1.5, bounds=[[0.1, 5.0]])
        b = self._wave(3.0, sigma=1.5, bounds=[[0.1, 5.0]])
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_opt_out_reproduces_the_single_start_fit_with_a_warning(self):
        # "multistart": false gives the single-start numbers (the trap a = 3.06 of E3b) with a single-start warning
        r = self._wave(3.0, sigma=1.5, bounds=[[0.1, 5.0]], multistart=False)
        self.assertAlmostEqual(r["theta"][0], 3.06, delta=0.01)
        self.assertAlmostEqual(r["chi2"], 33.9, delta=0.05)
        self.assertEqual(r["multistart"], {"ran": False, "n_starts": 1, "reason": "opted-out"})
        self.assertTrue(any(w.startswith("single start, multistart off") for w in r["warnings"]), r["warnings"])
        with self.assertRaises(Exception):
            self._wave(3.0, sigma=1.5, bounds=[[0.1, 5.0]], multistart="no")

    def test_half_open_box_keeps_one_start_and_warns(self):
        r = self._wave(3.0, sigma=1.5, bounds=[[0.1, None]])
        self.assertAlmostEqual(r["theta"][0], 3.06, delta=0.01)
        self.assertEqual(r["multistart"]["reason"], "open-bounds")
        self.assertTrue(any(w.startswith("single start, open bounds") for w in r["warnings"]), r["warnings"])

    def test_plain_fit_of_a_nonlinear_model_warns_single_start(self):
        # the plain form (no datasets keys) takes no bounds: always one start, warned (FIX-MULTISTART)
        _need_scipy(self)
        import covariance_fit as cf
        x = [0.5 * k for k in range(10)]
        w = [math.exp(-0.7 * v) for v in x]
        y = [v / sum(w) for v in w]
        r = cf.fit(y, [[1e-6 if i == j else 0.0 for j in range(10)] for i in range(10)], "exponential-normalized",
                   x=x, start=[0.5])
        self.assertAlmostEqual(r["theta"][0], 0.7, delta=1e-3)
        self.assertEqual(r["multistart"], {"ran": False, "n_starts": 1, "reason": "open-bounds"})
        self.assertTrue(any(w.startswith("single start, open bounds") for w in r["warnings"]), r["warnings"])

    def test_multistart_from_the_command_line(self):
        # the CLI (fit --allow-plugin) with a bounded broken power law from a far break: multistart reaches the
        # break of the single start from the near break (2.323), and the record is JSON
        _need_scipy(self)
        import covariance_fit as cf
        import random
        x = [1.5 * 1.3 ** k for k in range(16)]

        def flux(v):
            u = math.log(v) - math.log(10.0)
            h = max(u, 0.0)
            return math.exp(2.0 - 2.0 * (u - h) - 3.0 * h)
        rng = random.Random(5)
        y = [flux(v) * (1 + 0.03 * rng.gauss(0, 1)) for v in x]
        cov = [[(0.03 * flux(x[i])) ** 2 if i == j else 0.0 for j in range(16)] for i in range(16)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "b.json"
            p.write_text(json.dumps({"model": "broken-power-law", "x": x, "y": y, "cov": cov,
                                     "start": [2.0, 2.0, 3.0, math.log(40.0)],
                                     "bounds": [[0.0, 4.0], [1.0, 4.0], [1.0, 4.0], [0.0, math.log(50.0)]]}))
            code, out = _run_main(cf.main, ["fit", "--input", str(p)])
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["theta"][3], 2.323, delta=0.01)
        self.assertTrue(out["multistart"]["ran"])
        self.assertEqual(out["multistart"]["n_starts"], 16)

    def test_linear_models_are_unchanged(self):
        # one minimum: no multistart block and no single-start warning, in the plain and the bounded datasets forms
        _need_scipy(self)
        import covariance_fit as cf
        y = [1.0, 2.1, 2.9, 4.2, 5.0]
        cov = [[0.04 if i == j else 0.0 for j in range(5)] for i in range(5)]
        r = cf.fit(y, cov, "line")
        self.assertNotIn("multistart", r)
        self.assertNotIn("warnings", r)
        r = cf.fit_datasets({"model": "line", "y": y, "cov": cov, "start": [0.0, 1.0],
                             "bounds": [[-5.0, 5.0], [-5.0, 5.0]]})
        self.assertNotIn("multistart", r)
        self.assertNotIn("warnings", r)

    def test_broken_power_law_from_a_far_break_is_refused_or_right(self):
        # from a break start 4 times too high the fit is refused (0.93.0: it stops on a flat direction, exit 1) or ends
        # at the minimum that the near start finds (0.94.0); it never gives another point as a result
        _need_scipy(self)
        import covariance_fit as cf
        import random
        x = [1.5 * 1.3 ** k for k in range(16)]

        def flux(v):
            u = math.log(v) - math.log(10.0)
            h = max(u, 0.0)
            return math.exp(2.0 - 2.0 * (u - h) - 3.0 * h)
        rng = random.Random(5)
        y = [flux(v) * (1 + 0.03 * rng.gauss(0, 1)) for v in x]
        cov = [[(0.03 * flux(x[i])) ** 2 if i == j else 0.0 for j in range(16)] for i in range(16)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "b.json"
            ends = {}
            for name, position in (("near", 2.0), ("far", 40.0)):
                p.write_text(json.dumps({"model": "broken-power-law", "x": x, "y": y, "cov": cov,
                                         "start": [2.0, 2.0, 3.0, math.log(position)]}))
                code, out = _run_main(cf.main, ["fit", "--input", str(p)])
                if name == "far" and code == 1:
                    continue
                self.assertEqual(code, 0, out)
                ends[name] = out
            for out in ends.values():
                self.assertAlmostEqual(out["theta"][3], 2.323, delta=0.01)
                self.assertAlmostEqual(out["chi2"], ends["near"]["chi2"], delta=1e-4)
                for got, want, error in zip(out["theta"], ends["near"]["theta"], ends["near"]["theta_errors"]):
                    self.assertAlmostEqual(got, want, delta=0.01 * error)

    def test_calorimeter_shape_fit_keeps_the_fit_warnings(self):
        # fixed in R7b: _minimize dropped FitResult.warnings, so a converged fit with an ill-conditioned Hessian
        # (correlation 0.95 at |f| = 1e7, R7a's changed-verdict table) carried no warning
        cal = _load("calorimeter_resolution_r7b", ROOT / "skills" / "hep-detector" / "scripts" / "calorimeter_resolution.py")

        class Problem:
            def penalized(self, p, fixed):
                return 1e7 + (p["a"] ** 2 + p["b"] ** 2 + 2 * 0.95 * p["a"] * p["b"]) / 2
        r = cal._minimize(Problem(), ["a", "b"], {}, {"a": 0.3, "b": -0.2},
                          {"max_calls": 100000, "max_iter": 60, "edm_tol": 1e-5})
        self.assertTrue(r["converged"])
        self.assertEqual(r.get("warnings"), ["hessian_ill_conditioned"])


class HighToyFailureRate(unittest.TestCase):
    """Needs the toy harness (core/stats/toy_ensemble.py, R2): fixed in R7b."""

    def _ensemble(self, policy, fail_rate=0.2, n=400):
        from core.stats import toy_ensemble as te
        spec = te.EnsembleSpec(kind="plug-in", seed=1, n_toys=n, failure_policy=policy)

        def generate(rng, i):
            if rng.random() < fail_rate:
                raise te.ToyFailure("fit_failed")
            return rng.random()
        return te, te.run(spec, generate, lambda v, i: v)

    def test_coverage_warns_when_failures_exceed_the_binomial_error(self):
        te, res = self._ensemble("count-as-noncovering")
        cov = te.coverage(res, lambda v: v < 0.9, 0.9)
        self.assertGreater(cov["failed"] / cov["generated"], cov["standard_error_at_nominal"])
        self.assertEqual(len(cov.get("warnings", [])), 1, cov)
        te, res = self._ensemble("count-as-noncovering", fail_rate=0.0)
        self.assertNotIn("warnings", te.coverage(res, lambda v: v < 0.9, 0.9))

    def test_gate_pass_that_relies_on_failures_counted_as_covering_is_warned(self):
        # true coverage 0.9 (oracle: v ~ U(0, 1), covered when v < 0.9); with 20% failures counted as covering the
        # headline is about 0.92 and the gate passes; with them counted as not covering it is about 0.72
        te, res = self._ensemble("count-as-covering")
        cov = te.coverage(res, lambda v: v < 0.9, 0.9)
        gate = te.coverage_gate(cov, 0.01)
        self.assertEqual(gate["verdict"], "pass")
        self.assertEqual(len(gate.get("warnings", [])), 1, gate)
        self.assertIn("counting the", gate["warnings"][0])
        te, res = self._ensemble("count-as-noncovering")
        self.assertNotIn("warnings", te.coverage_gate(te.coverage(res, lambda v: v < 0.9, 0.9), 0.01))

    def test_bb_toys_warn_when_many_toys_are_lost(self):
        # two-event templates: a third of the toys draw an empty template and are skipped
        r = tf.bb_toys({"data": [3, 2, 1], "templates": {"a": [1, 1, 0], "b": [0, 1, 1]},
                        "mc_events": {"a": 2, "b": 2}}, 60, 3)
        lost = r["toys_skipped_empty"] + r["toys_failed_fit"]
        self.assertGreater(lost / 60, math.sqrt(0.6827 * 0.3173 / r["toys_used"]))
        self.assertEqual(len(r.get("warnings", [])), 1, r)
        r = tf.bb_toys({"data": [100, 90, 80, 70, 60], "templates": {"a": [50, 120, 300, 120, 50],
                                                                     "c": [100, 90, 80, 70, 60]}}, 20, 3)
        self.assertEqual(r["toys_skipped_empty"] + r["toys_failed_fit"], 0)
        self.assertNotIn("warnings", r)

    def test_likelihood_limits_toy_failures_make_the_run_incomplete(self):
        # caught: any failed toy fit makes a likelihood_limits result incomplete (_fit_summary)
        log = ll.FitLog()
        self.assertEqual(ll._fit_summary(log, toys_run=10, toys_failed=3)["status"], "incomplete")


class SmallEffectiveSample(unittest.TestCase):
    def test_weighted_template_with_few_effective_entries_is_warned(self):
        # fixed in R7b: Kish (sum w)^2 / sum w^2 = 17^2 / 75 = 3.85 (oracle) for the weighted template
        r = tf.wbb_fit({"data": [30, 40, 25], "templates": {"s": {"sumw": [5, 8, 4], "sumw2": [20, 40, 15]},
                                                            "b": [100, 120, 90]}})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["artifact_fit_status"], "converged-with-warnings")
        self.assertAlmostEqual(r["small_effective_samples"]["s"], 17 ** 2 / 75, places=12)
        self.assertNotIn("b", r["small_effective_samples"])
        r = tf.wbb_fit({"data": [30, 40, 25], "templates": {"s": [50, 80, 40], "b": [100, 120, 90]}})
        self.assertNotIn("small_effective_samples", r)

    @unittest.skipUnless(HAVE_NUMPY, "efficiency.py weighted needs numpy")
    def test_weighted_efficiency_with_few_rare_events_warns(self):
        # caught: a Kish count of the rarer outcome below 10 warns and says so in the ledger
        eff = _load("efficiency_r7b", ROOT / "skills" / "hep-statistics" / "scripts" / "efficiency.py")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.json"
            p.write_text(json.dumps({"passed": [1, 0, 1, 1, 0, 1], "weights": [5.0, 0.1, 0.2, 0.3, 4.0, 0.2]}))
            code, out = _run_main(eff.main, ["weighted", "--input", str(p), "--n-boot", "200"])
        self.assertEqual(code, 0)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "rarer-outcome-effective-count")
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))


class FullyCorrelatedCopy(unittest.TestCase):
    """Adding a fully correlated copy (rho = 1) of a measurement: caught by the existing rules, pinned here."""

    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_copy_declared_with_rho_one_is_refused(self):
        r = _combine(1.0)
        self.assertEqual(r["status"], "refused")
        self.assertIn("positive definite", r["reason"])

    def test_same_measurement_twice_is_refused_by_the_plan(self):
        from contracts.comparison.combination import plan_combination
        doc = _combine_doc(0.0)
        a = doc["datasets"][0]
        plan = plan_combination([a, copy.deepcopy(a)], [])
        self.assertFalse(plan["combinable"])
        self.assertIn("combine.duplicate_id", {p["code"] for p in plan["problems"]})

    def test_shared_auxiliary_without_a_declared_correlation_is_refused(self):
        from contracts.comparison.combination import plan_combination
        doc = _combine_doc(0.0)
        for ds in doc["datasets"]:
            ds["auxiliary"] = ["lumi:run2"]
        plan = plan_combination(doc["datasets"], [])
        self.assertFalse(plan["combinable"])

    def test_likelihood_with_a_duplicated_auxiliary_constraint_is_an_error(self):
        mod = _load("model_spec_contract_r7b", ROOT / "tests" / "contracts" / "test_model_spec_contract.py")
        c = mod.card()
        c["constraints"].append(dict(c["constraints"][0], parameter="lumi_cr"))
        self.assertIn("stats.duplicate_auxiliary", mod.codes(mod.result(c)))


class AsymptoticOutsideItsDomain(unittest.TestCase):
    def _lee(self, cmd, b, observed, *extra):
        le = _load("look_elsewhere_r7b", ROOT / "skills" / "hep-statistics" / "scripts" / "look_elsewhere.py")
        doc = {"background": [b] * 10, "observed": observed,
               "scan": {"parameter": "mass", "grid": [2, 3, 4, 5, 6, 7], "bin_centers": list(range(10)),
                        "signal_shape": {"kind": "gaussian", "width": 0.6}}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lee.json"
            p.write_text(json.dumps(doc))
            return _run_main(le.main, [cmd, "--input", str(p), *extra])

    @unittest.skipUnless(HAVE_NUMPY, "look_elsewhere.py needs numpy")
    def test_low_count_local_p_is_warned(self):
        # fixed in R7b: two events where 0.15 are expected under the signal; the half-chi2 local p (about 1.2e-3) is
        # outside its domain (the exact Poisson tail of n >= 2 at about 0.15 expected is about 1e-2)
        for cmd, extra in (("local", ()), ("gross-vitells", ("--toys", "200", "--seed", "1"))):
            code, out = self._lee(cmd, 0.05, [0, 0, 0, 2, 0, 0, 0, 0, 0, 0], *extra)
            self.assertEqual(code, 0)
            self.assertEqual(len(out.get("warnings", [])), 1, cmd)
            self.assertIn("outside its domain", out["warnings"][0])
        code, out = self._lee("local", 100.0, [100, 95, 104, 130, 98, 101, 99, 102, 97, 100])
        self.assertNotIn("warnings", out)

    @unittest.skipUnless(HAVE_NUMPY, "look_elsewhere.py needs numpy")
    def test_scan_global_p_is_not_the_local_p(self):
        # caught (Davies): a scan's global p comes from toys and is never below the local p
        code, out = self._lee("brute", 100.0, [100, 95, 104, 130, 98, 101, 99, 102, 97, 100], "--toys", "200",
                              "--seed", "1")
        self.assertGreaterEqual(out["global"]["global_p"], out["global"]["local_p"])
        self.assertGreater(out["global"]["trials_factor"], 1.0)

    def test_low_count_shape_limit_without_calibration_is_incomplete(self):
        # caught (R6b): the asymptotic limit below the asymptotic-counts threshold without --toys is incomplete
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text(json.dumps({"bins": [{"n": 12, "b": 5.0, "s": 2.0}, {"n": 6, "b": 3.0, "s": 1.0}]}))
            code, out = _run_main(ll.main, ["shape-limit", "--input", str(p), "--seed", "1"])
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIn("calibration-not-done", out["incomplete_reasons"])


class BoundaryMinimumLedger(unittest.TestCase):
    """The boundary-minimum ledger item (plan section 3.7; moved from R7a to R7b)."""

    def _validate(self, items):
        from contracts.schema import Report
        from contracts.validate import _ledger_rules
        rep = Report()
        _ledger_rules({"assumption_ledger": items}, rep)
        return [f.code for f in rep.findings]

    def test_shape_limit_on_mu_zero_writes_the_item(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text(json.dumps({"bins": [{"n": 2, "b": 5.0, "s": 2.0}, {"n": 1, "b": 3.0, "s": 1.0}],
                                     "nuisances": [{"name": "bkg", "kind": "background_norm", "sigma": 0.1}]}))
            _, out = _run_main(ll.main, ["shape-limit", "--input", str(p), "--seed", "1"])
            items = [i for i in out["assumption_ledger"] if i["name"] == "boundary-minimum"]
            self.assertEqual(len(items), 1)
            it = items[0]
            self.assertEqual((it["source"], it["result"], it["action"], it["summary"]),
                             ("numerical-guard", "pass", "none", True))
            self.assertEqual(it["evidence"]["minima"], out["fit_diagnostics"]["observed"]["boundary_minima"])
            self.assertEqual(self._validate(out["assumption_ledger"]), [])
            p.write_text(json.dumps({"bins": [{"n": 12, "b": 5.0, "s": 2.0}, {"n": 6, "b": 3.0, "s": 1.0}],
                                     "nuisances": [{"name": "bkg", "kind": "background_norm", "sigma": 0.1}]}))
            _, out = _run_main(ll.main, ["shape-limit", "--input", str(p), "--seed", "1"])
        self.assertNotIn("boundary-minimum", {i["name"] for i in out["assumption_ledger"]})

    def test_covariance_fit_strict_bound_writes_the_item(self):
        _need_scipy(self)
        import covariance_fit as cf
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps({"model": "constant", "y": [-1.0, -0.5, -0.8], "cov": [[1, 0, 0], [0, 1, 0],
                                                                                          [0, 0, 1]],
                                     "bounds": [[0, None]], "start": [0.5]}))
            code, out = _run_main(cf.main, ["fit", "--input", str(p)])
        self.assertEqual(code, 0)
        self.assertEqual(out.get("boundary_minimum"), {"regime": "strict", "parameters": [0]})
        self.assertEqual(out["theta_errors"], [None])           # no Hessian error at a boundary minimum
        it = next(i for i in out["assumption_ledger"] if i["name"] == "boundary-minimum")
        self.assertEqual((it["source"], it["result"], it["summary"]), ("numerical-guard", "pass", True))
        self.assertEqual(self._validate(out["assumption_ledger"]), [])

    def test_guard_item_refuses_another_source(self):
        from core.stats import applicability
        from core.stats.fit_diagnostics import boundary_ledger_item
        ctx = applicability.Context({"method": "x", "conditions": []})
        self.assertIsNone(ctx.guard_item(None))
        self.assertIsNone(boundary_ledger_item(["mu"], {}))
        with self.assertRaises(ValueError):
            ctx.guard_item({"name": "boundary-minimum", "source": "user-declaration", "result": "pass",
                            "action": "none"})


class UnidentifiedPointEstimateKeys(unittest.TestCase):
    """R7a's verification-review follow-up: decorations the stats.unidentified_point_estimate rule missed."""

    def test_case_stacked_and_prefix_decorations_are_refused(self):
        from contracts.schema import Report
        from contracts.validate import _identifiability_rules
        for key in ("MU_HAT", "mu_hat_err", "mu_hat_error", "sigma_mu", "err_mu", "best_fit_mu", "Mu"):
            rep = Report()
            _identifiability_rules({"identified": False, "identifiability": {"method": "profile-scan"},
                                    "parameters_of_interest": ["mu"], "results": {key: 1.0}}, rep)
            self.assertIn("stats.unidentified_point_estimate", [f.code for f in rep.findings], key)
        for key in ("mu_up", "limit_mu", "mu_upper_95", "nu_hat"):
            rep = Report()
            _identifiability_rules({"identified": False, "identifiability": {"method": "profile-scan"},
                                    "parameters_of_interest": ["mu"], "results": {key: 1.0}}, rep)
            self.assertNotIn("stats.unidentified_point_estimate", [f.code for f in rep.findings], key)


if __name__ == "__main__":
    unittest.main()
