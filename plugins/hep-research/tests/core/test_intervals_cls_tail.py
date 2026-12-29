"""Asymptotic CLs for data far below the background (likelihood_limits._cls_asymptotic): CLS-ASYMPTOTIC-TAIL.

CLs is a ratio of two upper tails of the normal distribution. Up to 0.93.0 both were computed as 1 - Phi, which is rounding
noise beyond about 7 and 0 beyond 8.3, where CLs was set to 1: the limit was too low or much too high, with status ok.

Oracles, none of which uses the code under test: the closed form of the count with a known background, solved with SciPy's
norm.logsf and brentq (independent implementation); the ratio of the integrals of the normal density, by mpmath's quadrature
with 30 digits (analytic, from the definition); the bounds x / (x^2 + 1) < Q(x) / phi(x) < 1 / x of the Mills ratio.
Invariant: CLs falls with the signal, stays at or below 1 and at or above CLs+b. Negative control: the ratio of 1 - Phi,
rebuilt here, gives 1 or a limit far from the oracle. All inputs are SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import intervals as iv  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402

HAVE_SCIPY = importlib.util.find_spec("scipy") is not None
HAVE_MPMATH = importlib.util.find_spec("mpmath") is not None
NORMAL = NormalDist()
DEFICITS = ((0, 60.0), (0, 80.0), (0, 120.0), (0, 880.0), (40, 200.0), (100, 400.0), (0, 1e4))


def run(tool, command, doc, *args, flag="--model"):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "m.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = tool.main([command, flag, str(path), *args])
    return code, json.loads(text.getvalue())


def count_model(n, b):
    poi = {"name": "m", "role": "poi", "init": 1.0, "lower": 0.0}
    return {"schema_version": "1.0", "name": "x", "poi": "m",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "b", "channel": "c", "yields": [b], "modifiers": []},
                        {"name": "s", "channel": "c", "yields": [1.0], "modifiers": [{"type": "poi", "parameter": "m"}]}],
            "constraints": [], "parameters": [poi]}


def three_nuisances():
    """Three templates with three shared nuisances: the best fit is near mu = 0.8, the false step of CLs near mu = 3.8."""
    names, hi_lo = ("t0", "t1", "t2"), {
        "a": ((1.0482105879056496, 1.0654048129135423), (1.089014261927277, 1.0822077940594674),
              (0.86452521162512, 0.7937120430978809)),
        "b": ((0.9644446668319684, 0.9256806467985722),),
        "c": ((1.0756639466927922, 0.9360202750989234), (1.0392691620076342, 0.9033649504461982)),
        "s": ((0.9581858294970986, 1.0647004770884305), None, (0.800556494597179, 0.8091177250390668))}
    yields = {
        "a": [11577.63010469964, 7887.241148002915, 5373.169842548206, 3660.462969891542, 2493.684276987749, 1698.8182436059901,
              1157.3170875884377],
        "b": [956.0544484807239, 669.2580636017437, 468.49460970316954, 327.9560027109897, 229.5760452448232, 160.7080221571654,
              112.49896895002968],
        "c": [964.9818138249601, 893.1525112126947, 826.6698883407587, 765.1359602196565, 708.1823662360571, 655.4681650353004,
              606.6777935438362],
        "s": [98.25000062856788, 405.38239180201197, 1253.2858784776479, 2824.1153295824233, 4614.82115237128, 5462.416753447383,
              4682.502774825486]}
    samples = [{"name": key, "channel": "r", "yields": yields[key],
                "modifiers": [{"type": "constrained-normalization", "parameter": name, "hi": pair[0], "lo": pair[1]}
                              for name, pair in zip(names, pairs) if pair]} for key, pairs in hi_lo.items()]
    samples[-1]["modifiers"].append({"type": "poi", "parameter": "mu"})
    widths = (0.06977355717084599, 0.1051548414443369, 0.17534767741140384)
    return {"schema_version": "1.0", "name": "x", "poi": "mu",
            "channels": [{"name": "r", "role": "signal-region", "observed": [16510, 11777, 9114, 8133, 8209, 8006, 6422]}],
            "samples": samples,
            "constraints": [{"parameter": name, "form": "gaussian", "width": width} for name, width in zip(names, widths)],
            "parameters": [{"name": "mu", "role": "poi", "init": 0.1, "lower": 0.0}]
            + [{"name": name, "role": "nuisance", "init": 0.0, "constraint": name} for name in names]}


def q_tilde(n, b, s):
    """2 ln L(best s >= 0) / L(s) of a count n with a known background b."""
    best = max(n - b, 0.0)
    return 2.0 * (s - best - (n * math.log((s + b) / (best + b)) if n else 0.0))


def scipy_limit(n, b, cl):
    from scipy.optimize import brentq
    from scipy.stats import norm

    def log_cls(s):
        q, qa = q_tilde(n, b, s), q_tilde(b, b, s)
        ra = math.sqrt(qa)
        if q <= qa:
            return norm.logsf(math.sqrt(q)) - norm.logcdf(ra - math.sqrt(q))
        return norm.logsf((q + qa) / (2 * ra)) - norm.logsf((q - qa) / (2 * ra))
    return brentq(lambda s: log_cls(s) - math.log(1 - cl), 1e-3, 20.0 * math.sqrt(b) + 20.0, xtol=1e-12)


def rounded_cls(q, qa):
    """The ratio of 1 - Phi, as it was."""
    ra = math.sqrt(qa)
    top, bottom = 1.0 - NORMAL.cdf((q + qa) / (2 * ra)), 1.0 - NORMAL.cdf((q - qa) / (2 * ra))
    return top / bottom if bottom > 0 else 1.0


class TestTail(unittest.TestCase):
    @unittest.skipUnless(HAVE_SCIPY, "needs SciPy")
    def test_limit_far_below_the_background_against_scipy(self):
        for n, b in DEFICITS:
            for cl in (0.9, 0.95):
                with self.subTest(n=n, b=b, cl=cl):
                    code, out = run(iv, "cls", count_model(n, b), "--cl", str(cl))
                    self.assertEqual((code, out["status"]), (0, "ok"))
                    ref = scipy_limit(n, b, cl)
                    self.assertLess(abs(out["upper_limit"] - ref), 1e-6 * ref)

    @unittest.skipUnless(HAVE_SCIPY, "needs SciPy")
    def test_multibin_limit_far_below_the_background(self):
        # equal signal-to-background in both bins: one count of the summed numbers
        doc = {"bins": [{"n": 0, "s": 1.0, "b": 100.0}, {"n": 0, "s": 1.0, "b": 100.0}]}
        code, out = run(ll, "multibin-limit", doc, "--seed", "1", flag="--input")
        self.assertEqual(code, 0)
        ref = scipy_limit(0, 200.0, 0.95) / 2.0
        self.assertLess(abs(out["asymptotic_observed_cls_upper_limit"] - ref), 1e-5 * ref)

    def test_data_near_the_model_with_a_false_step_in_the_search(self):
        # found by the tenth review: 3.764 was printed; 1.056 is the root of the review's own likelihood and CLs
        code, out = run(iv, "cls", three_nuisances(), "--cl", "0.9")
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertAlmostEqual(out["upper_limit"], 1.056, delta=1e-3)
        self.assertGreater(out["upper_limit"], out["clsb_upper_limit"])
        self.assertLess(out["upper_limit"], out["expected"]["median"])

    @unittest.skipUnless(HAVE_MPMATH, "needs mpmath")
    def test_cls_against_the_integrals_of_the_density(self):
        # 300 ordinary data sets (4 sigma above to 4 sigma below the background) and 100 in the lower tail
        import mpmath as mp
        rng = random.Random(4)
        with mp.workdps(30):
            def ratio(first, second):
                """Integral of the density above first over that above second."""
                def above(x):
                    width = 1 / (1 + max(x, 0))
                    return mp.quad(lambda u: mp.exp(-x * u - u * u / 2), [0, width, 4 * width, 16 * width, 64 * width + 12])
                return mp.exp((second * second - first * first) / 2) * above(first) / above(second)
            for k in range(400):
                root_a = 10.0 ** rng.uniform(-2.0, 0.6)
                deficit = rng.uniform(-4.0, 4.0) if k < 300 else rng.uniform(4.0, 60.0)
                qa = root_a * root_a
                q = qa + 2.0 * root_a * deficit if deficit > 0 else max(root_a + deficit, 0.0) ** 2
                ra, root = mp.sqrt(mp.mpf(qa)), mp.sqrt(mp.mpf(q))
                ref = ratio(root, root - ra) if q <= qa else ratio((mp.mpf(q) + qa) / (2 * ra), (mp.mpf(q) - qa) / (2 * ra))
                with self.subTest(root_a=root_a, deficit=deficit):
                    self.assertLess(abs(ll._cls_asymptotic(q, qa) - float(ref)), 1e-11)

    def test_cls_within_the_mills_bounds(self):
        for low in (4.5, 7.0, 9.0, 20.0, 37.0, 60.0, 1000.0):
            for ra in (1e-3, 0.05, 0.3, 1.0):
                with self.subTest(low=low, ra=ra):
                    high, q = low + ra, ra * ra + 2.0 * ra * low
                    scale = math.exp(-0.5 * q)
                    least = scale * high / (high * high + 1.0) * low
                    most = scale / high * (low * low + 1.0) / low
                    value = ll._cls_asymptotic(q, ra * ra)
                    self.assertGreaterEqual(value, least * (1 - 1e-12))
                    self.assertLessEqual(value, most * (1 + 1e-12))

    def test_cls_falls_with_the_signal(self):
        for n, b in DEFICITS:
            previous = 1.0
            for k in range(1, 60):
                s = 0.25 * k
                q, qa = q_tilde(n, b, s), q_tilde(b, b, s)
                value = ll._cls_asymptotic(q, qa)
                with self.subTest(n=n, b=b, s=s):
                    self.assertLess(value, previous)
                    self.assertGreaterEqual(value, iv._clsb_asymptotic(q, qa))
                previous = value

    def test_the_two_forms_agree_where_they_meet(self):
        for ra in (0.01, 0.5, 3.0):
            below, above = (ll._cls_asymptotic(ra * ra + 2 * ra * x, ra * ra) for x in (4.0 - 1e-13, 4.0 + 1e-13))
            self.assertLess(abs(below - above), 1e-10)

    def test_negative_control_the_old_ratio(self):
        self.assertEqual(rounded_cls(q_tilde(0, 880.0, 3.0), q_tilde(880.0, 880.0, 3.0)), 1.0)
        self.assertGreater(abs(rounded_cls(q_tilde(0, 80.0, 3.0), q_tilde(80.0, 80.0, 3.0)) - 0.05), 0.02)
        q, qa = q_tilde(8, 12.0, 6.0), q_tilde(12.0, 12.0, 6.0)      # an ordinary deficit: the same number
        self.assertEqual(ll._cls_asymptotic(q, qa), rounded_cls(q, qa))

if __name__ == "__main__":
    unittest.main()
