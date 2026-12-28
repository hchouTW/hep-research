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


if __name__ == "__main__":
    unittest.main()
