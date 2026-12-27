"""efficiency.py turn-on, opt-in extension (trigger-selection gate C3), fast tier: the errors, warnings and flags beside the
threshold, and scans with many distinct x or with x far away from 0. The registered designs, options and hostile input are
in test_efficiency_turn_on.py. All inputs SYNTHETIC."""
import math
import tracemalloc
import unittest
from unittest import mock

from tests.skills.hep_statistics import test_efficiency_turn_on as basic
from tests.skills.hep_statistics.test_efficiency_turn_on import KS, NS, XS, Base, deviance, ledger, points

try:
    import numpy as np
    import scipy.optimize
    import scipy.stats
except ImportError:  # pragma: no cover
    np = None


def edge(count=30, n=5000, a=0.95, mu=15.0, sigma=4.0, high=45.0, width=2.5):
    x = np.arange(count) * 2.0 + 1.0
    curve = a * scipy.stats.norm.cdf((x - mu) / sigma) * scipy.stats.norm.cdf((high - x) / width)
    return x.tolist(), np.round(n * curve).astype(int).tolist(), [n] * count


class SecondaryOutputs(Base):
    """Review round 2, F6: one test per planted fault that no test saw."""

    def test_weighted_points_in_any_order(self):
        doc = basic.Extension.weighted(None, 0.5)
        _, right = self.run_tool(doc, "--weighted-events", "--free-plateau", "--range", 0, 11)
        order = np.random.default_rng(7342).permutation(len(XS))
        _, out = self.run_tool({"points": [doc["points"][i] for i in order]}, "--weighted-events", "--free-plateau", "--range", 0, 11)
        self.assertEqual((out["threshold"], out["curve"], out["effective_counts"]),
                         (right["threshold"], right["curve"], right["effective_counts"]))

    def test_error_of_the_plateau_end(self):
        out = self.tool.turn_on_extended(*edge(), free=True, falling=True, declared_range=(0, 60))
        value = {q: v["value"] for q, v in out["parameters"].items()}
        order = out["parameter_order"]

        def end(v):
            def curve(q):
                return scipy.stats.norm.cdf((q - v["mu"]) / v["sigma"]) * scipy.stats.norm.cdf((v["mu_high"] - q) / v["sigma_high"])
            top = scipy.optimize.minimize_scalar(lambda q: -curve(q), bounds=(0, 60), method="bounded", options={"xatol": 1e-10})
            return scipy.optimize.brentq(lambda q: curve(q) + 0.99 * top.fun, top.x, 60)
        self.assertAlmostEqual(out["plateau_end"]["value"], end(value), delta=1e-6)
        slope = np.array([(end({**value, q: value[q] + 1e-3}) - end({**value, q: value[q] - 1e-3})) / 2e-3 for q in order])
        own = math.sqrt(slope @ np.array(out["covariance"]) @ slope)
        self.assertAlmostEqual(out["plateau_end"]["sigma_inverse_fisher"], own, delta=1e-3 * own)
        self.assertGreater(abs(out["threshold"]["sigma_inverse_fisher"] / own - 1), 0.1)

    def test_width_known_only_within_many_e_folds_is_undetermined(self):
        # converged minima; own errors of log sigma 9.9 and 7.9
        for x, k, n, options in (
                ([0.2962, 0.2976, 0.8927, 0.8992, 0.9317], [59, 43, 97, 98, 94], 100, {"free": True, "shape": "logistic"}),
                ([0.0445, 0.0981, 0.2844, 0.3207, 0.4641, 0.6606, 0.7227, 0.7486, 0.8821, 0.9877],
                 [0, 0, 0, 0, 0, 22, 22, 25, 21, 22], 35, {"plateau": 0.6626080889560985, "shape": "gompertz"})):
            out = self.tool.turn_on_extended(x, k, [n] * len(x), **options)
            self.assertEqual((out["parameters"], out["failures"]["fits"]), (None, 1))
            self.assertIn("do not determine every position and width", out["failures"]["reasons"][0])

    def test_expected_failures_count_too(self):
        x = [float(q) for q in range(12)]
        k = [400, 900, 2000, 5000, 9000, 9900, 9990, 9999, 10000, 10000, 10000, 9999]
        _, out = self.run_tool(points(x, k, [10000] * 12), "--free-plateau", "--shape", "logistic")
        p = np.array(out["fitted_efficiency"])
        self.assertGreater(10000 * p.min(), 5)
        self.assertAlmostEqual(out["min_expected_count"], 10000 * float(np.minimum(p, 1 - p).min()), places=6)
        self.assertLess(out["min_expected_count"], 5)
        self.assertIsNone(out["goodness_of_fit"]["p_value_asymptotic"])

    def test_the_worst_bin_decides_every_warning(self):
        good = points(XS, KS, NS)
        wide = points(XS, [round(1000 * scipy.stats.norm.cdf((q - 7) / 4)) for q in XS], [1000] * 12)
        jagged = points(XS, [0, 0, 1, 5, 17, 48, 80, 93, 60, 98, 60, 97], NS)
        short = points(XS[:9], KS[:9], NS[:9])
        x, k, n = edge()
        both, part = points(x, k, n), points(x[:22], k[:22], n[:22])
        weighted = basic.Extension.weighted(None, 1.0)
        few = {"points": [{**q, "passed": q["passed"][::12], "weights": q["weights"][::12]} for q in weighted["points"]]}
        for name, fine, bad, options in (
                ("plateau-reached", good, wide, ("--range", 0, 11)),
                ("deviance-per-degree-of-freedom", good, jagged, ("--range", 0, 11)),
                ("range-covered-by-points", good, short, ("--range", 0, 11)),
                ("falling-edge-in-data", both, part, ("--with-falling-edge",)),
                ("turn-on-effective-trials", weighted, few, ("--weighted-events",))):
            for order, action in (((fine, bad), "warned"), ((bad, fine), "warned"), ((fine, fine), "none")):
                doc = {"bins": [{"bin": str(i), **q} for i, q in enumerate(order)]}
                _, out = self.run_tool(doc, "--secondary-bins", "--free-plateau", *options)
                self.assertTrue(all(q["fit_converged"] for q in out["bins"]), name)
                self.assertEqual(ledger(out)[name]["action"], action, name)

    def test_fixed_amplitude_check_keeps_the_falling_edge(self):
        doc = points(*edge())
        options = ("--with-falling-edge", "--range", 0, 60)
        _, fixed = self.run_tool(doc, "--plateau", 0.94, *options)
        _, free = self.run_tool(doc, "--free-plateau", *options)
        cost = fixed["goodness_of_fit"]["value"] - free["goodness_of_fit"]["value"]
        self.assertGreater(cost, 4)
        self.assertAlmostEqual(fixed["fixed_amplitude_deviance_cost"], cost, places=5)

    def test_range_one_step_beyond_the_points_is_covered(self):
        for high, covered in ((12, True), (13, False)):
            out = self.tool.turn_on_extended(XS, KS, NS, free=True, declared_range=(0, high))
            self.assertEqual(out["range_covered_by_points"], covered)
        self.assertFalse(self.tool.turn_on_extended(XS, KS, NS, free=True, declared_range=(-2, 11))["range_covered_by_points"])

    def test_curve_is_tabulated_finely(self):
        out = self.tool.turn_on_extended(XS, KS, NS, free=True, declared_range=(0, 11))
        x = [q["x"] for q in out["curve"]]
        self.assertLessEqual(max(np.diff(x)), 11 / 200 + 1e-9)

    def test_refused_steps_do_not_end_the_search(self):
        real, right = self.tool._solve_turn_on, self.tool.turn_on_extended(XS, KS, NS, free=True, declared_range=(0, 11))
        t, error = right["threshold"]["value"], right["threshold"]["sigma_inverse_fisher"]

        def first_refused(*a, **q):  # the first constrained fits find nothing
            far = len(a) > 6 and a[6] is not None and len(refused) < 6
            if far:
                refused.append(1)
                return None
            return real(*a, **q)
        refused: list = []
        with mock.patch.object(self.tool, "_solve_turn_on", first_refused):
            out = self.tool.turn_on_extended(XS, KS, NS, free=True, declared_range=(0, 11))
        self.assertEqual((len(refused), out["failures"]["reasons"]), (6, []))
        self.assertAlmostEqual(out["threshold"]["interval"][0], right["threshold"]["interval"][0], delta=1e-4 * error)
        self.assertLess(out["threshold"]["interval"][0], t)


class LargeScans(Base):
    """Review round 3, F1 and F2: many distinct x, and x far away from 0 compared with the length of the scan."""

    @staticmethod
    def events(size, n=1, width=0.1, seed=7351, regular=False):
        rng = np.random.default_rng(seed)
        x = np.linspace(0, 1, size) if regular else np.sort(rng.uniform(0, 1, size))
        return x, rng.binomial(n, 0.95 * scipy.stats.norm.cdf((x - 0.4) / width)).astype(float), np.full(size, float(n))

    def both_ways(self, size, **changed):
        """_scan and _coarse_starts for several kinds of scan, as they are and with `changed` in the module, and x, k, n."""
        for shape, free, falling, single, width in (("erf", True, False, True, 0.1), ("logistic", False, False, False, 0.02),
                                                    ("gompertz", True, True, False, 0.1), ("erf", False, True, True, 0.001)):
            x, k, n = self.events(size, 10, width)
            args = (shape, x, k, n, 0.95, free)
            other = 1.0 if single else scipy.stats.norm.cdf((x - 0.2) / 0.1 if falling else (0.8 - x) / 0.1)
            with np.errstate(all="ignore"):
                found = self.tool._scan(*args, other, falling), np.array(self.tool._coarse_starts(*args, falling, 16))
                with mock.patch.multiple(self.tool, **changed):
                    whole = self.tool._scan(*args, other, falling), np.array(self.tool._coarse_starts(*args, falling, 16))
            yield found, whole, (x, k, n)

    def test_blocks_give_the_cells_of_one_table_bit_for_bit(self):
        self.assertGreater(len(self.tool._blocks(17 * 30 * 20, 30)), 1)
        for size in (9, 30, 101):
            for found, whole, _ in self.both_ways(size, _blocks=lambda rows, points: [slice(0, rows)]):
                for a, b in zip(found, whole):
                    np.testing.assert_array_equal(a, b)

    def test_points_far_from_the_edge_are_added_up_without_an_effect(self):
        self.assertGreater(320, self.tool.LONG_SCAN)
        kinds = list(self.both_ways(320, LONG_SCAN=10 ** 9))
        for found, single, _ in kinds[:3]:
            np.testing.assert_allclose(found[0], single[0], rtol=1e-12)
        # a falling step: cells narrower than the space between two points tie, and rounding decides which one is taken
        found, single, counts = kinds[3]
        lowest = [deviance("erf", (q[0, 0], 0.0, 1e-9, q[0, 1], math.exp(q[0, 2])), *counts) for q in (found[0], single[0])]
        self.assertAlmostEqual(*lowest, places=8)

    def test_memory_of_the_scan(self):
        for size, regular in ((1500, True), (600, False)):  # in one table: 10 GB and 5 GB
            x, k, n = self.events(size, 20, regular=regular)
            tracemalloc.start()
            try:
                with np.errstate(all="ignore"):
                    self.tool._scan("erf", x, k, n, 1.0, True)
                    self.tool._coarse_starts("erf", x, k, n, 1.0, True, True, 16)
                self.assertLess(tracemalloc.get_traced_memory()[1], 1e8)
            finally:
                tracemalloc.stop()

    def test_event_level_input(self):
        x, k, n = self.events(2000)
        out = self.tool.turn_on_extended(x, k, n, free=True, declared_range=(0, 1))
        self.assertEqual(out["failures"]["reasons"], [])
        plain = self.tool.turn_on(x.tolist(), k.astype(int).tolist(), n.astype(int).tolist(), free=True)
        for a, b in (("mu", "mu"), ("sigma", "sigma"), ("plateau", "amplitude")):
            self.assertAlmostEqual(plain["parameters"][a]["value"], out["parameters"][b]["value"], delta=1e-5)
        low, high = out["threshold"]["interval"]
        truth = 0.4 + 0.1 * scipy.stats.norm.ppf(0.99)
        self.assertTrue(truth - 0.1 < low < out["threshold"]["value"] < high < truth + 0.1)

    def test_too_many_points_are_refused_with_advice(self):
        good = points(XS, KS, NS)
        for options in ((), ("--with-falling-edge",)):
            limit = self.tool.MAX_DISTINCT_X[bool(options)]
            x, k, n = self.events(limit + 1)
            many = points(x.tolist(), k.astype(int).tolist(), [1] * len(x))
            code, out = self.run_tool(many, "--shape", "erf", "--free-plateau", *options)
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertIn("bins of x", out["error"])
        doc = {"bins": [{"bin": "good", **good}, {"bin": "many", **many}]}
        with mock.patch.dict(self.tool.MAX_DISTINCT_X, {False: 1500}):
            code, out = self.run_tool(doc, "--secondary-bins", "--free-plateau")
        self.assertEqual((code, out["status"], [q["fit_converged"] for q in out["bins"]]), (1, "failed", [True, False]))
        self.assertIn("bins of x", out["bins"][1]["failures"]["reasons"][0])

    def test_no_memory_is_a_stated_failure(self):
        for doc, options in ((points(XS, KS, NS), ()), ({"bins": [{"bin": "a", **points(XS, KS, NS)}]}, ("--secondary-bins",))):
            with mock.patch.object(self.tool, "_scan", side_effect=MemoryError):
                code, out = self.run_tool(doc, "--shape", "erf", *options)
            self.assertEqual((code, out["status"], out["parameters"], out["failures"]["fits"]), (1, "failed", None, 1))
            self.assertIn("not enough memory", out["failures"]["reasons"][0])

    def test_failure_far_from_zero_names_the_offset(self):
        x = np.linspace(0, 1, 20)
        k = np.random.default_rng(7352).binomial(10 ** 8, 0.95 * scipy.stats.norm.cdf((x - 0.4) / 0.12))
        out = self.tool.turn_on_extended(x, k, [1e8] * 20, free=True, declared_range=(0, 1))
        self.assertEqual(out["failures"]["reasons"], [])
        out = self.tool.turn_on_extended(x + 1e9, k, [1e8] * 20, free=True, declared_range=(1e9, 1e9 + 1))
        self.assertEqual(out["failures"]["fits"], 1)
        self.assertIn("subtract a constant from x", out["failures"]["reasons"][0])
        self.assertNotIn("points do not determine", out["failures"]["reasons"][0])
        step = [0] * 10 + [100] * 10
        out = self.tool.turn_on_extended(x + 100, step, [100] * 20, free=True)
        self.assertIn("points do not determine", out["failures"]["reasons"][0])
        self.assertNotIn("subtract", out["failures"]["reasons"][0])


if __name__ == "__main__":
    unittest.main()
