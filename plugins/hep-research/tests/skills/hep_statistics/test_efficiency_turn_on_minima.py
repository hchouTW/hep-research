"""efficiency.py turn-on, opt-in extension (trigger-selection gate C3), fast tier: the fit finds the lowest minimum or
says that there is no determined one, and the endpoints go past second minima. The registered designs, options and hostile
input are in test_efficiency_turn_on.py, secondary outputs and large scans in test_efficiency_turn_on_outputs.py. All
inputs SYNTHETIC."""
import math
import unittest
from unittest import mock

from tests.skills.hep_statistics import test_efficiency_turn_on as basic
from tests.skills.hep_statistics.test_efficiency_turn_on import KS, NS, XS, Base, deviance, ledger, points
from tests.skills.hep_statistics.test_efficiency_turn_on_outputs import edge

try:
    import numpy as np
    import scipy.optimize
    import scipy.stats
except ImportError:  # pragma: no cover
    np = None


class DeterminedMinimaAreFound(Base):
    """Review round 1, F1 to F5 and T3: scans whose minimum is well determined give a result. Not part of the gate."""

    @staticmethod
    def edge_curve(x, mu, sigma, mu_high, sigma_high):
        return scipy.stats.norm.cdf((x - mu) / sigma) * scipy.stats.norm.cdf((mu_high - x) / sigma_high)

    def test_scan_that_ends_on_the_falling_edge(self):
        ks = [6718, 23002, 59426, 113665, 168985, 207374, 226161, 232324, 233523, 233980, 233698, 233798, 233938, 233941, 233010, 202488]
        code, out = self.run_tool(points(np.linspace(0, 1, 16).tolist(), ks, [259889] * 16), "--with-falling-edge", "--free-plateau", "--range", 0, 1)
        self.assertEqual(code, 0, out["failures"] if "failures" in out else out)
        for name, value in (("mu", 0.20386), ("sigma", 0.10675), ("amplitude", 0.89988), ("mu_high", 1.0469), ("sigma_high", 0.0423)):
            self.assertAlmostEqual(out["parameters"][name]["value"], value, delta=6e-5)  # the reviewer's own fit
        self.assertEqual(ledger(out)["falling-edge-in-data"]["action"], "warned")
        ks = [107, 284, 736, 1770, 3662, 6038, 7930, 8964, 9416, 9593, 9661, 9685, 9695, 9697, 9604, 8161]
        code, out = self.run_tool(points(np.linspace(0, 60, 16).tolist(), ks, [10000] * 16), "--shape", "logistic", "--with-falling-edge", "--plateau", 0.97)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["parameters"]["mu_high"]["value"], 63.0, delta=0.01)

    def test_toys_with_the_edge_near_the_end_of_the_scan(self):
        rng = np.random.default_rng(7331)
        x = np.linspace(0, 60, 21)
        for position in (54.0, 57.0, 60.0, 63.0):
            for _ in range(4):
                k = rng.binomial(20000, 0.95 * self.edge_curve(x, 18, 5, position, 4.0))
                out = self.tool.turn_on_extended(x, k, [20000] * 21, free=True, falling=True, declared_range=(0, 60))
                self.assertEqual(out["failures"]["reasons"], [], position)
                self.assertLess(abs(out["parameters"]["mu_high"]["value"] - position), 5 * out["parameters"]["mu_high"]["sigma"])

    def test_undetermined_falling_edge_is_a_failed_fit(self):
        ks = [0, 0, 6, 65, 299, 671, 905, 964, 970, 970, 970, 970, 970, 970, 970, 948]  # one point falls: a ridge
        doc = points(np.linspace(0, 60, 16).tolist(), ks, [1000] * 16)
        code, out = self.run_tool(doc, "--with-falling-edge", "--plateau", 0.97)
        self.assertEqual((code, out["status"], out["parameters"], out["failures"]["fits"]), (1, "failed", None, 1))
        self.assertIn("do not determine", out["failures"]["reasons"][0])
        self.assertEqual(self.run_tool(doc, "--shape", "erf", "--plateau", 0.97)[0], 0)

    def test_true_plateau_of_one(self):
        scans = (([0, 0, 0, 0, 1, 13, 139, 1111, 4163, 9941, 15747, 18878, 19839, 19975, 19997] + [20000] * 10, 20000, (49.627, 49.737)),
                 ([0, 0, 0, 0, 0, 2, 2, 17, 83, 200, 313, 379, 397, 399] + [400] * 11, 400, (49.303, 50.075)))
        for ks, n, interval in scans:
            code, out = self.run_tool(points(list(range(2, 99, 4)), ks, [n] * 25), "--free-plateau", "--range", 0, 100)
            self.assertEqual((code, out["amplitude_at_bound"]), (0, True))
            for value, own in zip(out["threshold"]["interval"], interval):
                self.assertAlmostEqual(value, own, delta=1e-3)  # the reviewer's own profile
        rng = np.random.default_rng(7332)
        x = np.arange(30) * 2.0 + 1.0
        for sigma in (2.0, 3.0):
            for _ in range(20):
                k = rng.binomial(500, scipy.stats.norm.cdf((x - 30) / sigma))
                out = self.tool.turn_on_extended(x, k, [500] * 30, free=True, declared_range=(0, 60))
                self.assertEqual(out["failures"]["reasons"], [])
                fixed = self.tool.turn_on_extended(x, k, [500] * 30)
                self.assertLessEqual(out["goodness_of_fit"]["value"], fixed["goodness_of_fit"]["value"] + 1e-6)

    def test_interior_amplitude_close_to_one_is_kept(self):
        x = np.linspace(0, 60, 31)
        k = np.round(10 ** 6 * 0.9995 * scipy.stats.norm.cdf((x - 25) / 4)).astype(int)
        out = self.tool.turn_on_extended(x, k, [10 ** 6] * 31, free=True)
        self.assertFalse(out["amplitude_at_bound"])
        self.assertAlmostEqual(out["parameters"]["amplitude"]["value"], 0.9995, delta=1e-6)

    def test_pedestal_finds_the_lowest_minimum_and_warns(self):
        ks = [20, 16, 18, 10, 11, 14, 15, 17, 15, 14, 24, 12, 17, 15, 26, 149, 651, 1593, 2505, 2932, 3030, 3034, 3066, 3046, 3060,
              3031, 3033, 3017, 3042, 3000]
        code, out = self.run_tool(points(np.linspace(0, 1, 30).tolist(), ks, [3368] * 30), "--shape", "gompertz", "--free-plateau", "--range", 0, 1)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["goodness_of_fit"]["value"], 9046.60, delta=0.01)
        self.assertAlmostEqual(out["threshold"]["value"], 0.7893, delta=1e-4)
        self.assertEqual(ledger(out)["deviance-per-degree-of-freedom"]["action"], "warned")
        _, out = self.run_tool(points(XS, KS, NS), *basic.HostileInput.ALL)
        self.assertEqual(ledger(out)["deviance-per-degree-of-freedom"]["result"], "pass")

    def test_endpoint_far_from_the_threshold(self):
        ks = [0, 0, 0, 0, 47519, 2046341, 2739011, 2487824]
        ns = [1551863, 1893997, 3611279, 1611416, 4542518, 2558962, 3424780, 3109931]
        code, out = self.run_tool(points(np.linspace(0, 1, 8).tolist(), ks, ns), "--free-plateau", "--range", 0, 1)
        self.assertEqual(code, 0, out["failures"])
        low, high = out["threshold"]["interval"]
        self.assertAlmostEqual(low, 4 / 7, delta=1e-5)  # where the fifth point drops below a step-like rise the deviance jumps
        self.assertAlmostEqual(high, 0.6904, delta=1e-4)

    def test_step_like_rise_with_a_plateau_of_one_is_determined(self):
        x = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]  # two points on the rise determine mu and sigma; A = 1 has no error
        ks = [0, 0, 0, 1587, 8413, 9999, 10000, 10000]
        code, out = self.run_tool(points(x, ks, [10000] * 8), "--free-plateau", "--range", 0, 7)
        self.assertEqual((code, out["amplitude_at_bound"], out["parameters"]["amplitude"]["sigma"]), (0, True, 0.0))
        self.assertAlmostEqual(out["parameters"]["mu"]["value"], 3.5, delta=1e-2)
        _, fixed = self.run_tool(points(x, ks, [10000] * 8), "--shape", "erf", "--range", 0, 7)
        self.assertAlmostEqual(out["parameters"]["mu"]["sigma"], fixed["parameters"]["mu"]["sigma"], places=8)

    def test_endpoint_search_that_meets_a_lower_minimum_starts_the_fit_again(self):
        x, k, n = (np.array(q, float) for q in (XS, KS, NS))
        best = self.tool.turn_on_extended(x, k, n, free=True, declared_range=(0, 11))
        real, calls = self.tool._best_turn_on, []

        def too_high(*a):
            fit = real(*a)
            if not calls:  # the first free fit pretends to be a higher minimum
                calls.append(1)
                fit = {**fit, "deviance": fit["deviance"] + 5.0}
            return fit
        with mock.patch.object(self.tool, "_best_turn_on", too_high):
            out = self.tool.turn_on_extended(x, k, n, free=True, declared_range=(0, 11))
        self.assertAlmostEqual(out["goodness_of_fit"]["value"], best["goodness_of_fit"]["value"], places=8)
        for value, right in zip(out["threshold"]["interval"], best["threshold"]["interval"]):
            self.assertAlmostEqual(value, right, places=6)

    def test_jump_of_the_deviance_is_confirmed_from_inside(self):
        # stress case 1165: only one point with few events pins the start of a steep rise. Two starts that miss the
        # minimum in the same way must not end the search early (34.979 instead of the jump at the point, 34.822).
        x = [30.0, 34.822, 47.119, 60.0, 80.0, 100.0]
        ks, ns = [0, 51, 36, 847, 846, 850], [90000, 526382, 43, 1000, 1000, 1000]
        out = self.tool.turn_on_extended(x, ks, ns, free=True, declared_range=(0, 100), fraction=0.5)
        self.assertEqual(out["failures"]["reasons"], [])
        self.assertAlmostEqual(out["threshold"]["interval"][0], 34.822, delta=1e-3)

    def test_random_scans_have_an_interval(self):
        """A slice of the random comparison with an own fit: ordinary scans of every shape, free and fixed A."""
        rng = np.random.default_rng(7333)
        for i in range(60):
            shape, free = ("erf", "logistic", "gompertz")[i % 3], i % 2 == 0
            size = int(rng.integers(12, 40))
            x = np.linspace(0, 1, size)
            z = (x - rng.uniform(0.2, 0.6)) / rng.uniform(0.06, 0.15)
            g = {"erf": scipy.stats.norm.cdf(z), "logistic": 1 / (1 + np.exp(-z)), "gompertz": np.exp(-np.exp(-z))}[shape]
            n = np.full(size, int(10 ** rng.uniform(2.5, 5)))
            a = float(rng.choice([1.0, rng.uniform(0.5, 1)]))
            out = self.tool.turn_on_extended(x, rng.binomial(n, a * g), n, plateau=a, free=free, shape=shape,
                                             declared_range=(0, 1.0), fraction=(0.99, 0.9, 0.5)[int(rng.integers(3))])
            self.assertEqual(out["failures"]["reasons"], [], f"scan {i}")

    def test_second_minimum_of_the_constrained_fit(self):
        # stress case 34: near 1007.987 the search follows a rise of width 0.5, but a steeper one describes the points
        # better, so the interval goes on to the jump at the next point
        x = [1000.231552, 1000.92531, 1001.296359, 1001.641343, 1001.695554, 1002.874754, 1002.988946, 1003.282533, 1004.360607,
             1004.504209, 1005.329282, 1006.103209, 1008.111179, 1008.616595, 1008.830312, 1009.509364]
        ks = [0] * 12 + [13, 143016, 20, 27]
        ns = [18475, 43232, 44, 298, 178, 173908, 53, 344036, 3500, 52, 12273, 40, 20, 178555, 23, 32]
        out = self.tool.turn_on_extended(x, ks, ns, free=True, declared_range=(1000, 1010), fraction=0.5)
        self.assertEqual(out["failures"]["reasons"], [])
        self.assertAlmostEqual(out["threshold"]["interval"][1], 1008.1112, delta=1e-3)

    def test_search_that_runs_out_of_steps_says_so(self):
        x, k, n = (np.array(q, float) for q in (XS, KS, NS))
        fit = self.tool._best_turn_on("erf", x, k, n, 1.0, True, False)
        flat = {**fit, "converged": True}
        with mock.patch.object(self.tool, "_solve_turn_on", lambda *a, **q: flat):
            with self.assertRaisesRegex(self.tool._NoRoot, "limit the threshold from below"):
                self.tool._profile_endpoint("erf", x, k, n, fit, 7.0, 0.1, 1.0, (0.0, 11.0, 0.99), -1)
            with self.assertRaisesRegex(self.tool._NoRoot, "last step of the search"):  # steps far too small
                self.tool._profile_endpoint("erf", x, k, n, fit, 7.0, 1e-9, 1.0, (0.0, 11.0, 0.99), -1)
            with self.assertRaisesRegex(self.tool._NoRoot, "below the end of the range"):
                self.tool._profile_endpoint("erf", x, k, n, fit, 7.0, 0.1, 1.0, (0.0, 11.0, 0.99), 1)

    def test_a_bad_bin_keeps_the_results_of_the_others(self):
        good = {"bin": "good", **points(XS, KS, NS)}
        flat = {"bin": "bad", **points(XS, [1] * 12, NS)}
        short = {"bin": "bad", **points(XS[:2], KS[:2], NS[:2])}
        ridge = {"bin": "bad", **points(XS, [0] * 6 + [100] * 6, NS)}
        few = {"bin": "bad", **points(XS[3:6], [5, 50, 95], [100] * 3)}
        _, alone = self.run_tool(points(XS, KS, NS), "--free-plateau", "--range", 0, 11)
        for bad, options in ((flat, ()), (short, ()), (ridge, ())):
            code, out = self.run_tool({"bins": [bad, good]}, "--secondary-bins", "--free-plateau", "--range", 0, 11, *options)
            self.assertEqual((code, out["status"], out["failures"]["fits"]), (1, "failed", 1))
            self.assertEqual(out["bins"][1]["threshold"], alone["threshold"])
            self.assertIsNone(out["bins"][0]["parameters"])
            self.assertTrue(out["bins"][0]["failures"]["reasons"][0])
            self.assertIn("in the bins bad", ledger(out)["fit-converged"]["note"])
        x = np.linspace(0, 60, 16)
        full = points(x.tolist(), np.round(5000 * self.edge_curve(x, 15, 4, 45, 4)).astype(int).tolist(), [5000] * 16)
        code, out = self.run_tool({"bins": [few, {"bin": "good", **full}]}, "--secondary-bins", "--free-plateau", "--with-falling-edge")
        self.assertEqual((code, out["bins"][0]["parameters"], out["bins"][1]["fit_converged"]), (1, None, True))
        for wrong in ({"bins": [flat]}, {"bins": [short]}, {"bins": [good, {"bin": "bad", **points(XS, [101] * 12, NS)}]}):
            self.assertEqual(self.run_tool(wrong, "--secondary-bins")[0], 2)  # nothing to fit, or malformed input

    def test_a_bin_with_signed_weights_keeps_the_others(self):
        good = {"bin": "good", **basic.Extension.weighted(None, 1.0)}
        bad = {"bin": "bad", **basic.Extension.weighted(None, 1.0)}
        bad["points"][3]["weights"][5] = -1.0
        code, out = self.run_tool({"bins": [bad, good]}, "--secondary-bins", "--weighted-events", "--free-plateau")
        self.assertEqual((code, out["status"], out["bins"][0]["parameters"], out["bins"][1]["fit_converged"]), (1, "refused", None, True))

    def test_fixed_amplitude_check_that_cannot_be_made_says_so(self):
        real = self.tool._best_turn_on
        with mock.patch.object(self.tool, "_best_turn_on", lambda shape, x, k, n, plateau, free, falling: (
                None if free else real(shape, x, k, n, plateau, free, falling))):
            code, out = self.run_tool(points(XS, KS, NS), "--plateau", 0.97, "--range", 0, 11)
        self.assertEqual((code, out["fixed_amplitude_deviance_cost"]), (0, None))
        self.assertIn("not checked", out["fixed_amplitude_note"])
        self.assertEqual(ledger(out)["fixed-amplitude-supported"]["result"], "not-checked")
        self.assertIn("fixed-amplitude-supported: not checked", " ".join(out["warnings"]))

    def test_unequal_weights_warn(self):
        for weights, action in (([1.0, 10.0], "warned"), ([1.0, 1.5], "none")):
            doc = basic.Extension.weighted(None, 1.0)
            for point in doc["points"]:
                point["weights"] = [weights[i % 2] for i in range(100)]
            _, out = self.run_tool(doc, "--weighted-events", "--free-plateau")
            self.assertEqual(ledger(out)["turn-on-weights-comparable"]["action"], action)


class LowestMinimum(Base):
    """Review round 2, F1 to F5 and F7: a reported fit is the lowest minimum, however good another one looks."""
    #      x, k, n, options, lowest deviance that an own global search finds
    WRONG_MINIMUM = (
        ([0, .009, .078, .209, .217, .298, .426, .43, .609, .667, .727, .806, .811, .83, .838, .84, .921, .933, .978, 1],
         [0, 0, 0, 0, 0, 0, 0, 5, 8, 17, 16, 15, 8, 14, 10, 16, 13, 11, 17, 15], 30,
         {"shape": "logistic", "plateau": 0.5, "declared_range": (0, 1.5), "fraction": 0.95}),
        ([0, .049, .147, .276, .28, .507, .516, .559, .563, .902, .989, 1], [0, 0, 0, 0, 2, 2, 2, 1, 6, 6, 3, 4], 10,
         {"free": True, "declared_range": (0, 0.8)}))

    def test_lower_minimum_that_is_a_step_is_a_failed_fit(self):
        for x, k, n, options in self.WRONG_MINIMUM:
            out = self.tool.turn_on_extended(x, k, [n] * len(x), **options)
            self.assertEqual((out["fit_converged"], out["parameters"], out["failures"]["fits"]), (False, None, 1))
            self.assertIn("lowest deviance belongs to a curve", out["failures"]["reasons"][0])
        x, k, n, _ = self.WRONG_MINIMUM[0]
        code, out = self.run_tool(points(x, k, [n] * len(x)), "--shape", "logistic", "--plateau", 0.5, "--range", 0, 1.5)
        self.assertEqual((code, out["status"]), (1, "failed"))

    def test_no_curve_of_an_own_grid_lies_below_a_reported_fit(self):
        rng = np.random.default_rng(7341)
        fits = 0
        for i in range(45):
            shape, free = ("erf", "logistic", "gompertz")[i % 3], i % 2 == 0
            x = np.sort(rng.uniform(0, 1, int(rng.integers(5, 18))))
            a = float(rng.choice([1.0, rng.uniform(0.4, 1)]))
            n = np.full(len(x), int(rng.choice([8, 15, 30, 100])))
            z = (x - rng.uniform(0.2, 0.7)) / 10 ** rng.uniform(-2, -0.7)
            k = rng.binomial(n, a * {"erf": scipy.stats.norm.cdf(z), "logistic": 1 / (1 + np.exp(-z)),
                                     "gompertz": np.exp(-np.exp(-z))}[shape])
            out = self.tool.turn_on_extended(x, k, n, plateau=a, free=free, shape=shape)
            if not out.get("fit_converged"):
                continue
            fits += 1
            width = np.geomspace(1e-5, 3, 45)
            mu = np.concatenate([(x[:, None] + w * np.linspace(-6, 6, 13)).ravel() for w in width])
            theta = [1.0, mu[:, None], np.repeat(width, 13 * len(x))[:, None]]
            lowest = min(deviance(shape, [q, *theta[1:]], x, k, n).min() for q in (np.linspace(0.1, 1, 25) if free else [a]))
            self.assertLess(out["goodness_of_fit"]["value"], lowest + 1e-6, f"scan {i}")
        self.assertGreater(fits, 15)

    def test_bound_on_the_plateau_can_determine_the_fit(self):
        x, k, n = [0, 0.077, 0.966, 1], [13, 13, 190, 213], [500] * 4
        out = self.tool.turn_on_extended(x, k, n, free=True, shape="gompertz", declared_range=(0, 1))
        self.assertEqual((out["failures"]["reasons"], out["amplitude_at_bound"]), ([], True))
        self.assertAlmostEqual(out["parameters"]["mu"]["value"], 0.919, delta=1e-3)  # the reviewer's own fit
        self.assertAlmostEqual(out["parameters"]["sigma"]["value"], 0.680, delta=1e-3)
        self.assertEqual(out["parameters"]["amplitude"]["sigma"], 0.0)
        value = [out["parameters"][q]["value"] for q in ("mu", "sigma")]  # own errors for A = 1

        def curve(mu, sigma):
            return np.exp(-np.exp(-(np.array(x) - mu) / sigma))
        slope = np.array([(curve(*(value + h)) - curve(*(value - h))) / 2e-5 for h in 1e-5 * np.eye(2)])
        p = curve(*value)
        errors = np.sqrt(np.diag(np.linalg.inv((slope * 500 / (p * (1 - p))) @ slope.T)))
        for name, own in zip(("mu", "sigma"), errors):
            self.assertAlmostEqual(out["parameters"][name]["sigma"], own, places=5)

    def test_endpoint_goes_on_to_the_first_point_of_a_sparse_scan(self):
        out = self.tool.turn_on_extended([0, 0.727, 0.73, 0.899, 1], [0, 9, 9, 6, 10], [10] * 5, plateau=0.9, shape="gompertz",
                                         declared_range=(0, 1))
        self.assertEqual(out["failures"]["reasons"], [])
        self.assertAlmostEqual(out["threshold"]["interval"][0], 0.0, delta=1e-5)
        self.assertAlmostEqual(out["threshold"]["interval"][1], 0.9610, delta=1e-4)

    def test_endpoint_at_a_jump_with_a_fit_outside_that_does_not_converge(self):
        # own profile: 3.7 below the limit just inside the point at 0.4027, 91 above it just outside
        x = [0.1701, 0.4027, 0.6218, 0.8012]
        k = [0, 2, 85, 86]
        n = [91, 91, 91, 91]
        options = {"plateau": 1.0, "free": True, "shape": "gompertz", "declared_range": (0.0, 1.0)}
        real = self.tool._solve_turn_on
        out = self.tool.turn_on_extended(x, k, n, fraction=0.5, cl=0.95, **options)
        self.assertEqual(out["failures"]["reasons"], [])
        self.assertAlmostEqual(out["threshold"]["interval"][0], 0.4027, delta=1e-6)
        self.assertAlmostEqual(out["threshold"]["interval"][1], 0.506247, delta=1e-5)

        def sometimes_not_finite(*a, **q):  # one start that fails does not end the search
            calls.append(1)
            if len(a) > 6 and a[6] is not None and len(calls) % 3 == 0:
                raise ValueError("NaN")
            return real(*a, **q)
        calls: list = []
        with mock.patch.object(self.tool, "_solve_turn_on", sometimes_not_finite):
            again = self.tool.turn_on_extended(XS, KS, NS, free=True, declared_range=(0, 11))
        self.assertEqual(again["failures"]["reasons"], [])

    def test_second_minimum_with_another_falling_edge(self):
        # an own profile over both edges is 3.03 above the fit at 0.2429, where one falling edge alone gives 3.84
        x = [0, 0.0094, 0.0115, 0.017, 0.0317, 0.1064, 0.111, 0.1123, 0.1182, 0.1239, 0.1274, 0.2803, 0.2856, 0.2874, 0.2933,
             0.2959, 0.4215, 0.422, 0.7951, 0.7997, 0.8018, 0.8096, 0.821, 0.8222]
        k = [14, 14, 15, 17, 21, 24, 30, 20, 25, 27, 23, 38, 39, 38, 41, 39, 40, 34, 34, 46, 42, 34, 29, 42]
        out = self.tool.turn_on_extended(x, k, [72] * 24, free=True, falling=True, shape="logistic", declared_range=(0, 0.8),
                                         fraction=0.95, cl=0.95)
        self.assertEqual(out["failures"]["reasons"], [])
        self.assertAlmostEqual(out["threshold"]["interval"][0], 0.2346, delta=1e-4)

    def test_flat_efficiency_that_is_allowed_leaves_no_lower_endpoint(self):
        # a constant efficiency costs 2.245 < 3.84 more than the fit, so the threshold can lie as low as one likes
        x, k, n = [0.0451, 0.0656, 0.3639, 0.5411, 0.5628], [0, 0, 3, 1, 1], [5] * 5
        out = self.tool.turn_on_extended(x, k, n, declared_range=(0, 0.8), fraction=0.95, cl=0.95)
        flat = deviance("erf", (0.2 / 0.5, 0.0, 1e9), np.array(x), np.array(k), np.array(n))
        self.assertLess(flat - out["goodness_of_fit"]["value"], scipy.stats.chi2.ppf(0.95, 1))
        self.assertIsNone(out["threshold"]["interval"])
        self.assertEqual(out["failures"]["interval_roots"], 1)
        self.assertIn("does not limit the threshold from below", out["failures"]["reasons"][0])

    def test_first_point_with_the_highest_ratio(self):
        ks, ns = [1, 0, 0, 2, 20, 80, 99, 100, 100, 100], [1] + [100] * 9
        code, out = self.run_tool(points(range(10), ks, ns), "--shape", "erf", "--free-plateau")
        self.assertEqual((code, out["scan_crosses_midpoint"]), (0, True))
        self.assertAlmostEqual(out["parameters"]["mu"]["value"], 4.454, delta=1e-3)
        x, k, n = (q[:22] for q in edge())  # stops above half the plateau on the falling edge
        for first in ((k[0], n[0]), (1, 1)):
            out = self.tool.turn_on_extended(x, [first[0], *k[1:]], [first[1], *n[1:]], free=True, falling=True)
            self.assertEqual((out["fit_converged"], out["scan_reaches_falling_midpoint"]), (True, False))
        self.assertEqual(self.run_tool(points(range(9), ks[:0:-1], ns[:0:-1]), "--shape", "erf", "--free-plateau")[0], 2)  # falls


class PlateauCloseToOne(Base):
    """Missing transverse momentum of a synthetic trigger: the best plateau is 1 - 1.2e-6, where a step of the last search shortens the distance to
    the minimum by 0.4 % only. The fit was refused after 30 steps, 2.2e-5 standard errors from the minimum."""
    X = [-77.51301018, -72.51713171, -67.47686912, -62.48942685, -57.50408022, -52.56425858, -47.57189381, -42.51537085, -37.50470155, -32.53801904, -27.5668761,
         -22.44607677, -17.57850814, -12.55439027, -7.57676617, -2.53968149, 2.43318928, 7.42975874, 12.50399416, 17.46286385, 22.41805507, 27.51030349, 32.4593356,
         37.43640764, 42.51239903, 47.48703229, 52.43862413, 57.41059339, 62.44191422, 67.46933225, 72.6217367, 77.55057207, 82.68883848, 87.49316394, 92.40157064,
         97.59974528]
    K = [0, 0, 0, 0, 1, 2, 5, 8, 20, 40, 66, 102, 153, 219, 266, 268, 345, 376, 398, 390, 394, 409, 399, 336, 305, 328, 236, 264, 234, 190, 200, 197, 165, 152,
                  151, 147]
    N = [2407, 2303, 2132, 1862, 1774, 1592, 1504, 1387, 1259, 1200, 1087, 994, 904, 810, 776, 640, 672, 585, 520, 480, 452, 446, 414, 351, 311, 329, 238, 265,
                  234, 190, 200, 197, 165, 152, 151, 147]

    def test_the_fit_converges_to_the_minimum(self):
        fit = self.tool.turn_on_extended(self.X, self.K, self.N, free=True)
        self.assertTrue(fit["fit_converged"], fit["failures"])
        self.assertLess(fit["next_newton_step"], self.tool.MAX_DISTANCE)

        def cost(v):                                          # written here from the binomial likelihood; the plateau is held at 1
            p = scipy.stats.norm.cdf((np.array(self.X) - v[0]) / np.exp(v[1]))
            return -2.0 * float(scipy.stats.binom.logpmf(self.K, self.N, np.clip(p, 1e-12, 1 - 1e-12)).sum())
        best = scipy.optimize.minimize(cost, [0.0, 3.0], method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-10, "maxiter": 4000}).x
        self.assertAlmostEqual(fit["parameters"]["mu"]["value"], best[0], delta=1e-3)
        self.assertAlmostEqual(fit["parameters"]["sigma"]["value"], float(np.exp(best[1])), delta=1e-3)
        self.assertAlmostEqual(fit["parameters"]["amplitude"]["value"], 1.0, delta=1e-5)

    def test_the_small_error_of_the_plateau_is_called_too_small(self):
        """The deviance rises by 1 at 1 - A of about 1.1e-3, 19 times the quoted error."""
        code, out = self.run_tool(points(self.X, self.K, self.N), "--free-plateau", "--range", -20, 95)
        self.assertEqual(code, 0)
        self.assertLess(out["parameters"]["amplitude"]["sigma"], 1e-4)
        self.assertTrue(any("too small" in text for text in out["warnings"]), out["warnings"])
        x = np.arange(31) * 2.0                                # 40 000 events per point and a plateau of 0.99: some hundred failures at each point
        k = np.round(40000 * 0.99 * scipy.stats.norm.cdf((x - 25) / 4)).astype(int)
        code, out = self.run_tool(points(x.tolist(), k.tolist(), [40000] * 31), "--free-plateau", "--range", 0, 60)
        self.assertFalse(any("too small" in text for text in out.get("warnings", [])), out.get("warnings"))
        self.assertNotIn("amplitude_lower_limit", out)

    @staticmethod
    def profile(x, k, n, amplitude):
        """The deviance less a constant, minimized over position and width at this A; written here from the binomial likelihood."""
        def cost(v):
            z = (np.array(x) - v[0]) / np.exp(v[1])
            fail = 1 - amplitude + amplitude * scipy.stats.norm.sf(z)
            return -2.0 * float(np.sum(np.array(k) * (np.log(amplitude) + scipy.stats.norm.logcdf(z)) + (np.array(n) - np.array(k)) * np.log(fail)))
        starts = [(m, w) for m in (0.0, 25.0) for w in (1.5, 3.0)]
        return min(scipy.optimize.minimize(cost, s, method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-10, "maxiter": 4000}).fun for s in starts)

    def test_a_plateau_on_its_bound_has_a_note_and_a_lower_limit(self):
        """Review: the first scan had A = 1 with the error 4.5e-5 and no warning, while the deviance rises by 1 at 1 - A = 4.43e-4. In the second one
        the error is 0, and the limit is that of no failure in the N events of the plateau, 1/(2 N)."""
        n = [5582, 5136, 4725, 4347, 4000, 3680, 3386, 3115, 2866, 2637, 2426, 2232, 2054, 1889, 1738, 1599, 1471, 1354, 1246, 1146, 1054, 970, 892, 821, 755, 695,
             639, 588, 541, 498, 458, 422, 388, 357, 328]
        k = [0, 1, 5, 8, 12, 20, 46, 71, 117, 186, 272, 347, 479, 554, 689, 808, 876, 962, 972, 959, 951, 906, 861, 799, 745, 692, 637, 588, 539, 498, 458, 422, 388,
             357, 328]
        x = np.arange(-75, 100, 5).tolist()
        steep = [0] * 10 + [1000] * 10
        steep[9:11] = [160, 840]
        for x, k, n, own, error in ((x, k, n, 4.43e-4, 4.53e-5), (list(range(20)), steep, [1000] * 20, 1 / 18000, 0.0)):
            code, out = self.run_tool(points(x, k, n), "--free-plateau", "--range", x[2], x[-1])
            self.assertEqual((code, out["amplitude_at_bound"], out["parameters"]["amplitude"]["value"]), (0, True, 1.0))
            self.assertAlmostEqual(out["parameters"]["amplitude"]["sigma"], error, delta=1e-7)
            self.assertTrue(any("on its bound 1" in text and "amplitude_lower_limit" in text for text in out["warnings"]), out["warnings"])
            limit = out["amplitude_lower_limit"]["value"]
            self.assertAlmostEqual((1 - limit) / own, 1.0, delta=0.01)
        self.assertNotIn("amplitude_lower_limit", self.run_tool(points(x, k, n), "--range", 0, 19)[1])       # A is fixed

    def test_the_lower_limit_is_where_the_deviance_is_one_higher(self):
        code, out = self.run_tool(points(self.X, self.K, self.N), "--free-plateau", "--range", -20, 95)
        limit, best = out["amplitude_lower_limit"]["value"], out["parameters"]["amplitude"]["value"]
        self.assertAlmostEqual(self.profile(self.X, self.K, self.N, limit) - self.profile(self.X, self.K, self.N, best), 1.0, delta=1e-3)
        x = np.arange(31) * 2.0                                # and with a falling edge, that is as low as the plateau alone allows
        k = np.round(2000 * scipy.stats.norm.cdf((x - 20) / 3) * scipy.stats.norm.sf((x - 50) / 3)).astype(int).tolist()
        out = self.tool.turn_on_extended(x, k, [2000] * 31, free=True, falling=True)
        fixed = self.tool.turn_on_extended(x, k, [2000] * 31, plateau=out["amplitude_lower_limit"]["value"], falling=True)
        self.assertAlmostEqual(fixed["goodness_of_fit"]["value"] - out["goodness_of_fit"]["value"], 1.0, delta=1e-3)

    def test_the_note_gives_the_distance_in_units_of_the_error(self):
        """Failures only on the plateau, 1000 events in each of 20 points behind a steep rise: the gap is the root of their number."""
        steep, x = [0] * 9 + [50, 950], list(range(31))
        for failures, ratio in ((2, 1.24), (4, 1.17), (8, 1.12), (10, None), (12, None)):  # Poisson: the f > k with 2 (f - k - k log(f/k)) = 1, less k, over root k
            k = steep + [999] * failures + [1000] * (20 - failures)
            out = self.tool.turn_on_extended(x, k, [1000] * 31, free=True)
            a = out["parameters"]["amplitude"]
            self.assertAlmostEqual((1 - a["value"]) / a["sigma"], failures ** 0.5, delta=0.05)
            self.assertEqual(("amplitude_lower_limit" in out, "amplitude_error_note" in out), (ratio is not None,) * 2)
            if ratio is not None:
                self.assertAlmostEqual((a["value"] - out["amplitude_lower_limit"]["value"]) / a["sigma"], ratio, delta=0.02)
                for text in (f"which is {ratio:.2g} times the quoted error: on the lower side that error is too small", "Points on the plateau: 20, from x = 11 to 30",
                             f"with {failures} failures in 20000 events"):
                    self.assertIn(text, out["amplitude_error_note"])

    def test_the_note_judges_the_error_of_plateau_value_itself(self):
        """Review: the note gave the ratio of A for plateau_value, too. With A on its bound the error of A lacks the slope of the edge, that of plateau_value
        does not. Here the error of A is 0, and that of plateau_value is not, if the range ends at the first plateau point. The lower distance is the same: here from
        an own profile of plateau_value, A = value/G(end)."""
        x = np.arange(0, 41) * 0.6
        k = np.round(300 * scipy.stats.norm.cdf((x - 10) / 2)).astype(int)
        n = np.full(41, 300)
        first = float(self.tool.turn_on_extended(x, k, n, free=True)["amplitude_error_note"].split("from x = ")[1].split(" to ")[0])
        ratios = {}
        for end in (first, 24.0):
            out = self.tool.turn_on_extended(x, k, n, free=True, declared_range=(0, end))
            a, best, note = out["parameters"]["amplitude"], out["plateau_value"], out["amplitude_error_note"]
            down = a["value"] - out["amplitude_lower_limit"]["value"]
            self.assertTrue(out["amplitude_at_bound"])
            if best["sigma"] > 0:
                ratios[end] = down / best["sigma"]
                self.assertIn(f"plateau_value has the same lower distance, which is {ratios[end]:.2g} times its quoted error: on the lower side that error is too small", note)
            else:
                self.assertIn("plateau_value has the same lower distance, and its quoted error is 0", note)

            def cost(v, end=end, value=best["value"] - down):
                g = scipy.stats.norm.cdf((np.array([*x, end]) - v[0]) / np.exp(v[1]))
                p = value * g[:-1] / g[-1]
                return -2.0 * float(scipy.stats.binom.logpmf(k, n, np.clip(p, 0, 1)).sum()) if value <= g[-1] and p.max() <= 1 else 1e9
            lowest = scipy.optimize.minimize(cost, [out["parameters"]["mu"]["value"], math.log(out["parameters"]["sigma"]["value"])], method="Nelder-Mead",
                                             options={"xatol": 1e-9, "fatol": 1e-10, "maxiter": 4000}).fun
            least = -2.0 * float(scipy.stats.binom.logpmf(k, n, np.array(out["fitted_efficiency"])).sum())
            self.assertAlmostEqual(lowest - least, 1.0, delta=0.1)
            self.assertEqual(a["sigma"], 0)
        self.assertTrue(10 < ratios[first] < 100, ratios)
        out = self.tool.turn_on_extended(x, k, n, free=True, declared_range=(0, 14))   # 2 widths above the midpoint
        self.assertIn("plateau_value lies at x = 14, where the edge still matters: its error is not checked", out["amplitude_error_note"])
        self.assertNotIn("the same lower distance", out["amplitude_error_note"])

    def test_a_scan_that_ends_before_the_plateau(self):
        """Review: the error is about right or too large there, and the note called it far too small. The distances are the reviewer's own profile."""
        x, k = [-15 + 2.5 * i for i in range(13)], [1, 6, 23, 67, 159, 309, 500, 691, 841, 933, 977, 994, 999]
        more = [13, 62, 228, 668, 1587, 3085, 5000, 6915, 8413, 9332, 9772, 9938]
        for ks, n, bound, ratio, text in ((k, 1000, True, 0.89, "too large"), (k[:9], 1000, False, 0.94, "about right"), (more, 10000, False, 1.03, "about right")):
            code, out = self.run_tool(points(x[:len(ks)], ks, [n] * len(ks)), "--free-plateau", "--shape", "erf")
            a, note = out["parameters"]["amplitude"], out["amplitude_error_note"]
            self.assertEqual((code, out["amplitude_at_bound"]), (0, bound))
            self.assertAlmostEqual((a["value"] - out["amplitude_lower_limit"]["value"]) / a["sigma"], ratio, delta=0.01)
            self.assertIn(f"on the lower side that error is {text}", note)
            self.assertIn("No point lies so far on the plateau", note)
            self.assertNotIn("clopper-pearson", note)
            self.assertIn(note, out["warnings"])

    def test_the_note_for_gaps_below_one(self):
        """The same short scan with fewer passing events at its end; the note states the ratio of the two numbers in the report."""
        x = [-15 + 2.5 * i for i in range(12)]
        for last, low, high in ((993, 0.0, 0.5), (991, 0.5, 1.0)):
            out = self.tool.turn_on_extended(x, [1, 6, 23, 67, 159, 309, 500, 691, 841, 933, 977, last], [1000] * 12, free=True)
            a = out["parameters"]["amplitude"]
            self.assertFalse(out["amplitude_at_bound"])
            gap, ratio = (1 - a["value"]) / a["sigma"], (a["value"] - out["amplitude_lower_limit"]["value"]) / a["sigma"]
            self.assertTrue(low < gap < high, gap)
            self.assertIn(f"1 - A is {gap:.2g} of the error of A;", out["amplitude_error_note"])
            self.assertIn(f"which is {ratio:.2g} times the quoted error", out["amplitude_error_note"])

    def test_a_lower_limit_below_half_of_the_amplitude(self):
        """Review: a scan that ends at the midpoint; the deviance rises by 1 at A = 0.4578, and the search ended at 0.5."""
        x, k, n = [-15 + 2.5 * i for i in range(7)], [0, 0, 0, 3, 4, 6, 10], [19, 25, 27, 19, 20, 33, 17]
        self.assertAlmostEqual(self.tool.turn_on_extended(x, k, n, free=True)["amplitude_lower_limit"]["value"], 0.4578, delta=1e-4)

    def test_the_limit_goes_on_from_a_lower_minimum(self):
        """No scan with two such minima was found among some thousand, so the fit that follows the last one is made to miss the lower one by 0.5 until
        the full search has run. The limit stays; and when it always misses it, the search ends."""
        x, k, n = list(range(31)), [0] * 9 + [50, 950] + [999] * 2 + [1000] * 18, [1000] * 31
        right = self.tool.turn_on_extended(x, k, n, free=True)["amplitude_lower_limit"]["value"]
        limit, solve, search = self.tool._amplitude_limit, self.tool._solve_turn_on, self.tool._best_turn_on
        for once in (True, False):
            state = {"misses": False, "searches": 0}

            def misses(*args, solve=solve, state=state, **options):
                fit = solve(*args, **options)
                return {**fit, "deviance": fit["deviance"] + 0.5} if state["misses"] and fit else fit

            def searched(*args, once=once, state=state):
                missed, state["misses"], state["searches"] = state["misses"], False, state["searches"] + 1
                fit = search(*args)
                state["misses"] = missed and not once
                return fit

            def limited(*args, state=state):
                state["misses"] = True
                with mock.patch.object(self.tool, "_best_turn_on", searched):
                    return limit(*args)
            with mock.patch.object(self.tool, "_solve_turn_on", misses), mock.patch.object(self.tool, "_amplitude_limit", limited):
                found = self.tool.turn_on_extended(x, k, n, free=True)["amplitude_lower_limit"]["value"]
            self.assertGreaterEqual(state["searches"], 2)
            if once:
                self.assertAlmostEqual((1 - found) / (1 - right), 1.0, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
