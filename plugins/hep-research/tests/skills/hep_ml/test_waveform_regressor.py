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
import unittest.mock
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
    "time": {"time_jitter": 0.5, "amplitude": [5.0, 20.0], "noise": {"sigma": 0.1, "correlation": 0.0},
             "targets": ["amplitude", "time"], "training": {"pulses": 60_000, "batch_size": 256}},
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
        more = wave.channel_constants({**config["channels"], "number": 40}, 1)  # the first 16 are the same channels
        for key in ("gain", "stretch"):
            np.testing.assert_array_equal(more[key][:16], first["constants"][key])
            self.assertEqual(len(np.unique(more[key])), 40)
        self.assertAlmostEqual(np.std(np.log(wave.channel_constants({**config["channels"], "number": 2000}, 1)["stretch"])), 0.1,
                               delta=0.01)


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
        """W3: free time, and two pulses with free delay, with the default scan; the chi-square is at most 0.05 above the
        minimum that SciPy finds from several starts, and the amplitudes respect the bounds."""
        from scipy.optimize import least_squares
        pulse, noise = wave.DEFAULTS["pulse"], {"sigma": 1.0, "correlation": 0.3}
        covariance = wave.noise_covariance(noise, 10)
        whiten = np.linalg.inv(np.linalg.cholesky(covariance))
        cases = (({"time_jitter": 0.5}, lambda t: [wave.template(pulse, t[:, 0])], [[0, 20]], (-0.5, 0.5)),
                 ({"second_pulse": {}}, lambda d: [wave.template(pulse, 0 * d[:, 0]), wave.template(pulse, d[:, 0])],
                  [[0, 20], [0, 20]], (0, 6)))
        for changes, columns, bounds, limits in cases:
            waveforms = wave.generate_pulses(wave.read_config({"noise": noise, **changes}), 25, 8)["waveforms"]
            fitted = wave.template_fit(waveforms, lambda t: np.stack(columns(t), axis=2),
                                       [np.linspace(*limits, wave.DEFAULTS["fit_grid"])], covariance, bounds)
            self.assertTrue(np.all((fitted["amplitudes"] >= 0) & (fitted["amplitudes"] <= 20)))
            for x, chi2, a, t in zip(waveforms, fitted["chi2"], fitted["amplitudes"], fitted["times"]):
                def residual(p):
                    return whiten @ (x - sum(a * g[0] for a, g in zip(p, columns(np.array([[p[-1]]])))))
                low, high = [*(b[0] for b in bounds), limits[0]], [*(b[1] for b in bounds), limits[1]]
                best = min(2 * least_squares(residual, [*(8.0 for _ in bounds), start], bounds=(low, high)).cost
                           for start in np.linspace(*limits, 7)[1:-1])
                self.assertLess(chi2, best + 0.05)
                self.assertAlmostEqual(chi2, float(np.sum(residual([*a, *t]) ** 2)), delta=1e-6)

    @needs_scipy
    def test_time_of_the_default_fit(self):
        """W18: at a large amplitude over noise the time and its RMS error are those of a bounded SciPy minimization."""
        from scipy.optimize import least_squares
        for noise in (0.1, 1 / 30):
            config = wave.read_config({"time_jitter": 0.5, "amplitude": [5.0, 20.0], "targets": ["amplitude", "time"],
                                       "noise": {"sigma": noise, "correlation": 0.0}})
            pulses = wave.generate_pulses(config, 400, 21)
            ours = wave.classical_estimates(config, config, pulses, None)[0]["template_fit"]
            truth, theirs, above = pulses["truth"]["time"], [], []
            for i, x in enumerate(pulses["waveforms"]):
                def residual(p):
                    return (x - p[0] * wave.template(config["pulse"], p[1])) / noise
                found = least_squares(residual, [12.0, truth[i]], bounds=([5, -0.5], [20, 0.5]), xtol=1e-12, ftol=1e-12, gtol=1e-12)
                theirs.append(found.x[1])
                above.append(np.sum(residual([ours["amplitude"][i], ours["time"][i]]) ** 2) - 2 * found.cost)
            rms = [math.sqrt(np.mean((np.asarray(t) - truth) ** 2)) for t in (ours["time"], theirs)]
            square = (np.array(theirs) - truth) ** 2
            tolerance = square.std() / math.sqrt(len(truth)) / (2 * square.mean()) / 3
            self.assertAlmostEqual(rms[0] / rms[1], 1.0, delta=tolerance)
            self.assertLess(max(above), 0.001)

    def test_convergence_of_the_default_fit(self):
        """W17: half the step changes no RMS error by more than a third of its statistical error, from amplitude / noise 20,
        the default, to 600; for two pulses in every bin of the delay."""
        for ratio in (20, 60, 200, 600):
            for target, changes in (("time", {"time_jitter": 0.5, "targets": ["time"]}), ("amplitude", {"second_pulse": {}})):
                config = wave.read_config({**changes, "noise": {"sigma": 20 / ratio, "correlation": 0.0}})
                pulses = wave.generate_pulses(config, 6000, 22)
                truth, delay = pulses["truth"][target], pulses["truth"].get("second_delay", np.zeros(6000))
                errors = [wave.classical_estimates({**config, "fit_grid": points}, config, pulses, None)[0]["template_fit"][target]
                          - truth for points in (61, 121)]
                for low in range(6) if target == "amplitude" else (0,):
                    with self.subTest(ratio=ratio, target=target, delay=low):
                        coarse, fine = (e[(delay >= low) & (delay < low + 1)] ** 2 for e in errors)
                        tolerance = fine.std() / math.sqrt(len(fine)) / (2 * fine.mean()) / 3
                        self.assertAlmostEqual(math.sqrt(coarse.mean() / fine.mean()), 1.0, delta=tolerance)

    def test_unconverged_fit_is_refused(self):
        """W20: a scan that is too coarse to find the right minimum; and one that is fine reports its steps."""
        config = wave.read_config({"second_pulse": {}, "fit_grid": 3})
        pulses = wave.generate_pulses(config, 3000, 23)
        with self.assertRaisesRegex(wave.InputError, "not converged with fit_grid 3"):
            wave.classical_estimates(config, config, pulses, None)
        fit = wave.classical_estimates({**config, "fit_grid": 61}, config, pulses, None)[1]["fit"]
        self.assertAlmostEqual(fit["step"]["second_delay"], 0.1)
        self.assertEqual(len(fit["change_with_half_the_step"]["amplitude"]), 7)

    def test_delay_of_an_absent_second_pulse(self):
        """W25: with all targets the default scan is never refused, although the fit may see no second pulse, and a scan that is
        too coarse always is. W26: the limit, with a derivative written here, and the pulses without a delay."""
        for probability in (0.5, 1.0):  # with 0.5 the delay is no target
            for noise in (wave.WHITE, {"sigma": 1.0, "correlation": 0.5}):
                config = wave.read_config({"second_pulse": {"probability": probability}, "noise": noise,
                                           "targets": ["amplitude", "second_amplitude", "second_delay"][:2 + (probability == 1)]})
                for seed in range(3):
                    with self.subTest(probability=probability, noise=noise, seed=seed):
                        pulses = wave.generate_pulses(config, 3000, seed, (3, 1))
                        with self.assertRaisesRegex(wave.InputError, "not converged with fit_grid 3"):
                            wave.classical_estimates({**config, "fit_grid": 3}, config, pulses, None)
                        found, facts = wave.classical_estimates(config, config, pulses, None)
                        delay, size = (found["template_fit"][k] for k in ("second_delay", "second_amplitude"))
                        self.assertTrue(np.all(np.isnan(delay[size == 0])))
                        self.assertEqual(facts["fit"]["second_delay_undetermined"],
                                         {"pulses": int(np.isnan(delay).sum()), "share": float(np.isnan(delay).mean())})
                        self.assertTrue(np.all(np.isfinite(size)))
        only = {**config, "targets": ["second_delay"], "fit_grid": 3}
        with self.assertRaisesRegex(wave.InputError, "not converged"):
            wave.classical_estimates(only, config, pulses, None)
        fitted = wave._fitted

        def blind(config, waveforms, covariance, saturated, steps):  # the coarse fit misses a third of the second pulses
            values, step = fitted(config, waveforms, covariance, saturated, 121)
            values["second_amplitude"][:1000 if steps == 61 else 0] = 0.0
            return values, step
        with unittest.mock.patch.object(wave, "_fitted", blind), self.assertRaisesRegex(wave.InputError, "RMS error of second_amplitude"):
            wave.classical_estimates({**only, "fit_grid": 61}, config, pulses, None)
        for level, advice in ((14.0, "finer scan does not help: use the target amplitude only"), (1e6, "raise fit_grid$")):  # W29
            cut = wave.saturated_samples(pulses["waveforms"], level)
            with unittest.mock.patch.object(wave, "_fitted", blind), self.assertRaisesRegex(wave.InputError, advice):
                wave.classical_estimates({**only, "fit_grid": 61}, config, pulses, cut)
        covariance = wave.noise_covariance(noise, 10)
        tau, u = 1.8, np.maximum((np.arange(10) - 1.2 - 2.0) / 1.8, 1e-300)  # a pulse that starts 2 later
        for usable in (np.arange(10), np.r_[0:4, 6:10]):
            slope = -(4 / tau * u ** 3 * (1 - u) * np.exp(4 * (1 - u)))[usable]
            limit = math.sqrt(12) / 6 / math.sqrt(slope @ np.linalg.solve(covariance[np.ix_(usable, usable)], slope))
            values = {"second_amplitude": limit * np.array([0, 0.999, 1.001, 5]), "second_delay": np.full(4, 2.0)}
            cut = np.ones((4, 10), dtype=bool)
            cut[:, usable] = False
            self.assertEqual(wave._undetermined_delay(config, values, covariance, cut).tolist(), [True, True, False, False])

    def test_two_free_times(self):
        """Start and delay both free, amplitude over noise 1,000, some samples cut: the chi-square is not above that of the
        true values, and the values come back."""
        config = wave.read_config({"second_pulse": {"amplitude": [8.0, 20.0], "delay": [2.0, 6.0]}, "time_jitter": 0.5,
                                   "amplitude": [8.0, 20.0], "noise": {"sigma": 0.02, "correlation": 0.0}, "saturation": 15.0})
        pulses = wave.generate_pulses(config, 60, 24)
        cut = wave.saturated_samples(pulses["waveforms"], 15.0)
        self.assertGreater(cut.any(axis=1).sum(), 10)
        found = wave._fitted(config, pulses["waveforms"], 0.02 ** 2 * np.eye(10), cut, 61)[0]
        for name in ("amplitude", "time", "second_amplitude", "second_delay"):
            self.assertLess(np.median(np.abs(found[name] - pulses["truth"][name])), 0.05, name)

        def chi2(v):
            model = sum(v[a][:, None] * wave.template(config["pulse"], t) for a, t in (
                ("amplitude", v["time"]), ("second_amplitude", v["time"] + v["second_delay"])))
            return np.sum(np.where(cut, 0, (pulses["waveforms"] - model) / 0.02) ** 2, axis=1)
        self.assertLess(np.max(chi2(found) - chi2(pulses["truth"])), 1e-6)

    def test_one_pulse_seen_by_two(self):
        """Where one pulse explains the data as well as two, the fit takes no second pulse, whatever the step."""
        config = wave.read_config({"second_pulse": {}})
        x = np.outer([3.0, 9.0, 17.0], wave.template(config["pulse"]))
        for points in (31, 61, 100):
            found, _ = wave._fitted(config, x, np.eye(10), None, points)
            np.testing.assert_allclose(found["amplitude"], [3, 9, 17], atol=1e-6)
            np.testing.assert_allclose(found["second_amplitude"], 0, atol=1e-6)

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

    def test_pull_summary_and_warnings(self):
        """W21: coverage, its uncertainty against the scatter of toys with and without channels, and the warnings."""
        rng = np.random.default_rng(5)
        for channels in (0, 40):
            fractions, quoted = [], []
            for _ in range(300):
                channel = rng.integers(channels, size=2000) if channels else None
                pull = rng.standard_normal(2000) + (rng.standard_normal(channels)[channel] if channels else 0)
                found = wave.pull_summary(pull, channel)
                fractions.append(found["within_1_sigma"])
                quoted.append(found["within_1_sigma_uncertainty"])
            self.assertAlmostEqual(np.mean(quoted) / np.std(fractions), 1.0, delta=0.2)
        pull = rng.standard_normal(50_000)
        outside = np.arange(50_000) < 500
        good = {"all": wave.pull_summary(pull), "in_domain": wave.pull_summary(pull[~outside]), "saturated": wave.pull_summary(pull[:0])}
        self.assertAlmostEqual(good["all"]["width_68"], 1.0, delta=0.02)
        self.assertEqual(wave.pull_warnings("time", good), [])
        for factor, part in ((1.3, "all"), (0.7, "all"), (1.3, "in_domain"), (1.3, "saturated")):
            warnings = wave.pull_warnings("time", {**good, part: wave.pull_summary(factor * pull)})
            self.assertEqual(len(warnings), 1, warnings)
            self.assertRegex(warnings[0], "time: .*% of .*sigma is too " + ("small" if factor > 1 else "large"))
        wild = np.where(outside, 100 * pull, pull)
        parts = {"all": wave.pull_summary(wild), "in_domain": wave.pull_summary(wild[~outside]), "out_of_domain": wave.pull_summary(wild[outside])}
        self.assertRegex(" ".join(wave.pull_warnings("time", parts)), "outside the training domain drive the pull width")
        self.assertIsNone(wave.pull_summary(pull[:10], np.zeros(10, int))["within_1_sigma_uncertainty"])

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

    def test_warnings_of_the_report(self):
        """W21: a warning where sigma is wrong, none on samples like training; W22: the lower limit of sigma acts on one
        training pulse in 1,000 and leaves such samples as they are."""
        for name, sample, expected in (("noise", "nominal", False), ("noise", "correlated", True), ("noise", "cut", True),
                                       ("saturation", "nominal", False), ("two-pulses", "nominal", False),
                                       ("channels", "same channels", False), ("channels", "held-out channels", True)):
            with self.subTest(name=name, sample=sample):
                config, report, model, metadata = study(name, "conv")
                found = report["samples"][sample]
                self.assertEqual(bool(found["warnings"]), expected, found["warnings"])
                self.assertEqual(wave._summary(report)[sample]["warnings"], found["warnings"])
                pull = found["targets"]["amplitude"]["pull"]
                self.assertEqual(pull["in_domain"]["pulses"] + pull["out_of_domain"]["pulses"], 40_000)
                self.assertEqual(pull["out_of_domain"]["pulses"], round(40_000 * found["out_of_domain_fraction"]))
                if expected or name == "channels":
                    continue
                pulses = wave.generate_pulses(config, 40_000, 80, (9,))
                limited = wave.estimate(model, metadata, pulses["waveforms"])
                free = wave.estimate(model, {**metadata, "lowest_sigma": [0.0]}, pulses["waveforms"])
                self.assertAlmostEqual(limited["sigma_raised"].mean(), 0.001, delta=0.001)
                self.assertFalse(free["sigma_raised"].any())
                self.assertGreaterEqual(limited["sigma"].min(), metadata["lowest_sigma"][0])
                ours, plain = (wave.pull_summary((f["value"][:, 0] - pulses["truth"]["amplitude"]) / f["sigma"][:, 0])
                               for f in (limited, free))
                self.assertAlmostEqual(ours["within_1_sigma"], plain["within_1_sigma"], delta=0.002)
                self.assertAlmostEqual(ours["width"], plain["width"], delta=0.01)

    def test_time_against_the_converged_fit(self):
        """W19: at amplitude / noise up to 200 the network does not beat the fit for the time (information bound)."""
        _, report, _, _ = study("time", "conv")
        part = report["samples"]["nominal"]["targets"]["time"]
        inside = wave.combined_ratio(part["response"], -0.41, 0.41)  # sigma of the time is at most about 0.02
        self.assertEqual(inside["bins"], 16)
        self.assertGreater(inside["ratio"], 1 - 3 * inside["ratio_error"])
        self.assertLess(inside["ratio"], 1.25)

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
        config, report, _, metadata = study("channels", "conv")
        self.assertEqual(metadata["grouping_key"], "channel")
        same, other = report["samples"]["same channels"], report["samples"]["held-out channels"]
        self.assertTrue(same["channels"]["seen_in_training"])
        self.assertFalse(other["channels"]["seen_in_training"])
        errors = [s["channels"]["network"]["amplitude"] for s in (same, other)]
        self.assertGreater(errors[1]["rms_error"], errors[0]["rms_error"])
        for sample, error in zip((same, other), errors):  # the channels, not the 40,000 pulses, set the uncertainty
            pulses = sample["targets"]["amplitude"]["errors"]["network"]
            self.assertGreater(error["uncertainty_between_channels"], 3 * pulses["rms_error_uncertainty"])
            part = sample["targets"]["amplitude"]
            self.assertEqual(sample["reference"], "optimal_filter_nominal_shape")  # which is not optimal here
            known = part["interior_known_channel"]
            self.assertGreater(known["ratio"], 1 + 3 * known["ratio_error"])
            self.assertIn("network / optimal_filter_known_channel", wave._summary(report)["same channels"]["amplitude"][
                "resolution_ratio_inside"])

    def test_channels_of_the_samples(self):
        """W23, W27: training, validation and held-out channels are different; a sample says how many channels, with all their
        constants, are those of training."""
        small = {"pulses": 600, "validation_pulses": 300, "epochs": 1}
        config = wave.read_config({"channels": {}, "training": small, "test_pulses": 300, "bins": 2, "test_samples": {
            "same": {}, "more of the same": {"channels": {"number": 40}}, "wider": {"channels": {"stretch_spread": 0.2}},
            "others": {"channels": {"set": 1}}}})
        made, original = [], wave.generate_pulses

        def recorded(*arguments):
            made.append((arguments[-1], original(*arguments)))
            return made[-1][1]

        with unittest.mock.patch.object(wave, "generate_pulses", recorded):
            _, _, metadata = wave.run_study(config, 1)
            report = wave.run_study(config, 1)[0]
        self.assertIn("channel", metadata["split_manifest"])
        gains = {stream: pulses["constants"]["gain"] for stream, pulses in made}
        for a, b in (((1,), (2,)), ((1,), (3, 4)), ((2,), (3, 4))):
            self.assertEqual(np.intersect1d(gains[a], gains[b]).size, 0, (a, b))
        self.assertEqual(np.intersect1d(gains[(1,)], gains[(3, 2)]).size, 16)
        found = {name: (s["channels"]["seen_in_training"], s["channels"]["number_seen_in_training"])
                 for name, s in report["samples"].items()}
        unseen = {name: [w for w in s["warnings"] if "not in training" in w] for name, s in report["samples"].items()}
        self.assertEqual(unseen["same"], [])
        self.assertRegex(unseen["more of the same"][0], "^24 of 40 channels")
        for name in ("wider", "others"):  # another spread gives other constants, although the set is that of training
            self.assertRegex(unseen[name][0], "^16 of 16 channels")
        self.assertEqual(found, {"same": (True, 16), "more of the same": (True, 16), "wider": (False, 0), "others": (False, 0)})

    def test_errors_of_the_delay(self):
        """W26: network and fit are compared on the pulses whose delay the fit can tell, and on no others."""
        config = wave.read_config({"second_pulse": {}, "noise": wave.WHITE, "test_pulses": 3000, "bins": 5,
                                   "targets": ["second_delay", "amplitude"],
                                   "training": {"pulses": 3000, "validation_pulses": 500, "epochs": 1}})
        report, state, metadata = wave.run_study(config, 5)
        found, targets = report["samples"]["nominal"], report["samples"]["nominal"]["targets"]
        missing = found["fit"]["second_delay_undetermined"]["pulses"]
        self.assertGreater(missing, 10)
        self.assertEqual([targets[t]["without_classical_estimate"] for t in ("second_delay", "amplitude")], [missing, 0])
        pulses = wave.generate_pulses(config, 3000, 5, (3, 1))
        fitted = wave.classical_estimates(config, config, pulses, None)[0]["template_fit"]["second_delay"]
        network = wave.estimate(state["model"], metadata, pulses["waveforms"], check_domain=False)["value"][:, 0]
        kept = np.isfinite(fitted)
        for name, value in (("network", network), ("template_fit", fitted)):
            error = (value - pulses["truth"]["second_delay"])[kept]
            self.assertAlmostEqual(targets["second_delay"]["errors"][name]["rms_error"], math.sqrt(np.mean(error ** 2)), places=9)
        self.assertEqual(sum(r["pulses"] for r in targets["second_delay"]["by_second_delay"]), kept.sum())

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
            wild = {**small, "training": {**small["training"], "learning_rate": 1e14}}
            (folder / "wild.json").write_text(json.dumps(wild))
            out = run("--config", str(folder / "wild.json"), "--out-dir", str(folder / "wild"))
            self.assertEqual((out.returncode, json.loads(out.stdout)["status"]), (1, "failed"), out.stderr)
            self.assertNotIn("Traceback", out.stderr)
            self.assertEqual(list((folder / "wild").iterdir()), [])
            limited = ("import resource, runpy, sys; resource.setrlimit(resource.RLIMIT_FSIZE, (20000, 20000)); "
                       "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
            out = run("--config", str(folder / "small.json"), "--out-dir", str(folder / "full"), prefix=("-c", limited))
            self.assertEqual((out.returncode, json.loads(out.stdout)["status"]), (1, "failed"), out.stderr)  # W24
            self.assertIn("could not be written", out.stderr)
            self.assertNotIn("Traceback", out.stderr)


def run(*arguments, prefix=()):
    return subprocess.run([sys.executable, *prefix, str(ASSET), *arguments], capture_output=True, text=True, timeout=600,
                          env={**os.environ, "OMP_NUM_THREADS": "1"})


class RefusalTests(unittest.TestCase):
    @unittest.skipUnless(HAS_TORCH, "PyTorch not installed")
    def test_a_constant_target_of_many_pulses_is_refused(self):
        rng = np.random.default_rng(1)
        waveforms = rng.normal(size=(1_000_000, 32)).astype(np.float32)
        for value in (0.1, 91.2):
            with self.assertRaisesRegex(wave.InputError, "a target is constant"):
                wave.train_regressor((waveforms, np.column_stack([np.full(len(waveforms), value), np.arange(len(waveforms))])), (waveforms[:10], rng.normal(size=(10, 2))), ["c", "t"], training={"epochs": 1})

    @unittest.skipUnless(HAS_TORCH, "PyTorch not installed")
    def test_constant_waveforms_are_refused_whatever_their_last_digit(self):
        targets = np.random.default_rng(1).normal(size=(500, 1))
        for value in (0.1, 1 / 3, 91.2, 0.5):
            for samples in (32, 50):
                part = (np.full((500, samples), value), targets)
                with self.assertRaisesRegex(wave.InputError, "training waveforms are constant"):
                    wave.train_regressor(part, part, ["amplitude"], training={"epochs": 1})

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
                ({"noise": {"sigma": 1e200, "correlation": 0}}, "at most"), ({"amplitude": [0, 1e300]}, "at most"),
                ({"noise": {"covariance": [[1e200] * 10] * 10}}, "at most"), ({"test_pulses": 10 ** 12}, "test_pulses"),
                ({"network": {"kind": "rnn"}}, "kind"), ({"network": {"kernel": 4}}, "odd"),
                ({"training": {"epochs": 0}}, "epochs"), ({"training": {"learning_rate": 0}}, "learning_rate"),
                ({"test_samples": {}}, "test_samples"), ({"test_samples": {"a": {"bins": 3}}}, "bins"),
                ({"test_samples": {"a": {"pulse": {"samples": 9}}}}, "samples"),
                ({"saturation": 9.0, "test_samples": {"a": {"saturation": None}}}, "saturation"),
                ({"second_pulse": {}, "targets": ["second_delay"], "test_samples": {"a": {"second_pulse": None}}}, "second pulse")):
            with self.subTest(change=change):
                with self.assertRaisesRegex(wave.InputError, word):
                    wave.read_config(change)

    def test_delay_needs_a_second_pulse(self):
        """W28: the target second_delay needs probability 1, in training and in every test sample."""
        half, whole = {"probability": 0.5}, {"probability": 1.0}
        for targets in (["second_delay"], ["amplitude", "second_amplitude", "second_delay"]):
            for change, where in (({"second_pulse": half}, "^second_pulse"),
                                  ({"second_pulse": half, "test_samples": {"a": {"second_pulse": whole}}}, "^second_pulse"),
                                  ({"second_pulse": whole, "test_samples": {"a": {"second_pulse": half}}}, "^test_samples.a.second_pulse")):
                with self.subTest(targets=targets, change=change):
                    with self.assertRaisesRegex(wave.InputError, where + r"\.probability.*absent pulse is not defined; take probability 1, "
                                                                         "or leave second_delay out"):
                        wave.read_config({**change, "targets": targets})
            wave.read_config({"second_pulse": whole, "targets": targets})
        wave.read_config({"second_pulse": half, "targets": ["amplitude", "second_amplitude"]})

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
                               ("network.json", '{"network": 3}'), ("coarse.json", '{"second_pulse": {}, "fit_grid": 3}')):
                (folder / name).write_text(text)
            (folder / "binary.json").write_bytes(b"\xff\xfe\x00")
            (folder / "taken").mkdir()
            (folder / "taken" / "file").write_text("x")
            out_dir = ["--out-dir", str(folder / "out")]
            coarse = ["--config", str(folder / "coarse.json"), "--out-dir", str(folder / "coarse")]  # refused by the study itself
            for arguments in ([], ["--example", "nothing"], ["--example", "noise"], ["--example", "noise", "--seed", "-1", *out_dir],
                              ["--example", "noise", "--seed", str(2 ** 32), *out_dir],
                              ["--example", "noise", "--threads", "99999999999", *out_dir],
                              coarse,
                              ["--example", "noise", "--out-dir", str(folder / "taken")],
                              ["--example", "noise", "--out-dir", str(folder / "text.json")],
                              *(["--config", str(folder / f"{n}.json"), "--network", "conv", *out_dir]
                                for n in ("text", "list", "null", "network", "binary", "absent"))):
                with self.subTest(arguments=arguments):
                    out = run(*arguments)
                    expected = (3, "missing-dependency") if arguments is coarse and not HAS_TORCH else (2, "rejected")
                    self.assertEqual((out.returncode, json.loads(out.stdout)["status"]), expected, out.stderr)
                    self.assertNotIn("Traceback", out.stderr)
            blocked = ("import runpy, sys; sys.modules['torch'] = None; sys.argv = sys.argv[1:]; "
                       "runpy.run_path(sys.argv[0], run_name='__main__')")
            out = run("--example", "noise", *out_dir, prefix=("-c", blocked))
            self.assertEqual((out.returncode, json.loads(out.stdout)["status"]), (3, "missing-dependency"), out.stderr)
            self.assertFalse((folder / "out").exists())


if __name__ == "__main__":
    unittest.main()
