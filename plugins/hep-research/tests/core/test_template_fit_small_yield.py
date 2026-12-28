"""Template fits with a yield of a few events beside 1e5 or more (follow-up of sci-fix TEMPLATE-FIT-NAIVE-STALLED). All
inputs SYNTHETIC.

The search stopped when ln L, of the size n ln n of all observed, changed by 1e-10 of itself: 46 events of 2.5e6 gave the naive
yield 0, and 2 of 1e6 gave 2.16 +- 1.53. With separate templates the yield is the number of events in its bins."""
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

from core.stats import template_fit as tf  # noqa: E402

BINS = 20
GRID = [(i + 0.5) / BINS for i in range(BINS)]


def peak(centre, width):
    return [math.exp(-0.5 * ((x - centre) / width) ** 2) for x in GRID]


def simulated(shape, events=1e7):
    return [float(round(events * v / sum(shape))) for v in shape]


# shapes and yields; the first template does not overlap with the others
CASES = (((peak(0.8, 0.03), peak(0.2, 0.03)), (2.0, 1e6)), ((peak(0.8, 0.03), peak(0.2, 0.05)), (46.0, 2.5e6)),
         ((peak(0.8, 0.03), peak(0.2, 0.04), peak(0.35, 0.04)), (9.0, 6e5, 4e5)))
ORDINARY = ((peak(0.6, 0.1), [math.exp(-2.0 * x) for x in GRID]), (3000.0, 50000.0))


def document(case):
    rows = [simulated(s) for s in case[0]]
    observed = [float(round(sum(y * r[i] / sum(r) for y, r in zip(case[1], rows)))) for i in range(BINS)]
    return observed, rows


def fits(case, nuisance=False):
    """(yield, error) of the first template in every kind of fit, by name."""
    observed, rows = document(case)
    names = [f"t{i}" for i in range(len(rows))]
    weighted = {"data": observed, "templates": {n: {"sumw": r, "sumw2": r} for n, r in zip(names, rows)}}
    if nuisance:
        weighted["nuisances"] = [{"name": "norm", "kind": "norm", "template": "t1", "sigma": 0.1}]
        plain = {}
    else:
        plain = tf.bb_fit({"data": observed, "templates": dict(zip(names, rows))})
    out = {"plain " + k: plain[k] for k in ("naive", "barlow_beeston") if k in plain}
    out.update({"weighted " + k: v for k, v in tf.wbb_fit(weighted).items() if k in ("naive", "barlow_beeston")})
    return {k: (v["t0"]["yield"], v["t0"]["error"]) for k, v in out.items()}


def poisson_nll(yields, observed, rows):
    mean = np.asarray(yields) @ np.array([np.array(r) / sum(r) for r in rows])
    return float(np.sum(stats.poisson(mean[mean > 0]).logpmf(np.array(observed)[mean > 0]))) * -1.0


class SmallYield(unittest.TestCase):
    def test_against_the_count_in_its_own_bins(self):
        """Oracle (closed form): n +- sqrt(n), n the events in the bins of the first template (exact for 1e7 simulated)."""
        for case in CASES:
            observed, _ = document(case)
            n = sum(observed[BINS // 2 + 4:])
            for nuisance in (False, True):
                for kind, (value, error) in fits(case, nuisance).items():
                    with self.subTest(yields=case[1], kind=kind, nuisance=nuisance):
                        self.assertLess(abs(value - n) / math.sqrt(n), 1e-2)
                        self.assertIsNotNone(error)
                        self.assertLess(abs(error / math.sqrt(n) - 1.0), 5e-3)

    @unittest.skipIf(np is None, "needs numpy and scipy")
    def test_against_scipy(self):
        """Oracle (third party): scipy.stats' Poisson probabilities, maximized over the logarithm of the first yield."""
        for case in CASES:
            with self.subTest(yields=case[1]):
                observed, rows = document(case)

                def profile(u):
                    return poisson_nll([math.exp(u), *np.array(case[1][1:]) * 1.0], observed, rows)
                best = math.exp(optimize.minimize_scalar(profile, bounds=(-3.0, 8.0), method="bounded",
                                                         options={"xatol": 1e-8}).x)
                self.assertLess(abs(fits(case)["plain naive"][0] - best) / math.sqrt(best), 1e-2)

    def test_the_fit_is_not_improved_by_the_true_yields(self):
        """Invariant: no other yields give a higher ln L."""
        for case in CASES:
            with self.subTest(yields=case[1]):
                observed, rows = document(case)
                mc = [sum(r) for r in rows]
                yields = tf.fit_yields(observed, rows, mc, "naive")[0]
                self.assertGreater(tf._ll_naive(observed, rows, mc, yields, True),
                                   tf._ll_naive(observed, rows, mc, [float(sum(observed[BINS // 2 + 4:])), *case[1][1:]], True) - 1e-3)

    def test_an_ordinary_fit_keeps_its_value(self):
        observed, rows = document(ORDINARY)
        args = (observed, rows, [sum(r) for r in rows], "naive")
        now = tf.fit_yields(*args)[0]
        with mock.patch.object(tf, "_polish", lambda ll, x, observed, probs: x, create=True):
            self.assertLess(abs(tf.fit_yields(*args)[0][0] / now[0] - 1.0), 1e-3)

    def test_negative_control_the_search_alone(self):
        with mock.patch.object(tf, "_polish", lambda ll, x, observed, probs: x, create=True):
            self.assertLess(fits(CASES[1])["plain naive"][0], 1.0)


if __name__ == "__main__":
    unittest.main()
