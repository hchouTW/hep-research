"""efficiency.py turn-on, opt-in extension (trigger-selection gate C3), fast tier: a few toys of every registered design
against the independent reference, every registered wrong implementation planted and caught, unchanged behaviour without
the new options, secondary bins, weighted events, the values a trigger design needs, and hostile input. The full gate is
in test_efficiency_turn_on_{exact,coverage,out_of_family,edge}.py (HEP_SLOW_TESTS=1). All inputs SYNTHETIC."""
import argparse
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.skills.hep_statistics import turn_on_gate as gate

try:
    import numpy as np
    import scipy.optimize
    import scipy.stats
except ImportError:  # pragma: no cover
    np = None

HAVE_REFERENCE = np is not None and gate.evidence() is not None
XS = [float(x) for x in range(12)]
KS = [0, 0, 1, 5, 17, 48, 80, 93, 96, 98, 97, 97]
NS = [100] * 12
RECORDED = (("mu", 4.99357687, 0.09064049), ("sigma", 1.17549758, 0.08804099), ("plateau", 0.97202604, 0.00851067))


def points(xs, ks, ns):
    return {"points": [{"x": x, "k": k, "n": n} for x, k, n in zip(xs, ks, ns)]}


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = gate.tool()
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def write(self, doc):
        path = Path(self.tmp.name) / f"{len(list(Path(self.tmp.name).iterdir()))}.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        return str(path)

    def run_tool(self, doc, *options, command="turn-on"):
        """main() in this process: (exit code, stdout JSON)."""
        import contextlib
        import io
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            try:
                code = self.tool.main([command, "--input", self.write(doc), *map(str, options)])
            except SystemExit as exc:
                code = exc.code
        return code, json.loads(stream.getvalue())


@unittest.skipUnless(HAVE_REFERENCE, "NumPy, SciPy and docs/dev/trigger-selection/evidence needed")
class RegisteredDesigns(Base):
    def test_first_toys_agree_with_the_reference(self):
        for name in gate.EXACT:
            with self.subTest(design=name):
                worst, failures, reference_failures, bad = gate.distances(self.tool, name, 3)
                self.assertEqual((failures, reference_failures, bad), (0, 0, 0), worst)

    def test_minimum_behind_a_clipped_point(self):
        """Toy 126 of design B: one event far below the turn-on gives the Gompertz likelihood two minima."""
        x, passed = gate.toys("B")
        ref, _ = gate.evidence()
        spread, _ = ref.shape_spread(x, passed[126:127], 500.0, 60.0)
        out = gate.fit(self.tool, "B", x, passed[126])
        self.assertAlmostEqual(out["shape_systematic"]["spread"], float(spread[0]), delta=1e-5)

    def test_every_registered_wrong_implementation_is_caught(self):
        for label, (edits, seen_by) in gate.WRONG.items():
            wrong = gate.tool(edits)
            for name, clause in seen_by.items():
                with self.subTest(wrong=label, design=name):
                    with np.errstate(all="ignore"):
                        worst, _, _, bad = gate.distances(wrong, name, 1)
                    self.assertGreater(worst[clause], gate.TOLERANCE)
                    self.assertEqual(bad, 1)

    def test_coverage_smoke(self):
        ref, study = gate.evidence()
        x, passed, truth = study.generate(study.REGISTERED, "erf", 500, 60, 7311)
        hits = 0
        for row in passed:
            out = self.tool.turn_on_extended(x, row, [500] * 30, free=True, declared_range=(0, 60))
            low, high = out["threshold"]["interval"]
            hits += low <= truth <= high
        self.assertGreater(hits, 60 * (gate.C_REF - 0.30))
        self.assertLess(hits, 60 * (gate.C_REF + 0.26))

    def test_falling_edge_with_other_shapes_agrees_with_the_reference(self):
        ref, _ = gate.evidence()
        x, passed = gate.toys("D", 1)
        for shape in ("logistic", "gompertz"):
            best = ref.fit_with_falling_edge(x, passed, 500.0, shape, 0.0, 60.0)
            out = self.tool.turn_on_extended(x, passed[0], [500] * 30, free=True, shape=shape, falling=True, declared_range=(0, 60))
            self.assertTrue(best["converged"][0] and out["fit_converged"])
            self.assertAlmostEqual(out["threshold"]["value"], float(best["threshold"][0]), delta=1e-3 * best["hessian_error"][0])


class OldBehaviour(Base):
    """Without the opt-in options turn-on is as before (values recorded from the version before the extension)."""
    KEYS = ["label", "model", "points", "cl", "plateau", "scan_crosses_midpoint", "method", "parameters", "parameter_order",
            "covariance", "covariance_source", "goodness_of_fit", "fit_converged", "max_normalized_score", "min_expected_count",
            "min_pass_or_fail_count", "fitted_efficiency", "assumption_ledger", "warnings", "status"]

    def test_keys_values_and_ledger(self):
        code, out = self.run_tool(points(XS, KS, NS), "--free-plateau")
        self.assertEqual(code, 0)
        self.assertEqual(list(out), self.KEYS)
        self.assertEqual([i["name"] for i in out["assumption_ledger"]],
                         ["scan-crosses-midpoint", "fit-converged", "deviance-gof-asymptotic"])
        for name, value, sigma in RECORDED:
            self.assertAlmostEqual(out["parameters"][name]["value"], value, delta=1e-6)
            self.assertAlmostEqual(out["parameters"][name]["sigma"], sigma, delta=1e-6)

    def test_extension_is_reached_only_through_its_options(self):
        with mock.patch.object(self.tool, "turn_on_extended", side_effect=AssertionError("extension used")):
            for command in ("turn-on", "turn-on-chi2"):
                self.assertEqual(self.run_tool(points(XS, KS, NS), command=command)[0], 0)
        args = argparse.Namespace(input=self.write(points(XS, KS, NS)), cl=0.6827, plateau=1.0, free_plateau=True)
        self.assertEqual(self.tool.run_turn_on(args, None)["status"], "ok")  # callers without the new attributes

    def test_old_abbreviations_still_work_and_chi2_has_no_new_options(self):
        doc = points(XS, KS, NS)
        self.assertEqual(self.run_tool(doc, "--f", "--c", "0.9")[0], 0)
        self.assertEqual(self.run_tool(doc, "--shape", "logistic", command="turn-on-chi2")[0], 2)

    def test_erf_fit_equals_the_old_fit(self):
        _, plain = self.run_tool(points(XS, KS, NS), "--free-plateau")
        _, extended = self.run_tool(points(XS, KS, NS), "--free-plateau", "--shape", "erf")
        for a, b in (("mu", "mu"), ("sigma", "sigma"), ("plateau", "amplitude")):
            self.assertAlmostEqual(plain["parameters"][a]["value"], extended["parameters"][b]["value"], delta=1e-5)
            self.assertAlmostEqual(plain["parameters"][a]["sigma"], extended["parameters"][b]["sigma"], delta=1e-5)
        self.assertAlmostEqual(plain["goodness_of_fit"]["value"], extended["goodness_of_fit"]["value"], places=8)


class Extension(Base):
    def test_command_line_output(self):
        run = subprocess.run([sys.executable, str(gate.SCRIPT), "turn-on", "--input", self.write(points(XS, KS, NS)),
                              "--free-plateau", "--range", "-0.5", "11.5", "--shape-spread"],
                             capture_output=True, text=True, timeout=300)
        out = json.loads(run.stdout)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertEqual(out["failures"], {"fits": 0, "interval_roots": 0, "reasons": []})
        th, syst = out["threshold"], out["shape_systematic"]
        low, high = th["interval"]
        self.assertEqual((th["fraction"], th["interval_method"]), (0.99, "profile likelihood"))
        self.assertLess(low, th["value"])
        self.assertGreater(high - th["value"], th["value"] - low)  # not symmetric, as the inverse-Fisher interval is
        a, b = th["interval_inverse_fisher"]
        self.assertAlmostEqual(b - th["value"], th["value"] - a, places=10)
        self.assertAlmostEqual(syst["spread"], max(abs(syst["thresholds"][s] - th["value"]) for s in ("logistic", "gompertz")), places=12)
        self.assertAlmostEqual(syst["combined_interval"][0], th["value"] - math.hypot(th["value"] - low, syst["spread"]), places=10)
        self.assertAlmostEqual(syst["combined_interval"][1], th["value"] + math.hypot(high - th["value"], syst["spread"]), places=10)
        self.assertEqual(ledger(out)["threshold-interval-found"]["result"], "pass")

    def test_output_serves_a_trigger_design(self):
        from contracts import trigger_design
        x = np.arange(30) * 2.0 + 1.0
        rise = self.tool.stats.norm
        k = [int(round(5000 * 0.95 * rise.cdf((q - 15) / 4) * rise.sf((q - 48) / 4))) for q in x]
        _, out = self.run_tool(points(x.tolist(), k, [5000] * 30), "--free-plateau", "--with-falling-edge", "--range", 0, 60)
        curve, top = out["curve"], out["plateau_value"]["value"]
        self.assertTrue(all(p["x"] < q["x"] for p, q in zip(curve, curve[1:])))
        self.assertEqual((curve[0]["x"], curve[-1]["x"]), (0.0, 60.0))
        self.assertAlmostEqual(trigger_design.curve_range(curve, 0, 60)[1], top, places=12)
        start, stop = out["threshold"]["value"], out["plateau_end"]["value"]
        self.assertTrue(15 < start < out["plateau_value"]["x"] < stop < 48)
        lowest = trigger_design.curve_range(curve, start, stop)[0]
        self.assertFalse(trigger_design.exceeds(top * 0.99, lowest))  # TD5 holds between threshold and plateau end
        for wider in ((start - 0.5, stop), (start, stop + 0.5)):
            self.assertTrue(trigger_design.exceeds(top * 0.99, trigger_design.curve_range(curve, *wider)[0]))

    def test_secondary_bins_are_independent_fits(self):
        other = [min(k + 1, 100) for k in KS]
        doc = {"bins": [{"bin": "barrel", **points(XS, KS, NS)}, {"bin": "endcap", **points(XS, other, NS)}]}
        code, out = self.run_tool(doc, "--secondary-bins", "--free-plateau", "--range", 0, 11)
        self.assertEqual((code, [b["bin"] for b in out["bins"]], out["failures"]), (0, ["barrel", "endcap"], {"fits": 0, "interval_roots": 0}))
        for row, ks in zip(out["bins"], (KS, other)):
            _, alone = self.run_tool(points(XS, ks, NS), "--free-plateau", "--range", 0, 11)
            self.assertEqual(row["threshold"], alone["threshold"])
            self.assertEqual(row["curve"], alone["curve"])
        for bad in ({"bins": []}, points(XS, KS, NS), {"bins": [doc["bins"][0]] * 2}, {"bins": [points(XS, KS, NS)]}):
            self.assertEqual(self.run_tool(bad, "--secondary-bins")[0], 2)

    def test_one_bad_bin_fails_the_run_and_keeps_the_count(self):
        step = points([0, 1, 2], [0, 10, 10], [10] * 3)
        code, out = self.run_tool({"bins": [{"bin": "a", **points(XS, KS, NS)}, {"bin": "b", **step}]}, "--secondary-bins", "--free-plateau")
        self.assertEqual((code, out["status"], out["failures"]["fits"]), (1, "failed", 1))
        self.assertIsNotNone(out["bins"][0]["parameters"])
        self.assertIsNone(out["bins"][1]["parameters"])

    def weighted(self, weight):
        return {"points": [{"x": x, "passed": [1] * k + [0] * (n - k), "weights": [weight] * n} for x, k, n in zip(XS, KS, NS)]}

    def test_weighted_events(self):
        options = ("--free-plateau", "--range", 0, 11)
        _, plain = self.run_tool(points(XS, KS, NS), *options)
        code, out = self.run_tool(self.weighted(0.3), "--weighted-events", *options)  # equal weights carry no information
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["threshold"]["value"], plain["threshold"]["value"], delta=1e-5)
        self.assertAlmostEqual(out["threshold"]["interval"][1], plain["threshold"]["interval"][1], delta=1e-5)
        doc = self.weighted(1.0)
        for point in doc["points"]:
            point["weights"] = [1.0 + (i % 4) for i in range(100)]
        _, out = self.run_tool(doc, "--weighted-events", *options)
        for point, used in zip(doc["points"], out["effective_counts"]):
            s = self.tool.weighted_summary(*self.tool._weighted_input(point))
            self.assertAlmostEqual(used["n_eff"], s["n_eff"], places=9)
            self.assertAlmostEqual(used["k_eff"], s["n_eff"] * s["estimate"], places=9)
        doc["points"][3]["weights"][5] = -1.0
        code, out = self.run_tool(doc, "--weighted-events", *options)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertNotIn("threshold", out)
        small = {"points": [{"x": x, "passed": [int(i < x) for i in range(5)], "weights": [1.0] * 5} for x in range(6)]}
        _, out = self.run_tool(small, "--weighted-events", "--shape", "erf")
        self.assertEqual(ledger(out)["turn-on-effective-trials"]["action"], "warned")


class OptionsHaveAnEffect(Base):
    """One test per fault that the independent review planted and no test saw (review round 1, T2)."""

    @unittest.skipUnless(HAVE_REFERENCE, "docs/dev/trigger-selection/evidence needed")
    def test_fraction_and_level_agree_with_the_reference(self):
        ref, _ = gate.evidence()
        x, passed = gate.toys("A", 1)
        doc = points(x.tolist(), [int(k) for k in passed[0]], [500] * 30)
        for fraction, cl in ((0.9, 0.6827), (0.99, 0.95), (0.5, 0.9)):
            best = ref.fit(x, passed, 500.0, "erf", 60.0, fraction)
            interval = ref.profile_interval(x, passed, 500.0, best, delta=scipy.stats.chi2.ppf(cl, 1))
            _, out = self.run_tool(doc, "--free-plateau", "--range", 0, 60, "--threshold-fraction", fraction, "--cl", cl)
            error = float(best["hessian_error"][0])
            self.assertAlmostEqual(out["threshold"]["value"], float(best["threshold"][0]), delta=1e-3 * error)
            for value, name in zip(out["threshold"]["interval"], ("low", "high")):
                self.assertAlmostEqual(value, float(interval[name][0]), delta=1e-3 * error)
            z = math.sqrt(scipy.stats.chi2.ppf(cl, 1))
            self.assertAlmostEqual(out["threshold"]["interval_inverse_fisher"][1] - out["threshold"]["value"], z * error, delta=1e-3 * error)

    def test_lower_end_of_the_range(self):
        x = np.arange(30) * 2.0 + 1.0
        k = np.round(5000 * 0.95 * scipy.stats.norm.cdf((x - 15) / 4) * scipy.stats.norm.sf((x - 48) / 4)).astype(int)
        doc = points(x.tolist(), k.tolist(), [5000] * 30)
        _, out = self.run_tool(doc, "--free-plateau", "--with-falling-edge", "--range", 40, 60)
        self.assertEqual(out["plateau_value"]["x"], 40.0)
        self.assertAlmostEqual(out["plateau_value"]["value"], 0.95 * scipy.stats.norm.cdf(2), delta=1e-3)

    def test_plateau_error_and_p_value(self):
        xs = [float(q) for q in range(12)]
        ks = [103, 304, 731, 1402, 2281, 3106, 3802, 4207, 4423, 4469, 4502, 4490]
        _, out = self.run_tool(points(xs, ks, [5000] * 12), "--free-plateau", "--range", 0, 40)
        self.assertAlmostEqual(out["plateau_value"]["sigma"], out["parameters"]["amplitude"]["sigma"], places=10)  # there G = 1
        good = out["goodness_of_fit"]
        self.assertEqual(good["dof"], 12 - 3)
        self.assertGreater(out["min_expected_count"], 5)
        self.assertAlmostEqual(good["p_value_asymptotic"], float(scipy.stats.chi2.sf(good["value"], 9)), places=12)
        _, out = self.run_tool(points(XS, KS, NS), "--free-plateau", "--shape", "erf")
        self.assertLess(out["min_expected_count"], 5)
        self.assertIsNone(out["goodness_of_fit"]["p_value_asymptotic"])
        self.assertIn("withheld", out["goodness_of_fit"]["note"])

    def test_every_shape_is_fitted_with_its_own_definition(self):
        x = np.linspace(0, 60, 31)
        z = (x - 25) / 4
        curves = {"erf": scipy.stats.norm.cdf(z), "logistic": 1 / (1 + np.exp(-z)), "gompertz": np.exp(-np.exp(-z))}
        for shape, curve in curves.items():
            ks = np.round(10 ** 7 * 0.9 * curve).astype(int).tolist()
            _, out = self.run_tool(points(x.tolist(), ks, [10 ** 7] * 31), "--free-plateau", "--shape", shape)
            for name, value in (("mu", 25.0), ("sigma", 4.0), ("amplitude", 0.9)):
                self.assertAlmostEqual(out["parameters"][name]["value"], value, delta=1e-4, msg=f"{shape} {name}")

    def test_fixed_amplitude_errors_and_check_use_the_same_model(self):
        _, plain = self.run_tool(points(XS, KS, NS), "--plateau", 0.97)
        _, out = self.run_tool(points(XS, KS, NS), "--plateau", 0.97, "--shape", "erf")
        for name in ("mu", "sigma"):
            self.assertAlmostEqual(plain["parameters"][name]["sigma"], out["parameters"][name]["sigma"], delta=1e-5)
        for shape in ("logistic", "gompertz"):
            options = ("--shape", shape, "--range", 0, 11)
            _, fixed = self.run_tool(points(XS, KS, NS), "--plateau", 0.9, *options)
            _, free = self.run_tool(points(XS, KS, NS), "--free-plateau", *options)
            self.assertAlmostEqual(fixed["fixed_amplitude_deviance_cost"],
                                   fixed["goodness_of_fit"]["value"] - free["goodness_of_fit"]["value"], places=6)

    def test_a_fit_that_stops_early_is_not_converged(self):
        self.assertLessEqual(self.tool.MAX_DISTANCE, 1e-5)
        x, k, n = (np.array(q, float) for q in (XS, KS, NS))
        with mock.patch.object(self.tool, "_minimize", lambda shape, x, k, n, start, *rest: np.array(start)):
            fit = self.tool._solve_turn_on("erf", x, k, n, [0.5, 9.0, -1.0], True)
            self.assertGreater(fit["distance"], 1.0)
            self.assertFalse(fit["converged"])
            real = self.tool._solve_turn_on
            with mock.patch.object(self.tool, "_solve_turn_on", lambda shape, x, k, n, start, *a, **q: real(
                    shape, x, k, n, [0.5, 9.0, -1.0], *a, **q)):
                code, out = self.run_tool(points(XS, KS, NS), *HostileInput.ALL)
        self.assertEqual((code, out["parameters"]), (1, None))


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
        _, out = self.run_tool(points(XS, KS, NS), *HostileInput.ALL)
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
        good = {"bin": "good", **Extension.weighted(None, 1.0)}
        bad = {"bin": "bad", **Extension.weighted(None, 1.0)}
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
            doc = Extension.weighted(None, 1.0)
            for point in doc["points"]:
                point["weights"] = [weights[i % 2] for i in range(100)]
            _, out = self.run_tool(doc, "--weighted-events", "--free-plateau")
            self.assertEqual(ledger(out)["turn-on-weights-comparable"]["action"], action)


def deviance(shape, theta, x, k, n):
    """Own binomial deviance of A G((x - mu)/sigma)[1 - Phi((x - mu_high)/sigma_high)], efficiency in [1e-12, 1 - 1e-12].
    theta = (A, mu, sigma[, mu_high, sigma_high]); every entry may be a column of values."""
    z = (x - theta[1]) / theta[2]
    with np.errstate(all="ignore"):
        g = {"erf": scipy.stats.norm.cdf, "logistic": lambda q: 1 / (1 + np.exp(-q)),
             "gompertz": lambda q: np.exp(-np.exp(-q))}[shape](z)
        if len(theta) == 5:
            g = g * scipy.stats.norm.cdf((theta[3] - x) / theta[4])
        p = np.clip(theta[0] * g, 1e-12, 1 - 1e-12)
        r = k / n
        best = np.where(r > 0, k * np.log(np.where(r > 0, r, 1)), 0) + np.where(r < 1, (n - k) * np.log(np.where(r < 1, 1 - r, 1)), 0)
    return 2 * np.sum(best - k * np.log(p) - (n - k) * np.log1p(-p), axis=-1)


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
        x, k, n = (q[:22] for q in SecondaryOutputs.edge())  # stops above half the plateau on the falling edge
        for first in ((k[0], n[0]), (1, 1)):
            out = self.tool.turn_on_extended(x, [first[0], *k[1:]], [first[1], *n[1:]], free=True, falling=True)
            self.assertEqual((out["fit_converged"], out["scan_reaches_falling_midpoint"]), (True, False))
        self.assertEqual(self.run_tool(points(range(9), ks[:0:-1], ns[:0:-1]), "--shape", "erf", "--free-plateau")[0], 2)  # falls


class SecondaryOutputs(Base):
    """Review round 2, F6: one test per planted fault that no test saw."""

    @staticmethod
    def edge(count=30, n=5000, a=0.95, mu=15.0, sigma=4.0, high=45.0, width=2.5):
        x = np.arange(count) * 2.0 + 1.0
        curve = a * scipy.stats.norm.cdf((x - mu) / sigma) * scipy.stats.norm.cdf((high - x) / width)
        return x.tolist(), np.round(n * curve).astype(int).tolist(), [n] * count

    def test_weighted_points_in_any_order(self):
        doc = Extension.weighted(None, 0.5)
        _, right = self.run_tool(doc, "--weighted-events", "--free-plateau", "--range", 0, 11)
        order = np.random.default_rng(7342).permutation(len(XS))
        _, out = self.run_tool({"points": [doc["points"][i] for i in order]}, "--weighted-events", "--free-plateau", "--range", 0, 11)
        self.assertEqual((out["threshold"], out["curve"], out["effective_counts"]),
                         (right["threshold"], right["curve"], right["effective_counts"]))

    def test_error_of_the_plateau_end(self):
        out = self.tool.turn_on_extended(*self.edge(), free=True, falling=True, declared_range=(0, 60))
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
        x, k, n = self.edge()
        both, part = points(x, k, n), points(x[:22], k[:22], n[:22])
        weighted = Extension.weighted(None, 1.0)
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
        doc = points(*self.edge())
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


class HostileInput(Base):
    ALL = ("--free-plateau", "--range", "0", "12", "--shape-spread")

    def test_rejected_input(self):
        cases = {"all pass": points(XS, NS, NS), "all fail": points(XS, [0] * 12, NS), "one bin": points([1.0], [1], [2]),
                 "zero trials": points(XS, [0] + KS[1:], [0] + NS[1:]), "k above n": points(XS, KS[:-1] + [101], NS),
                 "negative k": points(XS, [-1] + KS[1:], NS), "one x": points([1.0] * 12, KS, NS), "not an object": [1],
                 "no points": {}, "NaN": '{"points": [{"x": NaN, "k": 1, "n": 2}]}', "text": "{"}
        for label, doc in cases.items():
            for options in (self.ALL, ("--shape", "gompertz"), ("--with-falling-edge", *self.ALL[:4])):
                with self.subTest(case=label, options=options):
                    code, out = self.run_tool(doc, *options)
                    self.assertEqual((code, out["status"]), (2, "rejected"))
        weighted = {"points": [{"x": x, "passed": [1, 0], "weights": w} for x, w in ((0, [0, 0]), (1, [1, 1]), (2, [1, 1]))]}
        self.assertEqual(self.run_tool(weighted, "--weighted-events")[0], 2)

    def test_rejected_options(self):
        doc = points(XS, KS, NS)
        for options in (("--range", "5", "5"), ("--range", "9", "1"), ("--range", "nan", "5"), ("--range", "0", "inf"),
                        ("--range", "0"), ("--shape", "tanh"), ("--shape-spread",), ("--threshold-fraction", "0.9"),
                        ("--threshold-fraction", "0"), ("--range", "0", "11", "--threshold-fraction", "1"),
                        ("--range", "0", "11", "--threshold-fraction", "0"),
                        ("--range", "0", "11", "--shape", "logistic", "--shape-spread"), ("--shape", "erf", "--plateau", "1.5"),
                        ("--shape", "erf", "--cl", "nan")):
            with self.subTest(options=options):
                code, out = self.run_tool(doc, *options)
                self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_step_is_a_counted_failure_without_a_result(self):
        for options in (self.ALL, ("--shape", "logistic")):
            code, out = self.run_tool(points(XS, [0] * 6 + [100] * 6, NS), *options)
            self.assertEqual((code, out["status"]), (1, "failed"))
            self.assertGreaterEqual(out["failures"]["fits"], 1)
            self.assertIsNone(out["parameters"])
            self.assertFalse({"threshold", "curve", "plateau_value"} & set(out))

    def test_failed_searches_are_counted_and_never_reported(self):
        real = self.tool._solve_turn_on

        calls = []

        def scattered(*a, **k):  # every start ends somewhere else
            fit = real(*a, **k)
            if fit is None or len(a) <= 6:
                return fit
            calls.append(1)
            return {**fit, "converged": False, "deviance": fit["deviance"] + 0.01 * len(calls)}

        def nothing(*a, **k):
            return None if len(a) > 6 else real(*a, **k)

        def other_shape(shape, *a, **k):
            fit = real(shape, *a, **k)
            return {**fit, "converged": False} if fit is not None and shape == "gompertz" else fit
        doc = points(XS, KS, NS)
        for failing in (scattered, nothing):
            with mock.patch.object(self.tool, "_solve_turn_on", failing):
                code, out = self.run_tool(doc, *self.ALL)
            self.assertEqual((code, out["status"], out["failures"]["interval_roots"]), (1, "failed", 2))
            self.assertIsNone(out["threshold"]["interval"])
            self.assertIsNone(out["shape_systematic"]["combined_interval"])
        with mock.patch.object(self.tool, "_solve_turn_on", other_shape):
            code, out = self.run_tool(doc, *self.ALL)
        self.assertEqual((code, out["status"], out["failures"]["fits"]), (1, "failed", 1))
        self.assertIsNone(out["shape_systematic"]["spread"])

    def test_range_that_does_not_reach_the_plateau(self):
        code, out = self.run_tool(points(XS, KS, NS), "--free-plateau", "--range", 0, 6)
        self.assertEqual(ledger(out)["plateau-reached"]["action"], "warned")
        self.assertEqual(out["plateau_value"]["x"], 6.0)
        self.assertLess(out["plateau_value"]["value"], 0.9 * out["parameters"]["amplitude"]["value"])
        self.assertLess(out["threshold"]["value"], 6.0)
        if out["threshold"]["interval"] is None:
            self.assertEqual(code, 1)
        else:
            self.assertLess(out["threshold"]["interval"][1], 6.0)

    def test_fixed_amplitude_that_the_data_do_not_support_warns(self):
        xs = np.linspace(20.0, 80.0, 25)
        for amplitude, warned in ((0.97, True), (1.0, False)):
            ks = np.round(4000 * amplitude * scipy.stats.norm.cdf((xs - 36.0) / 2.5)).astype(int)
            doc, options = points(xs.tolist(), ks.tolist(), [4000] * 25), ("--range", "20", "80")
            code, out = self.run_tool(doc, *options)
            self.assertEqual(out["fixed_amplitude_deviance_cost"] > 4, warned)
            self.assertEqual("fixed-amplitude-supported" in json.dumps(out["warnings"]), warned, out["warnings"])
            self.assertNotIn("fixed_amplitude_deviance_cost", self.run_tool(doc, *options, "--free-plateau")[1])

    def test_scan_that_ends_on_the_rise(self):
        """A is hardly determined there: the bound A <= 1 keeps the interval finite, and the extrapolation is flagged."""
        code, out = self.run_tool(points(XS[:6], KS[:6], NS[:6]), *self.ALL[:4])
        self.assertEqual((code, out["amplitude_at_bound"]), (0, True))
        self.assertEqual(ledger(out)["range-covered-by-points"]["action"], "warned")
        self.assertGreater(out["parameters"]["amplitude"]["sigma"], 0.5)

    def test_partial_falling_edge_warns(self):
        xs = [float(q) for q in range(20)]
        ks = [0, 2, 20, 90, 240, 390, 465, 485, 484, 486, 485, 485, 484, 482, 478, 468, 448, 415, 365, 300]
        code, out = self.run_tool(points(xs, ks, [500] * 20), "--free-plateau", "--with-falling-edge", "--range", 0, 19)
        self.assertEqual(code, 0, out)
        self.assertEqual(ledger(out)["falling-edge-in-data"]["action"], "warned")


if __name__ == "__main__":
    unittest.main()
