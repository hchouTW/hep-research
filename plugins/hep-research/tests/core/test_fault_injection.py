"""Fault injection on the existing tools (plan section 7.4; hep-statistics R7a, phase-1 acceptance of R7): the classes
that need no toy harness, boundary, degeneracy, non-positive-definite Hessian, multiple minima, near-singular
covariance and extreme p-values, fed to the tools that fit or combine. Each case must end correct (agreeing with its
oracle), failed or incomplete, or carry the correct warning; never a wrong ok without a warning.

Outcome classes of the record (docs/dev/hep-statistics-plan/R7a.md, development record; source repository only):
- caught: the tool already handles the case (the test pins it);
- fixed in R7a: an escape at the fork that this package fixed (the test fails on the fork's code);
- escape: still a wrong ok without a warning; the test states the wanted behaviour and is an expected failure until
  R7b fixes it (an unexpected success then fails the run, so the list cannot go stale).
ESCAPES below is the list of open escapes, in the record's order.

Oracles: the CHK-AT-08-01 profile scan of tests/skills/hep_detector/test_f_s12_chargeconf_template_maximum.py (it does
not import core/stats/template_fit.py) for the trapped Barlow-Beeston start; the exact Poisson tail summed in log space
with math.lgamma for the extreme p-value; the sign of the profile slope at mu = 0 for the boundary; template overlap 1
for the degenerate templates. All inputs SYNTHETIC.
"""
import contextlib
import copy
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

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
    "E1": "combine_measurements.py: a near-singular joint covariance (rho = 1 - 1e-12) is combined with no "
          "condition-number warning",
    "E2": "isotope_fraction.py: two indistinguishable isotopes give a fraction 1 at a boundary with a Hessian error "
          "of 4e-4 (now warned, R7a) and no identifiability profile scan (identified: false)",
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
        # n = b and a tiny signal (s = 1e-3): mu-hat = 0 with an outward derivative within the EDM tolerance of zero
        # (weakly active); the full Hessian with the nuisance is positive definite, and the bound step follows the
        # derivative's scale, so no spurious flat direction (step-8 findings 4 and 6)
        doc = {"bins": [{"n": 5, "b": 5.0, "s": 1e-3}, {"n": 3, "b": 3.0, "s": 1e-3}],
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
    def test_contour_fit_on_a_flat_direction_is_failed_with_its_reason(self):
        # a two-POI contour whose rays reach a region where s1 and s2 cannot be separated (s2 about 2.03 s1 in both bins):
        # an inner fit stops on a singular Hessian; the run is failed (exit 1), never ok, and since R7a the reason
        # names the zero eigenvalue (hessian_singular) beside hessian_not_positive_definite
        doc = {"bins": [{"n": 16, "b": 13.3, "s1": 6.5518, "s2": 13.3146},
                        {"n": 10, "b": 14.6, "s1": 0.3783, "s2": 0.7717}]}
        r = ll.profile_contour(doc)
        self.assertEqual(r["status"], "failed")
        reasons = r["fit_diagnostics"]["observed"]["reasons"]
        self.assertGreaterEqual(reasons.get("hessian_not_positive_definite", 0), 1)
        self.assertEqual(reasons.get("hessian_singular"), reasons.get("hessian_not_positive_definite"))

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
        self.assertEqual(r["fit_diagnostics"]["observed"].get("warnings"), {"hessian_ill_conditioned": 1})

    @unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py fit needs numpy")
    def test_indistinguishable_isotopes_are_warned(self):
        out = _isotope_degenerate()
        self.assertEqual(out["status"], "ok")
        self.assertTrue(any("bin 1: the fit is converged-at-boundary" in w for w in out["warnings"]), out["warnings"])

    @unittest.expectedFailure
    @unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py fit needs numpy")
    def test_escape_E2_indistinguishable_isotopes_are_not_identified(self):
        out = _isotope_degenerate()
        row = out["bins"][0]
        # wanted: identified false from a profile scan of the fraction (it is flat over [0, 1]), or no Hessian error
        self.assertTrue(row.get("identified") is False or (row["fractions"]["A"]["error"] or 0) > 0.1, row)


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
            mod.main(["fit", "--config", str(c), "--data", str(dd), "--seed", "3", "--no-nuisances"])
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
    def test_exactly_singular_is_refused(self):
        r = _combine(1.0)
        self.assertEqual(r["status"], "refused")

    @unittest.expectedFailure
    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_escape_E1_near_singular_carries_a_warning(self):
        r = _combine(1.0 - 1e-12)
        self.assertEqual(r["status"], "combined")
        self.assertTrue(any("condition" in k for k in r) or r.get("warnings"), sorted(r))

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
    obs = {"quantity": "differential-cross-section", "variables": [{"name": "x", "unit": "1", "edges": [-1.0, -0.5]}],
           "phase_space": {"definition": "synthetic", "fiducial": False}, "level": "parton", "frame": "rest",
           "normalization": {"kind": "integrated-luminosity", "value": "not-applicable"},
           "bin_semantics": "bin-averaged", "unit": "pb", "conventions": {"energy_variable": "sqrt_s"}}
    ds = [{"id": i, "observable": obs, "covariance": "present", "auxiliary": [], "uncertainties": [], "values": [v]}
          for i, v in (("alpha:A", 10.0), ("beta:B", 10.5))]
    assume = {"justification": "synthetic test assumption", "scope": "this test only"}
    return cm.combine({"datasets": ds, "correlations": [{"between": ["alpha:A", "beta:B"], "assumption": assume,
                                                         "source": "alpha:norm"}],
                       "joint_covariance": [[1.0, rho], [rho, 1.0]]})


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


if __name__ == "__main__":
    unittest.main()
