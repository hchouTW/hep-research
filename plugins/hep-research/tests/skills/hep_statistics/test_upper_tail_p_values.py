"""p-values far in the upper tail: UPPER-TAIL-P-VALUE.

intervals.py lrt, background_functions.py signal-fit and order-select (F test),
split_consistency.py, tail_extrapolation.py (target sf) and data_driven_background.py (weighted cells) formed a small p-value as
1 minus a number near 1, or with NormalDist.cdf, which is (1 + erf) / 2 and has the same rounding; expected_bands.py power-curve
took the logarithm of such a number. Up to 0.93.0 it lost its digits below 1e-13 and was
printed as 0 below 1e-16, about 8.3 sigma, with status ok; the significance of lrt was then null.

Oracles, none of which uses the code under test: SciPy's norm.sf, chi2.sf and f.sf (independent implementation); mpmath's
incomplete gamma and beta functions at 40 digits (analytic). Invariant: an ordinary p-value agrees with the old form.
Negative control: 1 - Phi, rebuilt here, gives 0. All inputs are SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import background_families as families  # noqa: E402
from core.stats import intervals as iv  # noqa: E402

try:
    import numpy as np
    from scipy import stats
except ImportError:  # pragma: no cover
    np = None
HAVE_MPMATH = importlib.util.find_spec("mpmath") is not None
NORMAL = NormalDist()


def load_script(name):
    path = ROOT / "skills" / "hep-statistics" / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"tail_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(tool, doc, *before, flag="--input", after=()):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "in.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = tool.main([*before, flag, str(path), *after])
    return code, json.loads(text.getvalue())


def count_model(n, b):
    return {"schema_version": "1.0", "name": "x", "poi": "m",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "b", "channel": "c", "yields": [b], "modifiers": []},
                        {"name": "s", "channel": "c", "yields": [1.0], "modifiers": [{"type": "poi", "parameter": "m"}]}],
            "constraints": [], "parameters": [{"name": "m", "role": "poi", "init": 1.0, "lower": None}]}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class UpperTail(unittest.TestCase):
    def test_likelihood_ratio(self):
        for n, b in ((150, 100.0), (180, 100.0), (200, 100.0), (300, 100.0), (600, 100.0)):
            for sides in ("unified", "lower"):
                with self.subTest(n=n, b=b, sides=sides):
                    code, out = run(iv, count_model(n, b), "lrt", flag="--model", after=("--mu0", "0", "--sides", sides))
                    self.assertEqual((code, out["status"]), (0, "ok"))
                    q = 2.0 * (n * math.log(n / b) - n + b)
                    ref = stats.chi2.sf(q, 1) * (1.0 if sides == "unified" else 0.5)
                    self.assertLess(abs(out["p_asymptotic"] - ref), 1e-6 * ref)
                    self.assertIsNotNone(out["z_asymptotic"])
                    log_ref = stats.norm.logsf(math.sqrt(q)) + (math.log(2.0) if sides == "unified" else 0.0)
                    self.assertAlmostEqual(stats.norm.logsf(out["z_asymptotic"]), log_ref, delta=1e-5)

    def test_significance_where_the_p_value_underflows(self):
        code, out = run(iv, count_model(9000, 1000.0), "lrt", flag="--model", after=("--mu0", "0", "--sides", "lower"))
        self.assertEqual(code, 0)
        self.assertIsNotNone(out["z_asymptotic"])
        self.assertAlmostEqual(out["z_asymptotic"], math.sqrt(out["q"]), delta=1e-9 * math.sqrt(out["q"]))

    @unittest.skipUnless(HAVE_MPMATH, "needs mpmath")
    def test_functions_against_mpmath(self):
        import mpmath as mp
        with mp.workdps(40):
            for q in (0.1, 1.0, 9.0, 40.0, 60.0, 70.0, 100.0, 900.0):
                with self.subTest(q=q):
                    ref = float(mp.gammainc(0.5, mp.mpf(q) / 2, regularized=True))
                    self.assertLess(abs(iv.p_reference(q, "chi2-1") - ref), 1e-13 * ref)
            for f, extra, bins in ((0.3, 1, 20), (4.0, 1, 40), (90.0, 2, 50), (300.0, 1, 50), (400.0, 3, 80)):
                dof = bins - 4 - extra
                with self.subTest(f=f, extra=extra, bins=bins):
                    out = families.f_test(1.0 + f * extra / dof, 1.0, 4, 4 + extra, bins)
                    ref = float(mp.betainc(dof / 2, extra / 2, 0, mp.mpf(dof) / (dof + extra * mp.mpf(out["statistic"])),
                                           regularized=True))
                    self.assertLess(abs(out["p_value"] - ref), 1e-11 * ref)

    def test_signal_fit(self):
        edges = [100.0 + 2.0 * k for k in range(41)]
        model = families.Model({"family": "expo-poly", "order": 1}, edges)
        shape = families.signal_template(edges, 140.0, 2.0)
        means = [v + 900.0 * s for v, s in zip(model.background([math.log(800.0), -3.0]), shape)]
        doc = {"edges": edges, "counts": [round(v) for v in means], "function": {"family": "expo-poly", "order": 1},
               "signal": {"mass": 140.0, "width": 2.0}}
        code, out = run(load_script("background_functions"), doc, "signal-fit")
        self.assertIn("signal", out, (code, out))
        local = out["signal"]["local_significance"]
        self.assertGreater(local["z"], 9.0)
        ref = stats.norm.sf(local["z"])
        self.assertLess(abs(local["p_value_one_sided"] - ref), 1e-12 * ref)

    def test_order_selection(self):
        edges = [100.0 + 2.0 * k for k in range(41)]
        model = families.Model({"family": "expo-poly", "order": 2}, edges)
        doc = {"edges": edges, "counts": [round(v) for v in model.background([math.log(8000.0), -4.0, 2.0])], "alpha": 0.05,
               "candidates": [{"family": "expo-poly", "order": k} for k in (1, 2, 3)]}
        _, out = run(load_script("background_functions"), doc, "order-select")
        first = out["pairs"][0]
        ref = stats.f.sf(first["statistic"], 1, 37)
        self.assertLess(ref, 1e-20)
        self.assertLess(abs(first["p_value_asymptotic"] - ref), 1e-9 * ref)

    def test_extrapolated_correction_factor(self):
        doc = {"target": "sf", "variable": "x", "factors": {"edges": [0, 1, 2, 3, 4, 5], "values": [1.0, 1.01, 0.99, 1.0, 1.3],
                                                            "covariance": [[4e-4 * (i == j) for j in range(5)] for i in range(5)]},
               "control_region": [0, 5], "validation_region": [4, 5], "start": 5, "max_range": 8, "evaluate_at": [6],
               "models": ["constant"], "nominal": "constant", "validation_alpha": 0.05, "cl": 0.6827}
        _, out = run(load_script("tail_extrapolation"), doc)
        found = out["models"]["constant"]["validation"]
        ref = stats.chi2.sf((found["deviation"] / found["sigma"]) ** 2, 1)
        self.assertLess(ref, 1e-20)
        self.assertLess(abs(found["p_value"] - ref), 1e-10 * ref)

    def test_weighted_cells(self):
        cells = {"A": 4000.0, "B": 1000.0, "C": 1000.0, "D": 1000.0}
        out = load_script("data_driven_background").kappa_from_cells(cells, cells, None, 0.6827, 0.05)
        ref = stats.chi2.sf((math.log(out["value"]) / out["sigma_log"]) ** 2, 1)
        self.assertLess(ref, 1e-20)
        self.assertLess(abs(out["test"]["p_value"] - ref), 1e-10 * ref)

    def test_discovery_threshold(self):
        tool = load_script("expected_bands")
        for z in (3.0, 8.0, 8.25, 9.0, 20.0):
            with self.subTest(z=z):
                try:
                    found = tool._n_critical(20.0, z)
                except ValueError:
                    self.fail("the logarithm of a probability that rounds to 0")
                self.assertLessEqual(stats.poisson.logsf(found - 1, 20.0), stats.norm.logsf(z))
                self.assertGreater(stats.poisson.logsf(found - 2, 20.0), stats.norm.logsf(z))

    def test_split_pairs(self):
        doc = {"splits": [{"id": name, "values": [value], "covariance": [[1.0]]}
                          for name, value in (("a", 0.0), ("b", 0.3), ("c", 14.0))]}
        code, out = run(load_script("split_consistency"), doc)
        self.assertEqual(code, 0)
        pairs = out["pairwise_global"]
        self.assertLess(pairs["p_min"], 1e-20)
        self.assertLess(abs(pairs["p_sidak"] - 3.0 * pairs["p_min"]), 1e-12 * pairs["p_min"])

    def test_ordinary_values_and_negative_control(self):
        for k in range(1, 300):
            q = 0.05 * k
            old = 2.0 * (1.0 - NORMAL.cdf(math.sqrt(q)))
            self.assertAlmostEqual(iv.p_reference(q, "chi2-1"), old, delta=1e-15)
        self.assertEqual(1.0 - NORMAL.cdf(9.0), 0.0)


if __name__ == "__main__":
    unittest.main()
