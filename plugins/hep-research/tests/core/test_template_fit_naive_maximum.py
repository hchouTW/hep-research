"""The naive template fit reaches the maximum of its likelihood (sci-fix TEMPLATE-FIT-NAIVE-STALLED): from the equal split alone
the search could stop with a yield at its floor, up to 14 in ln L below the maximum, with status ok. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:  # pragma: no cover
    np = None

from core.stats import template_fit as TF  # noqa: E402

BINS = 40
GRID = [(i + 0.5) / BINS for i in range(BINS)]
SHAPES = {"line": lambda x: math.exp(-0.5 * ((x - 0.5) / 0.1) ** 2) + 0.05, "steep": lambda x: math.exp(-2.0 * x),
          "less": lambda x: math.exp(-1.5 * x), "linear": lambda x: 1.0 + 0.2 * x, "square": lambda x: x * x,
          "falling": lambda x: 1.0 - 0.2 * x, "rising": lambda x: math.exp(2.1 * x)}
YIELDS = {"four": {"line": 2e3, "steep": 5e4, "less": 2.8e4, "linear": 2e4},
          "five": {"line": 2e3, "steep": 4e4, "less": 2.8e4, "linear": 2e4, "square": 1e4},
          "line": {"line": 3e3, "steep": 2.997e6}, "weighted": {"line": 3e5, "falling": 6e3, "rising": 3e5}}


def case(name):
    """Asimov data (rounded) and templates of 3e7 simulated events."""
    true = YIELDS[name]
    templates = {}
    for t in true:
        values = [SHAPES[t](x) for x in GRID]
        templates[t] = [float(round(3e7 * v / sum(values))) for v in values]
    observed = [float(round(sum(true[t] * templates[t][i] / sum(templates[t]) for t in true))) for i in range(BINS)]
    return {"data": observed, "templates": templates}


def shares(doc):
    return [[v / sum(row) for v in row] for row in doc["templates"].values()]


def log_l(doc, yields):
    """The Poisson log-likelihood by scipy.stats."""
    nu = np.array(yields) @ np.array(shares(doc))
    return float(stats.poisson(nu).logpmf(np.array(doc["data"])).sum())


def naive(doc, nuisances=False):
    if nuisances:       # a free-standing nuisance with a narrow constraint: the weighted-model fit
        t = list(doc["templates"])[-1]
        doc = {**doc, "nuisances": [{"name": "l", "kind": "norm", "template": t, "sigma": 0.1}]}
        out = TF.wbb_fit(doc)["naive"]
    else:
        out = TF.bb_fit(doc)["naive"]
    return [out[t]["yield"] for t in doc["templates"]]


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Maximum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {name: case(name) for name in YIELDS}
        cls.fits = {name: naive(doc) for name, doc in cls.docs.items()}

    def test_against_scipy(self):
        """Oracle (third party): the maximum of the scipy.stats likelihood by scipy.optimize (SLSQP) from five starts."""
        for name in YIELDS:
            doc = self.docs[name]
            total, k = sum(doc["data"]), len(YIELDS[name])
            a = np.array(shares(doc))
            d = np.array(doc["data"])

            def f(u):
                nu = total * u @ a
                return float((nu - d * np.log(nu)).sum())

            def g(u):
                return total * (a @ (1.0 - d / (total * u @ a)))
            best = max(log_l(doc, total * optimize.minimize(
                f, np.random.default_rng(s).dirichlet(np.ones(k)), jac=g, bounds=[(1e-12, None)] * k, method="SLSQP",
                options={"ftol": 1e-15, "maxiter": 1000}).x) for s in range(5))
            with self.subTest(name):
                self.assertGreater(log_l(doc, self.fits[name]), best - 0.1)
            if name == "weighted":           # the parent left the second yield at 0 here
                with self.subTest(name, nuisances=True):
                    self.assertGreater(log_l(doc, naive(doc, True)), best - 0.1)

    def test_not_below_the_true_yields(self):
        """Oracle (symbolic): the maximum cannot lie below ln L at the true yields, from the sympy.stats Poisson density
        (30 digits)."""
        try:
            import sympy as sp
            from sympy import stats as ss
        except ImportError:
            self.skipTest("needs sympy")
        n, rate = sp.symbols("n", integer=True, positive=True), sp.symbols("rate", positive=True)
        log_p = sp.lambdify((n, rate), sp.expand_log(sp.log(ss.density(ss.Poisson("k", rate))(n)), force=True), "mpmath")

        def total(doc, yields):
            nu = np.array(list(yields)) @ np.array(shares(doc))
            return float(sum(log_p(int(c), sp.Float(float(v), 30)) for c, v in zip(doc["data"], nu)))
        for name, doc in self.docs.items():
            with self.subTest(name):
                self.assertGreater(total(doc, self.fits[name]), total(doc, YIELDS[name].values()) - 0.1)

    def test_a_fit_that_reached_the_maximum_is_unchanged(self):
        """Two different shapes and moderate yields: the same numbers as the single search."""
        doc = {"data": [30, 42, 55, 41, 28, 19], "templates": {"a": [100, 300, 500, 300, 100, 50], "b": [400, 380, 360, 340, 320, 300]}}
        with mock.patch.object(TF, "_more_starts", lambda y, total: []):
            one = TF.bb_fit(doc)["naive"]
        self.assertEqual(TF.bb_fit(doc)["naive"], one)

    def test_an_ordinary_fit_costs_what_one_start_costs(self):
        """The other starts and the last search are for ends that are not the maximum: 0.93.0 needed 540 and 611 evaluations
        of ln L for these two fits, the first correction 1,397 and 1,449."""
        for doc, before in (({"data": [30, 42, 55, 41, 28, 19], "templates": {"a": [100, 300, 500, 300, 100, 50],
                                                                             "b": [400, 380, 360, 340, 320, 300]}}, 540),
                            ({"data": [120, 180, 260, 310, 250, 160, 90, 60],
                              "templates": {"a": [5, 20, 80, 150, 90, 30, 8, 2],
                                            "b": [300, 310, 290, 260, 230, 190, 150, 120]}}, 611)):
            calls = []
            with mock.patch.object(TF, "_ll_naive", lambda *a, _f=TF._ll_naive: calls.append(1) or _f(*a)), \
                    mock.patch.object(TF, "_ll_bb", lambda *a, _f=TF._ll_bb: calls.append(1) or _f(*a)):
                TF.bb_fit(doc)
            self.assertLess(len(calls), 1.2 * before)

    def test_negative_control_one_start(self):
        doc = case("five")
        with mock.patch.object(TF, "_fit_naive", lambda fit, *rest: fit(None), create=True), \
                mock.patch.object(TF, "_polish", lambda ll, x, *rest: x, create=True):
            self.assertLess(log_l(doc, naive(doc)), log_l(doc, list(YIELDS["five"].values())) - 0.1)


if __name__ == "__main__":
    unittest.main()
