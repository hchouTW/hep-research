"""environment_response.py (K4): lag models against direct integration, synthetic data with a known lag and coefficient, refusals, warnings, and the round trip fit, apply, stability_monitor.py. Coverage: test_environment_response_coverage.py."""
import contextlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy import integrate, stats

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-detector" / "scripts"
EXAMPLE = PLUGIN / "skills" / "hep-detector" / "assets" / "environment-response.example.json"
spec = importlib.util.spec_from_file_location("environment_response", SCRIPTS / "environment_response.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
READINGS = np.arange(-60, 144, 0.25)
COEFFICIENT, LAG = -1.2, 2.03
MISSING = object()  # in replaced: delete the entry
JUNK = (None, True, "a", [], {}, -1, 0, 1e200, 10 ** 400, float("nan"), [1, "a"], [[1]])


def temperature(rng):
    """a daily cycle and a random walk, read every quarter of an hour"""
    knots = READINGS[::16]
    return 20 + 3 * np.sin(2 * np.pi * READINGS / 24) + np.interp(READINGS, knots, np.cumsum(rng.normal(0, 0.4, len(knots))))


def document(rng, model="first-order", points=100, correlation=0.0, drift=0.0, sigma=0.5, **changes):
    readings = temperature(rng)
    time = np.linspace(0, 138, points)
    followed = tool.lagged({"time": READINGS, "value": readings}, time, model, [LAG])[0]
    noise = rng.normal(0, 1, points)
    for k in range(1, points if correlation else 0):
        noise[k] = correlation * noise[k - 1] + math.sqrt(1 - correlation ** 2) * noise[k]
    value = 100 + COEFFICIENT * (followed - 20) + drift * (time - 69) + sigma * noise
    grid = np.arange(-10, 51) / 10 if model == "delay" else np.arange(0, 61) / 10
    return {"response": {"name": "gain", "unit": "1", "time": time.tolist(), "value": value.tolist(), "sigma": [sigma] * points},
            "environment": {"name": "temperature", "unit": "degC", "time": READINGS.tolist(), "value": readings.tolist(), "interpolation": "linear"},
            "time_unit": "h", "lag": {"model": model, "grid": grid.tolist()}, "time_term": bool(drift), "reference": 20.0, **changes}


def cli(command, doc, fitted=None, residuals=None):
    with tempfile.TemporaryDirectory() as d:
        paths = [Path(d) / "input.json", Path(d) / "fit.json"]
        for path, content in zip(paths, (doc, fitted)):
            path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        args = [command, "--input", str(paths[0])] + (["--fit", str(paths[1])] if command == "apply" else []) + (["--residuals", str(residuals)] if residuals else [])
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = tool.main(args)
    return code, json.loads(text.getvalue())


def replaced(doc, path, value):
    if not path:
        return value
    key, *rest = path
    copy = list(doc) if isinstance(doc, list) else dict(doc)
    if value is MISSING and not rest:
        del copy[key]
    else:
        copy[key] = replaced(copy[key], rest, value)
    return copy


def places(doc, path=()):
    yield path
    items = doc.items() if isinstance(doc, dict) else list(enumerate(doc))[:1] if isinstance(doc, list) else ()
    for key, value in items:
        yield from places(value, (*path, key))


class LagModels(unittest.TestCase):
    def test_first_order_is_the_convolution(self):
        time = np.arange(0, 50, 0.7)
        environment = {"time": time, "value": np.sin(time) + 0.1 * time}
        at = np.array([31.3, 44.1, 49.7])
        for tau in (0.4, 1.7):
            got = tool.lagged(environment, at, "first-order", [0, tau])
            np.testing.assert_allclose(got[0], np.interp(at, time, environment["value"]), rtol=1e-14)
            for value, t in zip(got[1], at):
                edges = np.append(np.sort(t - time[time < t]), 0)
                expected = sum(integrate.quad(lambda s: np.interp(t - s, time, environment["value"]) * math.exp(-s / tau) / tau, a, b)[0]
                               for a, b in zip([0, *np.sort(t - time[time < t])], np.sort(t - time[time < t])))
                self.assertEqual(edges[-1], 0)
                self.assertAlmostEqual(value, expected + environment["value"][0] * math.exp(-t / tau), places=8)

    def test_delay(self):
        environment = {"time": np.array([0.0, 1, 2, 5]), "value": np.array([1.0, 3, 2, 8])}
        np.testing.assert_allclose(tool.lagged(environment, np.array([1.5, 2.0]), "delay", [0.5, -1]), [[3, 2.5], [3, 4]])

    def test_response_to_a_step(self):
        """after a step, the device approaches the new value as 1 - exp(-t/tau)"""
        environment = {"time": np.array([0.0, 10, 10 + 1e-9, 40]), "value": np.array([0.0, 0, 1, 1])}
        np.testing.assert_allclose(tool.lagged(environment, np.array([12.0, 16]), "first-order", [2.0])[0], [1 - math.exp(-1), 1 - math.exp(-3)], rtol=1e-8)


class Fit(unittest.TestCase):
    def test_known_lag_and_coefficient(self):
        for k, (model, drift) in enumerate((m, c) for m in ("delay", "first-order") for c in (0.0, 0.02)):
            with self.subTest(model=model, drift=drift):
                out, _, _ = tool.fit(document(np.random.default_rng([1, k]), model, 200, drift=drift, sigma=0.01))
                self.assertAlmostEqual(out["parameters"]["coefficient"], COEFFICIENT, delta=0.003)
                self.assertAlmostEqual(out["lag"]["value"], LAG, delta=0.01)
                self.assertAlmostEqual(out["parameters"]["value_at_reference"], 100, delta=0.02)
                self.assertAlmostEqual(out["parameters"].get("time_slope", 0.0), drift, delta=1e-4)

    def test_equals_a_direct_fit(self):
        """at a fixed lag: the normal equations, solved with NumPy"""
        rng = np.random.default_rng(2)
        doc = document(rng, "delay", 60, drift=0.02, lag={"model": "delay", "fixed": 1.5})
        doc["response"]["sigma"] = rng.uniform(0.3, 1, 60).tolist()
        out, _, series = tool.fit(doc)
        time, value, sigma = (np.array(doc["response"][key]) for key in ("time", "value", "sigma"))
        x = np.interp(time - 1.5, READINGS, doc["environment"]["value"])
        design = np.stack([np.ones(60), x - 20, time - time.mean()], axis=1)
        covariance = np.linalg.inv((design / sigma[:, None] ** 2).T @ design)
        parameters = covariance @ (design.T @ (value / sigma ** 2))
        np.testing.assert_allclose(list(out["parameters"].values()), parameters, rtol=1e-9)
        np.testing.assert_allclose(out["covariance"]["matrix"], covariance, rtol=1e-8)
        self.assertAlmostEqual(out["goodness_of_fit"]["chi_square"], (((value - design @ parameters) / sigma) ** 2).sum(), places=8)
        self.assertEqual(out["goodness_of_fit"]["degrees_of_freedom"], 57)
        low, high = out["intervals"]["coefficient"]["interval"]
        self.assertAlmostEqual((high - low) / 2 / math.sqrt(covariance[1, 1]), 1, places=4)
        self.assertIsNone(out["intervals"]["lag"])
        self.assertIn("fixed", out["intervals"]["coefficient"]["method"])
        np.testing.assert_allclose(series["residual"], value - design @ parameters, atol=1e-9)

    def test_intervals_from_a_dense_profile(self):
        """the hull of all coefficients and lags within the limit, from a grid of 2000 lags"""
        for model in ("delay", "first-order"):
            with self.subTest(model=model):
                doc = document(np.random.default_rng(5), model, confidence_level=0.95)
                out = tool.fit(doc)[0]
                dense = np.linspace(out["intervals"]["lag"]["interval"][0] - 0.3, out["intervals"]["lag"]["interval"][1] + 0.3, 2000)
                time, value = (np.array(doc["response"][key]) for key in ("time", "value"))
                rows = []
                for x in tool.lagged({"time": READINGS, "value": np.array(doc["environment"]["value"])}, time, model, dense):
                    design = np.stack([np.ones(len(time)), x - 20], axis=1) / 0.5
                    covariance = np.linalg.inv(design.T @ design)
                    parameters = covariance @ design.T @ value / 0.5
                    rows.append((((value / 0.5 - design @ parameters) ** 2).sum(), parameters[1], covariance[1, 1]))
                chi2, slope, variance = np.array(rows).T
                room = 3.841459 - (chi2 - chi2.min())
                inside = room >= 0
                np.testing.assert_allclose(out["intervals"]["lag"]["interval"], dense[inside][[0, -1]], atol=0.004)
                half = np.sqrt(variance[inside] * room[inside])
                np.testing.assert_allclose(out["intervals"]["coefficient"]["interval"], [(slope[inside] - half).min(), (slope[inside] + half).max()], atol=2e-3)

    def test_refused_when_the_lag_is_not_identifiable(self):
        doc = document(np.random.default_rng(3))
        for text, values in (("constant", [20.0] * len(READINGS)), ("not identifiable", (20 + 0.01 * READINGS).tolist()),
                             ("not identifiable", (20 + 2 * np.sin(READINGS / 300)).tolist())):
            with self.subTest(text=text):
                code, out = cli("fit", {**doc, "environment": {**doc["environment"], "value": values}, "lag": {"model": "delay", "grid": doc["lag"]["grid"]}})
                self.assertEqual((code, out["status"]), (1, "refused"), out)
                self.assertIn(text, out["error"])
        ramp = {**doc, "environment": {**doc["environment"], "value": (20 + 0.01 * READINGS).tolist()}, "lag": {"model": "delay", "fixed": 1.0}}
        self.assertEqual(cli("fit", ramp)[0], 0)
        code, out = cli("fit", {**ramp, "time_term": True})
        self.assertEqual(code, 1)
        self.assertIn("straight line in time", out["error"])

    def test_warnings(self):
        def warned(text, doc):
            return any(text in w for w in tool.fit(doc)[1])
        rng = np.random.default_rng(4)
        plain = document(rng, sigma=0.1)
        self.assertEqual(tool.fit(plain)[1], [])
        for grid in ([0, 0.2, 0.4, 0.6, 0.8], [3, 3.5, 4, 4.5, 5]):
            self.assertTrue(warned("at the edge of the grid", {**plain, "lag": {"model": "first-order", "grid": grid}}))
        wide = document(np.random.default_rng(6), points=30, sigma=2.0)
        cut = {**wide, "lag": {"model": "first-order", "grid": [0, 1, 1.5, 2, 2.5, 3]}, "thresholds": {"flat_profile_delta": 0}}
        self.assertTrue(warned("an edge of the grid cuts", cut))
        self.assertTrue(warned("points are left out", {**plain, "lag": {"model": "first-order", "grid": [0, 1, 2, 3, 4, 20]}}))
        drifting = {**plain, "environment": {**plain["environment"], "value": (np.array(plain["environment"]["value"]) + 0.1 * READINGS).tolist()}}
        self.assertTrue(warned("confounded", drifting))
        self.assertFalse(warned("confounded", {**drifting, "time_term": True}))
        bad = {**plain, "response": {**plain["response"], "sigma": [0.05] * 100}}
        out, warnings, _ = tool.fit(bad)
        self.assertTrue(out["intervals"]["flagged"])
        self.assertIn("p-value", out["intervals"]["reasons"][0])
        self.assertTrue(any("intervals flagged" in w for w in warnings))

    def test_two_minima(self):
        """a pure cycle of 4 h: delays one period apart are equivalent"""
        time = np.linspace(20, 100, 200)
        doc = document(np.random.default_rng(7), "delay")
        cycle = 20 + 3 * np.sin(np.pi * READINGS / 2)
        doc = {**doc, "environment": {**doc["environment"], "value": cycle.tolist()}, "lag": {"model": "delay", "grid": np.linspace(-3, 7, 101).tolist()},
               "response": {**doc["response"], "time": time.tolist(), "value": np.interp(time - 1, READINGS, cycle).tolist(), "sigma": [0.5] * 200}}
        self.assertTrue(any("more than one minimum" in w for w in tool.fit(doc)[1]))


    def test_points_without_readings(self):
        """delays from -1 to 5 h need readings from 5 h before to 1 h after each point; time constants up to 6 h a warm-up of 30 h"""
        doc = document(np.random.default_rng(12), "delay")
        time = np.linspace(-58, 143.5, 100)
        for model, first, last in (("delay", -55, 142.75), ("first-order", -30, 143.75)):
            with self.subTest(model=model):
                grid = np.arange(-1, 5.5, 0.5) if model == "delay" else np.arange(0, 6.5, 0.5)
                out = tool.fit({**doc, "response": {**doc["response"], "time": time.tolist()}, "lag": {"model": model, "grid": grid.tolist()}})[0]
                self.assertEqual(out["points"]["used"], ((time >= first) & (time <= last)).sum())
                self.assertEqual(out["goodness_of_fit"]["degrees_of_freedom"], out["points"]["used"] - 3)
                x = tool.lagged({"time": READINGS, "value": np.array(doc["environment"]["value"])}, time[(time >= first) & (time <= last)], model, [out["lag"]["value"]])
                np.testing.assert_allclose(out["validity_range"], [x.min(), x.max()])

    def test_verdicts_and_defaults(self):
        """p-value with hand-counted degrees of freedom, autocorrelation of the normalized residuals, default reference, sign of the correlation"""
        doc = document(np.random.default_rng(14), points=60)
        del doc["reference"]
        doc["response"]["sigma"] = np.random.default_rng(15).uniform(0.2, 1.5, 60).tolist()
        out, _, series = tool.fit(doc)
        self.assertEqual(out["goodness_of_fit"]["degrees_of_freedom"], 60 - 3)
        self.assertAlmostEqual(out["goodness_of_fit"]["p_value"], stats.chi2.sf(out["goodness_of_fit"]["chi_square"], 57), places=10)
        pull = series["residual"] / np.array(doc["response"]["sigma"])
        pull = pull - pull.mean()
        self.assertAlmostEqual(out["residual_autocorrelation"], (pull[1:] * pull[:-1]).sum() / (pull ** 2).sum(), places=10)
        environment = {"time": READINGS, "value": np.array(doc["environment"]["value"])}
        self.assertAlmostEqual(out["reference"], tool.lagged(environment, series["time"], "first-order", doc["lag"]["grid"]).mean(), places=8)
        falling = {**doc, "environment": {**doc["environment"], "value": (environment["value"] - 0.3 * READINGS).tolist()},
                   "response": {**doc["response"], "value": (np.array(doc["response"]["value"]) + 0.36 * np.array(doc["response"]["time"])).tolist()}}
        out, warnings, _ = tool.fit(falling)
        self.assertLess(out["correlation_with_time"], -0.5)
        self.assertTrue(any("confounded" in w for w in warnings))

    def test_no_edge_warning_at_time_constant_zero(self):
        """the device follows the sensor at once: zero is a physical end of the grid, not a cut"""
        doc = document(np.random.default_rng(16))
        environment = np.array(doc["environment"]["value"])
        for shift in (0.0, 0.04):  # best at zero; then best above zero, with zero inside the interval
            value = 100 + COEFFICIENT * (tool.lagged({"time": READINGS, "value": environment}, np.array(doc["response"]["time"]), "first-order", [shift])[0] - 20)
            out, warnings, _ = tool.fit({**doc, "response": {**doc["response"], "value": value.tolist()}})
            self.assertEqual(out["lag"]["value"] == 0, shift == 0)
            self.assertEqual((out["intervals"]["lag"]["interval"][0], out["intervals"]["lag"]["cut_by_grid"]), (0, [True, False]))
            self.assertFalse(any("edge" in w for w in warnings))

    def test_the_start_is_in_equilibrium(self):
        environment = {"time": np.array([0.0, 1, 2]), "value": np.array([20.0, 20, 20])}
        np.testing.assert_allclose(tool.lagged(environment, np.array([0.0, 0.5, 2]), "first-order", [3.0])[0], 20, rtol=1e-14)

    def test_gap_in_the_readings(self):
        """readings missing from 40 to 60 h: delays from -1 to 5 h exclude points from 39 to 65 h, time constants up to 6 h those from 40 to 90 h"""
        doc = document(np.random.default_rng(17), points=139)
        kept = (READINGS <= 40) | (READINGS >= 60)
        time = np.array(doc["response"]["time"])
        environment = {**doc["environment"], "time": READINGS[kept].tolist(), "value": np.array(doc["environment"]["value"])[kept].tolist()}
        for model, grid, first, last in (("delay", [-1, 0, 1, 2, 3, 4, 5], 39, 65), ("first-order", [0, 1, 2, 3, 4, 5, 6], 40, 90)):
            with self.subTest(model=model):
                gapped = {**doc, "environment": environment, "lag": {"model": model, "grid": grid}}
                out, warnings, series = tool.fit(gapped)
                np.testing.assert_allclose(series["time"], time[(time <= first) | (time >= last)])
                self.assertTrue(any("gap in them longer than 0.75" in w for w in warnings))
                self.assertEqual(out["readings"], {**out["readings"], "usual_spacing": 0.25, "max_gap": 0.75})
                short = (READINGS <= 40) | (READINGS >= 41)  # 1 h without readings is longer than three spacings, too
                left = tool.fit({**gapped, "environment": {**environment, "time": READINGS[short].tolist(), "value": np.array(doc["environment"]["value"])[short].tolist()}})[0]
                self.assertGreater(left["points"]["left_out"], 0)
                trusted = tool.fit({**gapped, "environment": {**environment, "max_gap": 20}})[0]
                self.assertEqual(trusted["points"]["left_out"], 0)

    def test_too_few_readings(self):
        """a cycle of 24 h: the interval is flagged when the coefficient is displaced, relation O10 of the page, for readings every h hours"""
        rng = np.random.default_rng(18)
        cycle = 20 + 3 * np.sin(2 * np.pi * READINGS / 24 + 0.4)
        time = np.linspace(0, 130, 200)
        value = 100 + COEFFICIENT * (np.interp(time - 2, READINGS, cycle) - 20) + rng.normal(0, 0.2, 200)
        for hours, flagged in ((0.25, False), (3, True), (6, True)):
            with self.subTest(hours=hours):
                step = int(4 * hours)
                doc = {**document(rng, "delay"), "response": {"name": "gain", "unit": "1", "time": time.tolist(), "value": value.tolist(), "sigma": [0.2] * 200},
                       "environment": {"name": "t", "unit": "degC", "time": READINGS[::step].tolist(), "value": cycle[::step].tolist(), "interpolation": "linear"}}
                out = tool.fit(doc)[0]
                self.assertEqual(any("too few readings" in reason for reason in out["intervals"]["reasons"]), flagged)
                shift = out["parameters"]["coefficient"] / COEFFICIENT
                displaced = (shift - 1) * abs(COEFFICIENT) / math.sqrt(out["covariance"]["matrix"][1][1])
                self.assertAlmostEqual(out["readings"]["interpolation_bias_in_standard_errors"] / displaced, 1, delta=0.2) if hours == 3 else None
                self.assertAlmostEqual(shift, 3 * np.sinc(hours / 24) ** 2 / (2 + math.cos(math.pi * hours / 12)), delta=0.01)
        few = {**doc, "environment": {**doc["environment"], "time": [-10, 40, 90, 140], "value": [18, 20, 22, 24], "max_gap": 60}, "lag": {"model": "delay", "fixed": 0}}
        self.assertLess(tool.fit(few)[0]["readings"]["interpolation_bias_in_standard_errors"], 1e-6)  # a straight line hides it: too few readings to tell
        self.assertTrue(any("too few readings" in reason for reason in tool.fit(few)[0]["intervals"]["reasons"]))

    def test_displacement_in_inflated_errors(self):
        doc = document(np.random.default_rng(21), "delay", correlation=0.6)
        for key in ("time", "value"):
            doc["environment"][key] = doc["environment"][key][::8]
        plain, inflated = (tool.fit({**doc, "inflate": inflate})[0] for inflate in (False, True))
        ratio = plain["readings"]["interpolation_bias_in_standard_errors"] / inflated["readings"]["interpolation_bias_in_standard_errors"]
        self.assertGreater(ratio, 1.5)
        self.assertAlmostEqual(ratio, math.sqrt(inflated["intervals"]["inflation_of_variance"]), places=10)

    def test_no_dependence_is_refused(self):
        doc = document(np.random.default_rng(19), "delay")
        flat = {**doc, "response": {**doc["response"], "value": np.random.default_rng(20).normal(100, 0.5, 100).tolist()}, "thresholds": {"flat_profile_delta": 0}}
        code, out = cli("fit", flat)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertIn("no significant dependence", out["error"])
        code, out = cli("fit", {**flat, "lag": {"model": "delay", "fixed": 1}})
        self.assertEqual(code, 0)
        low, high = out["intervals"]["coefficient"]["interval"]
        self.assertLess(low - 2 * (high - low), 0)
        gain = (out["parameters"]["coefficient"] ** 2) / out["covariance"]["matrix"][1][1]
        self.assertAlmostEqual(out["dependence"]["chi_square_gain"], gain, places=8)
        self.assertAlmostEqual(out["dependence"]["p_value_of_none"], stats.chi2.sf(gain, 1), places=10)

    def test_significance_with_inflation(self):
        """correlated noise and no dependence: the gain counts in units of the inflated variance"""
        rng = np.random.default_rng(22)
        doc, noise = document(rng, "delay", inflate=True), rng.normal(0, 0.5, 100)
        for k in range(1, 100):
            noise[k] = 0.6 * noise[k - 1] + 0.8 * noise[k]
        flat = {**doc, "response": {**doc["response"], "value": (100 + noise).tolist()}, "thresholds": {"flat_profile_delta": 0}}
        with self.assertRaisesRegex(tool.Refusal, "no significant dependence"):
            tool.fit(flat)
        out = tool.fit({**flat, "lag": {"model": "delay", "fixed": 1}})[0]
        self.assertGreater(out["intervals"]["inflation_of_variance"], 2)
        self.assertAlmostEqual(out["dependence"]["p_value_of_none"], stats.chi2.sf(out["dependence"]["chi_square_gain"] / out["intervals"]["inflation_of_variance"], 1), places=10)

    def test_bound_for_the_search_over_the_lags(self):
        """a variable that turns by a known angle: path length and bound by hand; the scale of each row and the other columns do not matter"""
        time = np.arange(40.0)
        others = np.stack([np.ones(40), time], axis=1)
        first, second = np.linalg.qr(np.concatenate([others, np.random.default_rng(23).normal(0, 1, (40, 2))], axis=1))[0][:, 2:].T
        angle = np.linspace(0, 1.3, 14)[:, None]
        x = (np.cos(angle) * first + np.sin(angle) * second) * np.linspace(1, 9, 14)[:, None] + 5 + 0.3 * time
        for gain in (4.0, 12.0):
            self.assertAlmostEqual(tool.no_dependence(x, others, np.full(40, 0.7), gain), math.erfc(math.sqrt(gain / 2)) + 1.3 / math.pi * math.exp(-gain / 2), places=10)
        changes = np.stack([0.2 * first + 3 - 0.1 * time, 0.1 * second])
        self.assertAlmostEqual(tool.interpolation_bias(changes, others, np.full(40, 0.7), -1.5), 1.5 * 0.2 / 0.7, places=10)

    def test_path_between_coarse_lags(self):
        """lags 4 h apart miss the path of a variable that changes every hour: the p-value uses the lags between, too"""
        doc = document(np.random.default_rng(24), "delay")
        doc["environment"]["value"] = (20 + np.interp(READINGS, READINGS[::4], np.random.default_rng(25).normal(0, 2, len(READINGS[::4])))).tolist()
        environment, time = {"time": READINGS, "value": np.array(doc["environment"]["value"])}, np.array(doc["response"]["time"])
        time = np.linspace(0, 130, 100)  # with readings 8 h later
        doc["response"]["time"] = time.tolist()
        doc["response"]["value"] = (100 + 0.4 * (tool.lagged(environment, time, "delay", [0])[0] - 20) + np.random.default_rng(26).normal(0, 0.5, 100)).tolist()
        out = tool.fit({**doc, "lag": {"model": "delay", "grid": [-8, -4, 0, 4, 8]}})[0]
        x = tool.lagged(environment, time, "delay", np.arange(-8, 8.5, 1))
        self.assertAlmostEqual(out["dependence"]["p_value_of_none"] / tool.no_dependence(x, np.ones((100, 1)), np.full(100, 0.5), out["dependence"]["chi_square_gain"]), 1, places=6)

    def test_thinner_readings(self):
        for time, selections, spacing in (
                (np.arange(9.0), ([0, 2, 4, 6, 8], [0, 1, 3, 5, 7, 8]), 1),
                (np.array([0, 0.1, 6, 6.1, 12, 12.1, 18, 18.1, 24, 24.1]), ([0, 4, 8, 9], [0, 2, 6, 9]), 5.9),  # pairs do not hide the spacing
                (np.array([0.0, 1, 2, 3, 4, 40, 41, 42, 43, 44]), ([0, 2, 4, 5, 7, 9], [0, 1, 3, 4, 5, 6, 8, 9]), 1),
                (np.array([0.0, 1, 2, 3, 4, 7, 10, 13, 16]), ([0, 4, 6, 8], [0, 2, 5, 7, 8]), 3),
                (np.array([0.0, 3, 6, 9, 10, 11, 12, 13, 14, 15, 16]), ([0, 2, 7, 10], [0, 1, 3, 10]), 3),
                (np.array([b + k for b in (0, 6, 12, 18, 24) for k in (0, 0.1, 0.2)]), ([0, 6, 12, 14], [0, 3, 9, 14]), 5.8),  # bursts
                (np.array([0.0, 1, 2, 6, 7, 8, 12, 13, 14]), ([0, 6, 8], [0, 3, 8]), 4),  # wide bursts
                (np.array([0.0, 1, 2, 4, 5]), ([0, 2, 4], [0, 1, 3, 4]), 1),  # the last step is shorter than twice its longest interval
                (np.array([0.0, 2, 3.4, 5.5]), ([0, 3], [0, 2, 3]), 2),  # 3.4 is nearer to the middle, 2.75, than 2
                (np.array([0, 0.1, 0.2, 6, 12, 18, 24, 30]), ([0, 4, 6, 7], [0, 3, 5, 7]), 6)):
            with self.subTest(time=time):
                got = tool.thinned(time, 20)
                self.assertEqual([list(kept) for kept in got], [list(kept) for kept in selections])
                if spacing != 1 or time[-1] < 20:
                    self.assertAlmostEqual(tool.usual_spacing(time), spacing)
        time = np.array([0.0, 1, 2, 3, 4, 7, 10, 13, 16])  # cubes: 112 in all; thinned 4^3 + 2 6^3 = 496 and 2^3 + 5^3 + 6^3 + 3^3 = 376
        np.testing.assert_allclose(tool.error_per_change(time, 20), [112 / (496 - 112), 112 / (376 - 112)])
        long = np.arange(4001.0)
        np.testing.assert_allclose(tool.error_per_change(long, 3), 1 / 3, rtol=1e-3)
        np.testing.assert_allclose(tool.error_per_change(np.r_[long, long + 9000], 3), 1 / 3, rtol=1e-3)  # a gap does not count

    def test_no_inflation_for_negative_autocorrelation(self):
        doc = document(np.random.default_rng(13), inflate=True)
        doc["response"]["value"] = (np.array(doc["response"]["value"]) + 0.5 * (-1) ** np.arange(100)).tolist()
        out = tool.fit(doc)[0]
        self.assertLess(out["residual_autocorrelation"], -0.2)
        self.assertEqual(out["intervals"]["inflation_of_variance"], 1)


class Apply(unittest.TestCase):
    def setUp(self):
        self.doc = document(np.random.default_rng(8), points=300, drift=0.02)
        code, self.fitted = cli("fit", self.doc)
        self.assertEqual(code, 0, self.fitted)

    def later_input(self, **changes):
        return {**{key: self.doc[key] for key in ("response", "environment", "time_unit")}, **changes}

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            table = Path(d) / "residuals.csv"
            code, out = cli("apply", self.later_input(), self.fitted, table)
            self.assertEqual((code, out["status"], out["warnings"]), (0, "ok", []))
            self.assertEqual({float(line.split(",")[2]) for line in table.read_text(encoding="utf-8").splitlines()[1:]}, {0.5})
            left = out["residuals"]
            self.assertEqual(left["points"], 300)
            self.assertLess(abs(left["mean"]), 4 * 0.5 / math.sqrt(300))
            row = out["series"][10]
            self.assertAlmostEqual(row["corrected"], row["value"] - self.fitted["parameters"]["coefficient"] * (row["x_lag"] - 20), places=10)
            self.assertTrue(row["correction_interval"][0] < row["correction"] < row["correction_interval"][1])
            for command in ("fit", "apply"):
                self.assertEqual(cli(command, self.doc if command == "fit" else self.later_input(), self.fitted, table)[0], 0)
                self.assertEqual({float(line.split(",")[2]) for line in table.read_text(encoding="utf-8").splitlines()[1:]}, {0.5})
                run = subprocess.run([sys.executable, str(SCRIPTS / "stability_monitor.py"), str(table), "--time-column", "time", "--value-column", "residual",
                                      "--error-column", "error", "--false-alarm", "0.01", "--toys", "1000", "--seed", "1"], capture_output=True, text=True, timeout=300)
                self.assertEqual(run.returncode, 0, run.stdout)
                self.assertEqual(json.loads(run.stdout)["change_points"], [])

    def test_correction_interval_at_a_fixed_lag(self):
        fitted = cli("fit", {**self.doc, "lag": {"model": "first-order", "fixed": 2}})[1]
        sigma, coefficient = math.sqrt(fitted["covariance"]["matrix"][1][1]), fitted["parameters"]["coefficient"]
        for row in cli("apply", self.later_input(), fitted)[1]["series"][::20]:
            low, high = sorted((coefficient + side * sigma) * (row["x_lag"] - 20) for side in (-1, 1))
            expected = low - row["interpolation_error"], high + row["interpolation_error"]
            np.testing.assert_allclose(row["correction_interval"], expected, rtol=1e-4)

    def test_correction_interval_over_the_accepted_lags(self):
        profile, limit = self.fitted["profile"], self.fitted["intervals"]["delta_chi_square"]
        least = min(row["chi_square"] for row in profile)
        accepted = [row for row in profile if row["chi_square"] - least <= limit]
        environment = {"time": READINGS, "value": np.array(self.doc["environment"]["value"])}
        rows = cli("apply", self.later_input(), self.fitted)[1]["series"][::20]
        x = tool.lagged(environment, np.array([row["time"] for row in rows]), "first-order", [a["lag"] for a in accepted]) - 20
        ends = [[(a["coefficient"] + side * a["sigma"] * math.sqrt(limit - a["chi_square"] + least)) * v for a, v in zip(accepted, column) for side in (-1, 1)] for column in x.T]
        np.testing.assert_allclose([row["correction_interval"] for row in rows], [(min(e) - row["interpolation_error"], max(e) + row["interpolation_error"]) for e, row in zip(ends, rows)], rtol=1e-9)

    def test_window_of_all_accepted_lags(self):
        """the correction interval needs readings for every accepted lag, with the warm-up, although the best lag is shorter"""
        environment = {**self.doc["environment"], "time": (READINGS[240:]).tolist(), "value": self.doc["environment"]["value"][240:]}
        least = min(row["chi_square"] for row in self.fitted["profile"])
        longest = max(row["lag"] for row in self.fitted["profile"] if row["chi_square"] - least <= self.fitted["intervals"]["delta_chi_square"])
        self.assertGreater(longest, self.fitted["lag"]["value"] + 0.05)
        time = np.arange(0, 30, 0.02)
        response = {"name": "gain", "unit": "1", "time": time.tolist(), "value": [100.0] * len(time)}
        rows = cli("apply", self.later_input(environment=environment, response=response), self.fitted)[1]["series"]
        self.assertEqual([row["flag"] == "no readings for the lag" for row in rows], (time < 5 * longest).tolist())

    def test_error_of_sparse_later_readings(self):
        """readings every 3 h: the change with readings every 6 h, for both selections, bounds the error of a smooth variable to second order"""
        fitted = cli("fit", {**self.doc, "lag": {"model": "delay", "fixed": 2}})[1]
        cycle = 20 + 3 * np.sin(2 * np.pi * READINGS / 24)
        for step, wide in ((1, False), (12, True)):
            time, value = READINGS[::step], cycle[::step]
            environment = {**self.doc["environment"], "time": time.tolist(), "value": value.tolist(), "max_gap": 3}
            out = cli("apply", self.later_input(environment=environment), fitted)[1]
            self.assertEqual(any("too few readings" in w for w in out["warnings"]), wide)
            self.assertEqual(out["max_gap"], 3)
            for row in [row for row in out["series"][60:200:7] if row["flag"] is None]:
                at = row["time"] - 2
                halves = [np.interp(at, time[k::2], value[k::2]) for k in (0, 1)]
                self.assertAlmostEqual(row["interpolation_error"], 1.2 / 2 * max(abs(h - row["x_lag"]) for h in halves) * abs(fitted["parameters"]["coefficient"]) / 1.2, places=9)
                self.assertGreaterEqual(1.1 * row["interpolation_error"], abs(fitted["parameters"]["coefficient"] * (np.interp(at, READINGS, cycle) - row["x_lag"])))
        kept = (READINGS <= 40) | (READINGS >= 46)  # an outage declared as trusted: few points, large error
        outage = {**self.doc["environment"], "time": READINGS[kept].tolist(), "value": cycle[kept].tolist(), "max_gap": 7}
        out = cli("apply", self.later_input(environment=outage), fitted)[1]
        rows = [row for row in out["series"] if row["flag"] is None]
        usual = np.median([(row["correction_interval"][1] - row["correction_interval"][0]) / 2 - row["interpolation_error"] for row in rows])
        count = sum(row["interpolation_error"] > usual for row in rows)
        self.assertGreater(count, 0)
        self.assertTrue(any("too few readings" in w and f"for {count} points" in w for w in out["warnings"]), out["warnings"])
        self.assertLess(np.mean([(row["interpolation_error"] or 0) > 0.1 for row in out["series"]]), 0.1)
        for number, warned in ((1, False), (9, True)):  # points at the outage, of about 250: the warning starts above 1 %
            time = sorted([*(t for t in self.doc["response"]["time"] if not 32 < t < 58), *np.linspace(45, 46, number)])
            response = {"name": "gain", "unit": "1", "time": time, "value": [100.0] * len(time)}
            out = cli("apply", self.later_input(environment=outage, response=response), fitted)[1]
            self.assertGreater(max(row["interpolation_error"] or 0 for row in out["series"]), 0.3)
            self.assertEqual(any(f"for {number} points" in w and "too few readings" in w for w in out["warnings"]), warned)
        few = {**self.doc["environment"], "time": [-10, 40, 90, 140], "value": [18, 20, 22, 24], "max_gap": 60}
        self.assertTrue(any("fewer than 5 readings" in w for w in cli("apply", self.later_input(environment=few), fitted)[1]["warnings"]))

    def test_gap_in_the_later_readings(self):
        kept = (READINGS <= 40) | (READINGS >= 78)
        environment = {**self.doc["environment"], "time": READINGS[kept].tolist(), "value": np.array(self.doc["environment"]["value"])[kept].tolist()}
        out = cli("apply", self.later_input(environment=environment), self.fitted)[1]
        self.assertEqual(out["max_gap"], 0.75)
        self.assertTrue(any("at a gap in them longer than 0.75" in w for w in out["warnings"]))
        flags = {row["time"]: row["flag"] for row in out["series"]}
        self.assertTrue(all(flag == "no readings for the lag" for time, flag in flags.items() if 40 < time < 85))
        self.assertTrue(all(flag is None for time, flag in flags.items() if time <= 40 or time > 95))
        sparse = {**self.doc["environment"], "time": READINGS[::16].tolist(), "value": self.doc["environment"]["value"][::16]}
        self.assertEqual(cli("apply", self.later_input(environment=sparse), self.fitted)[1]["corrected_points"], 0)  # the largest gap is that of the fit
        self.assertGreater(cli("apply", self.later_input(environment={**sparse, "max_gap": 4}), self.fitted)[1]["corrected_points"], 290)

    def test_flagged_fit_and_missing_sigma(self):
        tight = {**self.doc, "response": {**self.doc["response"], "sigma": [0.2] * 300}}
        out = cli("apply", self.later_input(), cli("fit", tight)[1])[1]
        self.assertTrue(any("of the fit are flagged" in w for w in out["warnings"]))
        response = {key: v for key, v in self.doc["response"].items() if key != "sigma"}
        self.assertEqual(cli("apply", self.later_input(response=response), self.fitted)[0], 0)
        with tempfile.TemporaryDirectory() as d:
            code, out = cli("apply", self.later_input(response=response), self.fitted, Path(d) / "residuals.csv")
        self.assertEqual(code, 2)
        self.assertIn("sigma is needed", out["error"])

    def test_correction_interval_covers_the_true_correction(self):
        rng, inside, total = np.random.default_rng(9), 0, 0
        for _ in range(60):
            doc = document(rng, confidence_level=0.95)
            fitted = json.loads(json.dumps(tool._plain({**tool.fit(doc)[0], "status": "ok"})))
            rows = tool.apply({key: doc[key] for key in ("response", "environment", "time_unit")}, fitted)[0]["series"]
            truth = COEFFICIENT * (tool.lagged({"time": READINGS, "value": np.array(doc["environment"]["value"])}, np.array(doc["response"]["time"]), "first-order", [LAG])[0] - 20)
            for row, value in zip(rows[::10], truth[::10]):
                inside, total = inside + (row["correction_interval"][0] <= value <= row["correction_interval"][1]), total + 1
        self.assertGreater(inside / total, 0.88)

    def test_outside_the_validity_range(self):
        environment = {**self.doc["environment"], "value": (np.array(self.doc["environment"]["value"]) + np.where(READINGS > 100, 15, 0) - np.where(READINGS < 20, 25, 0)).tolist()}
        late = {**self.doc["response"], "time": (np.array(self.doc["response"]["time"]) + 20).tolist()}
        code, out = cli("apply", self.later_input(environment=environment, response=late), self.fitted)
        self.assertEqual(code, 0)
        flags = {row["flag"] for row in out["series"]}
        self.assertEqual(flags, {None, "outside the validity range", "no readings for the lag"})
        self.assertTrue(all((row["corrected"] is None) == (row["flag"] is not None) for row in out["series"]))
        x = [row["x_lag"] for row in out["series"] if row["flag"] == "outside the validity range"]
        low, high = self.fitted["validity_range"]
        self.assertTrue(min(x) < low and max(x) > high and not any(low <= v <= high for v in x))
        inside = [row for row in out["series"] if row["flag"] is None and row["time"] <= self.fitted["time_range"][1]]
        self.assertEqual(out["residuals"]["points"], len(inside))
        self.assertEqual(out["flagged_points"] + out["corrected_points"], 300)
        self.assertTrue(any("get no corrected value" in w for w in out["warnings"]))
        self.assertTrue(any("drift is not removed" in w for w in out["warnings"]))

    def test_units_must_agree(self):
        for text, changes in (("name or unit differs", {"environment": {**self.doc["environment"], "unit": "K"}}), ("time_unit", {"time_unit": "s"}),
                              ("name or unit differs", {"response": {**self.doc["response"], "name": "pedestal"}})):
            code, out = cli("apply", self.later_input(**changes), self.fitted)
            self.assertEqual(code, 2)
            self.assertIn(text, out["error"])
        for fitted in ({}, [], {**self.fitted, "status": "refused"}, {**self.fitted, "command": "apply"}, {key: v for key, v in self.fitted.items() if key != "profile"}):
            self.assertEqual(cli("apply", self.later_input(), fitted)[0], 2)


class Guards(unittest.TestCase):
    def test_bad_input(self):
        doc = document(np.random.default_rng(10), points=20)
        response, environment = doc["response"], doc["environment"]
        for text, changes in (("must increase", {"response": {**response, "time": response["time"][::-1]}}), ("must increase", {"environment": {**environment, "time": [0.0] * len(READINGS)}}),
                              ("above 0", {"response": {**response, "sigma": [0.0] * 20}}), ("entries for 20 times", {"response": {**response, "value": [1.0]}}),
                              ("sigma", {"response": {key: v for key, v in response.items() if key != "sigma"}}), ("interpolation", {"environment": {**environment, "interpolation": "spline"}}),
                              ("not negative", {"lag": {"model": "first-order", "grid": [-1, 0, 1, 2, 3]}}), ("either a grid or a fixed", {"lag": {"model": "delay", "grid": [0, 1, 2, 3, 4], "fixed": 1}}),
                              ("at least 5", {"lag": {"model": "delay", "grid": [0, 1]}}), ("must increase", {"lag": {"model": "delay", "grid": [0, 2, 1, 3, 4]}}),
                              ("lag.fixed", {"lag": {"model": "delay", "fixed": "a"}}), ("max_gap: a number above 0", {"environment": {**environment, "max_gap": 0}}),
                              ("time_term", {"time_term": None}), ("confidence_level", {"confidence_level": 1}), ("thresholds", {"thresholds": {"min_p_value": -1}}),
                              ("unknown entries", {"tau": 1}), ("time_unit", {"time_unit": 3}), ("max_gap changes this limit", {"lag": {"model": "delay", "grid": [0, 1, 2, 3, 500]}})):
            with self.subTest(text=text, changes=str(changes)[:80]):
                code, out = cli("fit", {**doc, **changes})
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertIn(text, out["error"])
        self.assertEqual(cli("fit", "{")[0], 2)

    def test_any_malformed_input_ends_in_json(self):
        doc = document(np.random.default_rng(11), points=20, inflate=True, confidence_level=0.9, thresholds={"min_p_value": 0.1})
        doc["environment"] = {**doc["environment"], "time": READINGS[::8].tolist(), "value": doc["environment"]["value"][::8], "max_gap": 3}
        doc["lag"] = {"model": "first-order", "grid": [0, 1, 2, 3, 4, 5]}
        fitted = cli("fit", doc)[1]
        fitted["profile"] = fitted["profile"][:3]
        unfitted = {key: doc[key] for key in ("response", "environment", "time_unit")}
        for command, source in (("fit", doc), ("apply", unfitted), ("--fit", fitted)):
            for place in places(source):
                for value in (*JUNK, MISSING):
                    if value is MISSING and not (place and isinstance(place[-1], str)):
                        continue
                    changed = replaced(source, place, value)
                    code, out = cli("apply", unfitted, changed) if command == "--fit" else cli(command, changed, fitted)
                    self.assertIn((code, out["status"]), ((0, "ok"), (1, "refused"), (2, "rejected")), (command, place, value))

    def test_example(self):
        code, out = cli("fit", json.loads(EXAMPLE.read_text(encoding="utf-8")))
        self.assertEqual((code, out["status"], out["warnings"]), (0, "ok", []))
        self.assertEqual(out["defaults_used"]["thresholds"], tool.THRESHOLDS)
        self.assertEqual(out["defaults_used"]["status"], "unvalidated")


if __name__ == "__main__":
    unittest.main()
