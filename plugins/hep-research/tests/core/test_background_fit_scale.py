"""Background-function fits in any unit of the variable and with many events (follow-up of sci-fix
BACKGROUND-YIELD-ERROR-ROUNDING): the fits ran with steps of 1e-4 max(1, |parameter|), so a Landau peak at 0.003 GeV and
sums of exponentials above 1e7 events ended as not converged although the minimum had been found."""
import itertools
import math
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

try:
    import numpy as np
    from scipy import integrate, optimize, stats
except ImportError:
    np = None
from core.stats import background_families as bf  # noqa: E402

LANDAU, EXPONENTIALS = {"family": "landau", "order": 0}, {"family": "exp-sum", "order": 2}


def landau_counts(unit):
    """Rounded contents of 40 bins from 2 to 8 (in 1 / unit), peak 3, width 0.3, and 5,000 events."""
    edges = np.linspace(2.0, 8.0, 41)
    dens = [integrate.quad(lambda x: stats.landau.pdf((x - 3.0) / 0.3) / 0.3, a, b)[0] for a, b in zip(edges, edges[1:])]
    return edges * unit, np.round(5000.0 * np.array(dens))


def exponential_counts(events):
    edges = np.linspace(0.0, 1.0, 41)
    prim = lambda x: -np.exp(-x) - np.exp(-6.0 * x) / 6.0  # noqa: E731
    share = np.diff(prim(edges)) / (prim(1.0) - prim(0.0))
    return edges, np.round(events * share * (1.0 + 2.0 / math.sqrt(events / 40.0) * np.cos(np.arange(40.0))))


@unittest.skipIf(np is None or not hasattr(stats, "landau"), "needs numpy and scipy.stats.landau")
class FitScale(unittest.TestCase):
    def fitted(self, spec, edges, counts, signal=None):
        model = bf.Model(spec, edges)
        if signal:
            model.signal = bf.signal_template(model.edges, *signal)
        got = bf.fit(model, counts, "free" if signal else None)
        self.assertTrue(got["converged"], got["verdict"])
        return got

    def test_landau_in_any_unit(self):
        """Invariance: the unit of x changes the peak and the width only."""
        want = self.fitted(LANDAU, *landau_counts(1.0), (6.0, 0.3))
        for unit in (1e-9, 1e-3, 1e3, 1e6):
            with self.subTest(unit):
                got = self.fitted(LANDAU, *landau_counts(unit), (6.0 * unit, 0.3 * unit))
                size = np.array([1.0, unit, 1.0, 1.0])
                pull = (np.array(got["x"]) - [0.0, 0.0, math.log(unit), 0.0]) / size - want["x"]
                error = np.sqrt(np.diag(want["cov"]))
                self.assertLess(np.max(np.abs(pull / error)), 1e-3)
                self.assertLess(np.max(np.abs(np.sqrt(np.diag(got["cov"])) / size / error - 1.0)), 1e-3)

    def test_landau_in_a_small_unit_against_scipy(self):
        """Oracle (independent implementation): bin contents by scipy.integrate, minimized by scipy.optimize in MeV."""
        edges, counts = landau_counts(1e-3)
        got = self.fitted(LANDAU, edges, counts)

        def nll(p):
            mean = [math.exp(p[0]) * integrate.quad(lambda x: stats.landau.pdf((x - p[1]) / math.exp(p[2])) / math.exp(p[2]),
                                                    a, b)[0] for a, b in zip(1e3 * edges, 1e3 * edges[1:])]
            return float(np.sum(np.array(mean) - counts * np.log(mean)))
        best = optimize.minimize(nll, [8.5, 3.0, -1.2], method="Nelder-Mead", options={"xatol": 1e-6, "fatol": 1e-7})
        here = [got["theta"][0], 1e3 * got["theta"][1], got["theta"][2] + math.log(1e3)]
        self.assertLess(np.max(np.abs((np.array(here) - best.x) / [0.014, 0.007, 0.017])), 0.01)

    def test_yield_beside_the_background_with_many_events(self):
        """Oracle (by construction): contents equal to a member of the family plus a signal of 0.07 sqrt(N) events, about
        a fifth of its error, have their minimum there. The first correction ended at a yield of 0 and called it converged."""
        x = np.linspace(100.0, 300.0, 41)
        power = lambda q: np.diff(x ** (1.0 - q) / (1.0 - q))  # noqa: E731
        shapes = {"power-law": (2, power(3.0)), "expo-poly": (2, -np.diff(np.exp(-0.01 * x))),
                  "bernstein": (3, np.diff(x - 0.001 * (x - 100.0) ** 2)), "landau": (0, None),
                  "exp-sum": (2, -np.diff(135.0 * np.exp(-0.02 * x) + 200.0 * np.exp(-0.005 * x)))}
        for (family, (order, shape)), events in itertools.product(shapes.items(), (1e6, 3e8, 1e10)):
            with self.subTest(family=family, events=events):
                model = bf.Model({"family": family, "order": order}, x.tolist())
                model.signal = np.diff(stats.norm.cdf(x, 200.0, 6.0))
                shape = model.background([0.0, 160.0, 2.0]) if shape is None else shape
                got = bf.fit(model, shape * events / shape.sum() + 0.07 * math.sqrt(events) * model.signal, "free")
                self.assertTrue(got["converged"], got["verdict"])
                self.assertAlmostEqual(got["mu"] / math.sqrt(events), 0.07, delta=1e-4)

    def test_signal_at_other_masses_against_least_squares(self):
        """Oracle (independent implementation): with 3e8 events the maximum likelihood is the weighted least squares of a
        polynomial of degree 3 plus the signal, linear in all parameters, to 1e-3 of the error."""
        x = np.linspace(100.0, 300.0, 41)
        shape = np.diff(x - 0.001 * (x - 100.0) ** 2)
        shape *= 3e8 / shape.sum()
        counts = shape + 0.0675 * math.sqrt(3e8) * np.diff(stats.norm.cdf(x, 200.0, 6.0))
        for mass, expected in ((180.0, -269.5), (200.0, 1169.1), (220.0, -234.9)):
            with self.subTest(mass=mass):
                t = (x - 200.0) / 100.0
                columns = [np.diff(t ** (j + 1)) for j in range(4)] + [np.diff(stats.norm.cdf(x, mass, 6.0))]
                rows = np.array(columns).T / np.sqrt(counts)[:, None]
                size = np.linalg.norm(rows, axis=0)
                want = np.linalg.lstsq(rows / size, np.sqrt(counts), rcond=None)[0][4] / size[4]
                error = math.sqrt(np.linalg.inv((rows / size).T @ (rows / size))[4, 4]) / size[4]
                got = self.fitted({"family": "bernstein", "order": 3}, x.tolist(), counts, (mass, 6.0))
                self.assertAlmostEqual(want, expected, delta=0.5)
                self.assertLess(abs(got["mu"] - want), 1e-3 * error)
                self.assertAlmostEqual(math.sqrt(got["cov"][-1][-1]) / error, 1.0, delta=1e-3)

    def test_landau_whose_lower_tail_vanishes(self):
        """Oracle (independent implementation): a narrow peak far above the lowest bins, whose means underflow to 0 for the
        first steps of the fit; Fisher scoring with the bin contents of scipy."""
        x = np.linspace(100.0, 300.0, 41)
        node, weight = np.polynomial.legendre.leggauss(16)
        at = 0.5 * (x[1:] + x[:-1])[:, None] + 2.5 * node
        content = lambda p: math.exp(p[0]) * (stats.landau.pdf((at - p[1]) / p[2]) / p[2] * 2.5 * weight).sum(axis=1)  # noqa: E731
        counts = np.round(content((math.log(7e5), 180.0, 6.0)))
        got = self.fitted(LANDAU, x.tolist(), counts)
        p = np.array([math.log(7e5), 180.0, 6.0])
        for _ in range(8):
            jac = np.array([(content(p + d) - content(p - d)) / 2e-4 for d in 1e-4 * np.eye(3)]).T
            mean = np.maximum(content(p), 1e-200)
            info = (jac / mean[:, None]).T @ jac
            p = p + np.linalg.solve(info, jac.T @ (counts / mean - 1.0))
        error = np.sqrt(np.diag(np.linalg.inv(info)))
        here = np.array([got["theta"][0], got["theta"][1], math.exp(got["theta"][2])])
        self.assertLess(np.max(np.abs((here - p) / error)), 0.01)

    def test_exponentials_with_many_events(self):
        """Oracle (analytic): the zero of the exact score of the closed-form bin contents, found by Fisher scoring."""
        for events in (1e5, 1e7, 1e9):
            with self.subTest(events=events):
                edges, counts = exponential_counts(events)
                got = self.fitted(EXPONENTIALS, edges, counts, (0.5, 0.04))
                signal = np.diff(stats.norm.cdf(edges, 0.5, 0.04))

                def parts(p):
                    amp, slope = np.exp([p[0], p[2]]), np.array([p[1], p[3]])
                    ends = np.exp(-np.outer(edges, slope))
                    area = (ends[:-1] - ends[1:]) / slope * amp
                    moment = np.outer(edges, 1.0 / slope) + 1.0 / slope ** 2
                    fall = -amp * ((moment * ends)[:-1] - (moment * ends)[1:])
                    return area.sum(1) + p[4] * signal, np.column_stack([area[:, 0], fall[:, 0], area[:, 1], fall[:, 1], signal])

                def score(p):
                    mean, rows = parts(p)
                    return rows.T @ (1.0 - counts / mean)
                p = np.array(got["x"])
                for _ in range(8):          # Fisher scoring to the zero of the exact score
                    mean, rows = parts(p)
                    p = p - np.linalg.solve((rows.T / mean) @ rows, score(p))
                mean, rows = parts(p)
                error = np.sqrt(np.diag(np.linalg.inv((rows.T / mean) @ rows)))
                self.assertLess(np.max(np.abs((np.array(got["x"]) - p) / error)), 1e-3)


if __name__ == "__main__":
    unittest.main()
