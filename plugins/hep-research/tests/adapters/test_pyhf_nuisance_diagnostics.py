"""S04: adapters/pyhf-combine/assets/pyhf_nuisance_diagnostics.py (pulls, constraints, impacts, ranking, grouped
breakdown, correlations). Impacts on the SYNTHETIC shape workspace are checked against independent refits of the
HistFactory reference likelihood (histfactory_reference.py, no pyhf). Skipped, and therefore unverified, where
pyhf is not installed; the no-pyhf exit path is checked either way."""
import copy
import json
import math
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "adapters" / "pyhf-combine" / "assets"
SCRIPT = ASSETS / "pyhf_nuisance_diagnostics.py"
WS = ASSETS / "pyhf-shape-synthetic.json"
COUNTING = ASSETS / "pyhf-counting.json"
sys.path.insert(0, str(ASSETS))

try:
    import numpy as np
    import pyhf  # noqa: F401
    from scipy.optimize import minimize
    from .histfactory_reference import ShapeModel
    import pyhf_nuisance_diagnostics as diag
    HAVE = True
except ImportError:
    HAVE = False

REF_INDEX = {"jes": 1, "bkg_xsec": 2, **{f"staterror_synthetic_sr[{k}]": 3 + k for k in range(3)},
             **{f"cr_shape[{k}]": 6 + k for k in range(2)}}
NO_PYHF = "import runpy, sys; sys.modules['pyhf'] = None; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"


def ref_fit_fixed(ref, fixed):
    """Reference fit with some parameters fixed: (parameters, nll). Two starting points, as ShapeModel.fit."""
    free = [i for i in range(8) if i not in fixed]
    best = None
    for start in ([1, 0, 0, 1, 1, 1, 1, 1], [0.3, 0.5, -0.5, 1, 1, 1, 1, 1]):
        x0 = np.array(start, float)
        for i, v in fixed.items():
            x0[i] = v

        def f(x, x0=x0):
            q = x0.copy()
            q[free] = x
            return ref.nll(q)
        r = minimize(f, x0[free], method="L-BFGS-B", bounds=list(zip(ref.LO[free], ref.HI[free])),
                     options={"ftol": 1e-15, "gtol": 1e-11, "maxiter": 10000})
        q = x0.copy()
        q[free] = r.x
        if best is None or r.fun < best[1]:
            best = (q, r.fun)
    return best


class NoPyhf(unittest.TestCase):
    def test_exits_3_without_pyhf(self):  # a missing dependency (hep-computing script contract, T19)
        p = subprocess.run([sys.executable, "-c", NO_PYHF, str(SCRIPT), str(WS)], capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 3, p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"], "missing-dependency")
        self.assertIn("pyhf not installed", p.stdout)


@unittest.skipUnless(HAVE, "pyhf, numpy or scipy not installed: nuisance diagnostics unverified")
class ShapeWorkspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads(WS.read_text(encoding="utf-8"))
        groups = {"theory_like": ["bkg_xsec"], "detector": ["jes"], "mc_stat": ["staterror_synthetic_sr", "cr_shape"]}
        cls.out, cls.code = diag.diagnostics(cls.spec, groups=groups)
        cls.ref = ShapeModel(cls.spec)
        cls.ref_hat, _ = cls.ref.fit()

    def test_status_and_echo(self):
        self.assertEqual(self.code, 0, self.out["failures"])
        self.assertEqual(self.out["status"], "ok")
        self.assertIsNone(self.out["seed"])
        self.assertEqual(self.out["pyhf_version"], pyhf.__version__)
        self.assertAlmostEqual(self.out["best_fit"]["poi_hat"], self.ref_hat[0], delta=1e-4)

    def test_impacts_match_independent_refits(self):
        rows = {r["name"]: r for r in self.out["nuisances"]}
        self.assertEqual(set(rows), set(REF_INDEX))
        for name, i in REF_INDEX.items():
            r = rows[name]
            for kind, sigma in (("prefit", r["sigma_prefit"]), ("postfit", r["sigma_postfit"])):
                for sign, label in ((1, "up"), (-1, "down")):
                    p_fix, _ = ref_fit_fixed(self.ref, {i: r["theta_hat"] + sign * sigma})
                    expected = p_fix[0] - self.ref_hat[0]
                    got = r["impacts"][f"{kind}_{label}"]
                    with self.subTest(name=name, kind=kind, side=label):
                        self.assertTrue(abs(got - expected) <= max(1e-3 * abs(expected), 1e-4), (got, expected))

    def test_pull_convention_and_ranking(self):
        rows = {r["name"]: r for r in self.out["nuisances"]}
        r = rows["staterror_synthetic_sr[2]"]
        self.assertAlmostEqual(r["sigma_prefit"], 0.12)
        self.assertAlmostEqual(r["pull"], (r["theta_hat"] - 1.0) / 0.12, places=12)
        self.assertIn("Poisson", rows["cr_shape[0]"]["note"])
        self.assertAlmostEqual(rows["cr_shape[0]"]["sigma_prefit"], 0.05)
        mags = [max(abs(x["impacts"]["postfit_up"]), abs(x["impacts"]["postfit_down"])) for x in self.out["nuisances"]]
        self.assertEqual(mags, sorted(mags, reverse=True))

    def test_breakdown_reports_order_and_closure(self):
        b = self.out["breakdown"]
        self.assertEqual(set(b["sequential"]), {"given", "reversed"})
        self.assertLess(b["sigma_stat_all_frozen"], b["sigma_total"])
        self.assertIn("ratio_to_total", b["closure"])
        for v in b["freeze_one"].values():
            self.assertGreater(v, 0)


@unittest.skipUnless(HAVE, "pyhf, numpy or scipy not installed: nuisance diagnostics unverified")
class ConstructedWorkspaces(unittest.TestCase):
    def counting(self, extra_modifiers, background=20.0, observed=20):
        spec = json.loads(COUNTING.read_text(encoding="utf-8"))
        bkg = spec["channels"][0]["samples"][1]
        bkg["data"] = [background]
        bkg["modifiers"] += extra_modifiers
        spec["observations"][0]["data"] = [observed]
        return spec

    def test_inert_nuisance_has_zero_impact_and_unit_constraint(self):
        spec = self.counting([{"name": "inert", "type": "normsys", "data": {"hi": 1.0, "lo": 1.0}}])
        out, code = diag.diagnostics(spec)
        self.assertEqual(code, 0, out["failures"])
        r = {x["name"]: x for x in out["nuisances"]}["inert"]
        self.assertAlmostEqual(r["pull"], 0.0, delta=1e-6)
        self.assertAlmostEqual(r["constraint"], 1.0, delta=1e-4)
        for v in r["impacts"].values():
            self.assertAlmostEqual(v, 0.0, delta=1e-6)

    def test_degenerate_nuisances_flagged(self):
        # a signal bin and a large background-only bin; two normsys with identical effects: the data constrain only
        # their sum, so they are nearly fully anticorrelated
        mods = [{"name": n, "type": "normsys", "data": {"hi": 1.1, "lo": 0.9}} for n in ("bkg_norm", "twin_b")]
        spec = {"channels": [{"name": "synthetic_two_bins", "samples": [
                    {"name": "signal", "data": [50.0, 0.0], "modifiers": [{"name": "mu", "type": "normfactor", "data": None}]},
                    {"name": "background", "data": [100.0, 10000.0], "modifiers": mods}]}],
                "observations": [{"name": "synthetic_two_bins", "data": [100, 10000]}],
                "measurements": [{"name": "synthetic_degenerate", "config": {"poi": "mu", "parameters": []}}],
                "version": "1.0.0"}
        out, code = diag.diagnostics(spec)
        self.assertEqual(code, 0, out["failures"])
        pair = next(p for p in out["correlations"] if set(p["pair"]) == {"bkg_norm", "twin_b"})
        self.assertGreater(abs(pair["rho"]), 0.95)
        self.assertTrue(any("near-degenerate" in w for w in out["warnings"]))

    def test_bad_groups_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = Path(tmp) / "groups.json"
            g.write_text(json.dumps({"x": ["no_such_parameter"]}))
            p = subprocess.run([sys.executable, str(SCRIPT), str(WS), "--groups", str(g)], capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn("unknown parameter", p.stdout)


@unittest.skipUnless(HAVE, "pyhf, numpy or scipy not installed: nuisance diagnostics unverified")
class ScaleOfTheSignalYield(unittest.TestCase):
    """The nominal signal yield only sets the unit of the signal strength: mu times the yield, and its error, must not
    depend on it, or the fit is refused."""

    @staticmethod
    def one_bin(signal, background, observed, rel):
        bound = max(10.0, 1000.0 / signal)
        return {"channels": [{"name": "synthetic", "samples": [
                    {"name": "signal", "data": [signal], "modifiers": [{"name": "mu", "type": "normfactor", "data": None}]},
                    {"name": "background", "data": [background], "modifiers": [
                        {"name": "k", "type": "normsys", "data": {"hi": 1 + rel, "lo": 1 - rel}}]}]}],
                "observations": [{"name": "synthetic", "data": [observed]}],
                "measurements": [{"name": "synthetic", "config": {"poi": "mu", "parameters": [
                    {"name": "mu", "bounds": [[-bound, bound]], "inits": [1.0]}]}}], "version": "1.0.0"}

    def events(self, *args):
        out, code = diag.diagnostics(self.one_bin(*args))
        self.assertEqual(code, 0, out["failures"])
        return out["best_fit"]["poi_hat"] * args[0], out["best_fit"]["poi_sigma_hessian"] * args[0]

    def test_counting_error_closed_form(self):
        # an inert nuisance: s_hat = n - b and sigma = sqrt(n)
        for signal in (1.0, 1e3, 2e4, 1e5):
            for b, n in ((3.0, 8.0), (100.0, 120.0)):
                with self.subTest(signal=signal, background=b):
                    s, err = self.events(signal, b, n, 0.0)
                    self.assertAlmostEqual((s - (n - b)) / math.sqrt(n), 0.0, delta=0.05)
                    self.assertAlmostEqual(err / math.sqrt(n), 1.0, delta=2e-3)

    @staticmethod
    def slope(w):       # d ln / d alpha at 0 of the interpolation code 4 (polynomial of degree 6 that joins at +-1)
        up, down = 1 + w, 1 - w
        lu, ld = math.log(up), math.log(down)
        return 15 / 16 * (up - down) - 7 / 16 * (up * lu - down * ld) + 1 / 16 * (up * lu ** 2 - down * ld ** 2)

    def test_the_error_does_not_depend_on_where_the_minimizer_stops(self):
        # closed form as below; the minimizer's end is moved along (alpha) and across (in sqrt(b)) the narrow valley of -ln L
        fit = diag._fit
        for b, w in ((1e4, 0.2), (5e5, 0.05), (5e5, 0.2), (3e6, 0.2)):
            signal, want = math.sqrt(b) * 1e2, math.sqrt(b + (self.slope(w) * b) ** 2)
            for alpha, across in ((0.0, -0.04), (0.0, 0.001), (0.0, 0.04), (0.04, 0.0), (0.06, 0.0)):
                def ends_there(observed, model, fixed=None, init=None, _alpha=alpha, _across=across, _b=b, _signal=signal):
                    p, value = fit(observed, model, fixed=fixed, init=init)
                    if fixed is None:
                        p[1 - model.config.poi_index], p[model.config.poi_index] = _alpha, 0.0
                        p[model.config.poi_index] = (_b - model.expected_actualdata(p)[0] + _across * math.sqrt(_b)) / _signal
                    return p, value
                with self.subTest(background=b, width=w, alpha=alpha, across=across), mock.patch.object(diag, "_fit", ends_there):
                    events, err = self.events(signal, b, b, w)
                    self.assertAlmostEqual(err / want, 1.0, delta=1e-3)
                    self.assertAlmostEqual(events / want, 0.0, delta=1e-3)

    def test_large_counts_closed_form(self):
        # at the expected counts sigma_mu^2 = (1 + (w' b)^2 / b) b / s^2, w' the slope of the normsys: b = 5e5 to 3e6
        for b in (5e5, 1.5e6, 3e6):
            for w in (0.05, 0.2):
                with self.subTest(background=b, width=w):
                    signal = math.sqrt(b) * 1e2
                    _, err = self.events(signal, b, b, w)
                    self.assertAlmostEqual(err / math.sqrt(b + (self.slope(w) * b) ** 2), 1.0, delta=1e-3)

    def test_background_uncertainty_propagation(self):
        # sigma^2 = n + (0.05 b)^2 up to the interpolation of the normsys (d ln(1 + 0.05 a) / da at 0: 0.050042)
        for signal in (1.0, 2e4, 1e5):
            with self.subTest(signal=signal):
                _, err = self.events(signal, 100.0, 120.0, 0.05)
                self.assertAlmostEqual(err / math.sqrt(120 + 5.0042 ** 2), 1.0, delta=1e-3)

    def test_counting_error_against_sympy(self):
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("SymPy is needed")
        mu, s, b, n = sp.symbols("mu s b n", positive=True)
        f = s * mu + b - n * sp.log(s * mu + b)
        best = sp.solve(sp.diff(f, mu), mu)[0]
        err = 1 / sp.sqrt(sp.diff(f, mu, 2).subs(mu, best))
        for signal in (20.0, 2e4):
            with self.subTest(signal=signal):
                _, got = self.events(signal, 3.0, 8.0, 0.0)
                self.assertAlmostEqual(got / float((err * s).subs({s: signal, b: 3, n: 8})), 1.0, delta=2e-3)

    def test_shape_workspace_against_the_reference_likelihood(self):
        spec = json.loads(WS.read_text(encoding="utf-8"))
        ref = ShapeModel(spec)
        x, _ = ref.fit()

        def hessian(q):
            h = 1e-3 * np.ones(8)
            H = np.zeros((8, 8))
            for a in range(8):
                for b in range(8):
                    ea, eb = np.eye(8)[a] * h, np.eye(8)[b] * h
                    H[a, b] = (ref.nll(q + ea + eb) - ref.nll(q + ea - eb) - ref.nll(q - ea + eb) + ref.nll(q - ea - eb)) / (4e-6)
            return H
        want = math.sqrt(np.linalg.inv(hessian(np.array(x, float)))[0, 0])
        for factor in (1.0, 3e3, 1e4):
            with self.subTest(factor=factor):
                big = copy.deepcopy(spec)
                for channel in big["channels"]:
                    for sample in channel["samples"]:
                        if any(m["type"] == "normfactor" for m in sample["modifiers"]):
                            sample["data"] = [v * factor for v in sample["data"]]
                            for m in sample["modifiers"]:
                                if m["type"] in ("staterror", "shapesys"):
                                    m["data"] = [v * factor for v in m["data"]]
                                if m["type"] == "histosys":
                                    m["data"] = {k: [v * factor for v in c] for k, c in m["data"].items()}
                config = big["measurements"][0]["config"]
                config["parameters"] = [p for p in config["parameters"] if p["name"] != config["poi"]] + [
                    {"name": config["poi"], "bounds": [[0.0, 10.0 / factor]], "inits": [1.0 / factor]}]
                out, code = diag.diagnostics(big)
                self.assertEqual(code, 0, out["failures"])
                self.assertAlmostEqual(out["best_fit"]["poi_sigma_hessian"] * factor / want, 1.0, delta=5e-3)

    def test_rounding_of_a_large_likelihood(self):
        # a background uncertainty of 700 events against sqrt(n) = 67: mu and the nuisance are 0.995 correlated and
        # -ln L is about 3e4, so the rounding of a step of 2e-5 errors reaches the POI error
        for signal, rel in ((13.612, 0.174), (2.0, 0.15), (0.5, 0.174)):
            with self.subTest(signal=signal):
                _, err = self.events(signal, 4511.77, 4516.0, rel)
                slope = 4511.77 * math.log((1 + rel) / (1 - rel)) / 2
                self.assertAlmostEqual(err / math.hypot(math.sqrt(4516), slope), 1.0, delta=0.02)

    def test_a_fit_that_did_not_move_is_refused(self):
        # pyhf's minimizer reports success at the start value mu = 1 for these two yields
        for signal in (4e5, 1e-6):
            with self.subTest(signal=signal):
                out, code = diag.diagnostics(self.one_bin(signal, 100.0, 120.0, 0.05))
                right = "best_fit" in out and abs(out["best_fit"]["poi_hat"] * signal - 20.0) < 1.0
                self.assertTrue(code == 1 or right, out.get("best_fit"))

    def test_control_a_fixed_step_overestimates_the_curvature(self):
        # negative control: central second difference of -ln L = S mu - n ln(S mu + b) with the shift 2 x 1e-4 for S = 2e4
        def nll(mu):
            return 2e4 * mu + 3 - 8 * math.log(2e4 * mu + 3)
        mu, h = 5 / 2e4, 2e-4  # the shifts +h +h and -h -h of the four-point formula
        err = 2e4 * h / math.sqrt(nll(mu + h) + nll(mu - h) - 2 * nll(mu))
        self.assertGreater(abs(err / math.sqrt(8) - 1), 0.05)


@unittest.skipUnless(HAVE, "pyhf, numpy or scipy not installed: nuisance diagnostics unverified")
class SignalStrengthAtItsBound(unittest.TestCase):
    """Data below the background: the fit ends at mu = 0, or at 1e-15, where -ln L still falls outward. That is the
    minimum within the bounds, and it is accepted; a point short of that minimum is not."""
    SIGNAL, BACKGROUND = (5.0, 10.0, 5.0), (50.0, 52.0, 45.0)

    @classmethod
    def workspace(cls, observed, rel=0.05):
        return {"channels": [{"name": "synthetic", "samples": [
                    {"name": "signal", "data": list(cls.SIGNAL), "modifiers": [{"name": "mu", "type": "normfactor", "data": None}]},
                    {"name": "background", "data": list(cls.BACKGROUND), "modifiers": [
                        {"name": "k", "type": "normsys", "data": {"hi": 1 + rel, "lo": 1 - rel}}]}]}],
                "observations": [{"name": "synthetic", "data": [float(v) for v in observed]}],
                "measurements": [{"name": "synthetic", "config": {"poi": "mu", "parameters": []}}], "version": "1.0.0"}

    @staticmethod
    def model(spec):
        pyhf.set_backend("numpy", pyhf.optimize.scipy_optimizer(tolerance=diag.TOLERANCE))
        ws = pyhf.Workspace(spec)
        model = ws.model()
        return model, ws.data(model)

    @staticmethod
    def decrease_by_scipy(model, observed_data, p):
        """Independent of the quadratic form: -ln L at p minus its minimum within the bounds."""
        def nll(q):
            return -float(model.logpdf(np.asarray(q), observed_data)[0])
        r = minimize(nll, p, method="L-BFGS-B", bounds=model.config.suggested_bounds(), options={"ftol": 1e-15, "gtol": 1e-9})
        return nll(p) - min(r.fun, nll(p))

    def test_under_fluctuation_is_accepted(self):
        out, code = diag.diagnostics(self.workspace((45, 44, 43)))
        self.assertEqual(code, 0, out["failures"])
        self.assertAlmostEqual(out["best_fit"]["poi_hat"], 0.0, delta=1e-9)
        self.assertTrue(any("bound" in w for w in out["warnings"]))

    def test_random_under_fluctuations_are_accepted(self):
        rng = np.random.default_rng(20261228)
        at_zero = 0
        for _ in range(25):
            observed = [int(b) + int(rng.integers(-12, 3)) for b in self.BACKGROUND]
            with self.subTest(observed=observed):
                spec = self.workspace(observed)
                out, code = diag.diagnostics(spec)
                self.assertEqual(code, 0, out["failures"])
                model, observed_data = self.model(spec)
                p, _ = diag._fit(observed_data, model)
                self.assertLess(self.decrease_by_scipy(model, observed_data, p), 1e-3)
                at_zero += out["best_fit"]["poi_hat"] < 1e-6
        self.assertGreater(at_zero, 10)

    def test_a_point_short_of_the_minimum_is_not(self):
        # the expected decrease against SciPy: from points off the minimum, both at the bound and beside it
        model, observed_data = self.model(self.workspace((45, 44, 43)))
        best, _ = diag._fit(observed_data, model)
        poi = model.config.poi_index
        self.assertLess(diag._distance_to_minimum(observed_data, model, best, [0, 1], diag._covariance(observed_data, model, best)[0]), 1e-6)
        for mu, k in ((0.0, 0.3), (0.05, 0.0), (0.005, 0.0), (0.2, -0.2)):
            with self.subTest(mu=mu, k=k):
                p = np.array(best)
                p[poi], p[1 - poi] = mu, best[1 - poi] + k
                got = diag._distance_to_minimum(observed_data, model, p, [0, 1], diag._covariance(observed_data, model, p)[0])
                want = self.decrease_by_scipy(model, observed_data, p)
                self.assertGreater(got, diag.EDM_MAX)
                self.assertAlmostEqual(got / want, 1.0, delta=0.05)

    def test_a_stopped_fit_is_continued_to_the_minimum(self):
        # one bin, closed form: mu = (n - b) / s = 20 / s with the nuisance at its nominal value; pyhf stays at mu = 1
        for signal in (4e5, 1e-6):
            with self.subTest(signal=signal):
                spec = ScaleOfTheSignalYield.one_bin(signal, 100.0, 120.0, 0.05)
                model, observed_data = self.model(spec)
                stopped = np.array(model.config.suggested_init(), float)
                p, _ = diag._continue_fit(observed_data, model, stopped)
                cov, free, _, _ = diag._covariance(observed_data, model, p)
                self.assertLessEqual(diag._distance_to_minimum(observed_data, model, p, free, cov), diag.EDM_MAX)
                poi = model.config.poi_index
                self.assertAlmostEqual(p[poi] * signal, 20.0, delta=0.5)
                # a refit with the nuisance at +1: the background is 105 and mu s = 15
                q, _ = diag._refit(observed_data, model, p, {1 - poi: 1.0}, cov)
                self.assertAlmostEqual(q[poi] * signal, 15.0, delta=0.5)


if __name__ == "__main__":
    unittest.main()
