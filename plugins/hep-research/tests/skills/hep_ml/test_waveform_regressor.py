"""Lane P2: waveform_regressor.py, regression of pulse parameters with a predicted uncertainty.

Expected values come from hep-detector's filter, from SciPy, from numerical integration written here, or from the information
bound: for one pulse of known shape in Gaussian noise, spread / slope of the response of any estimator is at least the sigma
of the optimal filter. Tolerances: card of the lane."""
import contextlib
import functools
import importlib.util
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

ASSET = checks.ML / "assets" / "waveform_regressor.py"
FRONTEND = checks.ML.parent / "hep-detector" / "scripts" / "frontend_response.py"
sys.path.insert(0, str(ASSET.parent))
HAS_TORCH = importlib.util.find_spec("torch") is not None
HAS_SCIPY = importlib.util.find_spec("scipy") is not None
needs_torch = unittest.skipUnless(HAS_TORCH and HAS_SCIPY, "PyTorch not installed")
needs_scipy = unittest.skipUnless(HAS_SCIPY, "SciPy not installed")

import waveform_regressor as wave  # noqa: E402

WHITE = {"sigma": 1.0, "correlation": 0.0}


def frontend():
    spec = importlib.util.spec_from_file_location("frontend_response_for_waveforms", FRONTEND)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# trained once per process. "noise" has all rows of the single pulse: white noise in training, and as test samples the same
# noise, correlated noise, and pulses cut at a level that training did not have.
STUDIES = {
    "noise": {**wave.EXAMPLES["noise"], "test_samples": {**wave.EXAMPLES["noise"]["test_samples"], "cut": {"saturation": 12.0}}},
    **{name: {**wave.EXAMPLES[name], "training": {"pulses": 60_000, "batch_size": 256}}  # enough here, and faster
       for name in ("saturation", "two-pulses", "channels")},
}


@functools.lru_cache(maxsize=None)
def study(name, kind):
    """(configuration, report, model, metadata)"""
    import torch
    threads = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        config = wave.read_config({**STUDIES[name], "network": {"kind": kind}})
        report, state, metadata = wave.run_study(config, seed=11)
    finally:
        torch.set_num_threads(threads)
    return config, report, state["model"], metadata


def above_by(larger, smaller):
    """Mean difference of two paired arrays in units of its error."""
    difference = np.asarray(larger) - np.asarray(smaller)
    return difference.mean() / (difference.std(ddof=1) / math.sqrt(len(difference)))


class GeneratorTests(unittest.TestCase):
    def test_noise_covariance_of_the_pulses(self):
        """W2: 200,000 pulses, each element within 5 standard errors, sqrt((R_ii R_jj + R_ij^2) / n)."""
        measured = [[2.0, 0.7, 0.1], [0.7, 1.0, -0.3], [0.1, -0.3, 0.5]]
        lags = [1, 0.6, 0.2]
        for noise, expected in (
                ({"sigma": 2.0, "correlation": 0.6}, [[4 * 0.6 ** abs(i - j) for j in range(3)] for i in range(3)]),
                ({"sigma": 0.5, "autocorrelation": lags}, [[0.25 * lags[abs(i - j)] for j in range(3)] for i in range(3)]),
                ({"covariance": measured}, measured)):
            with self.subTest(noise=noise):
                config = wave.read_config({"noise": noise, "pulse": {"samples": 3, "first_sample": -1.0}})
                n = 200_000
                pulses = wave.generate_pulses(config, n, 5)
                residual = pulses["waveforms"] - pulses["truth"]["amplitude"][:, None] * wave.template(config["pulse"])
                expected = np.array(expected)
                error = np.sqrt((np.outer(np.diag(expected), np.diag(expected)) + expected ** 2) / n)
                self.assertLess(np.max(np.abs(np.cov(residual.T) - expected) / error), 5)
                self.assertLess(np.max(np.abs(residual.mean(axis=0)) / np.sqrt(np.diag(expected) / n)), 5)

    def test_pulse_shapes(self):
        """W2: CR-(RC)^n against frontend_response.pulse; a table is interpolated and zero outside."""
        times = np.linspace(-2, 30, 161)
        for order, peak in ((1, 3.0), (4, 1.8), (6, 7.5)):
            pulse = {"shape": "cr-rc", "order": order, "peaking_time": peak}
            np.testing.assert_allclose(wave.pulse_shape(pulse, times),
                                       [frontend().pulse(t, order, peak / order) for t in times], rtol=1e-10, atol=1e-14)
        table = {"shape": "table", "times": [0.0, 1.0, 3.0], "values": [0.0, 2.0, 0.0]}
        np.testing.assert_allclose(wave.pulse_shape(table, [-1, 0.5, 1, 2, 4]), [0, 1, 2, 1, 0])

    def test_second_pulse_jitter_channels_and_cut(self):
        """The waveform without noise is the sum written out here; the cut is exact."""
        config = wave.read_config({"noise": {"sigma": 1e-9, "correlation": 0.0}, "time_jitter": 0.4, "saturation": 9.0,
                                   "second_pulse": {"probability": 0.5}, "channels": {"number": 3}})
        pulses = wave.generate_pulses(config, 500, 3)
        truth, constants, tau = pulses["truth"], pulses["constants"], 1.8 / 4
        shape = frontend().pulse
        for i in range(0, 500, 25):
            c = pulses["channel"][i]
            stretch, start = constants["stretch"][c], truth["time"][i]
            expected = [constants["gain"][c] * (
                truth["amplitude"][i] * shape((1.8 - 3.0 + s - start) / stretch, 4, tau)
                + truth["second_amplitude"][i] * shape((1.8 - 3.0 + s - start - truth["second_delay"][i]) / stretch, 4, tau))
                for s in range(10)]
            np.testing.assert_allclose(pulses["waveforms"][i], np.minimum(expected, 9.0), atol=1e-7)
        self.assertEqual(pulses["waveforms"].max(), 9.0)
        self.assertAlmostEqual(np.mean(truth["second_amplitude"] == 0), 0.5, delta=0.12)
        self.assertLessEqual(np.abs(truth["time"]).max(), 0.4)

    def test_samples_are_independent(self):
        """Different streams, seeds and channel sets share no number; the same ones repeat."""
        config = wave.read_config({"channels": {}})
        first = wave.generate_pulses(config, 200, 1, (1,))
        np.testing.assert_array_equal(first["waveforms"], wave.generate_pulses(config, 200, 1, (1,))["waveforms"])
        for seed, stream in ((1, (2,)), (1, (3, 1)), (1, (3, 2)), (2, (1,))):
            other = wave.generate_pulses(config, 200, seed, stream)
            self.assertEqual(np.intersect1d(first["truth"]["amplitude"], other["truth"]["amplitude"]).size, 0)
        gains = [wave.channel_constants({**config["channels"], "set": s}, 1)["gain"] for s in (0, 1)]
        self.assertEqual(np.intersect1d(*gains).size, 0)
        np.testing.assert_array_equal(first["constants"]["gain"], gains[0])


class ClassicalTests(unittest.TestCase):
    def test_filter_equals_the_one_of_hep_detector(self):
        """W1: weights and sigma, correlated and measured noise, several shapes; and once through its command line."""
        tool = frontend()
        measured = [[1.3 * 0.5 ** abs(i - j) + 0.2 * (i == j) for j in range(7)] for i in range(7)]
        for order, peak, first in ((4, 1.8, -1.0), (1, 2.5, -2.0), (2, 4.0, -3.0)):
            pulse = {"shape": "cr-rc", "order": order, "peaking_time": peak, "period": 1.0, "samples": 7, "first_sample": first}
            for noise, options in (({"sigma": 1.0, "correlation": 0.6}, {"rho": 0.6}), (WHITE, {"rho": 0.0}),
                                   ({"covariance": measured}, {"noise_covariance": measured})):
                expected = tool.optimal_filter(order, peak, 1.0, 7, first, **options)
                weights, sigma = wave.optimal_filter(wave.template(pulse), wave.noise_covariance(noise, 7))
                np.testing.assert_allclose(weights, expected["weights_optimal"], rtol=1e-9, atol=1e-12)
                self.assertAlmostEqual(sigma / expected["sigma_optimal"], 1.0, delta=1e-9)
        out = subprocess.run([sys.executable, str(FRONTEND), "optimal-filter", "--order", "4", "--peaking", "1.8", "--period", "1",
                              "--samples", "10", "--first-offset", "-3", "--rho", "0.5"], capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        default = wave.read_config({})
        sigma = wave.optimal_filter(wave.template(default["pulse"]), wave.noise_covariance(default["noise"], 10))[1]
        self.assertAlmostEqual(json.loads(out.stdout)["sigma_optimal"] / sigma, 1.0, delta=1e-9)

    def test_filter_leaves_saturated_samples_out(self):
        """Without noise the amplitude comes back exactly although samples are cut; using them gives a wrong one. The sigma
        is that of the filter on the other samples."""
        pulse = wave.DEFAULTS["pulse"]
        shape, covariance = wave.template(pulse), wave.noise_covariance({"sigma": 1.0, "correlation": 0.4}, 10)
        true = np.array([5.0, 18.0, 40.0])
        waveforms = np.minimum(true[:, None] * shape, 14.0)
        cut = wave.saturated_samples(waveforms, 14.0)
        self.assertEqual(cut.any(axis=1).tolist(), [False, True, True])
        value, sigma = wave.filter_estimate(waveforms, shape, covariance, cut)
        np.testing.assert_allclose(value, true, rtol=1e-10)
        keep = ~cut[2]
        self.assertAlmostEqual(sigma[2], wave.optimal_filter(shape[keep], covariance[np.ix_(keep, keep)])[1], places=12)
        self.assertGreater(sigma[2], sigma[0])
        self.assertLess(wave.filter_estimate(waveforms, shape, covariance)[0][2], 35)
        nothing_left = wave.filter_estimate(np.full((1, 10), 14.0), shape, covariance, np.ones((1, 10), bool))
        self.assertTrue(np.isnan(nothing_left[0][0]) and np.isnan(nothing_left[1][0]))

    def test_saturation_in_single_precision(self):
        """A level that single precision rounds down (0.7) is still recognised, also after a conversion to double."""
        for level in (0.1, 0.7, 14.0, 1000.3):
            stored = np.minimum(np.array([[level / 2, level * 2]]), level).astype(np.float32)
            for waveforms in (stored, stored.astype(float)):
                self.assertEqual(wave.saturated_samples(waveforms, level).tolist(), [[False, True]], level)
        table, names = wave.model_table(np.array([[1.0, 5.0], [2.0, 3.0]]), 5.0)  # the network gets the flags as inputs
        self.assertEqual(table.tolist(), [[1, 5, 0, 1], [2, 3, 0, 0]])
        self.assertEqual(names, ["sample_0", "sample_1", "saturated_0", "saturated_1"])
        self.assertEqual(wave.model_table(np.ones((1, 2)), None)[1], ["sample_0", "sample_1"])

    @needs_scipy
    def test_template_fit_against_scipy(self):
        """W3: free time, and two pulses with free delay; the chi-square of the scan is at most 0.05 above the minimum that
        SciPy finds from several starts, and the amplitudes respect the bounds."""
        from scipy.optimize import least_squares
        pulse = wave.DEFAULTS["pulse"]
        covariance = wave.noise_covariance({"sigma": 1.0, "correlation": 0.3}, 10)
        whiten = np.linalg.inv(np.linalg.cholesky(covariance))
        one = wave.read_config({"noise": {"sigma": 1.0, "correlation": 0.3}, "time_jitter": 0.5})
        two = wave.read_config({"noise": {"sigma": 1.0, "correlation": 0.3}, "second_pulse": {}})
        cases = (
            (one, np.linspace(-0.5, 0.5, 401), lambda t: [wave.template(pulse, t)], [[0, 20]], (-0.5, 0.5)),
            (two, np.linspace(0, 6, 2401), lambda d: [wave.template(pulse, 0 * d), wave.template(pulse, d)],
             [[0, 20], [0, 20]], (0, 6)))
        for config, scan, columns, bounds, limits in cases:
            waveforms = wave.generate_pulses(config, 25, 8)["waveforms"]
            fitted = wave.template_fit(waveforms, np.stack(columns(scan), axis=2), covariance, bounds)
            self.assertTrue(np.all((fitted["amplitudes"] >= 0) & (fitted["amplitudes"] <= 20)))
            for x, chi2 in zip(waveforms, fitted["chi2"]):
                def residual(p):
                    return whiten @ (x - sum(a * g for a, g in zip(p, columns(np.array(p[-1])))))
                low, high = [*(b[0] for b in bounds), limits[0]], [*(b[1] for b in bounds), limits[1]]
                best = min(2 * least_squares(residual, [*(8.0 for _ in bounds), start], bounds=(low, high)).cost
                           for start in np.linspace(*limits, 7)[1:-1])
                self.assertLess(chi2, best + 0.05)

    @needs_scipy
    def test_posterior_mean(self):
        """Against numerical integration of the cut Gaussian; far outside the range it goes to the nearer end."""
        amplitude = (np.arange(200_000) + 0.5) / 200_000 * 20
        for value in (-3.0, 0.0, 0.4, 10.0, 19.0, 21.0, 24.0):
            density = np.exp(-0.5 * ((amplitude - value) / 0.8) ** 2)
            self.assertAlmostEqual(float(wave.posterior_mean_flat(value, 0.8, 0, 20)),
                                   float((amplitude * density).sum() / density.sum()), places=4)
        self.assertAlmostEqual(float(wave.posterior_mean_flat(500.0, 0.8, 0, 20)), 20.0)
        self.assertAlmostEqual(float(wave.posterior_mean_flat(-500.0, 0.8, 0, 20)), 0.0)


class ComparisonTests(unittest.TestCase):
    def test_a_linear_shrinkage_is_no_better_resolution(self):
        """W4: 0.7 a + 1 has the smaller spread and exactly the resolution of a. A value that contains the truth is seen as
        better, which is how a leak shows."""
        rng = np.random.default_rng(3)
        truth = rng.uniform(0, 10, 20_000)
        value = truth + rng.standard_normal(20_000)
        edges = np.linspace(0, 10, 6)
        for row in wave.response_table(truth, 0.7 * value + 1, value, edges):
            self.assertAlmostEqual(row["ratio"], 1.0, delta=1e-9)
            self.assertLess(row["estimate"]["spread"], 0.95 * row["reference"]["spread"])
        leak = wave.combined_ratio(wave.response_table(truth, 0.5 * (value + truth), value, edges), 0, 10)
        self.assertLess(leak["ratio"], 1 - 3 * leak["ratio_error"])

    def test_error_of_the_ratio(self):
        """W4: the quoted error against the scatter over 400 toys, within 25%."""
        rng = np.random.default_rng(4)
        for rho in (0.0, 0.9):
            ratios, quoted = [], []
            for _ in range(400):
                truth = rng.uniform(0, 4, 500)
                common, own = rng.standard_normal((2, 500))
                value = 0.6 * (truth + 1.5 * (rho * common + math.sqrt(1 - rho ** 2) * own))
                row, = wave.response_table(truth, value, truth + common, [0, 4])
                ratios.append(row["ratio"])
                quoted.append(row["ratio_error"])
            self.assertAlmostEqual(np.mean(quoted) / np.std(ratios), 1.0, delta=0.25)
            self.assertAlmostEqual(np.mean(ratios), 1.5, delta=0.05)

    def test_sparse_and_falling_response(self):
        """A bin with few pulses has its count only; a response that does not rise has no resolution."""
        truth = np.r_[np.linspace(0, 1, 10), np.linspace(1.01, 2, 100)]
        rows = wave.response_table(truth, -truth, truth, [0, 1, 2])
        self.assertEqual(rows[0], {"low": 0.0, "high": 1.0, "pulses": 9})  # 1.0 belongs to the next bin
        self.assertIsNone(rows[1]["ratio"])
        self.assertIsNone(wave.combined_ratio(rows, 0, 2)["ratio"])


@needs_torch
class NetworkTests(unittest.TestCase):
    """At least 20,000 test pulses per statement."""

    def test_loss(self):
        """W15: against scipy.stats.norm.logpdf without its constant; the weights are normalized to their sum."""
        import torch
        from scipy.stats import norm
        rng = np.random.default_rng(0)
        mean, log_sigma, target = rng.normal(size=(3, 50, 2))
        weight = rng.uniform(0.1, 3, 50)
        expected = -norm.logpdf(target, mean, np.exp(log_sigma)).sum(axis=1) - math.log(2 * math.pi)
        got = wave.gaussian_loss(*(torch.as_tensor(a) for a in (np.concatenate([mean, log_sigma], axis=1), target, weight)))
        self.assertAlmostEqual(float(got), float(np.average(expected, weights=weight)), delta=1e-6)

    def test_optimal_case(self):
        """W5: no better than the filter (information bound), and within 10% of it, inside the range."""
        for kind in ("conv", "dense"):
            with self.subTest(kind=kind):
                _, report, _, _ = study("noise", kind)
                sample = report["samples"]["nominal"]
                part = sample["targets"]["amplitude"]
                inside = part["interior"]
                margin = 3 * sample["filter_sigma"]
                self.assertGreaterEqual(inside["range"][0], margin)
                self.assertLessEqual(inside["range"][1], 20 - margin)
                self.assertGreaterEqual(inside["bins"], 10)
                self.assertLess(inside["ratio_error"], 0.02)
                self.assertLess(inside["ratio"], 1.10)
                self.assertGreater(inside["ratio"], 1 - 3 * inside["ratio_error"])
                for row in part["response"]:
                    self.assertGreater(row["ratio"], 1 - 4 * row["ratio_error"], row)

    def test_shrinkage_at_the_edges(self):
        """W6: bias and spread in the last sigma of the range against the ideal estimator, integrated here."""
        amplitude = np.linspace(0, 20, 4001)
        shift = np.linspace(-6, 6, 241)
        normal = np.exp(-shift ** 2 / 2)
        normal /= normal.sum()
        for kind in ("conv", "dense"):
            _, report, _, _ = study("noise", kind)
            sample = report["samples"]["nominal"]
            sigma = sample["filter_sigma"]
            first, second = [], []
            for truth in 20 - sigma * (np.arange(20) + 0.5) / 20:
                density = np.exp(-0.5 * ((truth + sigma * shift[:, None] - amplitude) / sigma) ** 2)
                density[:, [0, -1]] /= 2
                error = density @ amplitude / density.sum(axis=1) - truth
                first.append(normal @ error)
                second.append(normal @ error ** 2)
            bias, spread = np.mean(first), math.sqrt(np.mean(second) - np.mean(first) ** 2)
            for side, sign in (("upper", 1), ("lower", -1)):
                with self.subTest(kind=kind, side=side):
                    edge = sample["targets"]["amplitude"]["edges"][side]["estimators"]
                    self.assertAlmostEqual(edge["network"]["bias"] / sigma, sign * bias / sigma, delta=0.10)
                    self.assertAlmostEqual(edge["network"]["spread"] / sigma, spread / sigma, delta=0.10)
                    self.assertLess(edge["network"]["spread"], 0.8 * sigma)
                    self.assertGreater(abs(edge["network"]["bias"]), 0.3 * sigma)
                    self.assertAlmostEqual(edge["optimal_filter"]["spread"] / sigma, 1.0, delta=0.10)
                    self.assertLess(abs(edge["optimal_filter"]["bias"]), 0.10 * sigma)

    def test_not_better_than_the_posterior_mean(self):
        """W7: squared error over the training spectrum, on pulses of its own."""
        for kind in ("conv", "dense"):
            config, _, model, metadata = study("noise", kind)
            pulses = wave.generate_pulses(config, 40_000, 77, (9,))
            truth = pulses["truth"]["amplitude"]
            found = wave.estimate(model, metadata, pulses["waveforms"], check_domain=False)["value"][:, 0]
            weights, sigma = wave.optimal_filter(wave.template(config["pulse"]), np.eye(10))
            ideal = wave.posterior_mean_flat(pulses["waveforms"] @ weights, sigma, 0, 20)
            self.assertGreater(above_by((found - truth) ** 2, (ideal - truth) ** 2), -3)
            self.assertLess(np.mean((found - truth) ** 2), np.mean((pulses["waveforms"] @ weights - truth) ** 2))

    def test_pull(self):
        """W8: width 1 within 0.1, one-sigma coverage 0.683 within 0.05."""
        for name in ("noise", "saturation", "two-pulses"):
            for kind in ("conv", "dense") if name == "noise" else ("conv",):
                with self.subTest(name=name, kind=kind):
                    pull = study(name, kind)[1]["samples"]["nominal"]["targets"]["amplitude"]["pull"]["all"]
                    self.assertGreaterEqual(pull["pulses"], 20_000)
                    self.assertAlmostEqual(pull["width"], 1.0, delta=0.1)
                    self.assertAlmostEqual(pull["mean"], 0.0, delta=0.1)
                    self.assertAlmostEqual(pull["within_1_sigma"], 0.683, delta=0.05)

    def test_saturated_pulses(self):
        """W9: in training; the flag is exact and the pull is right for both kinds. W10: not in training; the flag is there
        and the sigma is wrong."""
        config, report, model, metadata = study("saturation", "conv")
        pulses = wave.generate_pulses(config, 20_000, 78, (9,))
        cut = (pulses["waveforms"] == 14.0).any(axis=1)
        for waveforms in (pulses["waveforms"], pulses["waveforms"].astype(np.float32)):
            np.testing.assert_array_equal(wave.estimate(model, metadata, waveforms, check_domain=False)["saturated"], cut)
        sample = report["samples"]["nominal"]
        self.assertTrue(sample["saturation_checked"])
        pull = sample["targets"]["amplitude"]["pull"]
        for part in ("saturated", "not_saturated"):
            self.assertGreater(pull[part]["pulses"], 5000)
            self.assertAlmostEqual(pull[part]["width"], 1.0, delta=0.1)
        self.assertEqual(sample["saturated_pulses"], pull["saturated"]["pulses"])
        for kind in ("conv", "dense"):
            _, untrained, _, _ = study("noise", kind)
            pull = untrained["samples"]["cut"]["targets"]["amplitude"]["pull"]
            self.assertGreater(pull["saturated"]["pulses"], 5000)
            self.assertGreater(pull["saturated"]["width"], 1.5)
            self.assertAlmostEqual(pull["not_saturated"]["width"], 1.0, delta=0.1)
            self.assertFalse(untrained["samples"]["nominal"]["saturation_checked"])

    def test_two_pulses(self):
        """W11: network and template fit against the posterior mean over both amplitudes and the delay, integrated here."""
        config, report, model, metadata = study("two-pulses", "conv")
        rows = report["samples"]["nominal"]["targets"]["amplitude"]["by_second_delay"]
        self.assertEqual(sum(r["pulses"] for r in rows), 40_000)
        for row in rows:
            self.assertEqual(set(row["errors"]), {"network", "template_fit"})
        n = 3000
        pulses = wave.generate_pulses(config, n, 79, (9,))
        x, truth, pulse = pulses["waveforms"], pulses["truth"]["amplitude"], config["pulse"]
        amplitude = (np.arange(40) + 0.5) / 2
        g = wave.template(pulse)
        weight, moment, best = np.zeros(n), np.zeros(n), np.full(n, -np.inf)
        for delay in (np.arange(120) + 0.5) / 20:  # white noise of sigma 1
            h = wave.template(pulse, delay)
            exponent = (np.outer(x @ g, amplitude)[:, :, None] + np.outer(x @ h, amplitude)[:, None, :]
                        - 0.5 * ((g @ g) * amplitude[:, None] ** 2 + (h @ h) * amplitude ** 2
                                 + 2 * (g @ h) * np.outer(amplitude, amplitude)))
            largest = np.maximum(best, exponent.max(axis=(1, 2)))
            old = np.exp(best - largest)
            density = np.exp(exponent - largest[:, None, None]).sum(axis=2)
            weight, moment, best = weight * old + density.sum(axis=1), moment * old + density @ amplitude, largest
        ideal = (moment / weight - truth) ** 2
        network = (wave.estimate(model, metadata, x, check_domain=False)["value"][:, 0] - truth) ** 2
        classical, _ = wave.classical_estimates(config, config, pulses, None)
        fitted = (classical["template_fit"]["amplitude"] - truth) ** 2
        self.assertGreater(above_by(network, ideal), -3)
        self.assertGreater(above_by(fitted, ideal), -3)
        self.assertLess(math.sqrt(network.mean()), 1.25 * math.sqrt(ideal.mean()))

    def test_noise_of_training_and_test_differ(self):
        """W12: trained on white noise, a network keeps the resolution of the filter for white noise, w^T R w."""
        shape = wave.template(wave.DEFAULTS["pulse"])
        weights = shape / (shape @ shape)
        correlated = 0.7 ** np.abs(np.subtract.outer(np.arange(10), np.arange(10)))
        expected = math.sqrt(weights @ correlated @ weights)
        for kind in ("conv", "dense"):
            with self.subTest(kind=kind):
                _, report, _, _ = study("noise", kind)
                sample = report["samples"]["correlated"]
                inside = sample["targets"]["amplitude"]["interior"]
                self.assertAlmostEqual(sample["filter_training_noise_sigma"], expected, places=9)
                self.assertAlmostEqual(inside["ratio"] * sample["filter_sigma"] / expected, 1.0, delta=0.10)
                self.assertGreater(inside["ratio"], 1 + 3 * inside["ratio_error"])
                widths = [report["samples"][s]["targets"]["amplitude"]["pull"]["all"]["width"] for s in ("nominal", "correlated")]
                self.assertGreater(abs(widths[1] - 1), abs(widths[0] - 1) + 0.1)

    def test_held_out_channels(self):
        """W13: both results in one report, no channel in common, and the held-out ones are worse."""
        config, report, _, _ = study("channels", "conv")
        same, other = report["samples"]["same channels"], report["samples"]["held-out channels"]
        self.assertTrue(same["channels"]["seen_in_training"])
        self.assertFalse(other["channels"]["seen_in_training"])
        errors = [s["channels"]["network"]["amplitude"] for s in (same, other)]
        self.assertGreater(errors[1]["rms_error"], errors[0]["rms_error"])
        for sample, error in zip((same, other), errors):  # the channels, not the 40,000 pulses, set the uncertainty
            pulses = sample["targets"]["amplitude"]["errors"]["network"]
            self.assertGreater(error["uncertainty_between_channels"], 3 * pulses["rms_error_uncertainty"])
        self.assertIn("optimal_filter_known_channel", other["targets"]["amplitude"]["errors"])

    def test_checkpoint(self):
        """W14: the metadata of I7, and the same output after loading."""
        from training_loop import load_model, save_checkpoint
        config = wave.read_config({"saturation": 15.0, "training": {"pulses": 2000, "validation_pulses": 500, "epochs": 2}})
        _, state, metadata = wave.run_study(config, 2)
        self.assertEqual(checks.metadata_problems(metadata), [])
        waveforms = wave.generate_pulses(config, 300, 5, (9,))["waveforms"]
        with tempfile.TemporaryDirectory() as folder:
            save_checkpoint(Path(folder) / "checkpoint.pt", state, metadata, config)
            model, checkpoint = load_model(Path(folder) / "checkpoint.pt")
        ours, loaded = (wave.estimate(m, d, waveforms) for m, d in ((state["model"], metadata), (model, checkpoint["metadata"])))
        for key in ("value", "sigma", "saturated", "out_of_domain"):
            np.testing.assert_array_equal(ours[key], loaded[key])

    def test_time_and_own_arrays(self):
        """Two targets in their order, and training on arrays of the caller; a bad array is refused."""
        config = wave.read_config({"amplitude": [10.0, 30.0], "time_jitter": 0.5, "targets": ["amplitude", "time"]})
        parts = [wave.generate_pulses(config, n, 6, (s,)) for s, n in ((1, 20_000), (2, 5000), (3, 5000))]
        arrays = [(p["waveforms"], np.stack([p["truth"]["amplitude"], p["truth"]["time"]], axis=1)) for p in parts]
        model, _, metadata = wave.train_regressor(*arrays[:2], ["amplitude", "time"], training={"epochs": 8}, seed=1)
        found = wave.estimate(model, metadata, arrays[2][0])
        self.assertIsNone(found["saturated"])
        error = found["value"] - arrays[2][1]
        self.assertTrue(np.all(error.std(axis=0) < 0.4 * arrays[2][1].std(axis=0)), error.std(axis=0))
        self.assertTrue(np.all(np.abs((error / found["sigma"]).std(axis=0) - 1) < 0.2))
        distorted = arrays[2][0].copy()
        distorted[:, 0] += 30
        self.assertTrue(np.all(wave.estimate(model, metadata, distorted)["out_of_domain"]))
        self.assertLess(np.mean(found["out_of_domain"]), 0.05)
        broken = arrays[0][0].copy()
        broken[0, 0] = np.nan
        for train in ((broken, arrays[0][1]), (arrays[0][0], arrays[0][1][:, :1]), (arrays[0][0][:, 0], arrays[0][1])):
            with self.assertRaises(wave.InputError):
                wave.train_regressor(train, arrays[1], ["amplitude", "time"])
        with self.assertRaises(wave.InputError):
            wave.estimate(model, metadata, arrays[2][0][:, :9])

    def test_command_line(self):
        """W16: two runs with one seed give the same report; strict JSON; the example of the help."""
        small = {**wave.EXAMPLES["saturation"], "test_samples": {"nominal": {}, "larger": {"amplitude": [0.0, 40.0]}},
                 "training": {"pulses": 1000, "validation_pulses": 300, "epochs": 2},
                 "test_pulses": 1000, "bins": 5}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "small.json").write_text(json.dumps(small))
            reports = []
            for name in ("first", "second"):
                out = run("--config", str(folder / "small.json"), "--out-dir", str(folder / name), "--seed", "4")
                self.assertEqual(out.returncode, 0, out.stderr)
                answer = json.loads(out.stdout)
                self.assertEqual((answer["status"], answer["status_label"]), ("ok", "synthetic"))
                reports.append((folder / name / "report.json").read_text())
                self.assertTrue((folder / name / "checkpoint.pt").is_file())
            self.assertEqual(*reports)
            report = json.loads(reports[0], parse_constant=self.fail)
            self.assertIn("training.batch_size", report["config"]["defaults_used"])
            self.assertNotIn("training.epochs", report["config"]["defaults_used"])
            outside = [report["samples"][s]["targets"]["amplitude"]["outside_training_range"] for s in ("nominal", "larger")]
            self.assertEqual(outside[0], 0)
            self.assertAlmostEqual(outside[1], 500, delta=80)
            again = run("--config", str(folder / "small.json"), "--out-dir", str(folder / "first"))
            self.assertEqual((again.returncode, json.loads(again.stdout)["status"]), (2, "rejected"))
            wild = {**small, "training": {**small["training"], "learning_rate": 1e30}}
            (folder / "wild.json").write_text(json.dumps(wild))
            out = run("--config", str(folder / "wild.json"), "--out-dir", str(folder / "wild"))
            self.assertEqual((out.returncode, json.loads(out.stdout)["status"]), (1, "failed"), out.stderr)
            self.assertNotIn("Traceback", out.stderr)
            self.assertEqual(list((folder / "wild").iterdir()), [])


def run(*arguments, prefix=()):
    return subprocess.run([sys.executable, *prefix, str(ASSET), *arguments], capture_output=True, text=True, timeout=600,
                          env={**os.environ, "OMP_NUM_THREADS": "1"})


class RefusalTests(unittest.TestCase):
    def test_configurations(self):
        """W16: every bad entry is an InputError that names it."""
        good = {"second_pulse": {}, "channels": {}}
        wave.read_config(good)
        for change, word in (
                ({"pulses": 3}, "pulses"), ({"pulse": {"shape": "gauss"}}, "shape"), ({"pulse": 3}, "pulse"),
                ({"pulse": {"samples": 2.5}}, "samples"), ({"pulse": {"first_sample": -30.0}}, "zero in every sample"),
                ({"pulse": {"shape": "table", "times": [0, 1], "values": [1]}}, "values"),
                ({"pulse": {"shape": "table", "times": [1, 0], "values": [1, 2]}}, "increase"),
                ({"noise": {"sigma": 1.0}}, "exactly one"), ({"noise": {"sigma": 0, "correlation": 0.1}}, "sigma"),
                ({"noise": {"sigma": 1, "correlation": 1.0}}, "correlation"),
                ({"noise": {"sigma": 1, "correlation": 0.1, "autocorrelation": [1]}}, "exactly one"),
                ({"noise": {"sigma": 1, "autocorrelation": [1, 0.9]}}, "positive definite"),
                ({"noise": {"covariance": [[1, 0], [0, 1]]}}, "10 x 10"), ({"noise": {"covariance": "x"}}, "matrix"),
                ({"amplitude": [3, 3]}, "low must be below"), ({"amplitude": [0, float("inf")]}, "finite"),
                ({"amplitude": 5}, "amplitude"), ({"time_jitter": -1}, "time_jitter"), ({"saturation": "high"}, "saturation"),
                ({"second_pulse": {"probability": 0}}, "probability"), ({"second_pulse": {"delays": [0, 1]}}, "delays"),
                ({"channels": {"number": 0}}, "number"), ({"channels": {"set": -1}}, "set"),
                ({"targets": ["time"]}, "targets"), ({"targets": []}, "targets"), ({"targets": [["amplitude"]]}, "targets"),
                ({"network": {"kind": "rnn"}}, "kind"), ({"network": {"kernel": 4}}, "odd"),
                ({"training": {"epochs": 0}}, "epochs"), ({"training": {"learning_rate": 0}}, "learning_rate"),
                ({"test_samples": {}}, "test_samples"), ({"test_samples": {"a": {"bins": 3}}}, "bins"),
                ({"test_samples": {"a": {"pulse": {"samples": 9}}}}, "samples"),
                ({"saturation": 9.0, "test_samples": {"a": {"saturation": None}}}, "saturation"),
                ({"second_pulse": {}, "targets": ["second_delay"], "test_samples": {"a": {"second_pulse": None}}}, "second pulse")):
            with self.subTest(change=change):
                with self.assertRaisesRegex(wave.InputError, word):
                    wave.read_config(change)

    def test_examples_and_printed_configuration(self):
        """Every example is valid, and its printed form gives the same configuration."""
        for name, changes in wave.EXAMPLES.items():
            config = wave.read_config(changes)
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertEqual(wave.main(["--example", name, "--print-config"]), 0)
            again = wave.read_config(json.loads(printed.getvalue()))
            for key in wave.DEFAULTS:
                self.assertEqual(config[key], again[key], (name, key))

    def test_command_line(self):
        """W16: exit 2 with JSON and no traceback; PyTorch missing gives exit 3 and writes nothing."""
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for name, text in (("text.json", "{"), ("list.json", "[1]"), ("null.json", '{"pulse": null}'),
                               ("network.json", '{"network": 3}')):
                (folder / name).write_text(text)
            (folder / "binary.json").write_bytes(b"\xff\xfe\x00")
            (folder / "taken").mkdir()
            (folder / "taken" / "file").write_text("x")
            out_dir = ["--out-dir", str(folder / "out")]
            for arguments in ([], ["--example", "nothing"], ["--example", "noise"], ["--example", "noise", "--seed", "-1", *out_dir],
                              ["--example", "noise", "--out-dir", str(folder / "taken")],
                              ["--example", "noise", "--out-dir", str(folder / "text.json")],
                              *(["--config", str(folder / f"{n}.json"), "--network", "conv", *out_dir]
                                for n in ("text", "list", "null", "network", "binary", "absent"))):
                with self.subTest(arguments=arguments):
                    out = run(*arguments)
                    self.assertEqual((out.returncode, json.loads(out.stdout)["status"]), (2, "rejected"), out.stderr)
                    self.assertNotIn("Traceback", out.stderr)
            blocked = ("import runpy, sys; sys.modules['torch'] = None; sys.argv = sys.argv[1:]; "
                       "runpy.run_path(sys.argv[0], run_name='__main__')")
            out = run("--example", "noise", *out_dir, prefix=("-c", blocked))
            self.assertEqual((out.returncode, json.loads(out.stdout)["status"]), (3, "missing-dependency"), out.stderr)
            self.assertFalse((folder / "out").exists())


if __name__ == "__main__":
    unittest.main()
