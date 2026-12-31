#!/usr/bin/env python3
"""Regression of pulse parameters from sampled waveforms, with a predicted uncertainty and a fair reference (PyTorch).

A worked example on synthetic pulses. No number here belongs to a detector: pulse shape, noise, ranges and channels are
inputs, and a result says nothing about real pulses until it is repeated on them.

  generate_pulses     sampled pulses of known truth: shape (CR-(RC)^n or a table), correlated noise, time jitter, a second
                      pulse, saturation, channels with their own gain and shape
  optimal_filter, filter_estimate   weights R^-1 g / (g^T R^-1 g) and sigma; saturated samples are left out per pulse
  template_fit        bounded least squares with free time and an optional second pulse: a scan of the times, then a refinement
  posterior_mean_flat smallest mean squared error for one pulse of known shape and a flat spectrum
  PulseNetwork        small convolutional or dense network; output mean and log(sigma) per target
  train_regressor     trains it on your own arrays through training_models.build_model and training_loop.fit
  estimate            value, sigma and the flags saturated and out_of_domain per pulse, from a trained model
  response_table      bias, spread and response-corrected resolution in bins of truth, with the ratio to a reference

How to read the comparison. A regressor approximates the posterior mean under its training spectrum and shrinks towards
that spectrum near its edges: a smaller spread there comes with a bias and is no better resolution. So the resolution is
the spread divided by the slope of the response, and network and filter are compared on the same pulses, at least 3 sigma
inside the training range. For one pulse of known shape in Gaussian noise no estimator can beat the filter in this
quantity; a network that does has seen the truth. The reference uses the covariance of the sample under test, and the
ranges the network was trained on where it has free parameters. The predicted sigma describes pulses like those of training.
Free times: the reference must be converged, or the network seems to win. The fit is made with fit_grid points per time and
with half that step; if an RMS error differs by more than a third of its statistical error, the comparison is refused.
A second pulse that is fitted as absent, or too small to say anything about its delay, has no fitted delay: such pulses are
left out of the errors of second_delay, for the network too, and counted in fit.second_delay_undetermined.
With second_pulse.probability below 1 the target second_delay is refused, because the delay of an absent pulse is not defined:
take probability 1, or leave the target out. second_amplitude is allowed, an absent pulse has amplitude 0. Its errors are then a
mixture of small ones (no second pulse) and large ones, not Gaussian, so about 82% and not 68% of the pulses lie within one sigma
(probability 0.5), and about 74% for the first amplitude; the warning on the coverage is then no fault of sigma.
Saturation with a second pulse: the unsaturated samples may not fix the second amplitude of some pulses. The fit then does not
converge for second_amplitude and second_delay, and a finer scan does not help: use the target amplitude only.
Pulses unlike those of training: the predicted sigma is not valid. The flag out_of_domain and the lower limit of sigma remove
the extreme pulls, but they do not restore the coverage: on held-out channels of the example about 60% of the pulses lie
within one sigma (55% to 73%, depending on the seed), and leaving flagged pulses out changes that by about one percent. Read the coverage
and the warnings, not only the pull width, which a few pulses can drive.
Channels count as single trials. uncertainty_between_channels covers the choice of the test channels only. The choice of the
training channels adds to it and shows only when the training is repeated with other channels (--seed): with the 16 of the
example the RMS error on held-out channels scatters by about 0.12 between seeds, twice what the test channels explain. The
validation channels are held out too, so training stops before the network has learned the 16 channels by heart. The
reference for channels has the nominal shape and is not optimal, so a ratio below 1 is possible; interior_known_channel
compares with the filter of each channel.
How close the network comes to the ideal shrinkage at the edges depends on the number of training pulses.
A saturated pulse keeps its estimate and is flagged; without a saturation level nothing is checked, and the output says so.
The level is an upper one: change the sign of negative pulses first.

CLI: python3 waveform_regressor.py --example single-pulse --out-dir out/
     python3 waveform_regressor.py --example noise --print-config > my.json;  ... --config my.json --out-dir out/
Examples: single-pulse, saturation, two-pulses, noise (trained on white, tested on correlated noise), channels (held-out
channels next to those of training). It writes OUT/checkpoint.pt and OUT/report.json and prints a JSON summary, always
labelled synthetic. load_model of training_loop reads the checkpoint after `import waveform_regressor`; assets/inference.py
does not know this model class. Exit codes: 0 ok; 1 training gave no finite result, or the results could not be written; 2 bad input; 3 PyTorch missing.
One seed gives the same numbers on the same processor type and library versions only.
Method: <plugin root>/skills/hep-ml/references/detector-signal-ml.md
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import copy
import itertools
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.status import exit_code  # noqa: E402
from table_reader import varying  # noqa: E402
from training_data import InputError, apply_preprocessing, domain_record  # noqa: E402

try:
    import torch
except ModuleNotFoundError:  # the generator and the classical estimators work without it
    torch, FitError = None, RuntimeError
else:
    from training_loop import FitError, FitSettings, batch_loader, fit, predict, save_checkpoint, seed_everything
    from training_models import build_model, register_model

# amplitudes in units of the noise per sample, times in sampling periods; only ratios matter
DEFAULTS = {
    "pulse": {"shape": "cr-rc", "order": 4, "peaking_time": 1.8, "times": None, "values": None, "period": 1.0, "samples": 10,
              "first_sample": -3.0},  # first sample relative to the peak ("cr-rc") or to the start of the table
    "noise": {"sigma": 1.0, "correlation": 0.5, "autocorrelation": None, "covariance": None},
    "amplitude": [0.0, 20.0],  # flat spectrum
    "time_jitter": 0.0,  # the pulse starts later by a flat number in [-j, j]
    "second_pulse": None,
    "saturation": None,  # largest value a sample can have
    "channels": None,
    "targets": ["amplitude"],
    "network": {"kind": "conv", "filters": 16, "kernel": 3, "hidden": 64},
    "training": {"pulses": 200000, "validation_pulses": 20000, "epochs": 30, "batch_size": 512, "learning_rate": 0.005},
    "test_pulses": 40000,
    "bins": 20,
    "fit_grid": 61,  # points of the time scan of the template fit, per free time; the best points are refined.
                     # With both time_jitter and second_pulse the scan has fit_grid^2 points: minutes per 1,000 pulses
    "test_samples": {"nominal": {}},  # name -> changes of pulse, noise, amplitude, time_jitter, second_pulse, saturation, channels
}
OPTIONAL_SECTIONS = {"second_pulse": {"amplitude": [0.0, 20.0], "delay": [0.0, 6.0], "probability": 1.0},
                     "channels": {"number": 16, "gain_spread": 0.05, "stretch_spread": 0.1, "set": 0}}
GENERATOR_KEYS = ("pulse", "noise", "amplitude", "time_jitter", "second_pulse", "saturation", "channels")
LARGEST = 1e15  # of any number in the configuration: its square still fits single precision
VALIDATION_CHANNELS = -1  # their set; a configuration can name only sets from 0
WHITE = {"sigma": 1.0, "correlation": 0.0}
EXAMPLES = {
    "single-pulse": {},
    "saturation": {"noise": WHITE, "saturation": 14.0},
    "two-pulses": {"noise": WHITE, "second_pulse": {}},
    "noise": {"noise": WHITE, "test_samples": {"nominal": {}, "correlated": {"noise": {"sigma": 1.0, "correlation": 0.7}}}},
    "channels": {"amplitude": [0.0, 50.0], "channels": {}, "test_samples": {
        "same channels": {}, "held-out channels": {"channels": {"set": 1, "number": 200}}}},
}


# ---------------------------------------------------------------- configuration

def _number(value, name, low=-math.inf, above=None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < low:
        raise InputError(f"{name}: need a finite number{'' if low == -math.inf else f' of at least {low}'}, not {value!r}")
    if abs(value) > LARGEST:
        raise InputError(f"{name}: must be at most {LARGEST:g} in size, not {value!r}")
    if above is not None and value <= above:
        raise InputError(f"{name}: must be above {above}, not {value!r}")
    return float(value)


def _whole(value, name, low, high=10 ** 9) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise InputError(f"{name}: need a whole number from {low} to {high}, not {value!r}")
    return value


def _range(value, name) -> list[float]:
    if not isinstance(value, list) or len(value) != 2:
        raise InputError(f"{name}: need [low, high], not {value!r}")
    low, high = (_number(v, name) for v in value)
    if not low < high:
        raise InputError(f"{name}: low must be below high, not {value!r}")
    return [low, high]


def _merged(base, changes, name: str, taken: list | None = None):
    """base with the changes; unknown keys are refused; taken collects the names of the defaults used."""
    if not isinstance(changes, dict):
        raise InputError(f"{name or 'configuration'}: need an object, not {changes!r}")
    unknown = sorted(set(changes) - set(base))
    if unknown:
        raise InputError(f"{name or 'configuration'}: unknown key(s) {unknown}; known: {sorted(base)}")
    if taken is not None:
        taken += [f"{name}.{key}" if name else key for key in base if key not in changes]
    return {**copy.deepcopy(base), **copy.deepcopy(changes)}


def _generator_section(key: str, base, change, name: str, taken: list | None = None):
    """One entry of GENERATOR_KEYS. A noise block replaces the old one, because its forms exclude each other."""
    if key == "noise":
        return _merged({"sigma": None, "correlation": None, "autocorrelation": None, "covariance": None}, change, name)
    if key in OPTIONAL_SECTIONS:
        return None if change is None else _merged(base or OPTIONAL_SECTIONS[key], change, name, taken)
    return _merged(base, change, name, taken) if key == "pulse" else copy.deepcopy(change)


def read_config(changes: dict) -> dict:
    """The complete configuration from the entries that differ from DEFAULTS, checked; "defaults_used" names the rest."""
    taken: list[str] = []
    config = _merged(DEFAULTS, {k: v for k, v in changes.items() if k != "defaults_used"}, "", taken)
    for key in GENERATOR_KEYS:
        if key in changes:
            config[key] = _generator_section(key, DEFAULTS[key], changes[key], key, taken)
    for key in ("network", "training"):
        if key in changes:
            config[key] = _merged(DEFAULTS[key], changes[key], key, taken)
    config["defaults_used"] = sorted(taken)
    _check_generator(config, "")
    _check_network(config["network"], config["training"])
    _whole(config["test_pulses"], "test_pulses", 100)
    _whole(config["bins"], "bins", 1)
    _whole(config["fit_grid"], "fit_grid", 3)
    free = ["amplitude"] + ["time"] * (config["time_jitter"] > 0)
    free += ["second_amplitude", "second_delay"] if config["second_pulse"] else []
    targets = config["targets"]
    if not isinstance(targets, list) or not targets or not all(t in free for t in targets) or len(set(targets)) != len(targets):
        raise InputError(f"targets: need different names out of {free} (what varies in this configuration), not {targets!r}")
    _check_delay_defined(config, "")
    if not isinstance(config["test_samples"], dict) or not config["test_samples"]:
        raise InputError("test_samples: need an object with at least one name")
    for name, change in config["test_samples"].items():
        sample, where = sample_config(config, name, change), f"test_samples.{name}"
        if sample["pulse"]["samples"] != config["pulse"]["samples"]:
            raise InputError(f"{where}: the number of samples per pulse must be that of training")
        if config["saturation"] is not None and sample["saturation"] != config["saturation"]:
            raise InputError(f"{where}: the saturation level must be that of training, which the network is given")
        if any(t.startswith("second") for t in targets) and not sample["second_pulse"]:
            raise InputError(f"{where}: no second pulse, so no truth for the targets {targets}")
        _check_delay_defined(sample, where + ".", targets)
    return config


def _check_delay_defined(config: dict, where: str, targets=None) -> None:
    if "second_delay" in (targets or config["targets"]) and config["second_pulse"]["probability"] < 1:
        raise InputError(f"{where}second_pulse.probability: must be 1 for the target second_delay, because the delay of an absent "
                         "pulse is not defined; take probability 1, or leave second_delay out of the targets")


def sample_config(config: dict, name: str, change: dict) -> dict:
    """The generator part of the configuration with the changes of one test sample."""
    where = f"test_samples.{name}"
    base = {key: config[key] for key in GENERATOR_KEYS}
    _merged(base, change, where)  # refuses unknown keys
    sample = {key: _generator_section(key, base[key], change[key], f"{where}.{key}") if key in change
              else copy.deepcopy(base[key]) for key in GENERATOR_KEYS}
    _check_generator(sample, where + ".")
    return sample


def _check_network(network: dict, training: dict) -> None:
    if network["kind"] not in ("conv", "dense"):
        raise InputError(f"network.kind: conv or dense, not {network['kind']!r}")
    for key in ("filters", "hidden", "kernel"):
        _whole(network[key], f"network.{key}", 1)
    if network["kernel"] % 2 == 0:
        raise InputError("network.kernel: need an odd number")
    for key, low in (("pulses", 100), ("validation_pulses", 100), ("epochs", 1), ("batch_size", 1)):
        _whole(training[key], f"training.{key}", low)
    _number(training["learning_rate"], "training.learning_rate", above=0)


def _check_generator(config: dict, where: str) -> None:
    pulse = config["pulse"]
    _whole(pulse["samples"], where + "pulse.samples", 1)
    _number(pulse["period"], where + "pulse.period", above=0)
    _number(pulse["first_sample"], where + "pulse.first_sample")
    if pulse["shape"] == "cr-rc":
        _whole(pulse["order"], where + "pulse.order", 1)
        _number(pulse["peaking_time"], where + "pulse.peaking_time", above=0)
    elif pulse["shape"] == "table":
        for key in ("times", "values"):
            if not isinstance(pulse[key], list) or len(pulse[key]) < 2:
                raise InputError(f"{where}pulse.{key}: a table needs a list of at least two numbers")
            for v in pulse[key]:
                _number(v, f"{where}pulse.{key}")
        if len(pulse["times"]) != len(pulse["values"]) or not np.all(np.diff(pulse["times"]) > 0):
            raise InputError(f"{where}pulse: times must increase, with one value each")
    else:
        raise InputError(f"{where}pulse.shape: cr-rc or table, not {pulse['shape']!r}")
    if not np.any(template(pulse) != 0):
        raise InputError(f"{where}pulse: the pulse is zero in every sample; change first_sample or the period")
    noise_covariance(config["noise"], pulse["samples"], where + "noise")
    _range(config["amplitude"], where + "amplitude")
    _number(config["time_jitter"], where + "time_jitter", 0)
    second = config["second_pulse"]
    if second:
        _range(second["amplitude"], where + "second_pulse.amplitude")
        _range(second["delay"], where + "second_pulse.delay")
        if not 0 < _number(second["probability"], where + "second_pulse.probability") <= 1:
            raise InputError(f"{where}second_pulse.probability: need a number in (0, 1]")
    if config["saturation"] is not None:
        _number(config["saturation"], where + "saturation")
    channels = config["channels"]
    if channels:
        _whole(channels["number"], where + "channels.number", 1)
        _whole(channels["set"], where + "channels.set", 0)
        for key in ("gain_spread", "stretch_spread"):
            _number(channels[key], f"{where}channels.{key}", 0)


# ---------------------------------------------------------------- pulses

def pulse_shape(pulse: dict, times) -> np.ndarray:
    """The pulse of amplitude 1 at times after its start: (t/tau)^n e^(-t/tau) with peak 1 at n tau, or the table,
    interpolated linearly and zero outside. The amplitude is the factor of this shape, whatever its peak value."""
    times = np.asarray(times, dtype=float)
    if pulse["shape"] == "table":
        return np.interp(times, pulse["times"], pulse["values"], left=0.0, right=0.0)
    n = pulse["order"]
    u = np.maximum(times / pulse["peaking_time"], 0.0)  # peak at u = 1
    return u ** n * np.exp(n * (1.0 - u))


def sample_times(pulse: dict) -> np.ndarray:
    """Sampling times after the start of a pulse without jitter."""
    origin = pulse["peaking_time"] if pulse["shape"] == "cr-rc" else 0.0
    return origin + pulse["first_sample"] + pulse["period"] * np.arange(pulse["samples"])


def template(pulse: dict, delay=0.0, stretch=1.0) -> np.ndarray:
    """Samples [..., S] of a unit pulse that starts later by delay, with its time axis stretched."""
    delay, stretch = np.asarray(delay, dtype=float)[..., None], np.asarray(stretch, dtype=float)[..., None]
    return pulse_shape(pulse, (sample_times(pulse) - delay) / stretch)


def noise_covariance(noise: dict, samples: int, name: str = "noise") -> np.ndarray:
    """[S, S] from sigma with one of correlation (rho^|i-j|) and autocorrelation (values at lag 0, 1, ...; zero beyond),
    or a measured covariance. A matrix that is not positive definite is refused, never repaired."""
    forms = [key for key in ("correlation", "autocorrelation", "covariance") if noise.get(key) is not None]
    if len(forms) != 1:
        raise InputError(f"{name}: need exactly one of correlation, autocorrelation and covariance, not {forms}")
    lag = np.abs(np.subtract.outer(np.arange(samples), np.arange(samples)))
    if forms == ["covariance"]:
        if noise.get("sigma") is not None:
            raise InputError(f"{name}: a covariance contains sigma; leave sigma out")
        try:
            matrix = np.array(noise["covariance"], dtype=float)
        except (TypeError, ValueError):
            raise InputError(f"{name}.covariance: need a matrix of numbers") from None
        if matrix.shape != (samples, samples) or not np.all(np.abs(matrix) <= LARGEST ** 2):
            raise InputError(f"{name}.covariance: need {samples} x {samples} finite numbers of at most {LARGEST ** 2:g}")
        if np.max(np.abs(matrix - matrix.T)) > 1e-12 * np.max(np.abs(matrix)):
            raise InputError(f"{name}.covariance: not symmetric")
    else:
        sigma = _number(noise.get("sigma"), name + ".sigma", above=0)
        if forms == ["correlation"]:
            rho = _number(noise["correlation"], name + ".correlation")
            if not -1 < rho < 1:
                raise InputError(f"{name}.correlation: need a number between -1 and 1")
            matrix = sigma ** 2 * rho ** lag
        else:
            values = noise["autocorrelation"]
            if not isinstance(values, list) or not values or values[0] != 1:
                raise InputError(f"{name}.autocorrelation: need a list that starts with 1, the value at lag 0")
            values = [_number(v, name + ".autocorrelation") for v in values][:samples]
            matrix = sigma ** 2 * np.array(values + [0.0] * (samples - len(values)))[lag]
    try:
        np.linalg.cholesky(matrix)
    except np.linalg.LinAlgError:
        raise InputError(f"{name}: the covariance is not positive definite") from None
    return matrix


def channel_constants(channels: dict, seed: int) -> dict:
    """Gain and time stretch of each channel, log-normal around 1. Channel number i of a "set" is the same however many
    channels there are. Another spread gives other channels, but with the same random numbers; take another set for new ones."""
    normal = np.array([np.random.default_rng([seed, 4, channels["set"] + 1, i]).standard_normal(2)
                       for i in range(channels["number"])])
    return {"gain": np.exp(channels["gain_spread"] * normal[:, 0]), "stretch": np.exp(channels["stretch_spread"] * normal[:, 1])}


def saturated_samples(waveforms, level) -> np.ndarray:
    """[N, S], True where a sample is at the level. The level rounded to single precision counts too, because a table may
    hold single precision."""
    return np.asarray(waveforms) >= min(level, float(np.float32(level)))


def generate_pulses(config: dict, n: int, seed: int, stream=(1,)) -> dict:
    """n pulses of one configuration (read_config or sample_config). (seed, stream) names an independent random sequence.

    Returns waveforms [N, S], truth {name: [N]} (time is the later start of the pulse, second_delay counts from the first
    pulse), channel [N] and constants (None without channels)."""
    rng = np.random.default_rng([seed, *stream])
    pulse, second, channels = config["pulse"], config["second_pulse"], config["channels"]
    jitter = config["time_jitter"]
    truth = {"amplitude": rng.uniform(*config["amplitude"], n), "time": rng.uniform(-jitter, jitter, n)}
    channel, constants, gain, stretch = np.zeros(n, dtype=int), None, np.ones(n), np.ones(n)
    if channels:
        constants = channel_constants(channels, seed)
        channel = rng.integers(channels["number"], size=n)
        gain, stretch = constants["gain"][channel], constants["stretch"][channel]
    signal = truth["amplitude"][:, None] * template(pulse, truth["time"], stretch)
    if second:
        present = rng.random(n) < second["probability"]
        truth["second_amplitude"] = np.where(present, rng.uniform(*second["amplitude"], n), 0.0)
        truth["second_delay"] = rng.uniform(*second["delay"], n)
        signal += truth["second_amplitude"][:, None] * template(pulse, truth["time"] + truth["second_delay"], stretch)
    lower = np.linalg.cholesky(noise_covariance(config["noise"], pulse["samples"]))
    waveforms = gain[:, None] * signal + rng.standard_normal((n, pulse["samples"])) @ lower.T
    if config["saturation"] is not None:
        waveforms = np.minimum(waveforms, config["saturation"])
    return {"waveforms": waveforms, "truth": truth, "channel": channel, "constants": constants}


# ---------------------------------------------------------------- classical estimators

def optimal_filter(shape, covariance) -> tuple[np.ndarray, float]:
    """(weights, sigma) of the unbiased linear amplitude estimate with the smallest variance: w = R^-1 g / (g^T R^-1 g)."""
    shape = np.asarray(shape, dtype=float)
    solved = np.linalg.solve(covariance, shape)
    information = float(shape @ solved)
    if not information > 0:
        raise InputError("the pulse has no projection on the samples")
    return solved / information, 1.0 / math.sqrt(information)


def _patterns(saturated, n: int, samples: int):
    """(rows, usable samples) for every pattern of saturated samples."""
    if saturated is None or not np.any(saturated):
        yield np.arange(n), np.arange(samples)
        return
    patterns, index = np.unique(saturated, axis=0, return_inverse=True)
    for i, pattern in enumerate(patterns):
        yield np.flatnonzero(index.reshape(-1) == i), np.flatnonzero(~pattern)


def filter_estimate(waveforms, shape, covariance, saturated=None) -> tuple[np.ndarray, np.ndarray]:
    """(amplitude, sigma) per pulse with the optimal filter. Saturated samples are left out: each pattern of them has its
    own weights. NaN where the remaining samples do not see the pulse. Leaving them out keeps a small bias near the level."""
    waveforms, shape = np.asarray(waveforms, dtype=float), np.asarray(shape, dtype=float)
    value, sigma = np.full(len(waveforms), np.nan), np.full(len(waveforms), np.nan)
    for rows, usable in _patterns(saturated, *waveforms.shape):
        if np.any(shape[usable] != 0):
            weights, error = optimal_filter(shape[usable], covariance[np.ix_(usable, usable)])
            value[rows], sigma[rows] = waveforms[np.ix_(rows, usable)] @ weights, error
    return value, sigma


def _profile(measured, columns, bounds) -> tuple[np.ndarray, np.ndarray]:
    """(amplitudes [N, G, K], chi2 [N, G]) of the best amplitudes inside the bounds, for whitened pulses measured [N, S] and
    whitened unit pulses columns, [G, S, K] for all pulses or [N, G, S, K]; K is 1 or 2."""
    low, high = np.asarray(bounds, dtype=float).T
    fisher = np.einsum("...sk,...sl->kl...", columns, columns)
    if columns.ndim == 3:
        linear = (measured @ np.moveaxis(columns, 1, 0).reshape(measured.shape[1], -1)).reshape(len(measured), -1, len(low))
    else:
        linear = np.einsum("ns,ngsk->ngk", measured, columns)
    linear = np.moveaxis(linear, -1, 0)

    def alone(k, rest):  # the best amplitude k when the other one is fixed
        size = np.broadcast_to(fisher[k, k], rest.shape)
        return np.clip(np.divide(rest, size, out=np.full(rest.shape, low[k]), where=size > 0), low[k], high[k])

    if len(low) == 1:
        best = alone(0, linear[0])
        return best[..., None], np.sum(measured ** 2, axis=1)[:, None] + best * (best * fisher[0, 0] - 2 * linear[0])
    (f, g), (_, h) = fisher

    def value(a, b):
        return a * (f * a + 2 * (g * b - linear[0])) + b * (h * b - 2 * linear[1])

    total = np.sum(measured ** 2, axis=1)[:, None]
    pairs = [(alone(0, linear[0] - g * low[1]), np.full(linear[0].shape, low[1]))]  # the four sides
    pairs += [(np.full(linear[0].shape, end), alone(1, linear[1] - g * end)) for end in (high[0], low[0])]
    pairs += [(alone(0, linear[0] - g * high[1]), np.full(linear[0].shape, high[1]))]
    determinant = f * h - g * g
    regular = determinant > 1e-12 * f * h  # otherwise the minimum is reached on a side too
    safe = np.where(regular, determinant, 1.0)
    a, b = (h * linear[0] - g * linear[1]) / safe, (f * linear[1] - g * linear[0]) / safe
    best = regular & (a >= low[0]) & (a <= high[0]) & (b >= low[1]) & (b <= high[1])
    first, second, objective = np.where(best, a, 0.0), np.where(best, b, 0.0), np.where(best, value(a, b), np.inf)
    for a, b in pairs:  # the first of equal ones: no second pulse where the data do not need one
        this = value(a, b)
        lower = (this < objective - 1e-11 * total) & ~best
        first, second = np.where(lower, a, first), np.where(lower, b, second)
        objective = np.where(lower, this, objective)
    return np.stack([first, second], axis=-1), total + objective


def _starts(chi2, sizes) -> np.ndarray:
    """[N, up to 3] the lowest local minima of a scan, chi2 [N, G] with G points on a grid of these sizes; -1 fills up."""
    grid = chi2.reshape(-1, *sizes)
    padded = np.pad(grid, [(0, 0)] + [(1, 1)] * len(sizes), constant_values=np.inf)
    lowest = np.ones(grid.shape, dtype=bool)
    for shift in itertools.product((0, 1, 2), repeat=len(sizes)):
        window = [slice(None)] + [slice(o, o + n) for o, n in zip(shift, sizes)]
        lowest &= grid <= padded[tuple(window)]
    masked = np.where(lowest.reshape(chi2.shape), chi2, np.inf)
    chosen = np.argsort(masked, axis=1)[:, :3]
    return np.where(np.isfinite(np.take_along_axis(masked, chosen, axis=1)), chosen, -1)


def _refined(measured, whiten, design, bounds, points, step, low, high) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(amplitudes, points [M, D], chi2) at the minimum near each start. In every round the lowest of the neighbours at one
    step and of the minimum of the parabola through them becomes the new start. The step shrinks by 4 when the start or a
    short move of the parabola wins, and by 1.5 after a long one, which may still be on its way along a valley."""
    d = points.shape[1]
    shifts = np.array(list(itertools.product((0, -1, 1), repeat=d)), dtype=float)  # the first one is the start itself
    index = {tuple(int(v) for v in shift): i for i, shift in enumerate(shifts)}
    unit = np.eye(d, dtype=int)
    size, points, last = np.ones(len(points)), points.copy(), np.full(len(points), np.inf)
    result = np.zeros((len(points), len(bounds)))

    def at(rows, places):
        columns = np.einsum("st,mptk->mpsk", whiten, design(places.reshape(-1, d)).reshape(*places.shape[:2], whiten.shape[1], -1))
        return _profile(measured[rows], columns, bounds)

    for _ in range(60):
        rows = np.flatnonzero(size > 1e-6)
        if not len(rows):
            break
        scale = size[rows, None, None] * step
        places = np.clip(points[rows, None] + shifts * scale, low, high)
        amplitudes, chi2 = at(rows, places)
        up, down = (np.stack([chi2[:, index[tuple(sign * u)]] for u in unit], axis=1) for sign in (1, -1))
        slope, curvature = (up - down) / 2, np.zeros((len(rows), d, d))
        curvature[:, range(d), range(d)] = up - 2 * chi2[:, :1] + down
        if d == 2:
            corner = [chi2[:, index[c]] for c in ((1, 1), (-1, -1), (1, -1), (-1, 1))]
            curvature[:, 0, 1] = curvature[:, 1, 0] = (corner[0] + corner[1] - corner[2] - corner[3]) / 4
        bent = np.all(np.linalg.eigvalsh(curvature) > 0, axis=1)
        curvature[~bent] = np.eye(d)
        move = np.clip(np.where(bent[:, None], -np.linalg.solve(curvature, slope[..., None])[..., 0], 0.0), -1, 1)
        guess = np.clip(points[rows, None] + move[:, None] * scale, low, high)
        more, value = at(rows, guess)
        places, amplitudes = np.concatenate([places, guess], axis=1), np.concatenate([amplitudes, more], axis=1)
        chi2 = np.concatenate([chi2, value], axis=1)
        best, all_rows = np.argmin(chi2, axis=1), np.arange(len(rows))
        points[rows], result[rows], last[rows] = places[all_rows, best], amplitudes[all_rows, best], chi2[all_rows, best]
        long = np.any(np.abs(move) >= 0.5, axis=1)
        size[rows] /= np.where(best == 0, 4.0, np.where(best == len(shifts), np.where(long, 1.5, 4.0), 1.0))
    return result, points, last


def template_fit(waveforms, design, axes, covariance, bounds, saturated=None) -> dict:
    """Least squares with the noise covariance. design(points [M, D]) gives the K <= 2 unit pulses [M, S, K] for M points of
    the D <= 2 free times; axes: the scan, D rising lists of evenly spaced times, whose ends limit the times. The three
    lowest local minima of the scan are refined. The amplitudes stay within bounds [[low, high], ...]; where one pulse
    explains the data as well as two, the second amplitude is the smallest one allowed.

    Returns amplitudes [N, K], times [N, D] and chi2 [N]. Saturated samples are left out; a pulse without any other sample
    gets NaN. The scan must be fine enough to find the right minimum: repeat it with half the step."""
    waveforms, axes = np.asarray(waveforms, dtype=float), [np.asarray(a, dtype=float) for a in axes]
    n, d, k = len(waveforms), len(axes), len(bounds)
    if k > 2 or not 1 <= d <= 2 or any(len(a) < 2 for a in axes):
        raise InputError("template_fit handles one or two pulses with one or two free times and at least two points for each")
    scan = np.stack([a.reshape(-1) for a in np.meshgrid(*axes, indexing="ij")], axis=1)
    low, high, step = (np.array(v) for v in zip(*((a[0], a[-1], a[1] - a[0]) for a in axes)))
    shapes = design(scan)
    amplitudes, times, chi2 = np.full((n, k), np.nan), np.full((n, d), np.nan), np.full(n, np.inf)
    for rows, usable in _patterns(saturated, *waveforms.shape):
        if not len(usable):
            continue
        whiten = np.linalg.inv(np.linalg.cholesky(covariance[np.ix_(usable, usable)]))
        columns = np.einsum("st,gtk->gsk", whiten, shapes[:, usable])
        for some in np.array_split(rows, math.ceil(len(rows) * len(scan) / 100_000)):
            measured = waveforms[np.ix_(some, usable)] @ whiten.T
            starts = _starts(_profile(measured, columns, bounds)[1], [len(a) for a in axes])
            pulse, rank = np.nonzero(starts >= 0)
            a, t, value = _refined(measured[pulse], whiten, lambda points: design(points)[:, usable], bounds,
                                   scan[starts[pulse, rank]], step, low, high)
            order = np.lexsort((value, pulse))
            first = order[np.unique(pulse[order], return_index=True)[1]]  # the lowest minimum of each pulse
            amplitudes[some], times[some], chi2[some] = a[first], t[first], value[first]
    return {"amplitudes": amplitudes, "times": times, "chi2": chi2}


def posterior_mean_flat(value, sigma, low: float, high: float) -> np.ndarray:
    """Mean of a Gaussian (value, sigma) cut to [low, high]: the best estimate, in mean squared error, of an amplitude with
    a flat spectrum in that range from its optimal filter value."""
    from scipy.special import ndtr
    value, sigma = np.broadcast_arrays(np.asarray(value, dtype=float), np.asarray(sigma, dtype=float))
    a, b = (low - value) / sigma, (high - value) / sigma
    a, b, sign = np.where(a > 0, -b, a), np.where(a > 0, -a, b), np.where(a > 0, -1.0, 1.0)  # stay in the lower tail
    area = ndtr(b) - ndtr(a)
    density = (np.exp(-a * a / 2) - np.exp(-b * b / 2)) / math.sqrt(2 * math.pi)
    with np.errstate(divide="ignore", invalid="ignore"):
        inside = value + sign * sigma * density / area
    return np.where(area > 0, inside, np.clip(value, low, high))  # tens of sigma outside, the limit is the nearer end


# ---------------------------------------------------------------- network

if torch is not None:
    class PulseNetwork(torch.nn.Module):
        """[N, samples * planes] -> [N, 2 K]: K means in the unit of the targets, then K values log(sigma)."""

        def __init__(self, samples: int, planes: int, kind: str, filters: int, kernel: int, hidden: int,
                     target_offset: list, target_scale: list):
            super().__init__()
            nn, outputs = torch.nn, 2 * len(target_offset)
            self.samples, self.planes, self.kind = samples, planes, kind
            if kind == "conv":
                self.layers = nn.Sequential(
                    nn.Conv1d(planes, filters, kernel, padding=kernel // 2), nn.SiLU(),
                    nn.Conv1d(filters, 2 * filters, kernel, padding=kernel // 2), nn.SiLU(), nn.Flatten(),
                    nn.Linear(2 * filters * samples, hidden), nn.SiLU(), nn.Linear(hidden, outputs))
            elif kind == "dense":
                self.layers = nn.Sequential(nn.Linear(planes * samples, 2 * hidden), nn.SiLU(),
                                            nn.Linear(2 * hidden, hidden), nn.SiLU(), nn.Linear(hidden, outputs))
            else:
                raise ValueError(f"kind is conv or dense, not {kind!r}")
            scale = torch.tensor(target_scale, dtype=torch.float32)
            self.register_buffer("offset", torch.cat([torch.tensor(target_offset, dtype=torch.float32), torch.log(scale)]))
            self.register_buffer("scale", torch.cat([scale, torch.ones_like(scale)]))

        def forward(self, table):
            inputs = table.reshape(-1, self.planes, self.samples) if self.kind == "conv" else table
            return self.offset + self.scale * self.layers(inputs).float()

    register_model("PulseNetwork", PulseNetwork)


def gaussian_loss(outputs, targets, weights):
    """sum(w * l) / sum|w| with l = r^2 / 2 + log(sigma), r = (target - mean) / sigma, summed over the targets: the negative
    log-likelihood without its constant. Its minimum is the conditional mean and the conditional spread."""
    k = outputs.shape[1] // 2
    mean, log_sigma = outputs[:, :k], outputs[:, k:]
    pull = (targets - mean) * torch.exp(-log_sigma)
    per_pulse = (0.5 * pull ** 2 + log_sigma).sum(dim=1)
    return (weights * per_pulse).sum() / weights.abs().sum()


def model_table(waveforms, level) -> tuple[np.ndarray, list[str]]:
    """The input table and its column names: the samples and, with a saturation level, one flag per sample."""
    waveforms = np.asarray(waveforms)
    names = [f"sample_{i}" for i in range(waveforms.shape[1])]
    if level is None:
        return waveforms.astype(float), names
    flags = saturated_samples(waveforms, level)
    return np.concatenate([waveforms, flags], axis=1).astype(float), names + [f"saturated_{i}" for i in range(len(names))]


def _checked_waveforms(waveforms, samples=None) -> np.ndarray:
    waveforms = np.asarray(waveforms)
    if waveforms.ndim != 2 or waveforms.dtype.kind not in "fiu" or (samples and waveforms.shape[1] != samples):
        raise InputError(f"waveforms: need numbers [pulses, {samples or 'samples'}], not {waveforms.dtype} {waveforms.shape}")
    if not np.all(np.isfinite(waveforms)):
        raise InputError("waveforms: a value is not finite")
    return waveforms


def train_regressor(train, validation, target_names, *, saturation=None, network=None, training=None, seed=0, groups=None,
                    grouping_key="pulse", on_epoch=None):
    """Train on your own pulses. train and validation: (waveforms [N, S], targets [N, K]) from different groups, for example
    runs or channels; this function cannot see whether they are. groups: one name per training pulse, for the thresholds
    of the training domain. Weights of pulses are not supported: the spectrum of the training pulses is the prior of the
    estimate. grouping_key names what the groups are. Returns (model, state of training_loop.fit, metadata for save_checkpoint)."""
    if torch is None:
        raise ModuleNotFoundError("PyTorch is needed for training", name="torch")
    network = _merged(DEFAULTS["network"], network or {}, "network")
    training = _merged(DEFAULTS["training"], training or {}, "training")
    _check_network(network, training)
    sets = []
    for waveforms, targets in (train, validation):
        waveforms = _checked_waveforms(waveforms, sets[0][0].shape[1] if sets else None)
        targets = np.asarray(targets, dtype=float)
        if targets.shape != (len(waveforms), len(target_names)) or not len(waveforms) or not np.all(np.isfinite(targets)):
            raise InputError(f"targets: need finite numbers [pulses, {len(target_names)}], one row per pulse")
        sets.append((waveforms, targets))
    (x, y), (x_val, y_val) = sets
    if np.any(~varying(y) | (y.std(axis=0) <= 1e-12 * np.maximum(np.abs(y.mean(axis=0)), 1.0))):
        raise InputError("a target is constant in the training sample")
    table, features = model_table(x, saturation)
    samples = x.shape[1]
    # one scale for all samples keeps the noise and its correlation as they are; centred samples put both edges of the
    # amplitude range at the same distance, so the network learns the shrinkage at the upper edge as well as at the lower
    centre, scale = x.mean(axis=0, dtype=float).tolist(), float(x.std(dtype=float))
    if not varying(x.ravel()):
        raise InputError("the training waveforms are constant")
    flags = len(features) - samples
    step = {"step": "standardize", "features": features, "mean": centre + [0.0] * flags,
            "std": [scale] * samples + [1.0] * flags}
    seeds = seed_everything(seed)
    model_config = {"type": "PulseNetwork", "samples": samples, "planes": len(features) // samples,
                    **{key: network[key] for key in ("kind", "filters", "kernel", "hidden")},
                    "target_offset": y.mean(axis=0).tolist(), "target_scale": y.std(axis=0).tolist()}
    model = build_model(model_config)
    inputs = apply_preprocessing(table, [step], features).astype(np.float32)
    inputs_val = apply_preprocessing(model_table(x_val, saturation)[0], [step], features).astype(np.float32)
    batches = batch_loader(inputs, y.astype(np.float32), np.ones(len(y)), batch_size=training["batch_size"], seed=seed)

    def validation_loss(current) -> float:
        outputs = torch.as_tensor(predict(current, inputs_val, output_kind="raw"))
        return float(gaussian_loss(outputs, torch.as_tensor(y_val), torch.ones(len(y_val), dtype=torch.float64)))

    settings = FitSettings(epochs=training["epochs"], learning_rate=training["learning_rate"],
                           validation_name="val_gaussian_loss")
    state = fit(model, batches, validation_loss, gaussian_loss, settings, on_epoch)
    sigma = np.exp(predict(model, inputs, output_kind="raw")[:, y.shape[1]:])
    lowest = np.nan_to_num(np.quantile(sigma, 0.001, axis=0), nan=0.0, posinf=0.0)
    metadata = {
        "task": "regression", "model": model_config, "features": features, "units": {}, "labels": list(target_names),
        "preprocessing": [step], "training_domain": domain_record(x.astype(float), groups, 0.99, seed),
        "domain_features": features[:samples],
        "weights": {"source": "none", "negative_weight_treatment": "none-present", "used_in": []},
        "seeds": seeds, "precision": "fp32", "grouping_key": grouping_key,
        "split_manifest": "none: training and validation arrays were given by the caller", "split_manifest_sha256": "",
        "saturation_level": saturation, "lowest_sigma": lowest.tolist(), "output": "mean of each target, then log(sigma) of each target"}
    return model, state, metadata


def estimate(model, metadata: dict, waveforms, *, saturation=None, check_domain=True) -> dict:
    """Value and sigma [N, K] for waveforms [N, S], in the order metadata["labels"], and flags per pulse.

    saturated: a sample is at the level of training or, if training had none, at the one given here; None without a level.
    out_of_domain: the waveform is unlike those of training (check_surrogate_domain.DomainModel, which by construction
    flags about 1% of ordinary pulses); None when not checked. A flagged pulse keeps its estimate, but its sigma is not valid.
    Leaving flagged pulses out removes the extreme pulls and does not restore the coverage on pulses unlike those of training,
    for example of other channels. sigma is at least metadata["lowest_sigma"], which one training pulse in 1,000 falls below;
    sigma_raised marks the pulses where this limit acts."""
    waveforms = _checked_waveforms(waveforms, metadata["model"]["samples"])
    trained_level = metadata["saturation_level"]
    if trained_level is not None and saturation is not None and saturation != trained_level:
        raise InputError(f"saturation {saturation} differs from the level {trained_level} of training")
    level = trained_level if trained_level is not None else saturation
    table, features = model_table(waveforms, trained_level)
    outputs = predict(model, apply_preprocessing(table, metadata["preprocessing"], features), output_kind="raw")
    k = outputs.shape[1] // 2
    outside = None
    if check_domain and metadata["training_domain"].get("model"):
        from check_surrogate_domain import DomainModel
        domain = DomainModel.from_dict(metadata["training_domain"]["model"])
        for text in domain.warnings(metadata["domain_features"]):
            print(f"WARNING: {text}", file=sys.stderr)
        status, _ = domain.classify(waveforms)
        outside = np.array([s != "inside" for s in status], dtype=bool)
    sigma, lowest = np.exp(outputs[:, k:]), np.asarray(metadata["lowest_sigma"])
    return {"value": outputs[:, :k], "sigma": np.maximum(sigma, lowest), "sigma_raised": sigma < lowest, "out_of_domain": outside,
            "saturated": None if level is None else saturated_samples(waveforms, level).any(axis=1)}


# ---------------------------------------------------------------- comparison

def _local_response(truth, value) -> dict:
    """Straight line through (truth, value) in one bin: slope, residuals and the resolution spread / slope."""
    centred = truth - truth.mean()
    slope = float(centred @ value / (centred @ centred))
    residuals = value - value.mean() - slope * centred
    spread = math.sqrt(float(residuals @ residuals) / (len(truth) - 2))
    return {"slope": slope, "residuals": residuals, "resolution": spread / slope if slope > 0 else None,
            "bias": float(np.mean(value - truth)), "spread": float(np.std(value - truth, ddof=1))}


def response_table(truth, value, reference, edges, sigma=None) -> list[dict]:
    """Bins of the true value. For the estimate and the reference: bias, spread of value - truth, slope of the response and
    resolution = spread around the local line / slope, which a linear shrinkage does not change. ratio: resolution of the
    estimate over that of the reference on the same pulses; ratio_error counts their correlation. A bin with fewer than 30
    pulses has only its count; a resolution is null where the response does not rise."""
    rows = []
    for low, high, last in zip(edges[:-1], edges[1:], [False] * (len(edges) - 2) + [True]):
        chosen = (truth >= low) & ((truth <= high) if last else (truth < high))
        n = int(chosen.sum())
        row = {"low": float(low), "high": float(high), "pulses": n}
        rows.append(row)
        if n < 30:
            continue
        t = truth[chosen]
        ours, theirs = _local_response(t, value[chosen]), _local_response(t, reference[chosen])
        for name, part in (("estimate", ours), ("reference", theirs)):
            row[name] = {key: part[key] for key in ("bias", "spread", "slope", "resolution")}
        if sigma is not None:
            row["pull"] = pull_summary((value[chosen] - t) / sigma[chosen])
        row["ratio"] = row["ratio_error"] = None
        if ours["resolution"] is not None and theirs["resolution"]:
            a, b = ours["resolution"], theirs["resolution"]
            joint = float(ours["residuals"] @ theirs["residuals"])
            rho = joint / math.sqrt(float(ours["residuals"] @ ours["residuals"]) * float(theirs["residuals"] @ theirs["residuals"])) \
                if a > 0 else 0.0
            variance = (1 - rho ** 2) / n + max(a * a + b * b - 2 * rho * a * b, 0.0) / (n * t.var())
            row["ratio"], row["ratio_error"] = a / b, a / b * math.sqrt(max(variance, 0.0))
    return rows


def combined_ratio(rows: list[dict], low: float, high: float) -> dict:
    """Mean ratio over the bins that lie completely in [low, high], with the error from independent bins."""
    chosen = [r for r in rows if r["low"] >= low and r["high"] <= high and r.get("ratio") is not None]
    if not chosen:
        return {"range": [low, high], "bins": 0, "ratio": None, "ratio_error": None}
    return {"range": [low, high], "bins": len(chosen), "ratio": float(np.mean([r["ratio"] for r in chosen])),
            "ratio_error": math.sqrt(sum(r["ratio_error"] ** 2 for r in chosen)) / len(chosen)}


def pull_summary(pull, channel=None) -> dict:
    """Pull (value - truth) / sigma: mean, width (standard deviation, which few pulses can drive), width_68 (half the distance
    between the 16% and 84% quantiles), and the fractions within one and two sigma (0.683 and 0.954 for a Gaussian). The
    uncertainty of the first fraction counts channels as single trials when they are given; None for a single channel."""
    n = len(pull)
    if n < 2:
        return {"pulses": n, "mean": None, "width": None, "width_68": None, "within_1_sigma": None,
                "within_1_sigma_uncertainty": None, "within_2_sigma": None}
    inside = np.abs(pull) <= 1
    fraction = float(inside.mean())
    if channel is None:
        error = math.sqrt(fraction * (1 - fraction) / n)
    else:
        index = np.unique(channel, return_inverse=True)[1]
        excess = np.bincount(index, weights=inside - fraction)
        error = float(math.sqrt(excess @ excess * len(excess) / (len(excess) - 1)) / n) if len(excess) > 1 else None
    quarter = np.quantile(pull, [0.15865525, 0.84134475])
    return {"pulses": n, "mean": float(np.mean(pull)), "width": float(np.std(pull, ddof=1)),
            "width_68": float(quarter[1] - quarter[0]) / 2, "within_1_sigma": fraction, "within_1_sigma_uncertainty": error,
            "within_2_sigma": float(np.mean(np.abs(pull) <= 2))}


def pull_warnings(name: str, pull: dict) -> list[str]:
    """What the pulls of one target say against its sigma. A coverage counts as wrong when it differs from 0.683 by more than
    three of its uncertainties and by more than 0.02; a posterior that is not Gaussian can differ by less."""
    found = []
    for part, text in (("all", "of all pulses"), ("in_domain", "of the pulses inside the training domain"),
                       ("saturated", "of the saturated pulses")):
        fraction, error = (pull.get(part) or {}).get("within_1_sigma"), (pull.get(part) or {}).get("within_1_sigma_uncertainty")
        if error is not None and abs(fraction - 0.683) > max(3 * error, 0.02):
            found.append(f"{name}: {100 * fraction:.1f}% {text} lie within one predicted sigma, not 68.3%; "
                         + ("sigma is too small here" if fraction < 0.683 else "sigma is too large here, or the errors are not Gaussian"))
    outside, inside = pull.get("out_of_domain") or {}, pull.get("in_domain") or {}
    if outside.get("width") and inside.get("width") and pull["all"]["width"] > 1.2 * inside["width"]:
        found.append(f"{name}: a few pulses outside the training domain drive the pull width {pull['all']['width']:.3g}; "
                     f"without them it is {inside['width']:.3g}")
    return found


def _error_summary(error) -> dict | None:
    """RMS error with its uncertainty from the number of pulses (not of channels), and bias; None without pulses."""
    if not len(error):
        return None
    square = error ** 2
    rms = math.sqrt(square.mean())
    return {"rms_error": rms, "rms_error_uncertainty": float(square.std() / math.sqrt(len(error)) / (2 * rms)) if rms else 0.0,
            "bias": float(error.mean())}


def _channel_summary(error, channel) -> dict:
    """RMS error with every channel counted once, and its uncertainty from the differences between channels. With few
    channels this is much larger than the statistical error of the pulses; None for a single channel. It covers the choice
    of these channels, not that of the training channels, which needs repeated trainings."""
    square = np.array([np.mean(error[channel == c] ** 2) for c in np.unique(channel)])
    rms = math.sqrt(square.mean())
    spread = float(square.std(ddof=1) / math.sqrt(len(square)) / (2 * rms)) if len(square) > 1 else None
    return {"rms_error": rms, "uncertainty_between_channels": spread, "largest_rms_error": math.sqrt(square.max())}


def _fit_convergence(coarse: dict, fine: dict, truth: dict, names, delay_edges) -> dict:
    """{target: {part: [relative change of the RMS error with half the step, tolerance]}}. The tolerance is a third of the
    statistical error of that RMS error, so the numerical error of the reference stays invisible next to it. Without the
    pulses for which one of the two has no value."""
    out: dict = {}
    for name in names:
        square, half = (coarse[name] - truth[name]) ** 2, (fine[name] - truth[name]) ** 2
        parts = {"all": np.isfinite(square) & np.isfinite(half)}
        if delay_edges is not None:
            delay = truth["second_delay"]
            parts.update({f"second delay {a:g} to {b:g}": parts["all"] & (delay >= a) & (delay < b)
                          for a, b in zip(delay_edges[:-1], delay_edges[1:])})
        out[name] = {}
        for part, rows in parts.items():
            mean = half[rows].mean() if rows.sum() >= 30 else 0.0
            if mean > 0:
                out[name][part] = [float(abs(math.sqrt(square[rows].mean() / mean) - 1)),
                                   float(half[rows].std() / math.sqrt(rows.sum()) / (2 * mean) / 3)]
    return out


def _undetermined_delay(config: dict, values: dict, covariance, saturated) -> np.ndarray:
    """True where the fitted second pulse is too small to say anything about its delay: the best possible uncertainty,
    1 / (A sqrt(h'^T R^-1 h')) with h' the derivative of the unit pulse, is not below the standard deviation D / sqrt(12) of a
    flat delay in the range D. Always true for amplitude 0. Saturated samples do not count."""
    start, (low, high) = values.get("time", 0.0) + values["second_delay"], config["second_pulse"]["delay"]
    h = 1e-4 * config["pulse"]["period"]
    slope = (template(config["pulse"], start + h) - template(config["pulse"], start - h)) / (2 * h)
    information = np.zeros(len(slope))
    for rows, usable in _patterns(saturated, *slope.shape):
        part = slope[np.ix_(rows, usable)]
        information[rows] = np.sum(part * np.linalg.solve(covariance[np.ix_(usable, usable)], part.T).T, axis=1)
    return ~(np.abs(values["second_amplitude"]) * np.sqrt(information) * (high - low) > math.sqrt(12))


def _fitted(config: dict, waveforms, covariance, saturated, steps: int) -> tuple[dict, dict]:
    """({truth name: values}, {time: step}) of the template fit, bounded to the ranges of training."""
    pulse, second, jitter = config["pulse"], config["second_pulse"], config["time_jitter"]
    axes, bounds = {}, [config["amplitude"]]
    if jitter > 0:
        axes["time"] = np.linspace(-jitter, jitter, steps)
    if second:
        axes["second_delay"] = np.linspace(*second["delay"], steps)
        low, high = second["amplitude"]
        bounds.append([low, high] if second["probability"] == 1 else [min(low, 0.0), max(high, 0.0)])

    def design(points):
        start = points[:, 0] if jitter > 0 else np.zeros(len(points))
        return np.stack([template(pulse, start)] + ([template(pulse, start + points[:, -1])] if second else []), axis=2)

    found = template_fit(waveforms, design, list(axes.values()), covariance, bounds, saturated)
    values = {"amplitude": found["amplitudes"][:, 0], **{key: found["times"][:, i] for i, key in enumerate(axes)}}
    if second:
        values["second_amplitude"] = found["amplitudes"][:, 1]
    return values, {key: float(a[1] - a[0]) for key, a in axes.items()}


def classical_estimates(config: dict, sample: dict, pulses: dict, saturated) -> tuple[dict, dict]:
    """({name: {truth name: values}}, facts). The model of the pulses is that of training (shape, ranges, number of pulses);
    the noise covariance is that of the sample. The first entry is the reference of the comparison. A template fit that is
    not converged raises InputError; facts["fit"] has its steps and the change with half the step, whose result is used. An
    undetermined second_delay is NaN."""
    pulse, second = config["pulse"], config["second_pulse"]
    shape, x = template(pulse), pulses["waveforms"]
    covariance = noise_covariance(sample["noise"], pulse["samples"])
    facts = {"filter_sigma": optimal_filter(shape, covariance)[1]}
    if config["time_jitter"] > 0 or second:
        steps = config["fit_grid"]
        (coarse, step), (values, _) = (_fitted(config, x, covariance, saturated, n) for n in (steps, 2 * steps - 1))
        edges = np.linspace(*sample["second_pulse"]["delay"], 7) if sample["second_pulse"] else None
        names = [t for t in ("amplitude", "time", "second_amplitude", "second_delay") if t in config["targets"]]
        facts["fit"] = {"step": step}
        if second:
            for part in (coarse, values):
                unknown = _undetermined_delay(config, part, covariance, saturated)
                part["second_delay"] = np.where(unknown, np.nan, part["second_delay"])
            facts["fit"]["second_delay_undetermined"] = {"pulses": int(unknown.sum()), "share": float(unknown.mean())}
            if "second_delay" in names and "second_amplitude" not in names:  # a pulse that only one of the fits sees
                names.append("second_amplitude")
        facts["fit"].update({"change_with_half_the_step": _fit_convergence(coarse, values, pulses["truth"], names, edges)})
        for name, parts in facts["fit"]["change_with_half_the_step"].items():
            for part, (change, limit) in parts.items():
                if not change <= limit:
                    advice = "raise fit_grid"
                    if name.startswith("second") and saturated is not None and saturated.any():
                        advice = ("the unsaturated samples may not fix the second amplitude of some pulses, and then a finer scan does "
                                  "not help: use the target amplitude only")
                    raise InputError(f"the template fit is not converged with fit_grid {steps}, so it is no fair reference: half the "
                                     f"step changes the RMS error of {name} ({part}) by {change:.2%}, more than {limit:.2%}; "
                                     + advice)
        return {"template_fit": values}, facts
    value, error = filter_estimate(x, shape, covariance, saturated)
    out = {"optimal_filter_nominal_shape" if sample["channels"] else "optimal_filter": {"amplitude": value}}
    trained = noise_covariance(config["noise"], pulse["samples"])
    if not np.array_equal(trained, covariance):
        out["optimal_filter_training_noise"] = {"amplitude": filter_estimate(x, shape, trained, saturated)[0]}
        weights = optimal_filter(shape, trained)[0]
        facts["filter_training_noise_sigma"] = math.sqrt(weights @ covariance @ weights)
    if sample["channels"]:
        known = np.empty(len(x))
        for c, (gain, stretch) in enumerate(zip(pulses["constants"]["gain"], pulses["constants"]["stretch"])):
            rows = pulses["channel"] == c
            known[rows] = filter_estimate(x[rows], gain * template(pulse, 0.0, stretch), covariance,
                                          None if saturated is None else saturated[rows])[0]
        out["optimal_filter_known_channel"] = {"amplitude": known}
    elif (sample["saturation"] is None and not sample["second_pulse"] and not sample["time_jitter"]
          and sample["pulse"] == pulse and sample["amplitude"] == config["amplitude"]):
        out["posterior_mean"] = {"amplitude": posterior_mean_flat(value, error, *config["amplitude"])}
    return out, facts


def _edge_summary(truth, estimators: dict, low: float, high: float) -> dict:
    """Bias and spread of value - truth in the last sigma of the range at one edge."""
    rows = (truth >= low) & (truth <= high)
    return {"range": [low, high], "pulses": int(rows.sum()), "estimators": {
        name: {"bias": float(np.mean((v - truth)[rows])), "spread": float(np.std((v - truth)[rows], ddof=1))}
        for name, v in estimators.items()} if rows.sum() > 1 else None}


def compare(config: dict, sample: dict, pulses: dict, model, metadata: dict, classical=None) -> dict:
    """The report on one test sample: network and classical estimates on the same pulses. classical: the result of
    classical_estimates, if it is there already."""
    x, level, shift = pulses["waveforms"], sample["saturation"], pulses["truth"]
    found = estimate(model, metadata, x, saturation=level)
    classical, facts = classical or classical_estimates(config, sample, pulses, None if level is None else saturated_samples(x, level))
    reference_name = next(iter(classical))
    flagged = np.zeros(len(x), dtype=bool) if found["saturated"] is None else found["saturated"]
    channel, outside = pulses["channel"] if sample["channels"] else None, found["out_of_domain"]
    report = {"pulses": len(x), "reference": reference_name, **facts,
              "saturation_checked": found["saturated"] is not None, "saturated_pulses": int(flagged.sum()),
              "out_of_domain_fraction": None if outside is None else float(outside.mean()),
              "sigma_raised_fraction": float(found["sigma_raised"].any(axis=1).mean()), "warnings": [], "targets": {}}
    limits = {"amplitude": config["amplitude"], "time": [-config["time_jitter"], config["time_jitter"]]}
    if config["second_pulse"]:
        limits.update(second_amplitude=config["second_pulse"]["amplitude"], second_delay=config["second_pulse"]["delay"])
    for k, name in enumerate(config["targets"]):
        truth, value, sigma = shift[name], found["value"][:, k], found["sigma"][:, k]
        usable = np.all([np.isfinite(e[name]) for e in classical.values()], axis=0)  # the same pulses for all estimators
        pull = (value - truth) / sigma

        def pulls(rows):
            return pull_summary(pull[rows], None if channel is None else channel[rows])

        low, high = limits[name]
        part = {"without_classical_estimate": int((~usable).sum()),
                "outside_training_range": int(np.sum((truth < low) | (truth > high))),  # in the errors, in no bin below
                "pull": {"all": pulls(slice(None)), "not_saturated": pulls(~flagged), "saturated": pulls(flagged),
                         "in_domain": None if outside is None else pulls(~outside),
                         "out_of_domain": None if outside is None else pulls(outside)}}
        report["warnings"] += pull_warnings(name, part["pull"])
        kept, truth, value, sigma = flagged[usable], truth[usable], value[usable], sigma[usable]
        estimators = {"network": value, **{key: e[name][usable] for key, e in classical.items()}}

        def errors(rows):
            return {key: _error_summary((v - truth)[rows]) for key, v in estimators.items()}

        part["errors"] = errors(slice(None))
        if flagged.any():
            part["errors_saturated"], part["errors_not_saturated"] = errors(kept), errors(~kept)
        part["response"] = response_table(truth, value, estimators[reference_name], np.linspace(low, high, config["bins"] + 1),
                                          sigma)
        if name == "amplitude":
            margin = facts["filter_sigma"]
            part["interior"] = combined_ratio(part["response"], low + 3 * margin, high - 3 * margin)
            if "optimal_filter_known_channel" in estimators:
                known = response_table(truth, value, estimators["optimal_filter_known_channel"], np.linspace(low, high, config["bins"] + 1))
                part["interior_known_channel"] = combined_ratio(known, low + 3 * margin, high - 3 * margin)
            part["edges"] = {"lower": _edge_summary(truth, estimators, low, low + margin),
                             "upper": _edge_summary(truth, estimators, high - margin, high)}
        if sample["second_pulse"]:
            delay, edges = shift["second_delay"][usable], np.linspace(*sample["second_pulse"]["delay"], 7)
            part["by_second_delay"] = [
                {"low": float(a), "high": float(b), "pulses": int(rows.sum()), "errors": errors(rows)}
                for a, b in zip(edges[:-1], edges[1:]) for rows in [(delay >= a) & (delay < b)]]
        report["targets"][name] = part
    if sample["channels"]:
        trained, ours = config["channels"], sample["channels"]
        same = trained and all(trained[key] == ours[key] for key in ("set", "gain_spread", "stretch_spread"))
        common = min(trained["number"], ours["number"]) if same else 0  # with all their constants
        if common < ours["number"]:
            report["warnings"].append(f"{ours['number'] - common} of {ours['number']} channels were not in training: the predicted "
                                      "sigma does not contain the differences between channels; read the coverage")
        report["channels"] = {"number": ours["number"], "seen_in_training": common > 0, "number_seen_in_training": common,
                              "network": {name: _channel_summary(found["value"][:, k] - shift[name], pulses["channel"])
                                          for k, name in enumerate(config["targets"])}}
    return report


# ---------------------------------------------------------------- command line

def run_study(config: dict, seed: int, on_epoch=None) -> tuple[dict, dict, dict]:
    """(report, state, metadata): train on one configuration, test on its test samples. Every sample has its own random stream;
    validation has channels of its own. The classical estimates come first: without a fair reference nothing is trained."""
    sizes, channels, tests = config["training"], config["channels"], {}
    for i, (name, change) in enumerate(config["test_samples"].items()):
        sample = sample_config(config, name, change)
        pulses = generate_pulses(sample, config["test_pulses"], seed, (3, i + 1))
        cut = None if sample["saturation"] is None else saturated_samples(pulses["waveforms"], sample["saturation"])
        try:
            tests[name] = (sample, pulses, classical_estimates(config, sample, pulses, cut))
        except InputError as exc:
            raise InputError(f"test_samples.{name}: {exc}") from None
    others = {**config, "channels": {**channels, "set": VALIDATION_CHANNELS}} if channels else config
    parts = {"train": generate_pulses(config, sizes["pulses"], seed, (1,)),
             "validation": generate_pulses(others, sizes["validation_pulses"], seed, (2,))}

    def arrays(part):
        return part["waveforms"], np.stack([part["truth"][name] for name in config["targets"]], axis=1)

    model, state, metadata = train_regressor(
        arrays(parts["train"]), arrays(parts["validation"]), config["targets"], saturation=config["saturation"],
        network=config["network"], training=sizes, seed=seed, on_epoch=on_epoch,
        groups=parts["train"]["channel"].tolist() if channels else None, grouping_key="channel" if channels else "pulse")
    metadata["split_manifest"] = "none: training, validation and test pulses are generated from separate random streams" + (
        "; the channels of training, validation and test sets with another number are different" if channels else "")
    report = {"status_label": "synthetic", "seed": seed, "config": config,
              "training": {"best_epoch": state["best"]["epoch"] + 1, "validation_loss": state["best"]["value"],
                           "parameters": sum(p.numel() for p in model.parameters())},
              "samples": {}}
    for name, (sample, pulses, classical) in tests.items():
        report["samples"][name] = compare(config, sample, pulses, model, metadata, classical)
    return report, state, metadata


def _summary(report: dict) -> dict:
    out = {}
    for name, sample in report["samples"].items():
        out[name] = {key: sample[key] for key in ("reference", "saturation_checked", "saturated_pulses", "out_of_domain_fraction",
                                               "warnings")}
        for target, part in sample["targets"].items():
            out[name][target] = {"rms_error": {key: e["rms_error"] for key, e in part["errors"].items()},
                                 "within_1_sigma": {key: [p["within_1_sigma"], p["within_1_sigma_uncertainty"]]
                                                    for key, p in part["pull"].items() if p and p["pulses"] > 1},
                                 "pull_width_68": part["pull"]["all"]["width_68"], "pull_width": part["pull"]["all"]["width"]}
            for key, label in (("interior", sample["reference"]), ("interior_known_channel", "optimal_filter_known_channel")):
                if key in part:
                    out[name][target].setdefault("resolution_ratio_inside", {})[f"network / {label}"] = [
                        part[key]["ratio"], part[key]["ratio_error"]]
    return out


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "status_label": "synthetic", "error": message}))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _stop(status: str, message: str) -> int:
    print(json.dumps({"status": status, "status_label": "synthetic", "error": message}))
    print(f"{Path(__file__).name}: {message}", file=sys.stderr)
    return exit_code(status)


def _config_of(args) -> dict:
    if args.example:
        changes = copy.deepcopy(EXAMPLES[args.example])
    else:
        try:
            changes = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # ValueError: not JSON, or not UTF-8
            raise InputError(f"--config {args.config}: {exc}") from None
        if not isinstance(changes, dict):
            raise InputError(f"--config {args.config}: need a JSON object")
    if args.network:
        network = changes.get("network", {})
        changes["network"] = {**network, "kind": args.network} if isinstance(network, dict) else network
    return read_config(changes)


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__.split("\n")[0], allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--example", choices=sorted(EXAMPLES), help="a built-in configuration")
    source.add_argument("--config", help="JSON file with the entries that differ from the defaults (see --print-config)")
    parser.add_argument("--network", choices=("conv", "dense"), help="replaces network.kind of the configuration")
    parser.add_argument("--seed", type=int, default=0, help="seed of pulses, channels and training (default 0)")
    parser.add_argument("--threads", type=int, default=1, help="CPU threads of PyTorch (default 1)")
    parser.add_argument("--out-dir", help="new or empty folder for checkpoint.pt and report.json")
    parser.add_argument("--status", choices=("synthetic",), default="synthetic",
                        help="status label of the output; the pulses are generated, so there is no other")
    parser.add_argument("--print-config", action="store_true", help="print the complete configuration and stop")
    args = parser.parse_args(argv)
    try:
        config = _config_of(args)
        if args.print_config:
            print(json.dumps(config, indent=1))
            return 0
        _whole(args.seed, "--seed", 0, 2 ** 32 - 1)
        _whole(args.threads, "--threads", 1, 1024)
        if not args.out_dir:
            raise InputError("--out-dir is needed")
        out_dir = Path(args.out_dir)
        if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
            raise InputError(f"--out-dir {args.out_dir}: exists and is not an empty folder")
        if torch is None:
            return _stop("missing-dependency", "PyTorch is needed for training (pip install torch)")
        torch.set_num_threads(args.threads)
        out_dir.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        report, state, metadata = run_study(config, args.seed, lambda s, improved: print(
            f"epoch {s['epoch'] + 1}: validation loss {s['history'][-1]['val_gaussian_loss']:.5f}", file=sys.stderr))
    except (InputError, OSError) as exc:
        return _stop("rejected", str(exc))
    except FitError as exc:
        return _stop("failed", str(exc))
    except (MemoryError, RuntimeError) as exc:
        if isinstance(exc, RuntimeError) and "memory" not in str(exc):  # what PyTorch raises when memory is short
            raise
        return _stop("rejected", f"not enough memory for this configuration: {exc}")
    try:
        text = json.dumps(report, indent=1, allow_nan=False)
    except ValueError:
        return _stop("failed", "the trained network gives values that are not finite; lower the learning rate")
    try:
        save_checkpoint(out_dir / "checkpoint.pt", state, metadata, config)
        (out_dir / "report.json").write_text(text + "\n", encoding="utf-8")
    except (OSError, RuntimeError) as exc:  # RuntimeError: PyTorch's writer
        return _stop("failed", f"--out-dir {args.out_dir}: the results could not be written completely: {str(exc).splitlines()[0]}")
    print(json.dumps({"status": "ok", "status_label": "synthetic", "report": str(out_dir / "report.json"),
                      "checkpoint": str(out_dir / "checkpoint.pt"), "seconds": round(time.monotonic() - start, 1),
                      "samples": _summary(report)}, indent=1))
    return exit_code("ok")


if __name__ == "__main__":
    sys.exit(main())
