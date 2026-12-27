"""efficiency.py turn-on, opt-in extension (trigger-selection gate C3), fast tier: a few toys of every registered design
against the independent reference, every registered wrong implementation planted and caught, unchanged behaviour without
the new options, secondary bins, weighted events, the values a trigger design needs, and hostile input. The search for the
lowest minimum is in test_efficiency_turn_on_minima.py, secondary outputs and large scans in
test_efficiency_turn_on_outputs.py. The full gate is in test_efficiency_turn_on_{exact,coverage,out_of_family,edge}.py (HEP_SLOW_TESTS=1). All inputs SYNTHETIC."""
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
        spread = self.tool.turn_on_extended(x, passed[0], [500] * 30, free=True, falling=True, declared_range=(0, 60), spread=True)
        for shape in ("logistic", "gompertz"):
            best = ref.fit_with_falling_edge(x, passed, 500.0, shape, 0.0, 60.0)
            out = self.tool.turn_on_extended(x, passed[0], [500] * 30, free=True, shape=shape, falling=True, declared_range=(0, 60))
            self.assertTrue(best["converged"][0] and out["fit_converged"])
            for value in (out["threshold"]["value"], spread["shape_systematic"]["thresholds"][shape]):
                self.assertAlmostEqual(value, float(best["threshold"][0]), delta=1e-3 * best["hessian_error"][0])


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
        options = ("--plateau", 0.97, "--cl", 0.9, "--range", 0, 11)  # not the defaults
        _, out = self.run_tool(doc, "--secondary-bins", *options)
        for row, ks in zip(out["bins"], (KS, other)):
            _, alone = self.run_tool(points(XS, ks, NS), *options)
            self.assertEqual((alone["cl"], alone["amplitude"]), (0.9, 0.97))
            self.assertEqual(row, {"bin": row["bin"], **{q: alone[q] for q in row if q != "bin"}})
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

    def test_plateau_error_when_the_range_ends_on_the_rise(self):
        """There mu and sigma contribute, too: own numerical derivatives of A Phi((6 - mu)/sigma)."""
        _, out = self.run_tool(points(XS, KS, NS), "--free-plateau", "--range", 0, 6)
        self.assertEqual((out["plateau_value"]["x"], out["parameter_order"]), (6.0, ["mu", "sigma", "amplitude"]))
        value = np.array([out["parameters"][q]["value"] for q in out["parameter_order"]])

        def top(v):
            return v[2] * scipy.stats.norm.cdf((6 - v[0]) / v[1])
        slope = np.array([(top(value + h) - top(value - h)) / 2e-5 for h in 1e-5 * np.eye(3)])
        own = math.sqrt(slope @ np.array(out["covariance"]) @ slope)
        self.assertAlmostEqual(out["plateau_value"]["sigma"], own, delta=1e-5 * own)
        self.assertGreater(abs(out["parameters"]["amplitude"]["sigma"] * top(value) / value[2] / own - 1), 0.1)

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
