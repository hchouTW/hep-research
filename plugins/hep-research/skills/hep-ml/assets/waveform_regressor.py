#!/usr/bin/env python3
"""Regression of pulse parameters from sampled waveforms, with a predicted uncertainty and a fair reference (PyTorch).

A worked example on synthetic pulses. No number here belongs to a detector: pulse shape, noise, ranges and channels are
inputs, and a result says nothing about real pulses until it is repeated on them.

  generate_pulses     sampled pulses of known truth: shape (CR-(RC)^n or a table), correlated noise, time jitter, a second
                      pulse, saturation, channels with their own gain and shape
  optimal_filter, filter_estimate   weights R^-1 g / (g^T R^-1 g) and sigma; saturated samples are left out per pulse
  template_fit        bounded least squares with free time and an optional second pulse, by a scan of the times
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
Channels count as single trials: the result on held-out channels has the uncertainty of their number, not of the pulses.
How close the network comes to the ideal shrinkage at the edges depends on the number of training pulses.
A saturated pulse keeps its estimate and is flagged; without a saturation level nothing is checked, and the output says so.
The level is an upper one: change the sign of negative pulses first.

CLI: python3 waveform_regressor.py --example single-pulse --out-dir out/
     python3 waveform_regressor.py --example noise --print-config > my.json;  ... --config my.json --out-dir out/
Examples: single-pulse, saturation, two-pulses, noise (trained on white, tested on correlated noise), channels (held-out
channels next to those of training). It writes OUT/checkpoint.pt and OUT/report.json and prints a JSON summary, always
labelled synthetic. load_model of training_loop reads the checkpoint after `import waveform_regressor`; assets/inference.py
does not know this model class. Exit codes: 0 ok; 1 training gave no finite result; 2 bad input; 3 PyTorch missing.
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
    "fit_grid": 61,  # points of the time scan of the template fit, per free time
    "test_samples": {"nominal": {}},  # name -> changes of pulse, noise, amplitude, time_jitter, second_pulse, saturation, channels
}
OPTIONAL_SECTIONS = {"second_pulse": {"amplitude": [0.0, 20.0], "delay": [0.0, 6.0], "probability": 1.0},
                     "channels": {"number": 16, "gain_spread": 0.05, "stretch_spread": 0.1, "set": 0}}
GENERATOR_KEYS = ("pulse", "noise", "amplitude", "time_jitter", "second_pulse", "saturation", "channels")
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
    if above is not None and value <= above:
        raise InputError(f"{name}: must be above {above}, not {value!r}")
    return float(value)


def _whole(value, name, low) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise InputError(f"{name}: need a whole number of at least {low}, not {value!r}")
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
    return config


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
        if matrix.shape != (samples, samples) or not np.all(np.isfinite(matrix)):
            raise InputError(f"{name}.covariance: need {samples} x {samples} finite numbers")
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
    """Gain and time stretch of each channel, log-normal around 1. Another "set" gives other channels."""
    rng = np.random.default_rng([seed, 4, channels["set"] + 1])
    n = channels["number"]
    return {"gain": np.exp(channels["gain_spread"] * rng.standard_normal(n)),
            "stretch": np.exp(channels["stretch_spread"] * rng.standard_normal(n))}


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


def _bounded_minimum(fisher: np.ndarray, linear: np.ndarray, bounds) -> np.ndarray:
    """Minimum of a^T F a - 2 a^T b inside the bounds, for one or two amplitudes; linear [N, K]."""
    low, high = np.asarray(bounds, dtype=float).T
    if len(low) == 1:
        return np.clip(linear / fisher[0, 0], low, high) if fisher[0, 0] > 0 else np.full_like(linear, low[0])
    candidates = []
    for fixed, other in ((0, 1), (1, 0)):  # the minimum on each side of the rectangle
        for end in (low[fixed], high[fixed]):
            side = np.empty_like(linear)
            side[:, fixed] = end
            rest = linear[:, other] - fisher[fixed, other] * end
            side[:, other] = np.clip(rest / fisher[other, other], low[other], high[other]) if fisher[other, other] > 0 \
                else low[other]
            candidates.append(side)
    objective = [np.einsum("ni,ij,nj->n", a, fisher, a) - 2 * np.sum(a * linear, axis=1) for a in candidates]
    best = np.stack(candidates)[np.argmin(objective, axis=0), np.arange(len(linear))]
    if np.linalg.det(fisher) > 1e-12 * fisher[0, 0] * fisher[1, 1]:  # otherwise the minimum is reached on a side too
        inside = linear @ np.linalg.inv(fisher)
        free = np.all((inside >= low) & (inside <= high), axis=1)
        best[free] = inside[free]
    return best


def template_fit(waveforms, designs, covariance, bounds, saturated=None) -> dict:
    """Least squares with the noise covariance over a scan: designs [G, S, K] has the K <= 2 unit pulses for every point of
    the scan of the times; the amplitudes stay within bounds [[low, high], ...].

    Returns amplitudes [N, K], point [N] (index into the scan) and chi2 [N]. Saturated samples are left out; a pulse without
    any other sample gets NaN."""
    waveforms, designs = np.asarray(waveforms, dtype=float), np.asarray(designs, dtype=float)
    n, k = len(waveforms), designs.shape[2]
    if k > 2:
        raise InputError("template_fit handles one or two pulses")
    amplitudes, point, chi2 = np.full((n, k), np.nan), np.zeros(n, dtype=int), np.full(n, np.inf)
    for rows, usable in _patterns(saturated, *waveforms.shape):
        if not len(usable):
            continue
        whiten = np.linalg.inv(np.linalg.cholesky(covariance[np.ix_(usable, usable)]))
        measured = waveforms[np.ix_(rows, usable)] @ whiten.T
        total = np.sum(measured ** 2, axis=1)
        for g, design in enumerate(designs):
            columns = whiten @ design[usable]
            fisher, linear = columns.T @ columns, measured @ columns
            a = _bounded_minimum(fisher, linear, bounds)
            value = total + np.einsum("ni,ij,nj->n", a, fisher, a) - 2 * np.sum(a * linear, axis=1)
            better = value < chi2[rows]
            chi2[rows[better]], point[rows[better]], amplitudes[rows[better]] = value[better], g, a[better]
    return {"amplitudes": amplitudes, "point": point, "chi2": chi2}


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
    estimate. Returns (model, state of training_loop.fit, metadata for save_checkpoint)."""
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
    if np.any(y.std(axis=0) <= 1e-12 * np.maximum(np.abs(y.mean(axis=0)), 1.0)):
        raise InputError("a target is constant in the training sample")
    table, features = model_table(x, saturation)
    samples = x.shape[1]
    # one scale for all samples keeps the noise and its correlation as they are; centred samples put both edges of the
    # amplitude range at the same distance, so the network learns the shrinkage at the upper edge as well as at the lower
    centre, scale = x.mean(axis=0, dtype=float).tolist(), float(x.std(dtype=float))
    if not scale > 0:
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
    metadata = {
        "task": "regression", "model": model_config, "features": features, "units": {}, "labels": list(target_names),
        "preprocessing": [step], "training_domain": domain_record(x.astype(float), groups, 0.99, seed),
        "domain_features": features[:samples],
        "weights": {"source": "none", "negative_weight_treatment": "none-present", "used_in": []},
        "seeds": seeds, "precision": "fp32", "grouping_key": grouping_key,
        "split_manifest": "none: training and validation arrays were given by the caller", "split_manifest_sha256": "",
        "saturation_level": saturation, "output": "mean of each target, then log(sigma) of each target"}
    return model, state, metadata


def estimate(model, metadata: dict, waveforms, *, saturation=None, check_domain=True) -> dict:
    """Value and sigma [N, K] for waveforms [N, S], in the order metadata["labels"], and flags per pulse.

    saturated: a sample is at the level of training or, if training had none, at the one given here; None without a level.
    out_of_domain: the waveform is unlike those of training (check_surrogate_domain.DomainModel, which by construction
    flags about 1% of ordinary pulses); None when not checked. A flagged pulse keeps its estimate; its sigma is not tested."""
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
        status, _ = DomainModel.from_dict(metadata["training_domain"]["model"]).classify(waveforms)
        outside = np.array([s != "inside" for s in status], dtype=bool)
    return {"value": outputs[:, :k], "sigma": np.exp(outputs[:, k:]), "out_of_domain": outside,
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


def pull_summary(pull) -> dict:
    """Pull (value - truth) / sigma: mean, width (standard deviation), and the fractions within one and two sigma (0.683 and
    0.954 for a Gaussian)."""
    n = len(pull)
    if n < 2:
        return {"pulses": n, "mean": None, "width": None, "within_1_sigma": None, "within_2_sigma": None}
    size = np.abs(pull)
    return {"pulses": n, "mean": float(np.mean(pull)), "width": float(np.std(pull, ddof=1)),
            "within_1_sigma": float(np.mean(size <= 1)), "within_2_sigma": float(np.mean(size <= 2))}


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
    channels this is much larger than the statistical error of the pulses; None for a single channel."""
    square = np.array([np.mean(error[channel == c] ** 2) for c in np.unique(channel)])
    rms = math.sqrt(square.mean())
    spread = float(square.std(ddof=1) / math.sqrt(len(square)) / (2 * rms)) if len(square) > 1 else None
    return {"rms_error": rms, "uncertainty_between_channels": spread, "largest_rms_error": math.sqrt(square.max())}


def classical_estimates(config: dict, sample: dict, pulses: dict, saturated) -> tuple[dict, dict]:
    """({name: {truth name: values}}, facts). The model of the pulses is that of training (shape, ranges, number of pulses);
    the noise covariance is that of the sample. The first entry is the reference of the comparison."""
    pulse, second = config["pulse"], config["second_pulse"]
    shape, x = template(pulse), pulses["waveforms"]
    covariance = noise_covariance(sample["noise"], pulse["samples"])
    facts = {"filter_sigma": optimal_filter(shape, covariance)[1]}
    jitter, steps = config["time_jitter"], config["fit_grid"]
    if jitter > 0 or second:
        starts = np.linspace(-jitter, jitter, steps) if jitter > 0 else np.zeros(1)
        delays = np.linspace(*second["delay"], steps) if second else np.zeros(1)
        grid = np.array([(t, d) for t in starts for d in delays])
        columns, bounds = [template(pulse, grid[:, 0])], [config["amplitude"]]
        if second:
            columns.append(template(pulse, grid[:, 0] + grid[:, 1]))
            low, high = second["amplitude"]
            bounds.append([low, high] if second["probability"] == 1 else [min(low, 0.0), max(high, 0.0)])
        fitted = template_fit(x, np.stack(columns, axis=2), covariance, bounds, saturated)
        values = {"amplitude": fitted["amplitudes"][:, 0], "time": grid[fitted["point"], 0]}
        if second:
            values.update(second_amplitude=fitted["amplitudes"][:, 1], second_delay=grid[fitted["point"], 1])
        facts["scan_points"] = len(grid)
        return {"template_fit": values}, facts
    value, error = filter_estimate(x, shape, covariance, saturated)
    out = {"optimal_filter": {"amplitude": value}}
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


def compare(config: dict, sample: dict, pulses: dict, model, metadata: dict) -> dict:
    """The report on one test sample: network and classical estimates on the same pulses."""
    x, level, shift = pulses["waveforms"], sample["saturation"], pulses["truth"]
    found = estimate(model, metadata, x, saturation=level)
    classical, facts = classical_estimates(config, sample, pulses, None if level is None else saturated_samples(x, level))
    reference_name = next(iter(classical))
    flagged = np.zeros(len(x), dtype=bool) if found["saturated"] is None else found["saturated"]
    report = {"pulses": len(x), "reference": reference_name, **facts,
              "saturation_checked": found["saturated"] is not None, "saturated_pulses": int(flagged.sum()),
              "out_of_domain_fraction": None if found["out_of_domain"] is None else float(found["out_of_domain"].mean()),
              "targets": {}}
    limits = {"amplitude": config["amplitude"], "time": [-config["time_jitter"], config["time_jitter"]]}
    if config["second_pulse"]:
        limits.update(second_amplitude=config["second_pulse"]["amplitude"], second_delay=config["second_pulse"]["delay"])
    for k, name in enumerate(config["targets"]):
        truth, value, sigma = shift[name], found["value"][:, k], found["sigma"][:, k]
        usable = np.all([np.isfinite(e[name]) for e in classical.values()], axis=0)  # the same pulses for all estimators
        pull = (value - truth) / sigma
        low, high = limits[name]
        part = {"without_classical_estimate": int((~usable).sum()),
                "outside_training_range": int(np.sum((truth < low) | (truth > high))),  # in the errors, in no bin below
                "pull": {"all": pull_summary(pull), "not_saturated": pull_summary(pull[~flagged]),
                         "saturated": pull_summary(pull[flagged])}}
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
            part["edges"] = {"lower": _edge_summary(truth, estimators, low, low + margin),
                             "upper": _edge_summary(truth, estimators, high - margin, high)}
        if sample["second_pulse"]:
            delay, edges = shift["second_delay"][usable], np.linspace(*sample["second_pulse"]["delay"], 7)
            part["by_second_delay"] = [
                {"low": float(a), "high": float(b), "pulses": int(rows.sum()), "errors": errors(rows)}
                for a, b in zip(edges[:-1], edges[1:]) for rows in [(delay >= a) & (delay < b)]]
        report["targets"][name] = part
    if sample["channels"]:
        report["channels"] = {"number": sample["channels"]["number"], "seen_in_training": config["channels"] == sample["channels"],
                              "network": {name: _channel_summary(found["value"][:, k] - shift[name], pulses["channel"])
                                          for k, name in enumerate(config["targets"])}}
    return report


# ---------------------------------------------------------------- command line

def run_study(config: dict, seed: int, on_epoch=None) -> tuple[dict, dict, dict]:
    """(report, state, metadata): train on one configuration, test on its test samples. Every sample has its own random stream."""
    sizes = config["training"]
    parts = {name: generate_pulses(config, n, seed, stream)
             for name, n, stream in (("train", sizes["pulses"], (1,)), ("validation", sizes["validation_pulses"], (2,)))}

    def arrays(part):
        return part["waveforms"], np.stack([part["truth"][name] for name in config["targets"]], axis=1)

    model, state, metadata = train_regressor(
        arrays(parts["train"]), arrays(parts["validation"]), config["targets"], saturation=config["saturation"],
        network=config["network"], training=sizes, seed=seed, on_epoch=on_epoch)
    metadata["split_manifest"] = "none: training, validation and test pulses are generated from separate random streams"
    report = {"status_label": "synthetic", "seed": seed, "config": config,
              "training": {"best_epoch": state["best"]["epoch"] + 1, "validation_loss": state["best"]["value"],
                           "parameters": sum(p.numel() for p in model.parameters())},
              "samples": {}}
    for i, (name, change) in enumerate(config["test_samples"].items()):
        sample = sample_config(config, name, change)
        pulses = generate_pulses(sample, config["test_pulses"], seed, (3, i + 1))
        report["samples"][name] = compare(config, sample, pulses, model, metadata)
    return report, state, metadata


def _summary(report: dict) -> dict:
    out = {}
    for name, sample in report["samples"].items():
        out[name] = {key: sample[key] for key in ("reference", "saturation_checked", "saturated_pulses", "out_of_domain_fraction")}
        for target, part in sample["targets"].items():
            out[name][target] = {"rms_error": {key: e["rms_error"] for key, e in part["errors"].items()},
                                 "pull_width": part["pull"]["all"]["width"]}
            if "interior" in part:
                out[name][target]["resolution_ratio_inside"] = [part["interior"]["ratio"], part["interior"]["ratio_error"]]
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
        if args.seed < 0 or args.threads < 1:
            raise InputError("--seed must not be negative and --threads must be at least 1")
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
    try:
        text = json.dumps(report, indent=1, allow_nan=False)
    except ValueError:
        return _stop("failed", "the trained network gives values that are not finite; lower the learning rate")
    save_checkpoint(out_dir / "checkpoint.pt", state, metadata, config)
    (out_dir / "report.json").write_text(text + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "status_label": "synthetic", "report": str(out_dir / "report.json"),
                      "checkpoint": str(out_dir / "checkpoint.pt"), "seconds": round(time.monotonic() - start, 1),
                      "samples": _summary(report)}, indent=1))
    return exit_code("ok")


if __name__ == "__main__":
    sys.exit(main())
