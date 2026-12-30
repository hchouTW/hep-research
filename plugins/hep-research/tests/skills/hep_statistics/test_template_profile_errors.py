"""syst_templates.py fit, mu_errors: the lower and upper error of mu from the likelihood curve (profile -ln L 1/2 above its minimum).

Needed where one number cannot be right: at the kink of a piecewise interpolation (code0, code1) with two different sides, and where the
minimum lies on the kink so that there is no Hessian error. Oracles: the curve profiled on a dense grid with NumPy and SciPy's Poisson
density, a SciPy minimizer for two nuisances, and the closed form of one bin without nuisances. All inputs SYNTHETIC."""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-statistics" / "scripts" / "syst_templates.py"


def norm(name, code, hi, lo, kind="background_norm"):
    return {"name": name, "kind": kind, "interpolation": code, "hi": hi, "lo": lo}


ONE_BIN = [{"n": 640, "b": 612.0, "s": 28.0}]
TWO_BINS = [{"n": 120, "b": 100.0, "s": 20.0}, {"n": 210, "b": 200.0, "s": 10.0}]
UNEQUAL = norm("a", "code0", 1.2, 0.99)
SAME_SIDE = norm("a", "code0", 1.1, 1.05)


def run_fit(bins, nuisances, *options, applicability=None):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "set.json"
        path.write_text(json.dumps({"bins": bins, "nuisances": nuisances, "cl": 0.95}))
        if applicability is not None:
            declared = Path(folder) / "applicability.json"
            declared.write_text(json.dumps(applicability))
            options = (*options, "--applicability", str(declared))
        done = subprocess.run([sys.executable, str(SCRIPT), "fit", "--input", str(path), "--compare-on", "observed", *options],
                              capture_output=True, text=True, check=False, timeout=300)
    return done.returncode, json.loads(done.stdout)


def factor(d, t, np):
    k = np.where(t >= 0, d["hi"], d["lo"])
    return 1 + np.abs(t) * (k - 1) if d["interpolation"] == "code0" else k ** np.abs(t)


def grid_errors(bins, d, mu_hat):
    """(minus, plus) of the curve profiled over one background factor on a dense grid of its nuisance."""
    import numpy as np
    from scipy import optimize, stats
    theta = np.linspace(-5, 5, 200001)
    f = factor(d, theta, np)

    def curve(mu):
        total = theta ** 2 / 2
        for b in bins:
            mean = mu * b["s"] + b["b"] * f
            total = total - np.where(mean > 0, stats.poisson.logpmf(b["n"], np.where(mean > 0, mean, 1.0)), -np.inf)
        return total.min()
    low = curve(mu_hat)
    ends = [optimize.brentq(lambda mu: curve(mu) - low - 0.5, *span) for span in ((mu_hat - 30, mu_hat), (mu_hat, mu_hat + 30))]
    return mu_hat - ends[0], ends[1] - mu_hat


class ProfileErrors(unittest.TestCase):
    def check(self, bins, d, *options, poi_lower=-50.0):
        code, out = run_fit(bins, [d], "--poi-lower", str(poi_lower), *options)
        self.assertEqual(code, 0, out)
        result = out["result"]
        minus, plus = grid_errors(bins, d, result["mu_hat"])
        self.assertAlmostEqual(result["mu_errors"]["minus"], minus, delta=2e-3 * minus)
        self.assertAlmostEqual(result["mu_errors"]["plus"], plus, delta=2e-3 * plus)
        return out

    def test_different_sides_give_both_errors_and_a_warning(self):
        out = self.check(ONE_BIN, UNEQUAL)
        self.assertGreater(out["result"]["mu_errors"]["minus"], 4 * out["result"]["mu_errors"]["plus"])
        self.assertTrue([w for w in out["warnings"] if w.startswith("two-errors")], out["warnings"])
        low, high = out["result"]["sigma_mu_sides"]
        self.assertLess(low, out["result"]["sigma_mu"])
        self.assertGreater(high, out["result"]["sigma_mu"])

    def test_a_fit_on_the_kink_without_hessian_error_has_both_errors(self):
        out = self.check(ONE_BIN, SAME_SIDE)
        self.assertIsNone(out["result"]["sigma_mu"])

    def test_code1_and_two_bins(self):
        for bins, d in ((ONE_BIN, norm("a", "code1", 1.15, 1.04)), (TWO_BINS, UNEQUAL), (TWO_BINS, norm("a", "code1", 0.9, 0.97))):
            with self.subTest(bins=len(bins), hi=d["hi"]):
                self.check(bins, d)

    def test_equal_sides_have_no_warning(self):
        out = self.check(ONE_BIN, norm("a", "code0", 1.1, 0.9))
        self.assertFalse([w for w in out.get("warnings", []) if w.startswith("two-errors")])
        self.assertNotIn("sigma_mu_sides", out["result"])

    def test_two_nuisances_against_a_scipy_minimizer(self):
        import numpy as np
        from scipy import optimize, stats
        pair = [UNEQUAL, norm("b", "code0", 1.04, 1.02, "signal_norm")]
        code, out = run_fit(TWO_BINS, pair, "--poi-lower", "-50")
        self.assertEqual(code, 0, out)

        def nll(t, mu):
            back, signal = (float(factor(d, np.asarray(v), np)) for d, v in zip(pair, t))
            means = [mu * b["s"] * signal + b["b"] * back for b in TWO_BINS]
            return math.inf if min(means) <= 0 else sum(v * v for v in t) / 2 - sum(stats.poisson.logpmf(b["n"], m) for b, m in zip(TWO_BINS, means))

        def curve(mu):
            quadrants = [((0, 5) if a else (-5, 0), (0, 5) if b else (-5, 0)) for a in (0, 1) for b in (0, 1)]
            return min(optimize.minimize(nll, [sum(s) / 25 for s in q], args=(mu,), bounds=q, method="Nelder-Mead",
                                         options={"xatol": 1e-9, "fatol": 1e-11, "maxiter": 4000}).fun for q in quadrants)
        result = out["result"]
        low = curve(result["mu_hat"])
        for key, sign in (("minus", -1), ("plus", 1)):
            self.assertAlmostEqual(curve(result["mu_hat"] + sign * result["mu_errors"][key]) - low, 0.5, delta=3e-3)

    def test_a_lower_limit_of_mu_leaves_that_side_without_error(self):
        code, out = run_fit(ONE_BIN, [UNEQUAL])
        self.assertEqual(code, 0, out)
        errors = out["result"]["mu_errors"]
        self.assertIsNone(errors["minus"])
        self.assertTrue(errors["minus_at_bound"])
        self.assertAlmostEqual(errors["plus"], grid_errors(ONE_BIN, UNEQUAL, out["result"]["mu_hat"])[1], delta=2e-3)

    def test_a_declared_nuisance_bound_is_kept(self):
        """Within |theta| <= 0.5 the curve is steeper, and the error smaller than without the bound."""
        declared = {"declarations": [{"name": "nuisance-bound", "justification": "synthetic test"}]}
        _, wide = run_fit(ONE_BIN, [UNEQUAL], "--poi-lower", "-50")
        code, narrow = run_fit(ONE_BIN, [UNEQUAL], "--poi-lower", "-50", "--nuisance-bound", "0.5", applicability=declared)
        self.assertEqual(code, 0, narrow)
        wide, narrow = wide["result"]["mu_errors"], narrow["result"]["mu_errors"]
        self.assertLess(narrow["minus"], 0.8 * wide["minus"])

    def test_a_side_without_an_end_is_named(self):
        module = {"__name__": "syst_templates_under_test", "__file__": str(SCRIPT)}
        exec(compile(SCRIPT.read_text(), str(SCRIPT), "exec"), module)
        doc = {"bins": ONE_BIN, "nuisances": [UNEQUAL], "cl": 0.95}
        with mock.patch.object(module["iv"], "_crossing", lambda g, start, step, limit, direction, *a: (start + 1, False, direction > 0)):
            out = module["op_fit"](module["Run"]("fit", compare_on="observed"), doc)
        self.assertIsNone(out["result"]["mu_errors"]["minus"])
        self.assertTrue([w for w in out["warnings"] if w.startswith("error-side-missing") and "minus" in w])

    def test_a_smooth_set_has_no_curve_errors(self):
        code, out = run_fit(ONE_BIN, [norm("a", "code4", 1.1, 0.9)])
        self.assertEqual(code, 0, out)
        self.assertNotIn("mu_errors", out["result"])


if __name__ == "__main__":
    unittest.main()
