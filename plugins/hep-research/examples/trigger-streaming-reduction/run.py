#!/usr/bin/env python3
"""Worked example: software reduction of a streaming readout, designed and measured on SYNTHETIC data.

SYNTHETIC; like a detector at an electron-ion collider in structure only. Every number is invented and represents no experiment.

The readout has no global trigger. A calorimeter channel that crosses its threshold sends its waveform (self-trigger). Software cuts the
stream into slices of 10 us and keeps a slice if one channel has enough online energy; the storage bandwidth limits what it can keep. A random
fraction of the slices is stored without reduction. The steps, in the order of main():
  1. size the unreduced fraction before the search (reference_sizing.py);
  2. choose the energy threshold and the stored content together, under the bandwidth budget of every intensity (trigger_selection_optimize.py);
  3. rates and bandwidths of the chosen design on slices that did not choose it, also with shifted conditions (trigger_rate.py);
  4. online energy in recorded and simulated slices (trigger_emulation_check.py);
  5. efficiency of the reduction from the unreduced fraction and from injected waveforms, compared with each other and with the truth;
  6. a burst of beam-background hits, flagged by the number of hits in a sliding window, with its rate of fake bursts (coincidence_logic.py).

Definition of the efficiency, the same for both methods. Population: signal clusters with an offline energy in one of the bins of ENERGY_EDGES,
with the spectrum inside the bin, the mixture of intensities and the occupancy that signal clusters have. Efficiency: the share of them that the
software reduction keeps. A cluster counts as kept only if its own channel passes the threshold. A cluster whose slice is kept because of another
channel counts as lost. The offline energy is the pulse height of the waveform; its own resolution is neglected.

What couples the two decisions: the number of background interactions in a slice (occupancy). They leave tails under the baseline samples, so
the online energy comes out too low. An unreduced sample that loses busy slices then gives a wrong efficiency.

Usage (from the plugin root): python3 examples/trigger-streaming-reduction/run.py [--out DIR]
Exit 0 when every check of the report passes, 1 otherwise. Needs NumPy and SciPy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.special import ndtr
from scipy.stats import norm, poisson

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
SCRIPTS = PLUGIN / "skills" / "hep-detector" / "scripts"
sys.path[:0] = [str(PLUGIN), str(SCRIPTS)]
from coincidence_logic import _count_distribution, burst_ends  # noqa: E402
from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.lineage import entries_digest  # noqa: E402
from core import repro  # noqa: E402
from core.stats.tail_estimation import clopper_pearson  # noqa: E402

# ---- the synthetic detector and beam

COLUMNS = ("low", "mid", "high")                         # beam intensity, one prescale column each
INTENSITY = {"low": (0.5, 1.5), "mid": (1.5, 2.5), "high": (2.5, 3.5)}      # arbitrary units
LIVE_TIME_S = 4.0e4                                      # per column; the readout has no dead time
SLICE_S = 1.0e-5
SLICE_RATE_HZ = 1.0 / SLICE_S
INTERACTIONS = np.array([2.0, 4.0, 6.0])                 # mean background interactions per slice: the occupancy
SIGNAL_RATE_HZ = np.array([20.0, 40.0, 60.0])            # signal clusters in the energy range of ENERGY_EDGES
SIGNAL_SHARE = SIGNAL_RATE_HZ / SIGNAL_RATE_HZ.sum()     # the columns have equal live times

ENERGY_EDGES = np.array([1.5, 1.66, 1.83, 2.03, 2.26, 2.53, 2.87, 3.30, 3.90, 4.95, 10.0])     # GeV, offline energy
SIGNAL_SLOPE_GEV = 1.5                                   # exponential spectra
CLUSTER_PROBABILITY = 0.1                                # that a background interaction leaves a cluster
CLUSTER_MINIMUM_GEV, CLUSTER_SLOPE_GEV = 0.5, 0.5

PULSE = np.array([0.0, 0.0, 0.0, 0.0, 0.3, 0.8, 1.0, 0.8, 0.55, 0.35, 0.2, 0.1])     # height at the 12 samples of a channel
BASELINE = np.array([1.0, 1.0, 1.0, 1.0] + [0.0] * 8)    # samples before the pulse
SAMPLE_NOISE_GEV = 0.2
TAIL_GEV = 0.06                                          # that one background interaction leaves under the baseline samples
FRONT_END_THRESHOLD_GEV = 0.6                            # on the sample at the peak
MASKED_SHARE = 0.02                                      # of the clusters lie in channels that the software masks

# ---- what the software computes, and what it stores

ENERGY_WEIGHTS = PULSE / (PULSE @ PULSE) - BASELINE / BASELINE.sum() * PULSE.sum() / (PULSE @ PULSE)      # pulse fit minus baseline
CONTENT = {"features": (3.0e3, 0.65), "regional": (6.0e3, 0.86), "full": (1.2e4, 0.95)}      # bytes, share identified offline
INTERACTION_BYTES = 40.0
UNREDUCED_BYTES = 4.0e4
STORAGE_LIMIT_BYTES_PER_S = 3.4e7
WRITE_LIMIT_HZ = 5.0e3                                   # slices per second that the storage accepts
HEADROOM = 0.2                                           # of the design
SEARCH_HEADROOM = 0.3                                    # of the search: room for the shifted conditions of VARIATIONS
THRESHOLDS_GEV = [round(1.2 + 0.05 * i, 2) for i in range(37)]
MINIMUM_EFFICIENCY = 0.55                                # target for the whole population, in every variation

# ---- the burst monitor

HITS = {1: 0.60, 2: 0.25, 3: 0.10, 4: 0.05}              # simultaneous hits of one background interaction, with their probabilities
WINDOW_S = 2.0e-5
BURST_MULTIPLICITY = 70                                  # hits in the window
CONTROL_MULTIPLICITY = 45                                # low enough to count fake bursts in the recorded stream
QUIET_STREAM_S = 1.0
BLOCK_S = 1.0e-3                                         # 50 windows: much longer than a clump of fake bursts
BURST_HITS, BURST_DECAY_S = 100, 5.0e-6                  # the planted burst of beam background
FAKE_BURST_LIMIT_HZ = 0.2
BURST_SLICES = 3                                         # a window of two slice lengths at a random phase touches three slices
BURST_BYTES = BURST_SLICES * UNREDUCED_BYTES

# ---- the two efficiency measurements

TARGET_SIGMA = 0.015                                     # per energy bin, for the worst case of an efficiency of one half
INJECTED_PER_BIN = 1200
SLICES, CLUSTERS = 200_000, 30_000                      # per intensity in the optimization and in the evaluation sample
CHECK_LEVEL = 0.01                                       # two-sided level of the bias check

SEEDS = {"optimization": 11, "evaluation": 12, "recorded": 13, "references": 14, "front_end": 15, "burst": 16}

VARIATIONS = {                                           # changes of the generator; must_hold
    "online_scale_up": ({"online_scale": 1.02}, True),
    "online_scale_down": ({"online_scale": 0.98}, True),
    "background_up": ({"interactions": 1.15}, True),
    "noise_up": ({"noise": 1.2}, True),
    "background_surge": ({"interactions": 1.6}, False)}


# ---- generating model

def waveforms(rng, energy, occupancy, noise: float = 1.0):
    """The samples of one channel: a pulse of this energy, the tails of the background interactions in the slice, and noise.
    Real clusters and injected pulses both come from here, so they see the same noise and the same occupancy."""
    electronics = rng.standard_normal((len(energy), len(PULSE)), dtype=np.float32) * SAMPLE_NOISE_GEV * noise
    return electronics + np.multiply.outer(energy, PULSE) + np.multiply.outer(occupancy, BASELINE) * TAIL_GEV


def online_energy(samples, scale: float = 1.0):
    return samples @ ENERGY_WEIGHTS * scale


def signal_energy(rng, low, high, size=None):
    """Exponential spectrum between low and high (numbers or arrays)."""
    first, last = np.exp(-low / SIGNAL_SLOPE_GEV), np.exp(-high / SIGNAL_SLOPE_GEV)
    return -SIGNAL_SLOPE_GEV * np.log(first - rng.random(size) * (first - last))


def signal_clusters(rng, column: int, size: int, *, online_scale=1.0, interactions=1.0, noise=1.0) -> dict:
    """Signal clusters of one intensity, as the software and the offline analysis see them."""
    energy = signal_energy(rng, ENERGY_EDGES[0], ENERGY_EDGES[-1], size)
    occupancy = rng.poisson(INTERACTIONS[column] * interactions, size)
    online = online_energy(waveforms(rng, energy, occupancy, noise), online_scale)
    online[rng.random(size) < MASKED_SHARE] = 0.0
    draw = rng.random(size)
    return {"online_energy": online, **{f"identified_{name}": (draw < share).astype(float) for name, (_, share) in CONTENT.items()}}


def random_slices(rng, column: int, size: int, *, online_scale=1.0, interactions=1.0, noise=1.0) -> dict:
    """Slices of one intensity taken at random (zero bias), with the online energy of their most energetic channel."""
    occupancy = rng.poisson(INTERACTIONS[column] * interactions, size)
    clusters = rng.binomial(occupancy, CLUSTER_PROBABILITY)
    largest = CLUSTER_MINIMUM_GEV - CLUSTER_SLOPE_GEV * np.log1p(-rng.random(size) ** (1.0 / np.maximum(clusters, 1)))
    energy = np.where(clusters > 0, largest, 0.0)
    signal = rng.random(size) < SIGNAL_RATE_HZ[column] * SLICE_S
    energy = np.where(signal, np.maximum(energy, signal_energy(rng, ENERGY_EDGES[0], ENERGY_EDGES[-1], size)), energy)
    online = online_energy(waveforms(rng, energy, occupancy, noise), online_scale)
    online[rng.random(size) < MASKED_SHARE] = 0.0
    return {"online_energy": online, "random_slice": np.ones(size), "unreduced_bytes": np.full(size, UNREDUCED_BYTES),
            **{f"bytes_{name}": content + INTERACTION_BYTES * occupancy for name, (content, _) in CONTENT.items()}}


# ---- truth

def true_efficiency(threshold: float, loss_per_interaction: float = 0.0):
    """Efficiency of the reduction in every energy bin, and the share of the clusters of each bin that is left.

    The online energy of a cluster is Gaussian for a given energy and occupancy, so only a sum over the occupancy and an integral over the
    spectrum in the bin remain. With loss_per_interaction the efficiency is that of an unreduced sample that loses a slice with n background
    interactions with the probability 1 - exp(-loss n): not the efficiency on the population, but the value that such a sample tends to."""
    width = SAMPLE_NOISE_GEV * np.sqrt(ENERGY_WEIGHTS @ ENERGY_WEIGHTS)
    counts = np.arange(60)
    probability = SIGNAL_SHARE @ poisson.pmf(counts, INTERACTIONS[:, None]) * np.exp(-loss_per_interaction * counts)
    pull = TAIL_GEV * (BASELINE @ ENERGY_WEIGHTS)        # of one interaction on the online energy, negative
    nodes, weights = np.polynomial.legendre.leggauss(40)
    low, high = ENERGY_EDGES[:-1, None], ENERGY_EDGES[1:, None]
    energy = 0.5 * (high + low) + 0.5 * (high - low) * nodes
    spectrum = weights * np.exp(-energy / SIGNAL_SLOPE_GEV)
    passing = ndtr((energy[..., None] + pull * counts - threshold) / width) @ (probability / probability.sum())
    return (1.0 - MASKED_SHARE) * (spectrum * passing).sum(axis=1) / spectrum.sum(axis=1), probability.sum()


def bin_shares():
    """Share of the signal clusters in every energy bin."""
    edges = np.exp(-ENERGY_EDGES / SIGNAL_SLOPE_GEV)
    return (edges[:-1] - edges[1:]) / (edges[0] - edges[-1])


# ---- the two efficiency measurements

def unreduced_counts(rng, threshold: float, prescale: int, loss_per_interaction: float = 0.0):
    """(kept by the reduction, all) signal clusters per energy bin in the unreduced slices, identified offline with the full waveforms. The
    slices are drawn at random, one in prescale, without a look at their content; nor does the identification depend on the reduction.
    loss_per_interaction plants the fault described in true_efficiency."""
    size = rng.poisson(SIGNAL_RATE_HZ.sum() * LIVE_TIME_S * CONTENT["full"][1] / prescale)
    column = rng.choice(len(COLUMNS), size, p=SIGNAL_SHARE)
    occupancy = rng.poisson(INTERACTIONS[column])
    stored = rng.random(size) < np.exp(-loss_per_interaction * occupancy)
    occupancy = occupancy[stored]
    energy = signal_energy(rng, ENERGY_EDGES[0], ENERGY_EDGES[-1], len(occupancy))
    return passed_and_all(rng, energy, occupancy, threshold)


def injected_counts(rng, threshold: float):
    """The same for pulses added to the waveforms of random slices. The slices are taken from the intensities in the proportion of the signal,
    and the energies follow the signal spectrum inside each bin: otherwise the two methods would measure two populations."""
    energy = signal_energy(rng, np.repeat(ENERGY_EDGES[:-1], INJECTED_PER_BIN), np.repeat(ENERGY_EDGES[1:], INJECTED_PER_BIN),
                           INJECTED_PER_BIN * (len(ENERGY_EDGES) - 1))
    column = rng.choice(len(COLUMNS), len(energy), p=SIGNAL_SHARE)
    return passed_and_all(rng, energy, rng.poisson(INTERACTIONS[column]), threshold)


def passed_and_all(rng, energy, occupancy, threshold: float):
    kept = (online_energy(waveforms(rng, energy, occupancy)) >= threshold) & (rng.random(len(energy)) >= MASKED_SHARE)
    return np.histogram(energy[kept], ENERGY_EDGES)[0], np.histogram(energy, ENERGY_EDGES)[0]


def bias_check(unreduced, injected) -> dict:
    """Compare the two efficiencies of the whole population: each is a sum over the bins with the shares of the signal as weights. A bin
    without a reference entry leaves the check without a result (nan), which counts as flagged."""
    (passed_u, all_u), (passed_i, all_i) = unreduced, injected
    with np.errstate(invalid="ignore", divide="ignore"):
        pooled = (passed_u + passed_i) / (all_u + all_i)
        difference = bin_shares() @ (passed_u / all_u - passed_i / all_i)
        uncertainty = np.sqrt(bin_shares() ** 2 @ (pooled * (1.0 - pooled) * (1.0 / all_u + 1.0 / all_i)))
    z = difference / uncertainty
    return {"difference": float(difference), "uncertainty": float(uncertainty), "z": float(z),
            "flagged": not abs(z) <= norm.isf(CHECK_LEVEL / 2.0)}


# ---- the design: the plugin's tools do the calculations

def tool(script: str, *arguments, accepted=(0,)) -> dict:
    """The JSON report of one of the plugin's scripts."""
    done = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *map(str, arguments)], capture_output=True, text=True, timeout=600)
    if done.returncode not in accepted:
        raise RuntimeError(f"{script} {arguments[0]} ended with {done.returncode}: {(done.stdout + done.stderr)[-2000:]}")
    return json.loads(done.stdout)


def tool_on_input(script: str, work: Path, name: str, document: dict, *arguments, accepted=(0,)) -> dict:
    path = work / f"{name}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return tool(script, "--input", path, *arguments, accepted=accepted)


def size_unreduced_fraction(work: Path) -> dict:
    """The largest integer prescale of the unreduced slices. The efficiency of every bin is taken as one half, the worst case, because the
    turn-on can lie in any bin before the threshold is chosen. The probes are clusters identified with the full waveforms, which these
    slices hold."""
    probes = SIGNAL_RATE_HZ.sum() * LIVE_TIME_S * CONTENT["full"][1]
    return tool_on_input("reference_sizing.py", work, "sizing", {
        "width": "standard-deviation", "weight_inflation": 1, "background": {"estimate": "none"},
        "columns": [{"column": "all", "prescale": "search"}],
        "bins": [{"bin": f"bin{i}", "efficiency": 0.5, "target_sigma": TARGET_SIGMA,
                  "columns": [{"column": "all", "signal_probes": float(probes * share)}]} for i, share in enumerate(bin_shares())]},
        "--status", "synthetic")


def write_samples(work: Path, role: str, *, tag: str = "", slices: int = SLICES, clusters: int = CLUSTERS, **shift) -> dict:
    """Random slices and signal clusters of every intensity in files; {kind: {column: file name}}."""
    rng = np.random.default_rng(SEEDS[role])
    names = {"rate": {}, "signal": {}}
    for i, column in enumerate(COLUMNS):
        for kind, make, size in (("rate", random_slices, slices), ("signal", signal_clusters, clusters)):
            names[kind][column] = f"{role}{tag}_{kind}_{column}.npz"
            np.savez(work / names[kind][column], event_number=np.arange(size) + 10_000_000 * (len(COLUMNS) * (kind == "rate") + i) + 100_000_000 * SEEDS[role],
                     **make(rng, i, size, **shift))
    return names


def search(work: Path, prescale: int, slices: int = SLICES) -> dict:
    """Threshold and stored content together: a lower threshold keeps more signal, a richer content identifies more of it, and both cost
    bandwidth. The unreduced slices are a fixed part of the menu."""
    samples = []
    for role in ("optimization", "evaluation"):
        for kind, names in write_samples(work, role, slices=slices).items():
            for column, name in names.items():
                extra = {"source_class": "zero-bias", "live_time_s": slices * SLICE_S} if kind == "rate" else {"process": "signal_cluster"}
                samples.append({"id": f"{role}_{kind}_{column}", "role": role, "kind": kind, "condition_bin": column, "origin": "synthetic",
                                "status": ["synthetic"], "weight_column": None, "file": name, **extra})
    return tool_on_input("trigger_selection_optimize.py", work, "search", {
        "problem_id": "streaming-reduction",
        "condition_bins": [{"id": c, "prescale_column": c, "wall_clock_s": LIVE_TIME_S} for c in COLUMNS],
        "prescale_columns": [{"id": c, "prescales": {"cluster_energy": 1, "unreduced_slices": prescale},
                              "budget": {"headroom": SEARCH_HEADROOM, "rate_hz": WRITE_LIMIT_HZ, "bandwidth_Bps": STORAGE_LIMIT_BYTES_PER_S}} for c in COLUMNS],
        "prescale_model": "independent-random", "dead_time": {"model": "none"},
        "streams": {"reduced": {"gene": "content", "cases": {name: {"column": f"bytes_{name}"} for name in CONTENT}},
                    "unreduced": {"bytes": UNREDUCED_BYTES}},
        "paths": [{"id": "cluster_energy", "streams": ["reduced"],
                   "logic": {"op": "threshold", "variable": "online_energy", "comparison": ">=", "value": {"gene": "threshold_gev"}}},
                  {"id": "unreduced_slices", "role": "unbiased", "streams": ["unreduced"],
                   "logic": {"op": "threshold", "variable": "random_slice", "comparison": ">=", "value": 1.0}}],
        "menu": ["cluster_energy"], "fixed_paths": ["unreduced_slices"],
        "offline": [{"id": "identification", "logic": {"op": "threshold", "comparison": ">=", "value": 0.5, "variable": {
            "gene": "content", "cases": {name: f"identified_{name}" for name in CONTENT}}}}],
        "search_space": [{"name": "threshold_gev", "type": "levels", "levels": THRESHOLDS_GEV},
                         {"name": "content", "type": "categorical", "options": list(CONTENT)}],
        "processes": [{"id": "signal_cluster", "kind": "signal", "rate_per_live_second": dict(zip(COLUMNS, SIGNAL_RATE_HZ.tolist()))}],
        "samples": samples, "event_key": ["event_number"], "objective": {"figure_of_merit": "efficiency-at-budget"},
        "selection_rule": {"rule": "best-figure-of-merit"},
        "search": {"method": "grid"}}, accepted=(0, 1, 3))


def judge(work: Path, name: str, threshold: float, content: str, prescale: int, *, slices: int = SLICES, **shift) -> dict:
    """The chosen design on the evaluation sample, nominal or shifted: rates and budgets of every intensity, and the signal efficiency."""
    files = write_samples(work, "evaluation", tag=f"_{name}", slices=slices, **shift)
    samples = []
    for column, file in files["rate"].items():
        with np.load(work / file) as slices_read:
            bits = {"cluster_energy": (slices_read["online_energy"] >= threshold).astype(int), "unreduced_slices": np.ones(slices, int),
                    "reduced_bytes": slices_read[f"bytes_{content}"]}
        np.savez(work / f"bits_{name}_{column}.npz", **bits)
        samples.append({"id": f"evaluation_{column}", "status": ["synthetic"], "source_class": "zero-bias", "live_time_s": slices * SLICE_S,
                        "weight_column": None, "recording": {"trigger": "random", "prescale": 1, "covers": "all"}, "file": f"bits_{name}_{column}.npz"})
    report = tool_on_input("trigger_rate.py", work, f"rates_{name}", {
        "table_id": f"streaming-reduction-{name}",
        "streams": {"reduced": {"column": "reduced_bytes"}, "unreduced": {"bytes": UNREDUCED_BYTES}},
        "stages": [{"id": "reduction", "budget": {"headroom": HEADROOM, "rate_hz": WRITE_LIMIT_HZ, "bandwidth_Bps": STORAGE_LIMIT_BYTES_PER_S},
                    "paths": [{"id": "cluster_energy", "streams": ["reduced"]}, {"id": "unreduced_slices", "streams": ["unreduced"]}]}],
        "samples": samples,
        "columns": [{"id": c, "prescales": {"cluster_energy": 1, "unreduced_slices": prescale}, "prescale_model": "independent-random",
                     "samples": [f"evaluation_{c}"]} for c in COLUMNS]}, accepted=(0, 1))
    efficiency, variance = 0.0, 0.0
    for share, file in zip(SIGNAL_SHARE, files["signal"].values()):
        with np.load(work / file) as clusters:
            kept = float((clusters["online_energy"] >= threshold).mean())
            efficiency, variance = efficiency + share * kept, variance + share ** 2 * kept * (1.0 - kept) / len(clusters["online_energy"])
    return {"report": report, "efficiency": float(efficiency), "efficiency_uncertainty": float(np.sqrt(variance))}


def compare_online_energy(work: Path, prescale: int, simulated: int = 100_000) -> dict:
    """Online energy of the signal clusters in the unreduced slices against an independent simulated sample. Both come from the same generator
    here, so agreement is expected. The scale shift of VARIATIONS is compared with the smallest distance that the test would flag."""
    rng = np.random.default_rng(SEEDS["recorded"])
    recorded = int(SIGNAL_RATE_HZ.sum() * LIVE_TIME_S * CONTENT["full"][1] / prescale)
    energies = {}
    for name, size in (("recorded", recorded), ("simulated", simulated)):
        counts = rng.multinomial(size, SIGNAL_SHARE)
        energies[name] = np.concatenate([signal_clusters(rng, i, n)["online_energy"] for i, n in enumerate(counts)])
        np.savez(work / f"online_{name}.npz", online_energy=energies[name])
    comparison = tool("trigger_emulation_check.py", "online-inputs", "--recorded", work / "online_recorded.npz", "--emulation", work / "online_simulated.npz",
                "--input", "online_energy", "--alpha", CHECK_LEVEL, "--data-source", "unbiased-stream", "--samples", "independent")["tests"][0]
    ordered, scale = np.sort(energies["simulated"]), VARIATIONS["online_scale_up"][0]["online_scale"]
    shift = np.abs(np.searchsorted(ordered, ordered / scale) - np.searchsorted(ordered, ordered)).max() / simulated
    return {**{key: comparison[key] for key in ("data_events", "emulation_events", "distance", "p_value", "critical_distance", "flagged")},
            "distance_from_a_scale_shift": {"online_scale": scale, "distance": float(shift)}}


def compare_decisions(work: Path, threshold: float) -> dict:
    """The decision of the online software against an emulation that works with energies rounded to 1/64 GeV, slice by slice."""
    with np.load(work / f"evaluation_rate_{COLUMNS[-1]}.npz") as slices:
        energy, number = slices["online_energy"], slices["event_number"]
    for name, value in (("recorded", energy), ("emulated", np.round(energy * 64.0) / 64.0)):
        np.savez(work / f"decisions_{name}.npz", run=np.ones(len(number), int), event=number, cluster_energy=(value >= threshold).astype(int))
    report = tool("trigger_emulation_check.py", "bits", "--recorded", work / "decisions_recorded.npz", "--emulation", work / "decisions_emulated.npz",
                  "--key", "run", "--key", "event")
    return report["contract"]["online_inputs"]["emulator_agreement"][0]


# ---- the burst monitor

def fake_burst_rate(rate_hz: float, shares: dict, multiplicity: int, *options, **more) -> dict:
    """Rate at which the number of hits in a sliding window rises to the multiplicity without a burst, from the scan statistics of clustered hits."""
    settings = {"window_s": WINDOW_S, "minimum_multiplicity": multiplicity, "window_type": "sliding", "burst_counting": "up-crossing",
                "background_model": "clusters", "background_rate_hz": rate_hz, "cluster_sizes": list(shares), "cluster_probabilities": list(shares.values()),
                **more}
    return tool("coincidence_logic.py", "burst", "--status", "synthetic", *options,
                *(token for key, value in settings.items() for token in ("--set", f"{key}={json.dumps(value)}")))


def fake_rate_uncertainty(rate_hz: float, shares: dict, multiplicity: int, interactions: int) -> float:
    """Uncertainty of the fake rate from the measured shares of the hit numbers: the multinomial spread of the shares among this number of
    interactions, propagated linearly. The rate of the interactions is taken as known."""
    sizes, measured = np.array(list(shares)), np.array(list(shares.values()))

    def fake_rate(probabilities) -> float:
        window = _count_distribution(rate_hz * WINDOW_S, sizes, probabilities, multiplicity)
        return rate_hz * sum(p * window[multiplicity - size:multiplicity].sum() for p, size in zip(probabilities, sizes))
    step = 1.0e-4
    slopes = np.array([(fake_rate(measured + step * unit) - fake_rate(measured - step * unit)) / (2.0 * step) for unit in np.eye(len(sizes))])
    return float(np.sqrt(measured @ (slopes - measured @ slopes) ** 2 / interactions))


def counted_bursts(work: Path, name: str, times, live_time_s: float, multiplicity: int) -> dict:
    np.savez(work / f"{name}.npz", background_times_s=np.sort(times))
    settings = {"window_s": WINDOW_S, "minimum_multiplicity": multiplicity, "window_type": "sliding", "burst_counting": "up-crossing",
                "background_model": "recorded-times", "live_time_s": live_time_s}
    return tool("coincidence_logic.py", "burst", "--status", "synthetic", "--input", work / f"{name}.npz",       # 3: no burst, an upper limit
                *(token for key, value in settings.items() for token in ("--set", f"{key}={json.dumps(value)}")), accepted=(0, 3))["fake_burst_rate"]


def clumped_interval(times, live_time_s: float, multiplicity: int) -> dict:
    """Uncertainty of the number of fake bursts counted in a stream. A sliding window that is almost full crosses the multiplicity several times in
    a row, so the bursts come in clumps and a Poisson error is too small. The variance is taken from the counts in blocks of the stream."""
    blocks = round(live_time_s / BLOCK_S)
    counts = np.histogram(burst_ends(times, multiplicity, WINDOW_S, False), blocks, (0.0, live_time_s))[0]
    rate, uncertainty = counts.sum() / live_time_s, np.sqrt(blocks * counts.var(ddof=1)) / live_time_s
    reach = norm.isf(0.025) * uncertainty
    return {"uncertainty_hz": float(uncertainty), "variance_over_mean": float(counts.var(ddof=1) / counts.mean()), "block_s": BLOCK_S,
            "confidence_level": 0.95, "interval_hz": [float(rate - reach), float(rate + reach)], "interval_method": "normal, variance from blocks"}


def burst_monitor(work: Path) -> dict:
    """The number of hits per background interaction is measured on a quiet stretch of the stream, and the scan statistics use that distribution.
    Hits of one interaction are simultaneous: with the same hit rate but independent hits, the fake rate comes out far too low."""
    rng = np.random.default_rng(SEEDS["burst"])
    interactions = np.sort(rng.random(rng.poisson(INTERACTIONS[-1] * SLICE_RATE_HZ * QUIET_STREAM_S)) * QUIET_STREAM_S)
    hits = rng.choice(list(HITS), len(interactions), p=list(HITS.values()))
    quiet = np.repeat(interactions, hits)
    measured = {size: float((hits == size).mean()) for size in HITS}
    burst = 0.5 * QUIET_STREAM_S + rng.exponential(BURST_DECAY_S, BURST_HITS)
    near = quiet[np.abs(quiet - 0.5 * QUIET_STREAM_S) < 1.0e-3]
    mean_hits = float(hits.mean())
    with ThreadPoolExecutor(4) as pool:                  # the tool runs as a process of its own
        fakes = {column: pool.submit(fake_burst_rate, float(rate * SLICE_RATE_HZ), measured, BURST_MULTIPLICITY)
                 for column, rate in zip(COLUMNS, INTERACTIONS)}
        shifted = {name: {column: pool.submit(fake_burst_rate, float(rate * SLICE_RATE_HZ * shift["interactions"]), measured, BURST_MULTIPLICITY)
                          for column, rate in zip(COLUMNS, INTERACTIONS)} for name, (shift, _) in VARIATIONS.items() if "interactions" in shift}
        independent = pool.submit(fake_burst_rate, float(INTERACTIONS[-1] * SLICE_RATE_HZ * mean_hits), {1: 1.0}, BURST_MULTIPLICITY)
        control = pool.submit(fake_burst_rate, float(INTERACTIONS[-1] * SLICE_RATE_HZ), measured, CONTROL_MULTIPLICITY)
        efficiency = pool.submit(fake_burst_rate, float(INTERACTIONS[-1] * SLICE_RATE_HZ), measured, BURST_MULTIPLICITY, "--toys", 4000,
                                 expected_signal_hits=[60, 80, 100], signal_time_profile={"shape": "exponential", "decay_time_s": BURST_DECAY_S})
        counted = pool.submit(counted_bursts, work, "quiet_stream", quiet, QUIET_STREAM_S, CONTROL_MULTIPLICITY)
        without = pool.submit(counted_bursts, work, "stretch_without_burst", near, 2.0e-3, BURST_MULTIPLICITY)
        planted = pool.submit(counted_bursts, work, "stretch_with_burst", np.concatenate([near, burst]), 2.0e-3, BURST_MULTIPLICITY)
    rate = {column: job.result()["fake_burst_rate"]["rate_hz"] for column, job in fakes.items()}

    def uncertainties(factor: float) -> dict:
        return {column: fake_rate_uncertainty(float(mean * SLICE_RATE_HZ * factor), measured, BURST_MULTIPLICITY, len(interactions))
                for column, mean in zip(COLUMNS, INTERACTIONS)}
    return {"window_s": WINDOW_S, "multiplicity": BURST_MULTIPLICITY, "limit_hz": FAKE_BURST_LIMIT_HZ, "headroom": HEADROOM,
            "measured_hits_per_interaction": {str(size): share for size, share in measured.items()},
            "variance_over_mean_of_window_count": float((hits.astype(float) ** 2).mean() / mean_hits),
            "fake_rate_hz": rate, "fake_rate_hz_shifted": {name: {c: job.result()["fake_burst_rate"]["rate_hz"] for c, job in jobs.items()}
                                                            for name, jobs in shifted.items()},
            "fake_rate_uncertainty_hz": uncertainties(1.0),
            "fake_rate_uncertainty_hz_shifted": {name: uncertainties(VARIATIONS[name][0]["interactions"]) for name in shifted},
            "fake_rate_hz_if_hits_were_independent": independent.result()["fake_burst_rate"]["rate_hz"],
            "control": {"multiplicity": CONTROL_MULTIPLICITY, "predicted_hz": control.result()["fake_burst_rate"]["rate_hz"],
                        "counted": {**counted.result(), **clumped_interval(quiet, QUIET_STREAM_S, CONTROL_MULTIPLICITY)}},
            "burst_efficiency": efficiency.result()["efficiency"]["points"],
            "planted_burst": {"hits": BURST_HITS, "found_without_it": without.result()["bursts"], "found_with_it": planted.result()["bursts"]}}


# ---- efficiencies of the chosen design

def intervals(passed, total) -> list:
    return [list(clopper_pearson(int(k), int(n))) for k, n in zip(passed, total)]


def measure_efficiency(threshold: float, prescale: int) -> dict:
    """One set of references: both efficiencies per energy bin with 68.27 % Clopper-Pearson intervals, beside the truth, and the bias check."""
    rng = np.random.default_rng(SEEDS["references"])
    truth, _ = true_efficiency(threshold)
    unreduced, injected = unreduced_counts(rng, threshold, prescale), injected_counts(rng, threshold)
    result = {"energy_edges_gev": ENERGY_EDGES.tolist(), "truth": truth.tolist(), "truth_population": float(bin_shares() @ truth)}
    for name, (passed, total) in (("unreduced", unreduced), ("injected", injected)):
        result[name] = {"passed": passed.tolist(), "total": total.tolist(), "efficiency": (passed / total).tolist(), "interval": intervals(passed, total),
                        "pull": ((passed / total - truth) / np.sqrt(truth * (1.0 - truth) / total)).tolist()}
    return {**result, "bias_check": bias_check(unreduced, injected)}


def front_end_efficiency() -> dict:
    """Pulses injected at the front end around the threshold of the channel. A cluster below it leaves no hit in the
    reduced stream. In the unreduced slices all channels are read out, but the comparison there starts at the lowest analysis energy, so the loss
    around the threshold is measured by injection. In the analysis population it is negligible."""
    rng = np.random.default_rng(SEEDS["front_end"])
    energies, injected, peak = [0.3, 0.45, 0.6, 0.75, 0.9, 1.2, float(ENERGY_EDGES[0])], 2000, int(PULSE.argmax())
    fired = [int((waveforms(rng, np.full(injected, energy), np.zeros(injected))[:, peak] >= FRONT_END_THRESHOLD_GEV).sum()) for energy in energies]
    return {"energy_gev": energies, "injected": injected, "fired": fired, "interval": intervals(fired, [injected] * len(fired)),
            "truth": ndtr((np.array(energies) - FRONT_END_THRESHOLD_GEV) / SAMPLE_NOISE_GEV).tolist()}


# ---- the whole study

def rate_row(column: dict) -> dict:
    """Rate, bandwidth and the shares of both streams of one intensity, from the report of trigger_rate.py."""
    stage = column["stages"][0]
    return {"rate_hz": stage["or_rate_hz"], "rate_uncertainty_hz": stage["or_rate_uncertainty_hz"], "bandwidth_Bps": stage["bandwidth_Bps"],
            "bandwidth_uncertainty_Bps": stage["bandwidth_uncertainty_Bps"],
            "stream_bandwidth_Bps": {name: row["bandwidth_Bps"] for name, row in stage["streams"].items()},
            "budgets_hold": all(row["holds"] is True for row in stage["budget"].values())}


def study(work: Path) -> dict:
    sizing = size_unreduced_fraction(work)
    prescale = sizing["largest_prescale"]
    found = search(work, prescale)
    chosen, evaluation = found["chosen"]["design"], found["chosen"]["evaluation"]
    threshold, content = chosen["threshold_gev"], chosen["content"]
    burst = burst_monitor(work)
    allowed_fakes = FAKE_BURST_LIMIT_HZ * (1.0 - HEADROOM)
    conditions = {}
    for name, (shift, must_hold) in {"nominal": ({}, True), **VARIATIONS}.items():
        judged = judge(work, name, threshold, content, prescale, **shift)
        columns = {column["column"]: rate_row(column) for column in judged["report"]["columns"]}
        for column, row in columns.items():
            row["fake_burst_rate_hz"] = burst["fake_rate_hz_shifted"].get(name, burst["fake_rate_hz"])[column]
            row["fake_burst_rate_uncertainty_hz"] = burst["fake_rate_uncertainty_hz_shifted"].get(name, burst["fake_rate_uncertainty_hz"])[column]
            row["fake_burst_limit_holds"] = row["fake_burst_rate_hz"] <= allowed_fakes
        holds = all(row["budgets_hold"] and row["fake_burst_limit_holds"] for row in columns.values()) and judged["efficiency"] >= MINIMUM_EFFICIENCY
        conditions[name] = {"shift": shift, "must_hold": must_hold, "holds": holds, "columns": columns, "efficiency": judged["efficiency"],
                            "efficiency_uncertainty": judged["efficiency_uncertainty"]}
        if name == "nominal":
            rate_table = judged["report"]["rate_table"]
    efficiency = measure_efficiency(threshold, prescale)
    probes = SIGNAL_RATE_HZ.sum() * LIVE_TIME_S * CONTENT["full"][1] * bin_shares() / prescale
    truth = np.array(efficiency["truth"])
    summary = {
        "example": "trigger-streaming-reduction", "status": ["synthetic"],
        "sizing": {"target_sigma": TARGET_SIGMA, "prescale": prescale, "unreduced_fraction": 1.0 / prescale,
                   "smallest_fraction": sizing["smallest_unreduced_fraction"],
                   "expected_probes": probes.tolist(), "predicted_sigma": np.sqrt(truth * (1.0 - truth) / probes).tolist(),
                   "trigger_design_sizing": sizing["trigger_design_sizing"]},
        "search": {"evaluations": found["search"]["evaluations"], "feasible": found["search"]["feasible_candidates"], "chosen": chosen,
                   "figure_of_merit": found["figure_of_merit"], "optimization_value": found["chosen"]["optimization"]["figure_of_merit"],
                   "evaluation_value": evaluation["figure_of_merit"], "evaluation_uncertainty": evaluation["figure_of_merit_uncertainty"],
                   "optimism": {key: found["optimism"][key] for key in ("value", "uncertainty")}, "flatness": found["flatness"],
                   "feasible_on_evaluation": found["feasible"],
                   "front": [{**row["design"], "figure_of_merit": row["figure_of_merit"], "use": row["use"]} for row in found["front"]]},
        "conditions": conditions, "rate_table": rate_table, "online_inputs": compare_online_energy(work, prescale),
        "emulator": compare_decisions(work, threshold), "efficiency": efficiency,
        "front_end": front_end_efficiency(), "burst": burst}
    summary["checks"] = checks(summary)
    return summary


def checks(summary: dict) -> dict:
    truth, sizing, burst = np.array(summary["efficiency"]["truth"]), summary["sizing"], summary["burst"]
    probes = np.minimum(np.array(sizing["expected_probes"]), INJECTED_PER_BIN)
    low, high = burst["control"]["counted"]["interval_hz"]
    return {
        "unreduced fraction meets the target width in every bin": bool(max(sizing["predicted_sigma"]) <= TARGET_SIGMA),
        "every efficiency bin expects at least 10 passing and 10 failing clusters": bool((probes * np.minimum(truth, 1.0 - truth)).min() >= 10.0),
        "the chosen design is feasible on the evaluation sample": summary["search"]["feasible_on_evaluation"] is True,
        "every budget and target holds in the nominal conditions and in every variation that must hold":
            all(row["holds"] for row in summary["conditions"].values() if row["must_hold"]),
        "the bias check does not flag the two references": not summary["efficiency"]["bias_check"]["flagged"],
        "the rate of fake bursts counted in the stream agrees with the scan statistics": low <= burst["control"]["predicted_hz"] <= high,
        "the planted burst is found, and nothing without it": burst["planted_burst"]["found_without_it"] == 0 < burst["planted_burst"]["found_with_it"]}


# ---- the design as a trigger-design artifact, with its records

# Invented times in the order of the steps: the objective is registered before the search; the run ends after the last sample is opened.
DECIDED, FINISHED = "2026-12-27T08:00:00Z", "2026-12-27T13:00:00Z"
ANALYSIS = "synthetic-streaming-reduction"


def exposure_record() -> dict:
    releases = ("optimization-sample", "evaluation-sample", "reference-samples", "quiet-stream")
    return {"record_version": "1.0.0", "analysis": ANALYSIS, "previous_sha256": None,
            "source": {"snapshot_id": "SEEDS of run.py", "sha256": hashlib.sha256(json.dumps(SEEDS).encode()).hexdigest()},
            "entries": [{"seq": i, "release_id": release, "via": {"kind": "session", "id": "run.py"}, "seen": ["synthetic"],
                         "time": f"2026-12-27T{hour}:00:00Z",
                         "actor": "example script"} for i, (release, hour) in enumerate(zip(releases, ("07", "10", "11", "12")), start=1)]}


def objective_decision() -> dict:
    return {"record_version": "1.0.0", "decision_id": "objective", "analysis": ANALYSIS, "category": "selection",
            "decision": "largest share of the signal clusters kept and identified, with every budget held in every intensity",
            "actor": {"kind": "agent", "id": "example script"}, "time": DECIDED,
            "seen": {"through_seq": 1, "entries_sha256": entries_digest(exposure_record(), 1)}, "artifacts": []}


def envelope(kind: str, name: str, objective: str, created: str, skill: str, extension: dict) -> dict:
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": f"{ANALYSIS}-{name}", "artifact_type": kind, "objective": objective,
            "bindings": {"experiments": [], "theory": []}, "versions": {"plugin": version, "contracts": CONTRACTS_VERSION, "profiles": {}},
            "provenance": {"producer_skill": skill, "created": created, "evidence_ids": []}, "inputs": [], "outputs": [],
            "status": ["synthetic", "unvalidated"], "unresolved_inputs": [], "extension": extension}


def search_run(files: dict) -> dict:
    """The record of the whole run, because the summary that it hashes holds the results of every sample. The inputs are the files that describe
    the samples: the samples themselves are made from their seeds and not stored."""
    summary_file, samples = files["summary"], [files[name] for name in ("optimization_sample", "evaluation_sample", "reference_samples", "quiet_stream")]
    scripts = ("reference_sizing.py", "trigger_selection_optimize.py", "trigger_rate.py", "trigger_emulation_check.py", "coincidence_logic.py")
    purpose = "SYNTHETIC: grid search over the energy threshold and the stored content, and the study of the chosen design"
    return envelope("computational-run", "search", purpose, FINISHED, "hep-computing", {
        "input_manifest": [{"path": item["ref"], "sha256": item["sha256"]} for item in samples],
        "tools": [{"name": script, "version": CONTRACTS_VERSION} for script in scripts],
        "commands": ["python3 examples/trigger-streaming-reduction/run.py"], "environment": repro.environment(), "seeds": dict(SEEDS), "tolerances": {},
        "exit_status": 0, "output_hashes": {summary_file["ref"]: summary_file["sha256"]}})


def stage_rates(summary: dict, condition: str) -> list:
    """The rates of both stages in every intensity; the pattern tables only for the nominal condition."""
    tables = {entry["column"]: entry["table"] for entry in summary["rate_table"]["entries"]} if condition == "nominal" else {}
    columns = []
    for column, row in summary["conditions"][condition]["columns"].items():
        reduction = {"stage": "reduction", "or_rate_hz": row["rate_hz"], "or_rate_uncertainty_hz": row["rate_uncertainty_hz"],
                     "bandwidth_Bps": row["bandwidth_Bps"], "bandwidth_uncertainty_Bps": row["bandwidth_uncertainty_Bps"]}
        fakes, uncertainty = row["fake_burst_rate_hz"], row["fake_burst_rate_uncertainty_hz"]
        monitor = {"stage": "burst_monitor", "or_rate_hz": fakes, "or_rate_uncertainty_hz": uncertainty,
                   "bandwidth_Bps": fakes * BURST_BYTES, "bandwidth_uncertainty_Bps": uncertainty * BURST_BYTES}
        if tables:
            reduction["pattern_table"] = tables[column]
            monitor["pattern_table"] = {"prescale_state": "after-prescale", "patterns": [
                {"paths": ["beam_burst"], "rate_hz": fakes, "bandwidth_Bps": fakes * BURST_BYTES}]}
        columns.append({"column": column, "stages": [reduction, monitor]})
    return columns


def build_design(summary: dict, files: dict) -> dict:
    """The trigger-design of the study. files: {ref, sha256} of the summary, the samples, and the records."""
    source, efficiency, found, sizing = files["summary"], summary["efficiency"], summary["search"], summary["sizing"]
    check, burst, online, nominal = efficiency["bias_check"], summary["burst"], summary["online_inputs"], summary["conditions"]["nominal"]
    done = {"status": "done", "method": "unreduced slices against injected waveforms, whole population", "file": source,
            "samples": ["reference-samples"],
            "result": {"difference": check["difference"], "uncertainty": check["uncertainty"]}}
    control, shares = burst["control"], bin_shares()
    counted_over_predicted = {"result": control["counted"]["rate_hz"] / control["predicted_hz"],
                              "uncertainty": control["counted"]["uncertainty_hz"] / control["predicted_hz"]}
    relative_uncertainties = ", ".join(f"{100.0 * burst['fake_rate_uncertainty_hz'][c] / burst['fake_rate_hz'][c]:.1f} % ({c})" for c in COLUMNS)

    def measured(method: dict) -> dict:
        """Efficiency of the whole population: the bins with the shares of the signal as weights."""
        value, total = np.array(method["efficiency"]), np.array(method["total"])
        return {"value": float(shares @ value), "uncertainty": float(np.sqrt(shares ** 2 @ (value * (1.0 - value) / total))), "process": "signal_cluster"}
    intervals_of = {name: {"beam_intensity": {"low": low, "high": high}} for name, (low, high) in INTENSITY.items()}
    unreduced = {"kind": "random-trigger", "fraction": sizing["unreduced_fraction"], "sizing_plan": "cluster_unreduced"}
    injected_bins = [{"bin": f"bin{i}", "target_sigma": TARGET_SIGMA, "efficiency": 0.5, "signal_probes": INJECTED_PER_BIN}
                     for i in range(len(ENERGY_EDGES) - 1)]
    unreduced_sizing = {**sizing["trigger_design_sizing"], "samples": "not-applicable",
                        "notes": "calculated from the expected rate of the signal clusters; no sample was used"}
    unreduced_sizing.pop("prescale", None)
    unreduced_sizing["unreduced_fraction"] = sizing["unreduced_fraction"]
    extension = {
        "schema": "trigger-design/1", "mode": "new",
        "conditions": {"variables": [{"name": "beam_intensity", "unit": "arbitrary", "low": INTENSITY["low"][0], "high": INTENSITY["high"][1]}],
                       "bins": [{"id": name, "intervals": box, "wall_clock_s": LIVE_TIME_S} for name, box in intervals_of.items()]},
        "prescale_columns": [{"id": name, "intervals": box, "prescales": {"unreduced_slices": sizing["prescale"]}} for name, box in intervals_of.items()],
        "graph": {
            "stages": [
                {"id": "front_end", "kind": "front-end-self-trigger", "streaming": True, "after": [],
                 "budget": "not-applicable", "dead_time": {"model": "none"},
                 "unreduced_sample": unreduced, "notes": "every channel above its threshold is sent; in the unreduced slices all channels are read out"},
                {"id": "reduction", "kind": "software", "streaming": True, "after": ["front_end"], "dead_time": {"model": "none"},
                 "unreduced_sample": unreduced,
                 "budget": {"headroom": HEADROOM, "rate_hz": WRITE_LIMIT_HZ, "bandwidth_Bps": STORAGE_LIMIT_BYTES_PER_S},
                 "inputs": [{"name": "online energy of a channel", "kind": "object",
                             "online_resolution": "0.19 GeV, and -0.09 GeV per background interaction"}]},
                {"id": "burst_monitor", "kind": "filter", "after": ["front_end"], "dead_time": {"model": "none"},
                 "budget": {"headroom": HEADROOM, "rate_hz": FAKE_BURST_LIMIT_HZ, "bandwidth_Bps": FAKE_BURST_LIMIT_HZ * BURST_BYTES}}],
            "streams": [{"id": "reduced", "event_content": f"slice with the content '{found['chosen']['content']}' around the cluster",
                         "event_size_bytes": float(CONTENT[found["chosen"]["content"]][0] + INTERACTION_BYTES * (SIGNAL_SHARE @ INTERACTIONS))},
                        {"id": "unreduced", "event_content": "every waveform of the slice", "event_size_bytes": UNREDUCED_BYTES},
                        {"id": "bursts", "event_content": f"every waveform of the {BURST_SLICES} slices that the window touches", "event_size_bytes": BURST_BYTES}]},
        "paths": [
            {"id": "cluster_energy", "stage": "reduction", "class": "event", "role": "physics", "seeds": [], "streams": ["reduced"], "prescale": 1,
             "logic": {"op": "threshold", "variable": "online_energy", "comparison": ">=", "value": found["chosen"]["threshold_gev"], "unit": "GeV"},
             "probed_variables": ["online_energy"]},
            {"id": "unreduced_slices", "stage": "reduction", "class": "periodic-random", "role": "unbiased", "seeds": [], "streams": ["unreduced"],
             "prescale": sizing["prescale"], "logic": {"op": "random", "rate_hz": SLICE_RATE_HZ, "cut_variables": []}, "budget_share": 0.06},
            {"id": "beam_burst", "stage": "burst_monitor", "class": "time-window-multiplicity", "role": "monitoring", "seeds": [], "streams": ["bursts"],
             "prescale": 1,
             "logic": {"op": "window-multiplicity", "minimum_multiplicity": burst["multiplicity"], "window_s": burst["window_s"],
                       "cut_variables": ["hit_count"],
                       "accidentals": {"rate_hz": burst["fake_rate_hz"][COLUMNS[-1]], "treatment": "exact", "window_convention": "sliding-window",
                                       "window_s": burst["window_s"], "notes": "at the highest intensity"},
                       "channel_independence": {
                           "assumption": "background interactions are independent, their hits are not",
                           "test": {"method": "control-count", **counted_over_predicted, "file": source,
                                    "notes": f"in the quiet stream, at {control['multiplicity']} hits; the uncertainty includes that fake bursts come "
                                             "in clumps"}}},
             "notes": "flags beam background; the hits of one interaction are simultaneous, which the fake rate includes"}],
        "samples": [{"id": "optimization-sample", "origin": "synthetic", "roles": ["optimization"],
                     "file": files["optimization_sample"], "release_id": "optimization-sample"},
                    {"id": "evaluation-sample", "origin": "synthetic", "roles": ["rate", "evaluation"], "file": files["evaluation_sample"],
                     "release_id": "evaluation-sample"},
                    {"id": "reference-samples", "origin": "synthetic", "roles": ["online-input"], "file": files["reference_samples"],
                     "release_id": "reference-samples", "notes": "signal clusters in unreduced slices, and injected waveforms"},
                    {"id": "quiet-stream", "origin": "synthetic", "roles": ["rate"], "file": files["quiet_stream"], "release_id": "quiet-stream",
                     "notes": "hits per background interaction and control count, for the rates of the burst monitor"}],
        "rate_estimate": {"source_class": "zero-bias", "samples": ["evaluation-sample", "quiet-stream"],
                          "extrapolation": {
                              "form": "reduction: none, measured in every column; burst_monitor: calculated for every column from the hits per interaction "
                                      f"measured in the column {COLUMNS[-1]}",
                              "relative_uncertainty": 0.0,
                              "notes": "0: nothing is added to the uncertainties of the rates in columns. Those of burst_monitor come from the measured "
                                       f"hits per interaction: {relative_uncertainties}. One measurement gives all of them, so they are correlated. The hits per "
                                       "interaction are taken as independent of the intensity, as in the generator. The rate of the background "
                                       "interactions is taken as known, and its uncertainty is not included: d ln(fake rate) / d ln(interaction rate) = 23.1 (low), "
                                       "22.6 (mid), 21.1 (high)"},
                          "columns": stage_rates(summary, "nominal")},
        "efficiency_plan": [
            {"id": "cluster_unreduced", "path": "cluster_energy", "method": "unbiased-stream", "reference_path": "unreduced_slices",
             "both_fired_rule": "counted once, in the unreduced sample", "bias_check": done, "sizing": unreduced_sizing,
             "result": measured(efficiency["unreduced"])},
            {"id": "cluster_injection", "path": "cluster_energy", "method": "waveform-injection", "bias_check": done,
             "result": measured(efficiency["injected"]),
             "injection": {"what": "pulse with the signal spectrum inside each energy bin",
                           "where": "waveforms of random slices, in the proportion of the signal",
                           "rate_hz": INJECTED_PER_BIN * (len(ENERGY_EDGES) - 1) / (LIVE_TIME_S * len(COLUMNS))},
             "sizing": {"samples": "not-applicable", "prescale": 1, "weight_inflation": 1.0, "background_estimate": "none", "bins": injected_bins}}],
        "offline_binding": [
            {"id": "cluster_energy", "variable": "offline_energy", "unit": "GeV", "trigger_variables": ["online_energy"], "paths": ["cluster_energy"],
             "analysis_range": {"low": float(ENERGY_EDGES[0]), "high": float(ENERGY_EDGES[-1])},
             "cut": {"low": float(ENERGY_EDGES[0]), "high": float(ENERGY_EDGES[-1])},
             "turn_on_applied": True, "shape_uncertainty": check["uncertainty"] / efficiency["truth_population"], "object_multiplicity": 1,
             "notes": "the efficiency is applied in bins of the offline energy; the uncertainty is that of the comparison of both methods"}],
        "objective": {"family": "single-signal", "figure_of_merit": "efficiency-at-budget", "signals": [{"id": "signal_cluster", "weight": 1.0}],
                      "live_fraction": {"included": False, "notes": "no stage has dead time in this model"},
                      "registration": files["decision"]},
        "optimization": {
            "search_space": [{"name": "threshold_gev", "kind": "categorical", "values": [str(value) for value in THRESHOLDS_GEV]},
                             {"name": "content", "kind": "categorical", "values": list(CONTENT)}],
            "method": "grid", "evaluations": found["evaluations"], "optimization_samples": ["optimization-sample"], "evaluation_samples": ["evaluation-sample"],
            "search_run": files["search_run"], "pareto_file": source, "selection_rule": "largest figure of merit within every budget",
            "optimism": found["optimism"], "figure_of_merit_value": found["evaluation_value"],
            "figure_of_merit_uncertainty": found["evaluation_uncertainty"],
            "flatness": {"description": "smallest figure of merit one threshold step away, relative to the chosen design, on the evaluation sample",
                         "value": min(row["relative_figure"] for row in found["flatness"]["neighbours"])}},
        "online_inputs": {"data_model_agreement": [{"input": "online_energy", "sample": "reference-samples",
                                                    "statistic": "two-sample Kolmogorov-Smirnov distance",
                                                    "value": online["distance"],
                                                    "uncertainty": 0.26 * (1.0 / online["data_events"] + 1.0 / online["emulation_events"]) ** 0.5,
                                                    "file": source,
                                                    "notes": f"flagged from {online['critical_distance']:.3g}; uncertainty:"
                                                             "spread of the distance for equal distributions"}],
                          "emulator_agreement": [{"path": "cluster_energy", "agreeing_events": summary["emulator"]["agreeing_events"],
                                                  "events": summary["emulator"]["events"], "file": source}]},
        "robustness": [{"id": name, "description": ", ".join(f"{key} times {value}" for key, value in row["shift"].items()), "must_hold": row["must_hold"],
                        "columns": stage_rates(summary, name),
                        "targets": [{"name": "efficiency of the reduction", "value": row["efficiency"], "minimum": MINIMUM_EFFICIENCY}]}
                       for name, row in summary["conditions"].items() if name != "nominal"],
        "exposure_record": files["exposure"], "notes": "SYNTHETIC; every number is invented"}
    return envelope("trigger-design", "design", "SYNTHETIC: software reduction of a streaming readout", FINISHED, "hep-measurement", extension)


def write_project(out: Path, summary: dict) -> dict:
    """The summary, the design and the records that it names: a project folder for contracts/trigger_design.py check."""
    def write(name: str, document: dict) -> dict:
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        content = (json.dumps(repro.maybe_round(document), indent=1) + "\n").encode("utf-8")
        path.write_bytes(content)
        return {"ref": name, "sha256": hashlib.sha256(content).hexdigest()}
    files = {"summary": write("summary.json", summary), "exposure": write("exposure.json", exposure_record()),
             "decision": write("objective_decision.json", objective_decision())}
    for role in ("optimization", "evaluation"):          # the samples are made again from their seed, not stored
        files[f"{role}_sample"] = write(f"{role}_sample.json", {
            "sample": f"{role}-sample", "status": ["synthetic"], "made_by": "write_samples in run.py", "seed": SEEDS[role], "slices_per_intensity": SLICES,
            "live_time_s_per_intensity": SLICES * SLICE_S, "signal_clusters_per_intensity": CLUSTERS})
    files["reference_samples"] = write("reference_samples.json", {
        "sample": "reference-samples", "status": ["synthetic"], "parts": [
            {"made_by": "compare_online_energy in run.py", "seed": SEEDS["recorded"], "unreduced_clusters": summary["online_inputs"]["data_events"]},
            {"made_by": "measure_efficiency in run.py", "seed": SEEDS["references"], "unreduced_clusters": sum(summary["efficiency"]["unreduced"]["total"]),
             "injected_waveforms": sum(summary["efficiency"]["injected"]["total"])}]})
    files["quiet_stream"] = write("quiet_stream.json", {
        "sample": "quiet-stream", "status": ["synthetic"], "made_by": "burst_monitor in run.py", "seed": SEEDS["burst"], "live_time_s": QUIET_STREAM_S,
        "intensity": COLUMNS[-1]})
    files["search_run"] = write("artifacts/search_run.json", search_run(files))
    return write("artifacts/trigger_design.json", build_design(summary, files))


def report_text(summary: dict) -> str:
    sizing, found, efficiency, burst = (summary[key] for key in ("sizing", "search", "efficiency", "burst"))
    chosen, check, online = found["chosen"], efficiency["bias_check"], summary["online_inputs"]
    neighbours = ", ".join(f"{row['gene']} {row['value']}: {row['relative_figure']:.3f}{'' if row['within_constraints'] else ' (over the search budget)'}"
                           for row in found["flatness"]["neighbours"])
    lines = [
        "# Streaming reduction: synthetic worked example", "",
        "SYNTHETIC: every number is invented and represents no experiment. Written by run.py.", "",
        f"Unreduced slices: one in {sizing['prescale']} (fraction {sizing['unreduced_fraction']:.5f}), "
        f"for a width of at most {sizing['target_sigma']} per energy bin.", "",
        f"Chosen design: online energy >= {chosen['threshold_gev']} GeV, stored content '{chosen['content']}'. "
        "Share of the signal clusters kept and identified: "
        f"{found['evaluation_value']:.4f} +- {found['evaluation_uncertainty']:.4f} on the evaluation sample.",
        f"Optimism (optimization minus evaluation sample): {found['optimism']['value']:.4f} +- {found['optimism']['uncertainty']:.4f}.",
        f"Flatness, figure of the neighbours relative to the chosen design: {neighbours}.", "",
        f"## Budgets, with a headroom of {HEADROOM:.0%}", "",
        f"Limits: {STORAGE_LIMIT_BYTES_PER_S / 1e6:.0f} MB/s, {WRITE_LIMIT_HZ:.0f} slices/s, {FAKE_BURST_LIMIT_HZ} fake bursts/s. "
        f"The search left {SEARCH_HEADROOM:.0%} free, "
        "as room for the variations.", "",
        "| Condition | Must hold | MB/s low, mid, high | Slices/s at high | Fake bursts/s at high | Efficiency | Holds |", "|---|---|---|---|---|---|---|"]
    for name, row in summary["conditions"].items():
        last = row["columns"][COLUMNS[-1]]
        bandwidths = ", ".join(f"{column['bandwidth_Bps'] / 1e6:.1f}" for column in row["columns"].values())
        lines.append(f"| {name} | {'yes' if row['must_hold'] else 'no'} | {bandwidths} | "
                     f"{last['rate_hz']:.0f} | {last['fake_burst_rate_hz']:.2g} | {row['efficiency']:.3f} | {'yes' if row['holds'] else 'NO'} |")
    lines += ["", f"Online energy, unreduced against simulated clusters: distance {online['distance']:.4f}, "
              f"flagged from {online['critical_distance']:.4f}. A scale shift of "
              f"{online['distance_from_a_scale_shift']['online_scale'] - 1:.0%} gives {online['distance_from_a_scale_shift']['distance']:.4f}.", "",
              "## Efficiency of the reduction", "", "| Offline energy (GeV) | Truth | Unreduced slices | Injected waveforms |", "|---|---|---|---|"]
    edges = efficiency["energy_edges_gev"]
    for i, truth in enumerate(efficiency["truth"]):
        cells = []
        for method in (efficiency["unreduced"], efficiency["injected"]):
            low, high = method["interval"][i]
            cells.append(f"{method['efficiency'][i]:.3f} [{low:.3f}, {high:.3f}]")
        lines.append(f"| {edges[i]:g} to {edges[i + 1]:g} | {truth:.3f} | {' | '.join(cells)} |")
    front = summary["front_end"]
    lines += ["", f"Bias check, unreduced minus injected, whole population: "
              f"{check['difference']:.4f} +- {check['uncertainty']:.4f} (z = {check['z']:.2f}).", "",
              "Threshold of the front end, by injection only: " +
              ", ".join(f"{k / front['injected']:.3f} at {e:g} GeV" for e, k in zip(front["energy_gev"], front["fired"])) + ".", "",
              "## Burst monitor", "",
              f"At least {burst['multiplicity']} hits in a sliding window of {burst['window_s'] * 1e6:.0f} us. "
              "Fake bursts per second at the highest intensity: "
              f"{burst['fake_rate_hz'][COLUMNS[-1]]:.5f} +- {burst['fake_rate_uncertainty_hz'][COLUMNS[-1]]:.5f}, "
              "from the measured hits, with the rate of the interactions taken as known; "
              f"with independent hits at the same hit rate it would be {burst['fake_rate_hz_if_hits_were_independent']:.2g}.",
              f"Control at {burst['control']['multiplicity']} hits: {burst['control']['predicted_hz']:.0f} per second predicted, "
              f"{burst['control']['counted']['rate_hz']:.0f} +- "
              f"{burst['control']['counted']['uncertainty_hz']:.0f} counted "
              f"(95 % interval {burst['control']['counted']['interval_hz'][0]:.0f} to {burst['control']['counted']['interval_hz'][1]:.0f}, "
              f"from blocks of {burst['control']['counted']['block_s'] * 1e3:.0f} ms; fake bursts come in clumps, and the variance is "
              f"{burst['control']['counted']['variance_over_mean']:.1f} times that of independent ones).",
              "Bursts found: " + ", ".join(f"{p['efficiency']:.3f} at {p['expected_signal_hits']:.0f} hits" for p in burst["burst_efficiency"]) + ".", "",
              "## Checks", "", "| Check | Result |", "|---|---|"]
    lines += [f"| {name} | {'pass' if passed else 'FAIL'} |" for name, passed in summary["checks"].items()]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--out", type=Path, default=HERE / "output")
    out = parser.parse_args(argv).out
    with repro.on(), tempfile.TemporaryDirectory() as work:
        summary = repro.round_floats(study(Path(work)))
        write_project(out, summary)
    (out / "report.md").write_text(report_text(summary), encoding="utf-8")
    passed = sum(summary["checks"].values())
    print(f"{passed} of {len(summary['checks'])} checks pass; {out}")
    return 0 if passed == len(summary["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
