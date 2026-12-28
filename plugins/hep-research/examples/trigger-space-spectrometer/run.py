#!/usr/bin/env python3
"""Trigger and offline selection of a space spectrometer along its orbit, on SYNTHETIC data.

SYNTHETIC and ILLUSTRATIVE: a spectrometer in low Earth orbit with four time-of-flight planes, an anticoincidence counter around the
aperture and a slow readout. Every number is invented; it describes no experiment. No profile is loaded.

The story, in the order of main():
1. Orbit. Ten bins of geomagnetic cutoff. The particle rate falls by a factor of several hundred from the lowest to the highest cutoff.
2. Coincidence and veto. Random and partial-track accidentals of 3 of 4 planes, inside and outside the validity range of the formula; the test
   that the planes are independent; the random and the self-inflicted veto loss.
3. Reference sizing: the prescales of the unbiased path and of the calorimeter path, bin by bin of the cutoff.
4. Search: online threshold, number of planes and offline cut together. Objective: the sum over orbit bins of efficiency x live fraction of the
   INPUT rate x signal rate x wall-clock time. Two wrong objectives run beside it: the efficiency alone, and the live fraction at the mean rate.
5. Rates and budgets of the chosen design, and its variations.
6. Closure: the efficiency from the unbiased path against the known truth, and against the calorimeter path (bias check).

The orbit is built so that the live-fraction terms do not cancel: the signal lies above every cutoff, so its rate is the same in every bin, and its
efficiency falls where the rate is high, because the anticoincidence counter is busier there.

7. The design as an artifact, with its decision record, exposure record and search run: a project that contracts/trigger_design.py check accepts.

Usage (from the plugin root): python3 examples/trigger-space-spectrometer/run.py [--out DIR] [--with-samples]
--with-samples also writes the event samples (8 MB) and the cut flow, which the project check reads and which are not committed.
Exit 0 when every criterion passes, 1 otherwise. Needs NumPy and SciPy. About 30 s.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy import integrate, stats

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[1]
sys.path.insert(0, str(PLUGIN))
from contracts.lineage import entries_digest, file_sha256  # noqa: E402
from core import repro  # noqa: E402
from core.stats.tail_estimation import clopper_pearson  # noqa: E402

TOOLS = PLUGIN / "skills" / "hep-detector" / "scripts"
LABEL = "SYNTHETIC and ILLUSTRATIVE: invented spectrometer, orbit and particles; describes no experiment"

# ---- 1. The orbit and the particles: the generating model.

CUTOFF_EDGES_GV = np.array([0.5, 1.0, 1.5, 2.5, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0])
BINS = len(CUTOFF_EDGES_GV) - 1
BIN_IDS = [f"cutoff_{c + 1:02d}" for c in range(BINS)]
COLUMNS = ("low_cutoff", "middle_cutoff", "high_cutoff")          # prescale columns
COLUMN_OF_BIN = np.array([0, 0, 0, 1, 1, 1, 2, 2, 2, 2])
TIME_SHARE = np.array([7, 7, 8, 9, 10, 11, 12, 12, 12, 12]) / 100.0
MISSION_S = 1.0e7
WALL_CLOCK_S = MISSION_S * TIME_SHARE

_cutoff = np.sqrt(CUTOFF_EDGES_GV[1:] * CUTOFF_EDGES_GV[:-1])
_transmitted = 1.0 / (1.0 + (_cutoff / 2.5) ** 3.0)               # share of the particle flux above the cutoff
CHARGE_ONE_HZ = 3.0e4 * _transmitted                              # crossing the aperture
SINGLES_HZ = 3.0 * CHARGE_ONE_HZ + 2.0e3                          # hits of one time-of-flight plane
SIDE_PAIR_HZ = 0.5 * CHARGE_ONE_HZ                                # side-going particles that cross exactly two planes
VETO_HZ = 3.0e5 * np.sqrt(_transmitted) + 2.0e4                   # random hits of the anticoincidence counter, mean in the bin
SIGNAL_HZ = np.full(BINS, 0.05)                                   # rare negative particles above every cutoff, per second of live time

PLANES, PLANE_EFFICIENCY = 4, 0.97
WINDOW_S, PAIR_SPREAD_S, VETO_WIDTH_S = 1.0e-7, 4.0e-9, 1.0e-6
DEAD_TIME_S = 3.0e-4                                              # non-paralyzable, after every accept
# Rate of the side_pair events (a side pair and another hit) in the generated samples. It counts a coincidence of two side pairs more than once: in the first
# bin it is 5 % above expected_accidentals() and 7 % above simulated hits, 0.05 % of the input rate. The samples are registered, so it stays.
ACCIDENTAL_HZ = 2 * SIDE_PAIR_HZ * SINGLES_HZ * (2 * WINDOW_S - PAIR_SPREAD_S)

# species: (rate, probability to fire the veto itself, probability of an online charge below 1.5, calorimeter probability)
CALORIMETER_SHARE, HELIUM_SHARE = 0.05, 0.05                       # of all particles; per charge-one particle
SPECIES = {
    "charge_one": (CHARGE_ONE_HZ, 0.02, 0.999, CALORIMETER_SHARE),
    "helium": (HELIUM_SHARE * CHARGE_ONE_HZ, 0.06, 0.006, CALORIMETER_SHARE),
    "heavy": (0.005 * CHARGE_ONE_HZ, 0.60, 0.0, CALORIMETER_SHARE),
    "side_pair": (ACCIDENTAL_HZ, 0.50, 0.999, 0.0)}
SIGNAL_SELF_VETO, SIGNAL_LOW_CHARGE = SPECIES["charge_one"][1:3]
# The online score of negative bending: exponential for everything but the signal. The offline score of the signal is a Gaussian, the online one
# adds the resolution of the fast bending estimate.
BACKGROUND_SCORE_SCALE, SIGNAL_SCORE_MEAN, SIGNAL_SCORE_WIDTH, ONLINE_RESOLUTION = 1.0, 4.0, 1.0, 0.15
PLATEAU_START = 0.4                                               # above the threshold; the curve is 0.996 there
OFFLINE_MARGIN = 0.5                                              # distance of an offline cut from the threshold that lies on the plateau

# Orbit position inside a bin: the hidden variable, uniform in [0, 1]. The veto counter is busier at its upper end.
VETO_LOW, VETO_HIGH = 0.2, 1.8                                    # veto rate over its mean at position 0 and 1

THRESHOLDS = [0.0, 1.25, 2.5, 3.75]
OFFLINE_CUTS = [t + OFFLINE_MARGIN for t in THRESHOLDS]
CHARGE_ONE_PRESCALES = (200, 50, 20)
RATE_BUDGET_HZ, BANDWIDTH_BUDGET_BYTES_PER_S, HEADROOM, MINIMUM_LIVE = 4.0e4, 1.0e8, 0.2, 0.1
SCIENCE_BYTES, MONITOR_BYTES = 2000, 1000
CHOSEN = {"threshold": 1.25, "planes": 3, "offline_cut": 1.75}    # the design that the binned objective takes from the true yields


def veto_survival(c=slice(None)):
    """Probability that no random veto hit kills an event, averaged over the orbit position of the bin."""
    low, high = (VETO_HZ[c] * VETO_WIDTH_S * x for x in (VETO_LOW, VETO_HIGH))
    return (np.exp(-low) - np.exp(-high)) / (high - low)


def plane_probability(count: int) -> float:
    return float(stats.binom.pmf(count, PLANES, PLANE_EFFICIENCY))


AT_LEAST_THREE = plane_probability(3) + plane_probability(4)


@functools.lru_cache
def signal_score_share(threshold: float, cut: float) -> float:
    """P(offline score >= cut and online score >= threshold) for the signal."""
    def density(x):
        return stats.norm.pdf(x, SIGNAL_SCORE_MEAN, SIGNAL_SCORE_WIDTH) * stats.norm.cdf((x - threshold) / ONLINE_RESOLUTION)
    return integrate.quad(density, cut, SIGNAL_SCORE_MEAN + 10 * SIGNAL_SCORE_WIDTH, epsabs=1e-12, epsrel=1e-10)[0]


def offline_score_share(cut: float) -> float:
    return float(stats.norm.sf(cut, SIGNAL_SCORE_MEAN, SIGNAL_SCORE_WIDTH))


def charge_one_efficiency():
    """Trigger condition of a charge-one particle that the offline selection keeps (three planes): no veto, online charge one."""
    return veto_survival() * (1 - SPECIES["charge_one"][1]) * SPECIES["charge_one"][2]


def negative_efficiency(design=CHOSEN):
    """The negative path for signal that the offline selection keeps (three planes, offline score above the cut)."""
    planes = 1.0 if design["planes"] == 3 else plane_probability(4) / AT_LEAST_THREE
    score = signal_score_share(design["threshold"], design["offline_cut"]) / offline_score_share(design["offline_cut"])
    return veto_survival() * (1 - SIGNAL_SELF_VETO) * SIGNAL_LOW_CHARGE * planes * score


def true_input_rate(design: dict, prescales: dict, survival=None):
    """Rate of all accepts before dead time, per bin: every kind of event with the probability that the independent prescales keep it. survival: of
    the random veto, by default the mean over the orbit positions of a bin."""
    total = np.zeros(BINS)
    above = float(np.exp(-design["threshold"] / BACKGROUND_SCORE_SCALE))
    survival = veto_survival() if survival is None else survival
    for name, (rate, self_veto, low_charge, calorimeter) in SPECIES.items():
        planes_share = {3: 1.0} if name == "side_pair" else {3: plane_probability(3), 4: plane_probability(4), 2: 1 - AT_LEAST_THREE}
        clear = survival * (1 - self_veto)
        for (planes, share), quiet, low, high_score, calo in itertools.product(planes_share.items(), *[(True, False)] * 4):
            weight = share * (clear if quiet else 1 - clear) * (low_charge if low else 1 - low_charge) * (above if high_score else 1 - above)
            weight = weight * (calorimeter if calo else 1 - calorimeter)
            fired = {"negative": planes >= design["planes"] and quiet and low and high_score, "charge_one": planes >= design["planes"] and quiet and low,
                     "high_charge": planes >= design["planes"] and not low, "unbiased": planes >= 3, "calorimeter": calo}
            lost = np.ones(BINS)
            for path, yes in fired.items():
                if yes:
                    lost = lost * (1 - 1 / np.array([prescales[column][path] for column in COLUMNS])[COLUMN_OF_BIN])
            total += rate * weight * (1 - lost)
    return total


def true_yields(design: dict, prescales: dict) -> dict:
    """The expected yield of a design under the three objectives, from the generating model."""
    rate = true_input_rate(design, prescales)
    kept = SIGNAL_HZ * WALL_CLOCK_S * AT_LEAST_THREE * offline_score_share(design["offline_cut"]) * negative_efficiency(design)
    live = 1 / (1 + rate * DEAD_TIME_S)
    return {"binned": float(kept @ live), "efficiency_only": float(kept.sum()), "mean_rate": float(kept.sum() / (1 + TIME_SHARE @ rate * DEAD_TIME_S)),
            "live_fraction": live, "input_rate_hz": rate, "kept_per_bin": kept}


def within_bin_term(design: dict, prescales: dict) -> float:
    """Yield with the live fraction and the efficiency at each orbit position, minus the yield with one of each per bin. Midpoints of 50 slices."""
    positions = (np.arange(50) + 0.5) / 50
    kept = true_yields(design, prescales)["kept_per_bin"] / veto_survival()
    total = 0.0
    for u in positions:
        survival = np.exp(-VETO_HZ * VETO_WIDTH_S * (VETO_LOW + (VETO_HIGH - VETO_LOW) * u))
        total += float((kept * survival / (1 + true_input_rate(design, prescales, survival) * DEAD_TIME_S)).sum()) / len(positions)
    return total - true_yields(design, prescales)["binned"]


# ---- Generated samples. Every row is one event; `weight_hz` is what it stands for.

COMMISSIONING_LIVE_S = 100.0
RATE_EVENTS_PER_BIN, SIGNAL_EVENTS_PER_BIN = 3000, 200


def plane_hits(rng, size):
    return rng.random((size, PLANES)) < PLANE_EFFICIENCY


def vetoed(rng, bins, self_veto):
    """Random veto hits at the orbit position of each event, or the particle fires the counter itself."""
    position = rng.random(len(bins))
    expected = VETO_HZ[bins] * VETO_WIDTH_S * (VETO_LOW + (VETO_HIGH - VETO_LOW) * position)
    return (rng.random(len(bins)) < -np.expm1(-expected)) | (rng.random(len(bins)) < self_veto)


def crossing_rate():
    return sum(rate for rate, *_ in SPECIES.values())


def commissioning_prescale():
    return np.maximum(1, np.rint(crossing_rate() * COMMISSIONING_LIVE_S / RATE_EVENTS_PER_BIN)).astype(int)


def rate_sample(rng, first_event: int) -> dict:
    """Commissioning data: every event with three planes or a calorimeter signal, one in commissioning_prescale() of them."""
    prescale = commissioning_prescale()
    rows = []
    for name, (rate, self_veto, low_charge, calorimeter) in SPECIES.items():
        bins = np.repeat(np.arange(BINS), rng.poisson(rate * COMMISSIONING_LIVE_S / prescale))
        hits = plane_hits(rng, len(bins))
        if name == "side_pair":                                   # two planes and a random hit in a third one: one plane is always silent
            hits = np.arange(PLANES) != rng.integers(PLANES, size=len(bins))[:, None]
        low = rng.random(len(bins)) < low_charge
        rows.append({"orbit_bin": bins, "hits": hits, "acc_fired": vetoed(rng, bins, self_veto),
                     "online_charge": np.where(low, 1.0, 2.0 if name != "heavy" else 8.0),
                     "online_score": rng.exponential(BACKGROUND_SCORE_SCALE, len(bins)), "calorimeter": rng.random(len(bins)) < calorimeter})
    table = {key: np.concatenate([row[key] for row in rows]) for key in rows[0]}
    recorded = (table["hits"].sum(axis=1) >= 3) | table["calorimeter"]
    table = {key: values[recorded] for key, values in table.items()}
    return finish(table, first_event, prescale[table["orbit_bin"]] / COMMISSIONING_LIVE_S, TIME_SHARE)


def signal_sample(rng, first_event: int) -> dict:
    """Simulated signal, equally many particles in every bin. The offline score exists for these events only: the background has no offline part here."""
    bins = np.repeat(np.arange(BINS), SIGNAL_EVENTS_PER_BIN)
    offline = rng.normal(SIGNAL_SCORE_MEAN, SIGNAL_SCORE_WIDTH, len(bins))
    table = {"orbit_bin": bins, "hits": plane_hits(rng, len(bins)), "acc_fired": vetoed(rng, bins, SIGNAL_SELF_VETO),
             "online_charge": np.where(rng.random(len(bins)) < SIGNAL_LOW_CHARGE, 1.0, 2.0),
             "online_score": offline + rng.normal(0, ONLINE_RESOLUTION, len(bins)), "calorimeter": rng.random(len(bins)) < CALORIMETER_SHARE,
             "offline_score": offline, "offline_score_less_margin": offline - OFFLINE_MARGIN}
    return finish(table, first_event, np.ones(len(bins)), SIGNAL_HZ * WALL_CLOCK_S)


def finish(table: dict, first_event: int, weight, orbit_weight) -> dict:
    """Plane columns, event numbers and both weights: per orbit bin, and for an orbit that is averaged into one bin."""
    hits = table.pop("hits")
    size = len(hits)
    columns = {f"tof_{i + 1}": hits[:, i].astype(np.int64) for i in range(PLANES)}
    columns.update({key: values.astype(np.int64) if values.dtype == bool else values for key, values in table.items()})
    columns.update(event=np.arange(first_event, first_event + size), planes_hit=hits.sum(axis=1), prescale_column=COLUMN_OF_BIN[table["orbit_bin"]],
                   cutoff_gv=_cutoff[table["orbit_bin"]], weight_hz=weight, averaged_weight_hz=weight * orbit_weight[table["orbit_bin"]])
    return columns


# ---- The tools of the plugin.

ONE_THREAD = dict.fromkeys(("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"), "1")


def tool(command: list, allowed=(0,)) -> dict:
    """The report of a tool. One thread for linear algebra: the last digits of a sum depend on their number, and hashes of unrounded numbers with them."""
    finished = subprocess.run([sys.executable, "-B", *map(str, command)], capture_output=True, text=True, timeout=600, env={**os.environ, **ONE_THREAD})
    if finished.returncode not in allowed:
        raise RuntimeError(f"{Path(command[0]).name} ended with {finished.returncode}: {finished.stdout[-1500:]} {finished.stderr[-1500:]}")
    return json.loads(finished.stdout)


def tool_with_input(name: str, document: dict, work: Path, *options, allowed=(0,)) -> dict:
    path = work / f"{name}.input.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return tool([TOOLS / f"{name}.py", "--input", path, *options], allowed)


def coincidence(command: str, *options, **values) -> dict:
    settings = [part for key, value in values.items() for part in ("--set", f"{key}={value if isinstance(value, str) else json.dumps(value)}")]
    return tool([TOOLS / "coincidence_logic.py", command, *settings, *options, "--status", "synthetic"])


# ---- 2. Coincidence and veto.

HIT_STREAMS = {"inside_validity": (BINS - 1, 300.0), "outside_validity": (0, 4.0)}      # orbit bin and seconds of recorded hits
DELAY_S = 1.0e-5
VETO_CHECK_BINS = (0, 5, 9)


def hit_stream(rng, c: int, seconds: float) -> list:
    """Hit times of the four planes without particles that cross the whole detector: random hits, and pairs of side-going particles."""
    random_hz = SINGLES_HZ[c] - 0.5 * SIDE_PAIR_HZ[c]             # a pair hits two of four planes, so the singles rate comes out right
    times = [rng.uniform(0, seconds, rng.poisson(random_hz * seconds)) for _ in range(PLANES)]
    pairs = np.array(list(itertools.combinations(range(PLANES), 2)))
    start = rng.uniform(0, seconds, rng.poisson(SIDE_PAIR_HZ[c] * seconds))
    which = pairs[rng.integers(len(pairs), size=len(start))]
    return [np.concatenate([times[p], start[which[:, 0] == p], start[which[:, 1] == p] + PAIR_SPREAD_S]) for p in range(PLANES)]


def expected_accidentals(c: int) -> dict:
    """Leading-order rates of three planes in a window for the hits of hit_stream(), by origin. Each hit belongs to one origin, so nothing counts twice.
    One pair in six covers the same two planes as the one before it and gives no third plane; the spread of the second pair is left out. Where the rate is
    highest, the sum is about 2 % above simulated hits."""
    random_hz, pair_hz = SINGLES_HZ[c] - 0.5 * SIDE_PAIR_HZ[c], SIDE_PAIR_HZ[c]
    return {"side_pair_and_random_hit": 2 * pair_hz * random_hz * (2 * WINDOW_S - PAIR_SPREAD_S), "two_side_pairs": 5 / 6 * pair_hz ** 2 * WINDOW_S,
            "three_random_hits": 12 * random_hz ** 3 * WINDOW_S ** 2}


def count_triples(times: list, with_plane=None) -> int:
    """Three distinct planes inside the window that the first hit opens; the hits of a found coincidence are used up. with_plane: count those only that
    hold this plane."""
    all_times = np.concatenate(times)
    order = np.argsort(all_times, kind="stable")
    all_times, plane = all_times[order], np.repeat(np.arange(len(times)), [len(t) for t in times])[order]
    count, used = 0, -np.inf
    for i in np.flatnonzero(all_times[2:] - all_times[:-2] <= WINDOW_S):
        if all_times[i] > used:
            seen = set()
            for j in range(i, len(all_times)):
                if all_times[j] - all_times[i] > WINDOW_S:
                    break
                seen.add(plane[j])
                if len(seen) == 3:
                    count, used = count + (with_plane is None or with_plane in seen), all_times[j]
                    break
    return count


def count_pairs(first, second) -> int:
    first, second = np.sort(first), np.sort(second)
    return int((np.searchsorted(second, first + WINDOW_S, side="right") - np.searchsorted(second, first - WINDOW_S, side="left")).sum())


def independence_test(rng, c: int, seconds: float) -> dict:
    """Are the planes independent? Pairs in time against pairs with one plane delayed; and the accidentals from delayed planes. A coincidence
    that holds the delayed plane j is a side pair with a random hit of j, or purely random. The sum over j counts the first kind once and the second kind
    three times, once for each of its planes; with all planes delayed by different times only the second kind is left. Hits of other side pairs count as
    random hits here, so the estimate is a few per cent high where the rate is high."""
    times = hit_stream(rng, c, seconds)
    pairs = list(itertools.combinations(range(PLANES), 2))
    in_time = sum(count_pairs(times[i], times[j]) for i, j in pairs)
    delayed = sum(count_pairs(times[i], times[j] + DELAY_S) for i, j in pairs)
    one_delayed = sum(count_triples([t + DELAY_S * (p == j) for p, t in enumerate(times)], j) for j in range(PLANES))
    all_delayed = count_triples([t + DELAY_S * p for p, t in enumerate(times)])
    observed = count_triples(times)
    estimate = one_delayed - 2 * all_delayed
    return {"seconds": seconds, "pairs_in_time": in_time, "pairs_delayed": delayed, "pair_excess_sigma": (in_time - delayed) / np.sqrt(in_time + delayed),
            "side_pair_rate_hz": (in_time - delayed) / seconds, "true_side_pair_rate_hz": SIDE_PAIR_HZ[c],
            "accidentals_observed_hz": observed / seconds, "accidentals_observed_error_hz": np.sqrt(observed) / seconds,
            "accidentals_from_delayed_planes_hz": estimate / seconds,
            "accidentals_from_delayed_planes_error_hz": np.sqrt(one_delayed + 4 * all_delayed) / seconds,
            "expected_accidentals_hz": expected_accidentals(c)}


def coincidence_study(rng) -> dict:
    regions = {}
    for name, (c, seconds) in HIT_STREAMS.items():
        run_length = ("--hits", "3000000") if name == "outside_validity" else ()       # above the validity limit the tool simulates
        report = coincidence("accidentals", "--seed", "71", *run_length, required_channels=3, channels=PLANES, rate_hz=float(SINGLES_HZ[c]), width_s=WINDOW_S,
                             window_convention="first-hit-opens-window")
        regions[name] = {"orbit_bin": BIN_IDS[c], "singles_hz": SINGLES_HZ[c], "independent_planes": report["contract"]["accidentals"],
                         "independence_test": independence_test(rng, c, seconds)}
    veto = [coincidence("veto", veto_rate_hz=float(VETO_HZ[c]), veto_width_s=VETO_WIDTH_S, veto_channels=1, veto_required_channels=1,
                        self_veto_probability=SPECIES["charge_one"][1])["random_veto_loss"] for c in VETO_CHECK_BINS]
    return {"window_convention": "first-hit-opens-window", "regions": regions,
            "random_veto_loss_at_mean_veto_rate": dict(zip([BIN_IDS[c] for c in VETO_CHECK_BINS], veto)),
            "random_veto_loss_true": 1 - veto_survival(), "self_veto_by_charge": {name: values[1] for name, values in SPECIES.items() if name != "side_pair"},
            "why_no_veto_on_high_charge": "with the veto, secondaries of the heavy particles would lose this share of them"}


# ---- 3. Reference sizing.

CALIBRATION_S = 21600.0                                           # charge-one efficiency per cutoff bin in every quarter of a day
PLANNING_LIVE_FRACTION = np.array([0.25, 0.5, 0.9])[COLUMN_OF_BIN]     # assumed before the search, checked after it
TARGET_CHARGE_ONE, TARGET_CALORIMETER, TARGET_NEGATIVE, TARGET_HIGH_CHARGE = 0.01, 0.006, (0.02, 0.012, 0.010), 0.005


def negative_probes(live) -> np.ndarray:
    """Signal in the live time of the mission that the offline selection keeps, before the prescale."""
    return SIGNAL_HZ * WALL_CLOCK_S * live * AT_LEAST_THREE * offline_score_share(CHOSEN["offline_cut"])


def charge_one_probes(live, share: float = 1.0) -> np.ndarray:
    return CHARGE_ONE_HZ * AT_LEAST_THREE * share * TIME_SHARE * CALIBRATION_S * live


def merged(values, weights) -> np.ndarray:
    """Average over the bins of each prescale column: the merged bins of the rare signal."""
    return np.array([np.average(np.broadcast_to(values, BINS)[COLUMN_OF_BIN == g], weights=weights[COLUMN_OF_BIN == g]) for g in range(len(COLUMNS))])


def sizing(work: Path) -> dict:
    """Largest prescales of the two reference paths that meet the target width in every bin, column by column."""
    live = PLANNING_LIVE_FRACTION
    charge_one, negative, probes = charge_one_efficiency(), negative_efficiency(), negative_probes(live)
    result = {"unbiased": {}, "calorimeter": {}, "bins": []}
    for g, column in enumerate(COLUMNS):
        members = np.flatnonzero(COLUMN_OF_BIN == g)
        rare = {"bin": f"negative, {column}", "efficiency": float(merged(negative, probes)[g]), "target_sigma": TARGET_NEGATIVE[g],
                "columns": [{"column": column, "signal_probes": float(probes[members].sum())}]}
        helium = {"bin": f"high_charge, {column}", "efficiency": 1 - SPECIES["helium"][2], "target_sigma": TARGET_HIGH_CHARGE,
                  "columns": [{"column": column, "signal_probes": float(charge_one_probes(live, HELIUM_SHARE)[members].sum())}]}
        for path, target, share, extra in (("unbiased", TARGET_CHARGE_ONE, 1.0, [rare, helium]), ("calorimeter", TARGET_CALORIMETER, CALORIMETER_SHARE, [])):
            bins = [{"bin": BIN_IDS[c], "efficiency": float(charge_one[c]), "target_sigma": target,
                     "columns": [{"column": column, "signal_probes": float(charge_one_probes(live, share)[c])}]} for c in members]
            report = tool_with_input("reference_sizing", {"width": "standard-deviation", "weight_inflation": 1, "background": {"estimate": "none"},
                                                          "columns": [{"column": column, "prescale": "search"}], "bins": bins + extra},
                                     work, "--status", "synthetic")
            block = report["trigger_design_sizing"]
            result[path][column] = block["prescale"] if "prescale" in block else report["prescale"]
            result["bins"].append({"path": path, "column": column, "sizing": block})
    return result


def all_prescales(sized: dict) -> dict:
    return {column: {"negative": 1, "charge_one": CHARGE_ONE_PRESCALES[g], "high_charge": 1, "unbiased": int(sized["unbiased"][column]),
                     "calorimeter": int(sized["calorimeter"][column])} for g, column in enumerate(COLUMNS)}


# ---- 4. The search.

def threshold(variable: str, value, comparison: str = ">=") -> dict:
    return {"op": "threshold", "variable": variable, "comparison": comparison, "value": value}


def paths(planes, score) -> list:
    """The menu. planes and score: a number or a gene of the search."""
    def majority(k):
        return {"op": "k-of-n", "k": k, "terms": [threshold(f"tof_{i + 1}", 0.5) for i in range(PLANES)]}

    def clean(*more):
        return {"op": "coincidence-veto", "terms": [majority(planes), threshold("online_charge", 1.5, "<"), *more], "veto": threshold("acc_fired", 0.5)}
    return [{"id": "negative", "role": "physics", "streams": ["science"], "logic": clean(threshold("online_score", score))},
            {"id": "charge_one", "role": "physics", "streams": ["science"], "logic": clean()},
            {"id": "high_charge", "role": "physics", "streams": ["science"],
             "logic": {"op": "and", "terms": [majority(planes), threshold("online_charge", 1.5)]}},
            {"id": "unbiased", "role": "unbiased", "streams": ["monitor"], "logic": majority(3)},
            {"id": "calorimeter", "role": "reference", "streams": ["monitor"], "logic": threshold("calorimeter", 0.5)}]


def turn_on_points() -> list:
    offsets = [-12.0, *np.arange(-0.6, 0.61, 0.1).round(1).tolist(), 12.0]
    return [{"x": x, "efficiency": float(stats.norm.cdf(x / ONLINE_RESOLUTION))} for x in offsets]


def search_problem(files: dict, prescales: dict, objective: str = "binned", search=None, registration=None) -> dict:
    """The input of trigger_selection_optimize.py. files: role -> (rate file, signal file). objective: binned; efficiency_only (no dead time in the
    figure); mean_rate: the orbit is averaged into one condition bin, so that the live fraction is that of the mean input rate."""
    averaged = objective == "mean_rate"
    menu = paths({"gene": "planes"}, {"gene": "threshold"})
    columns = [{"id": column, "prescales": prescales[column], "budget": {
        "headroom": HEADROOM, "rate_hz": RATE_BUDGET_HZ, "bandwidth_Bps": BANDWIDTH_BUDGET_BYTES_PER_S}}
               for column in COLUMNS]
    bins = [{"id": BIN_IDS[c], "prescale_column": COLUMNS[COLUMN_OF_BIN[c]], "wall_clock_s": float(WALL_CLOCK_S[c]),
             "interval": [float(CUTOFF_EDGES_GV[c]), float(CUTOFF_EDGES_GV[c + 1])]} for c in range(BINS)]
    signal_rate = dict(zip(BIN_IDS, SIGNAL_HZ.tolist()))
    if averaged:                                                  # one column can hold one prescale per path: a path for each prescale column
        menu = [{**path, "id": f"{path['id']}_{column}", "logic": {"op": "and", "terms": [path["logic"], threshold("prescale_column", g - 0.5), threshold(
            "prescale_column", g + 0.5, "<")]}} for path in menu for g, column in enumerate(COLUMNS)]
        columns = [{"id": "orbit", "prescales": {f"{path}_{column}": d for column in COLUMNS for path, d in prescales[column].items()}}]
        bins = [{"id": "orbit", "prescale_column": "orbit", "wall_clock_s": MISSION_S}]
        signal_rate = {"orbit": float(TIME_SHARE @ SIGNAL_HZ)}
    signal_paths = [path["id"] for path in menu if path["id"].startswith("negative")]
    samples = []
    for role, (rates, signal) in files.items():
        common = {"role": role, "condition_bin": "orbit" if averaged else {"column": "cutoff_gv"}, "origin": "synthetic", "status": ["synthetic"],
                  "weight_column": "averaged_weight_hz" if averaged else "weight_hz"}
        samples += [{**common, "id": f"rate_{role}", "kind": "rate", "file": str(rates), "source_class": "unbiased-stream",
                     "live_time_s": 1.0 if averaged else dict.fromkeys(BIN_IDS, 1.0)},
                    {**common, "id": f"signal_{role}", "kind": "signal", "process": "negative", "file": str(signal)}]
    return {
        "problem_id": f"trigger-space-spectrometer-{objective}", "note": LABEL, "condition_bins": bins,
        **({} if averaged else {"condition_variable": {"name": "geomagnetic_cutoff", "unit": "GV"}}),
        "prescale_columns": columns, "prescale_model": "independent-random", **({} if averaged else {"budget_scope": "each-condition-bin"}),
        "dead_time": {"model": "none"} if objective == "efficiency_only" else
                     {"model": "non-paralyzable", "tau_s": DEAD_TIME_S, "rate": "after-prescales",
                      **({} if averaged else {"minimum_live_fraction": MINIMUM_LIVE})},
        "streams": {"science": {"bytes": SCIENCE_BYTES}, "monitor": {"bytes": MONITOR_BYTES}},
        "paths": menu, "menu": [path["id"] for path in menu],
        "offline": [{"id": "three_planes", "logic": threshold("planes_hit", 2.5)},
                    {"id": "offline_score", "logic": threshold("offline_score", {"gene": "offline_cut"}), "plateau": {
                        "threshold": {"gene": "threshold"}, "abscissa": "offset", "analysis_range": [OFFLINE_CUTS[0], 12.0], "trigger_variable": "online_score",
                        "curves": [{"bin": "all", "points": turn_on_points()}]}}],
        "search_space": [{"name": "threshold", "type": "levels", "levels": THRESHOLDS}, {"name": "planes", "type": "integer", "low": 3, "high": 4},
                         {"name": "offline_cut", "type": "levels", "levels": OFFLINE_CUTS}],
        "processes": [{"id": "negative", "kind": "signal", "rate_per_live_second": signal_rate, "paths": signal_paths}],
        "samples": samples, "event_key": ["event"], "objective": {"figure_of_merit": "yield"}, "selection_rule": {"rule": "best-figure-of-merit"},
        "search": search or {"method": "grid"}, **({"registration": registration} if registration else {})}


def comparison_problem(files: dict, prescales: dict, points: dict) -> dict:
    """The binned yield at the points of the three objectives on the same events. One gene, the threshold; the offline cut follows it at the fixed
    margin. The points of the other two objectives are the neighbours of the binned one, so the tool gives their paired uncertainties."""
    document = search_problem(files, prescales)
    levels = [points[name]["threshold"] for name in ("efficiency_only", "binned", "mean_rate")]
    document["paths"] = paths(points["binned"]["planes"], {"gene": "threshold"})
    document["offline"] = [document["offline"][0], {"id": "offline_score", "logic": threshold("offline_score_less_margin", {"gene": "threshold"})}]
    document["search_space"] = [{"name": "threshold", "type": "levels", "levels": levels}]
    document["search"] = {"method": "user-candidates", "candidates": [{"threshold": levels[1]}]}
    return document


def optimize(document: dict, work: Path, *options, allowed=(0,)) -> dict:
    return tool_with_input("trigger_selection_optimize", document, work, *options, allowed=allowed)


def draw_samples(seed, work: Path) -> dict:
    """Optimization and evaluation samples from independent streams, with event numbers that never repeat."""
    files = {}
    for i, (role, stream) in enumerate(zip(("optimization", "evaluation"), np.random.SeedSequence(seed).spawn(2))):
        rng = np.random.default_rng(stream)
        files[role] = []
        for j, (name, make) in enumerate((("rate", rate_sample), ("signal", signal_sample))):
            files[role].append(work / f"{name}_{role}.npz")
            np.savez(files[role][-1], **make(rng, 10_000_000 * (2 * i + j + 1)))
    return files


def paired_differences(report: dict) -> dict:
    """How far the yields of the other points lie below that of the binned point, relative to it, on the evaluation sample. The uncertainty is that of
    the ratio on the same events (paired)."""
    rows = {row["value"]: row for row in report["flatness"]["neighbours"]}
    return {value: {"yield": row["figure_of_merit"], "relative_difference": 1 - row["relative_figure"],
                    "paired_uncertainty": row["relative_uncertainty"], "sigma": (1 - row["relative_figure"]) / row["relative_uncertainty"]}
            for value, row in rows.items()}


# ---- 5. Rates of the chosen design, and variations.

def fired_paths(events: dict, design: dict) -> dict:
    """The decision bits of the menu, as the trigger would write them."""
    planes = sum(events[f"tof_{i + 1}"] for i in range(PLANES))
    clean = (planes >= design["planes"]) & (events["acc_fired"] == 0) & (events["online_charge"] < 1.5)
    return {"negative": clean & (events["online_score"] >= design["threshold"]), "charge_one": clean,
            "high_charge": (planes >= design["planes"]) & (events["online_charge"] >= 1.5), "unbiased": planes >= 3, "calorimeter": events["calorimeter"] == 1}


def menu_rates(events: dict, design: dict, prescales: dict, work: Path) -> dict:
    """trigger_rate.py with one column for each orbit bin: OR, unique and per path, before dead time."""
    bits, commissioning = fired_paths(events, design), commissioning_prescale()
    streams = {path["id"]: path["streams"] for path in paths(3, 0.0)}
    samples = []
    for c, name in enumerate(BIN_IDS):
        here = events["orbit_bin"] == c
        file = work / f"menu_{name}.npz"
        np.savez(file, event=events["event"][here], **{path: fired[here].astype(np.int64) for path, fired in bits.items()})
        samples.append({"id": name, "status": ["synthetic"], "source_class": "unbiased-stream", "live_time_s": COMMISSIONING_LIVE_S, "weight_column": None,
                        "recording": {"trigger": "random", "prescale": int(commissioning[c]), "covers": list(bits)}, "file": str(file)})
    return tool_with_input("trigger_rate", {
        "table_id": "trigger-space-spectrometer", "streams": {"science": {"bytes": SCIENCE_BYTES}, "monitor": {"bytes": MONITOR_BYTES}},
        "stages": [{"id": "trigger", "budget": {"headroom": HEADROOM, "rate_hz": RATE_BUDGET_HZ, "bandwidth_Bps": BANDWIDTH_BUDGET_BYTES_PER_S},
                    "paths": [{"id": path, "streams": streams[path]} for path in bits]}], "samples": samples,
        "columns": [{"id": name, "prescales": prescales[COLUMNS[COLUMN_OF_BIN[c]]], "prescale_model": "independent-random", "samples": [name]}
                    for c, name in enumerate(BIN_IDS)]}, work)


def varied(events: dict, variation: str) -> dict:
    changed = dict(events)
    if variation == "rate_up_20_percent":
        changed["weight_hz"] = events["weight_hz"] * (1.2 if "offline_score" not in events else 1.0)
    elif variation.startswith("online_score_shift"):
        changed["online_score"] = events["online_score"] + (0.1 if variation.endswith("up") else -0.1)
    elif variation == "veto_noise":                               # a noisy counter: 5 % more events are vetoed, chosen by event number
        changed["acc_fired"] = np.where(events["event"] % 20 == 0, 1, events["acc_fired"])
    elif variation == "dead_plane":
        changed["tof_1"] = np.zeros_like(events["tof_1"])
        changed["planes_hit"] = events["planes_hit"] - events["tof_1"]
    return changed


VARIATIONS = {"rate_up_20_percent": True, "online_score_shift_up": True, "online_score_shift_down": True, "veto_noise": True, "dead_plane": False}
YIELD_TARGET = 0.9                                                # of the nominal yield; must hold where VARIATIONS says True


def robustness(files: dict, design: dict, prescales: dict, nominal: float, work: Path) -> list:
    """Every budget in every column, and the yield, for each variation of the evaluation events. The design is kept."""
    rows = []
    for name, must_hold in VARIATIONS.items():
        varied_files = []
        for file in files["evaluation"]:
            with np.load(file) as events:
                varied_files.append(work / f"{name}_{file.name}")
                np.savez(varied_files[-1], **varied(dict(events), name))
        one_design = {"method": "user-candidates", "candidates": [design]}
        report = optimize(search_problem({"optimization": varied_files}, prescales, search=one_design), work, allowed=(0, 1))
        result = (report["chosen"] or {}).get("optimization") or report["nearest_design"]
        holds = result["budgets"] == "hold" and result["live_fraction"]["verdict"] == "holds"
        ratio = result["figure_of_merit"] / nominal
        bins = {entry["id"]: entry for column in result["columns"] for entry in column["condition_bins"]}
        rows.append({"variation": name, "must_hold": must_hold, "bins": [{
            "or_rate_hz": bins[b]["rate_hz"], "or_rate_uncertainty_hz": bins[b]["rate_uncertainty_hz"], "bandwidth_Bps": bins[b]["bandwidth_Bps"],
            "bandwidth_uncertainty_Bps": bins[b]["bandwidth_uncertainty_Bps"]} for b in BIN_IDS],
                     "largest_rate_hz": max(c["rate_hz"] for c in result["columns"]),
                     "largest_bandwidth_Bps": max(c["bandwidth_Bps"] for c in result["columns"]), "lowest_live_fraction": result["live_fraction"]["value"],
                     "budgets_hold": holds, "yield_over_nominal": ratio, "yield_target_met": bool(ratio >= YIELD_TARGET),
                     "passed": bool(holds and (ratio >= YIELD_TARGET or not must_hold))})
    return rows


# ---- 6. Closure and bias check.

ALPHA_CHECK = 0.01                                                # two-sided level of the bias check
INJECTED_COLUMN = "low_cutoff"                                    # the unbiased path follows the orbit position here when a correlation is injected
RARE_BINS = [f"negative_{column}" for column in COLUMNS]
CLOSURE_BINS = BIN_IDS + RARE_BINS


def closure_live_fraction(prescales: dict) -> np.ndarray:
    return true_yields(CHOSEN, prescales)["live_fraction"]


def expected_probes(prescales: dict) -> dict:
    """Expected probes per closure bin of the unbiased path (charge one in a quarter of a day; signal in the mission, by prescale column), and per
    cutoff bin of the calorimeter path (charge one only). signal_by_cutoff: the signal probes before the bins are merged."""
    live = closure_live_fraction(prescales)
    d = {path: np.array([prescales[column][path] for column in COLUMNS]) for path in ("unbiased", "calorimeter")}
    signal = negative_probes(live) / d["unbiased"][COLUMN_OF_BIN]
    return {"unbiased": np.concatenate([charge_one_probes(live) / d["unbiased"][COLUMN_OF_BIN], np.bincount(COLUMN_OF_BIN, signal)]),
            "signal_by_cutoff": signal,
            "calorimeter": charge_one_probes(live, CALORIMETER_SHARE) / d["calorimeter"][COLUMN_OF_BIN]}


def closure_truth(prescales: dict) -> np.ndarray:
    """Efficiency on the analysis population: a merged bin averages over the signal recorded in its live time."""
    return np.concatenate([charge_one_efficiency(), merged(negative_efficiency(), negative_probes(closure_live_fraction(prescales)))])


def biased_survival(correlation: float) -> np.ndarray:
    """Veto survival per bin seen by a reference that keeps an event at orbit position u with a probability in proportion to 1 + correlation (2u - 1).
    With x(u) = a + b u: the integrals of exp(-x) and of u exp(-x) over [0, 1]."""
    a = VETO_HZ * VETO_WIDTH_S * VETO_LOW
    b = VETO_HZ * VETO_WIDTH_S * (VETO_HIGH - VETO_LOW)
    first = np.exp(-a) * -np.expm1(-b) / b
    second = np.exp(-a) * (1 - np.exp(-b) * (1 + b)) / b ** 2
    return (1 - correlation) * first + 2 * correlation * second


def injected_shift(prescales: dict, correlation: float) -> np.ndarray:
    """Expected shift of the efficiency from the unbiased path, per closure bin."""
    ratio = np.where(COLUMN_OF_BIN == COLUMNS.index(INJECTED_COLUMN), biased_survival(correlation) / veto_survival(), 1.0)
    rare = merged(negative_efficiency() * ratio, negative_probes(closure_live_fraction(prescales)))
    return np.concatenate([charge_one_efficiency() * ratio, rare]) - closure_truth(prescales)


def sigma_true(prescales: dict) -> np.ndarray:
    """Binomial spread at the expected number of probes: plain counting, no background, no weights."""
    truth = closure_truth(prescales)
    return np.sqrt(truth * (1 - truth) / expected_probes(prescales)["unbiased"])


def orbit_positions(rng, size: int, correlation: float) -> np.ndarray:
    """Positions with the density 1 + correlation (2u - 1), by inversion."""
    v = rng.random(size)
    if correlation == 0:
        return v
    return (correlation - 1 + np.sqrt((1 - correlation) ** 2 + 4 * correlation * v)) / (2 * correlation)


def replica(rng, expected: dict, correlation: float = 0.0) -> dict:
    """One set of reference data, event by event: the orbit position decides the veto loss and, with a correlation, also whether the unbiased path keeps the
    event. Returns the probes and those that pass, per closure bin for the unbiased path and per cutoff bin for the calorimeter path."""
    charge_one, signal = (float((efficiency / veto_survival())[0]) for efficiency in (charge_one_efficiency(), negative_efficiency()))

    def draw(means, other_factors, correlated):
        bins = np.repeat(np.arange(BINS), rng.poisson(means))
        position = orbit_positions(rng, len(bins), 0.0)
        if correlated:
            injected = COLUMN_OF_BIN[bins] == COLUMNS.index(INJECTED_COLUMN)
            position[injected] = orbit_positions(rng, int(injected.sum()), correlation)
        survival = np.exp(-VETO_HZ[bins] * VETO_WIDTH_S * (VETO_LOW + (VETO_HIGH - VETO_LOW) * position))
        passed = rng.random(len(bins)) < survival * other_factors
        return [np.bincount(b, minlength=BINS) for b in (bins, bins[passed])]
    common = draw(expected["unbiased"][:BINS], charge_one, correlation != 0)
    rare = draw(expected["signal_by_cutoff"], signal, correlation != 0)
    return {"unbiased": tuple(np.concatenate([x, np.bincount(COLUMN_OF_BIN, y).astype(int)]) for x, y in zip(common, rare)),
            "calorimeter": tuple(draw(expected["calorimeter"], charge_one, False))}


def check_weights(expected: dict) -> np.ndarray:
    """Weights of the cutoff bins in the bias check: the inverse of 1/n + 1/m, fixed before the data."""
    weight = 1 / (1 / expected["unbiased"][:BINS] + 1 / expected["calorimeter"])
    return weight / weight.sum()


def bias_check(counts: dict, expected: dict) -> dict:
    """Weighted mean difference of the efficiency of charge one between both references. Variance from the pooled efficiency of each bin."""
    weight = check_weights(expected)
    (n, k), (m, j) = (tuple(x[:BINS] for x in counts[name]) for name in ("unbiased", "calorimeter"))
    pooled = (k + j) / (n + m)
    difference = float(weight @ (k / n - j / m))
    uncertainty = float(np.sqrt(weight ** 2 @ (pooled * (1 - pooled) * (1 / n + 1 / m))))
    return {"difference": difference, "uncertainty": uncertainty, "z": difference / uncertainty,
            "flagged": bool(abs(difference / uncertainty) > stats.norm.isf(ALPHA_CHECK / 2))}


def check_resolution(expected: dict) -> float:
    """sigma_check: the spread of the bias check over replicas without a correlation."""
    efficiency = charge_one_efficiency()
    return float(np.sqrt(check_weights(expected) ** 2 @ (efficiency * (1 - efficiency) * (1 / expected["unbiased"][:BINS] + 1 / expected["calorimeter"]))))


def closure(seed, prescales: dict, correlation: float = 0.0) -> dict:
    expected = expected_probes(prescales)
    counts = replica(np.random.default_rng(seed), expected, correlation)
    truth, sigma = closure_truth(prescales), sigma_true(prescales)
    rows = []
    for name, n, k, e, s in zip(CLOSURE_BINS, *counts["unbiased"], truth, sigma):
        rows.append({"bin": name, "probes": int(n), "passed": int(k), "efficiency": k / n, "interval": clopper_pearson(int(k), int(n), 0.6827),
                     "truth": e, "pull": (k / n - e) / s})
    return {"unbiased": rows, "bias_check": bias_check(counts, expected), "sigma_check": check_resolution(expected)}


def high_charge_check(seed, prescales: dict) -> dict:
    """The same check for the high-charge path, on helium with three planes: no veto there, only the online charge can fail."""
    _, _, wrong_charge, share = SPECIES["helium"]
    expected = {name: values[:BINS] * HELIUM_SHARE for name, values in expected_probes(prescales).items() if name != "signal_by_cutoff"}
    rng = np.random.default_rng(seed)
    probes = {name: rng.poisson(values) for name, values in expected.items()}
    return bias_check({name: (n, rng.binomial(n, 1 - wrong_charge)) for name, n in probes.items()}, expected)


def negative_check(seed, prescales: dict) -> dict:
    """The same check for the negative path, on negative particles that the offline selection keeps, merged within a prescale column: this path alone cuts on
    the online score. Few of them reach the calorimeter, so the check is about as wide as the targets of the sizing, and wider in the first column."""
    recorded = negative_probes(closure_live_fraction(prescales)) * CALORIMETER_SHARE
    expected = {"unbiased": expected_probes(prescales)["unbiased"][BINS:],
                "calorimeter": np.bincount(COLUMN_OF_BIN, recorded) / np.array([prescales[column]["calorimeter"] for column in COLUMNS])}
    rng, efficiency = np.random.default_rng(seed), closure_truth(prescales)[BINS:]
    probes = {name: rng.poisson(values) for name, values in expected.items()}
    return {**bias_check({name: (n, rng.binomial(n, efficiency)) for name, n in probes.items()}, expected),
            "probes": probes, "uncertainty_by_column": np.sqrt(efficiency * (1 - efficiency) * (1 / expected["unbiased"] + 1 / expected["calorimeter"]))}


# ---- 7. The design as an artifact (contracts/schemas/ext_trigger_design.json).

# Every event of a physics path has three planes, as the unbiased path asks, so the plans do not see what the planes themselves lose: a particle that crosses
# all four planes and fires fewer than three. From the plane efficiency of the model, a binomial probability without an uncertainty.
LOOSER_REFERENCE = {"inefficiency": 1 - AT_LEAST_THREE, "uncertainty": 0.0, "notes": (
    "probability that a particle through four planes fires fewer than three, for the plane efficiency of 0.97 in the generating model; the offline selection "
    "asks for three planes, too, so this loss belongs to its efficiency and not to that of the trigger on the analysis population")}
THRESHOLD_UNITS = {"online_charge": "elementary charge", "online_score": "arbitrary", "acc_fired": "fired or not", "calorimeter": "fired or not"}


SUBSYSTEMS = {"negative": ["time_of_flight", "veto", "bending"], "charge_one": ["time_of_flight", "veto"], "high_charge": ["time_of_flight"],
              "unbiased": ["time_of_flight"], "calorimeter": ["calorimeter"]}      # the online charge comes from the time-of-flight planes


def design_artifact(draft: dict, results: dict, references: dict) -> dict:
    """The draft of the optimizer with everything it leaves open. references: {ref, sha256} of the files `results` (checks), `search_run`,
    `registration` (decision record) and `exposure_record`."""
    document = json.loads(json.dumps(draft))
    design, evidence = document["extension"], references["results"]
    worst = results["coincidence"]["regions"]["outside_validity"]
    planes = worst["independence_test"]
    observed = f"{planes['accidentals_observed_hz']:.0f} +- {planes['accidentals_observed_error_hz']:.0f} Hz"
    pairs = [planes[f"pairs_{kind}"] for kind in ("in_time", "delayed")]
    independence = {"assumption": "the planes fire independently; tested and wrong: side-going pairs with another hit dominate the accidentals. In the orbit "
                    f"bin with the highest rate {observed} are observed, and independent planes give {worst['independent_planes']['rate_hz']:.0f} Hz", "test": {
        "method": "delayed-windows", "result": float((pairs[0] - pairs[1]) / planes["seconds"]),
        "uncertainty": float(np.sqrt(sum(pairs)) / planes["seconds"]), "file": evidence,
        "notes": f"rate of pairs of planes in time minus that with one plane delayed, in Hz, in the bin with the highest rate; independent planes give "
                 f"zero, and this is {planes['pair_excess_sigma']:.0f} standard deviations. The accidentals of three planes estimated from delayed planes are "
                 f"{planes['accidentals_from_delayed_planes_hz']:.0f} +- {planes['accidentals_from_delayed_planes_error_hz']:.0f} Hz"}}

    def complete_logic(node: dict) -> None:
        if node["op"] == "threshold":
            node["unit"] = THRESHOLD_UNITS.get(node["variable"], "hit or not")
        if "accidentals" in node:
            node.update(channel_independence=independence, accidentals={**worst["independent_planes"], "notes": (
                f"rate_hz holds for independent planes; observed, side-going pairs included: {observed}. " + worst["independent_planes"]["notes"])})
        if node["op"] == "coincidence-veto":
            node.update(random_veto_loss=float(max(results["coincidence"]["random_veto_loss_true"])), veto_self_inefficiency=SPECIES["charge_one"][1])
        for child in [*node.get("terms", []), *([node["veto"]] if "veto" in node else [])]:
            complete_logic(child)
    design["graph"]["stages"][0]["kind"] = "hardware"
    for stream, content in zip(design["graph"]["streams"], ("full event", "reduced event of the reference paths")):
        stream["event_content"] = content
    stage_hz = design["graph"]["stages"][0]["budget"]["rate_hz"]
    for path in design["paths"]:
        complete_logic(path["logic"])
        path.update(subsystems=SUBSYSTEMS[path["id"]])
        if path["role"] in ("unbiased", "reference"):
            used = max(sum(
                pattern["rate_hz"] for pattern in column["stages"][0]["pattern_table"]["patterns"] if path["id"] in pattern["paths"])
                / results["prescales"][COLUMNS[COLUMN_OF_BIN[c]]][path["id"]] for c, column in enumerate(design["rate_estimate"]["columns"])) / stage_hz
            path["budget_share"] = float(np.ceil(used * 1e4) / 1e4)              # of the rate budget; every particle that fires the path counts
    for sample in design["samples"]:
        sample["release_id"] = f"synthetic-{sample['id']}"
    design["rate_estimate"]["extrapolation"]["relative_uncertainty"] = 0.0
    columns = [column["id"] for column in design["prescale_columns"]]

    def plan(path: str, check: str, particles: str, bins: list, reference: str = "unbiased", method: str = "unbiased-stream") -> dict:
        return {"id": f"efficiency_of_{path}_from_{reference}", "path": path, "method": method, "reference_path": reference,
                "both_fired_rule": f"N(both) / N({reference}): an event that fires both counts in both", "bias_check": {
                    "status": "done", "file": evidence,
                    "method": f"weighted mean difference of the efficiency of the path {path} between the paths unbiased and calorimeter, for {particles}",
                    "result": {key: float(results["closure"][check][key]) for key in ("difference", "uncertainty")}},
                "sizing": {"samples": "not-applicable", "weight_inflation": 1.0, "background_estimate": "none", "bins": bins},
                **({"implied_reference": LOOSER_REFERENCE} if reference == "unbiased" else {})}

    def sizing_bins(path: str, efficiency, probes, targets, reference: str = "unbiased", merge: bool = False) -> list:
        """One bin for each cutoff bin, or for each prescale column."""
        groups = [(name, np.flatnonzero(COLUMN_OF_BIN == g)) for g, name in enumerate(COLUMNS)] if merge else [(name, [c]) for c, name in enumerate(BIN_IDS)]
        return [{"bin": f"{path}, {name}", "efficiency": float(np.average(np.asarray(efficiency)[members], weights=probes[members])), "target_sigma": target,
                 "columns": [{"column": columns[c], "prescale": results["prescales"][COLUMNS[COLUMN_OF_BIN[c]]][reference],
                              "signal_probes": float(probes[c])} for c in members]} for (name, members), target in zip(groups, targets)]
    live = PLANNING_LIVE_FRACTION
    common = "bias_check", "particles of charge one"
    design["efficiency_plan"] = [
        plan("negative", "negative_bias_check", "negative particles that the offline selection keeps", sizing_bins(
            "negative", negative_efficiency(), negative_probes(live), TARGET_NEGATIVE, merge=True)),
        plan("charge_one", *common, sizing_bins("charge_one", charge_one_efficiency(), charge_one_probes(live), [TARGET_CHARGE_ONE] * BINS)),
        plan("charge_one", *common, sizing_bins("charge_one", charge_one_efficiency(), charge_one_probes(live, CALORIMETER_SHARE),
                                              [TARGET_CALORIMETER] * BINS, "calorimeter"), "calorimeter", "subsystem-orthogonal"),
        plan("high_charge", "high_charge_bias_check", "helium nuclei", sizing_bins(
            "high_charge", np.full(BINS, 1 - SPECIES["helium"][2]), charge_one_probes(live, HELIUM_SHARE), [TARGET_HIGH_CHARGE] * len(COLUMNS),
            merge=True))]
    design["objective"]["live_fraction"]["within_bin_term"] = abs(results["search"]["within_bin_term"])
    design["objective"]["registration"], design["exposure_record"] = references["registration"], references["exposure_record"]
    document["inputs"][0]["sha256"] = references["search_run"]["sha256"]
    design["optimization"]["search_run"] = references["search_run"]
    design["offline_binding"][0].update(unit="arbitrary", object_multiplicity=1, plateau_threshold={
        "value": results["search"]["points"]["binned"]["threshold"] + PLATEAU_START, "margin": OFFLINE_MARGIN - PLATEAU_START})
    offset = results["turn_on"]["mean_online_minus_offline_score"]
    design["offline_binding"][0]["turn_on"].update(model=evidence, notes=(
        "calculated, not fitted: the Gaussian resolution of the online score in the generating model; entry turn_on of the file"))
    design["online_inputs"] = {"notes": (
        "no data are compared with a model: every sample is simulated, and there is no emulator. Inside the simulated signal the mean online minus "
        f"offline score is {offset['value']:.4f} +- {offset['uncertainty']:.4f}, which checks the simulation only")}
    design["robustness"] = [{
        "id": row["variation"], "description": row["variation"].replace("_", " "), "must_hold": row["must_hold"],
        "columns": [{"column": column, "stages": [{"stage": "trigger", **row["bins"][c]}]} for c, column in enumerate(columns)],
        "live_time": [{"stage": "trigger", "condition_bin": name, "input_rate_hz": row["bins"][c]["or_rate_hz"]} for c, name in enumerate(BIN_IDS)],
        "targets": [{"name": "yield relative to nominal", "value": row["yield_over_nominal"], "minimum": YIELD_TARGET}]} for row in results["robustness"]]

    document.update(objective=LABEL, unresolved_inputs=[])
    return document


# ---- The whole example.

# Times of a synthetic history, fixed so that the output can be regenerated: the objective is registered, then samples are opened, then the search runs.
DECISION_TIME, EXPOSURE_TIME, SEARCH_TIME = "2026-12-27T10:00:00Z", "2026-12-27T11:00:00Z", "2026-12-27T12:00:00Z"
SAMPLES = [f"{kind}_{role}" for role in ("optimization", "evaluation") for kind in ("rate", "signal")]
COMMITTED = ("results.json", "report.md", "rate_table.json", "exposure.json", "decisions/objective.json", "artifacts/trigger_design.json",
             "artifacts/computational_run.json", "artifacts/pareto.json")
SAMPLE_SEED, HIT_SEED, CLOSURE_SEED = 20261227, 20261228, 20261229
WEAK_CORRELATION, STRONG_CORRELATION = 0.01, 0.5                  # of the registered negative closure; run() shows the strong one once


def write_json(path: Path, value) -> None:
    def plain(x):
        return x.tolist() if isinstance(x, (np.ndarray, np.generic)) else str(x)
    text = json.dumps(value, default=plain)
    path.write_text(json.dumps(repro.maybe_round(json.loads(text)), indent=1, sort_keys=True) + "\n", encoding="utf-8")


def report_text(results: dict) -> str:
    orbit, search, points = results["orbit"], results["search"], results["search"]["points"]
    lines = ["# Trigger of a space spectrometer: results", "", f"**{LABEL}.** Written by `run.py`.", "",
             "| Orbit bin | Charge-one rate (Hz) | Input rate, samples (Hz) | Input rate, model (Hz) | Live fraction, model | `charge_one` efficiency, truth | "
             "`charge_one` efficiency from `unbiased` |",
             "|---|---|---|---|---|---|---|"]
    for c, name in enumerate(BIN_IDS):
        lines.append(f"| {name} | {orbit['charge_one_hz'][c]:.0f} | {results['rates'][c]['rate_hz']:.0f} +- {results['rates'][c]['uncertainty_hz']:.0f} | "
                     f"{orbit['input_rate_hz'][c]:.0f} | {orbit['live_fraction'][c]:.3f} | {results['closure']['unbiased'][c]['truth']:.4f} | "
                     f"{results['closure']['unbiased'][c]['efficiency']:.4f} |")
    lines += ["", "The efficiencies above are those of the path `charge_one`, from simulated reference data of a quarter of a day. Those of the path "
              "`negative`, which the design optimizes, come from the whole mission, in one bin for each prescale column:", "",
              "| Prescale column | Probes | `negative` efficiency, truth | `negative` efficiency from `unbiased` |", "|---|---|---|---|"]
    lines += [f"| {row['bin'].removeprefix('negative_')} | {row['probes']} | {row['truth']:.4f} | {row['efficiency']:.4f} |"
              for row in results["closure"]["unbiased"] if row["bin"] in RARE_BINS]
    lines += ["", "| Objective | Threshold | Planes | Offline cut | Binned yield, evaluation events | Below the binned point |", "|---|---|---|---|---|---|"]
    for name in ("binned", "efficiency_only", "mean_rate"):
        point, other = points[name], search["paired_differences"].get(name)
        value = search["evaluation_yield"] if name == "binned" else other["yield"]
        lines.append(f"| {name} | {point['threshold']} | {point['planes']} | {point['offline_cut']} | {value:.0f} | "
                     + ("- |" if other is None else f"{100 * other['relative_difference']:.1f} %, {other['sigma']:.1f} paired sigma |"))
    optimism = search["optimism"]
    candidates = search["candidates"]
    if candidates["within_constraints"] == candidates["with_the_offline_cut_on_the_plateau"]:
        lines += ["", f"The budgets exclude no candidate: all {candidates['within_constraints']} candidates with the offline cut on the plateau meet every "
                  f"constraint. The largest expected input rate is {candidates['largest_input_rate_hz']:.0f} Hz, and "
                  f"{RATE_BUDGET_HZ * (1 - HEADROOM):.0f} Hz are allowed."]
    lines += ["", f"Optimism of the binned search: {optimism['value']:.0f} +- {optimism['uncertainty']:.0f} events.", "",
              "| Variation | Must hold | Largest rate (Hz) | Lowest live fraction | Budgets | Yield / nominal | Passed |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {r['variation']} | {r['must_hold']} | {r['largest_rate_hz']:.0f} | {r['lowest_live_fraction']:.3f} | "
              f"{'hold' if r['budgets_hold'] else 'FAIL'} | {r['yield_over_nominal']:.3f} | {r['passed']} |" for r in results["robustness"]]
    lines += ["", "| 3 of 4 planes | Validity variable | Independent planes (Hz) | Expected (Hz) | Observed (Hz) | From delayed planes (Hz) | Pair excess |",
              "|---|---|---|---|---|---|---|"]
    for name, region in results["coincidence"]["regions"].items():
        planes, formula = region["independence_test"], region["independent_planes"]
        lines.append(f"| {name} | {formula['validity_variable']:.2g} | {formula['rate_hz']:.3g} | {sum(planes['expected_accidentals_hz'].values()):.3g} | "
                     f"{planes['accidentals_observed_hz']:.3g} +- "
                     f"{planes['accidentals_observed_error_hz']:.2g} | {planes['accidentals_from_delayed_planes_hz']:.3g} +- "
                     f"{planes['accidentals_from_delayed_planes_error_hz']:.2g} | {planes['pair_excess_sigma']:.0f} sigma |")
    negative = results["closure"]["negative_bias_check"]
    check, injected = results["closure"]["bias_check"], results["closure_with_injected_correlation"]["bias_check"]
    lines += ["", f"Bias check of the negative path, on negative particles: {negative['difference']:.4f} +- {negative['uncertainty']:.4f}.",
              "", f"Bias check of the charge-one path, unbiased path minus calorimeter path: {check['difference']:.4f} +- {check['uncertainty']:.4f}. "
              f"With an injected correlation between the unbiased path and the orbit position: {injected['difference']:.4f} +- {injected['uncertainty']:.4f}.",
              "", "| Criterion | Passed |", "|---|---|"]
    lines += [f"| {name} | {passed} |" for name, passed in results["pass"].items()]
    return "\n".join(lines) + "\n"


def reference_to(project: Path, name: str) -> dict:
    return {"ref": name, "sha256": file_sha256(project / name)}


def write_records(project: Path) -> None:
    """The exposure record (what was opened, when) and the decision record of the objective, made before anything was opened."""
    exposure = {"record_version": "1.0.0", "analysis": "trigger-space-spectrometer", "previous_sha256": None,
                "source": {"snapshot_id": "SAMPLE_SEED of run.py", "sha256": hashlib.sha256(str(SAMPLE_SEED).encode()).hexdigest()}, "entries": [
                    {"seq": i, "release_id": f"synthetic-{name}", "via": {"kind": "session", "id": "synthetic-session"}, "seen": ["synthetic"],
                     "time": EXPOSURE_TIME, "actor": "synthetic example"} for i, name in enumerate(SAMPLES, 1)]}
    write_json(project / "exposure.json", exposure)
    write_json(project / "decisions" / "objective.json", {
        "record_version": "1.0.0", "decision_id": "objective", "analysis": "trigger-space-spectrometer", "category": "selection",
        "decision": "SYNTHETIC: maximize the yield of the negative signal, the sum over cutoff bins of efficiency x live fraction of the input rate x "
                    "signal rate per second of live time x wall-clock time, within every budget in every bin; take the design with the largest value",
        "actor": {"kind": "agent", "id": "synthetic example"}, "time": DECISION_TIME,
        "seen": {"through_seq": 0, "entries_sha256": entries_digest(exposure, 0)}, "artifacts": []})


def name_folders(path: Path, project: Path) -> None:
    """Folder names of this machine out of the run record: <project>, <plugin> and <python> stand for them."""
    text = path.read_text(encoding="utf-8")
    for real, name in ((project, "<project>"), (PLUGIN, "<plugin>"), (sys.executable, "<python>")):
        text = text.replace(json.dumps(str(real))[1:-1], name)
    path.write_text(text, encoding="utf-8")


def bias_criteria(results: dict) -> dict:
    """The criteria on the bias checks: that of every physics path counts."""
    closure_checks = results["closure"]
    return {"bias check passes without and fails with the correlation": not closure_checks["bias_check"]["flagged"]
            and results["closure_with_injected_correlation"]["bias_check"]["flagged"],
            "bias checks of the negative and the high-charge path pass": not (
                closure_checks["negative_bias_check"]["flagged"] or closure_checks["high_charge_bias_check"]["flagged"])}


def run(project: Path) -> dict:
    """Writes the whole project, samples included, into an empty folder; returns the results."""
    project = project.resolve()
    for folder in ("samples", "decisions"):
        (project / folder).mkdir(parents=True)
    write_records(project)
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        coincidences = coincidence_study(np.random.default_rng(HIT_SEED))
        sized = sizing(work)
        prescales = all_prescales(sized)
        files = draw_samples(SAMPLE_SEED, project / "samples")
        searches = {objective: optimize(search_problem(files, prescales, objective), work) for objective in ("efficiency_only", "mean_rate")}
        beside_input = {role: [Path(file.name) for file in pair] for role, pair in files.items()}  # a kept file has no path of this machine
        document = search_problem(beside_input, prescales, registration=reference_to(project, "decisions/objective.json"))
        searches["binned"] = optimize(document, project / "samples", "--out", project / "artifacts", "--root", project, "--created",
                                      SEARCH_TIME)
        points = {objective: report["chosen"]["design"] for objective, report in searches.items()}
        compared = optimize(comparison_problem(files, prescales, points), work)
        differences = paired_differences(compared)
        with np.load(files["evaluation"][0]) as events:
            rates = menu_rates(dict(events), points["binned"], prescales, work)
        with np.load(files["evaluation"][1]) as events:
            offset = events["online_score"] - events["offline_score"]
        chosen = searches["binned"]["chosen"]
        nominal = chosen["evaluation"]["figure_of_merit"]
        variations = robustness(files, points["binned"], prescales, nominal, work)
        write_json(project / "rate_table.json", rates["rate_table"])
    truth = {objective: true_yields(point, prescales) for objective, point in points.items()}
    stages = [column["stages"][0] for column in rates["columns"]]
    results = {
        "label": LABEL, "seeds": {"samples": SAMPLE_SEED, "hits": HIT_SEED, "closure": CLOSURE_SEED},
        "orbit": {"cutoff_edges_gv": CUTOFF_EDGES_GV, "wall_clock_s": WALL_CLOCK_S, "charge_one_hz": CHARGE_ONE_HZ, "singles_hz": SINGLES_HZ,
                  "veto_hz": VETO_HZ,
                  "input_rate_hz": truth["binned"]["input_rate_hz"], "live_fraction": truth["binned"]["live_fraction"]},
        "coincidence": coincidences, "sizing": sized, "prescales": prescales,
        "rates": [{"orbit_bin": b, "rate_hz": s["or_rate_hz"], "uncertainty_hz": s["or_rate_uncertainty_hz"], "bandwidth_Bps": s["bandwidth_Bps"]}
                  for b, s in zip(BIN_IDS, stages)],
        "search": {"points": points, "evaluations": searches["binned"]["search"]["evaluations"],
                   "optimization_yield": chosen["optimization"]["figure_of_merit"],
                   "evaluation_yield": nominal, "evaluation_yield_uncertainty": chosen["evaluation"]["figure_of_merit_uncertainty"],
                   "optimism": {k: searches["binned"]["optimism"][k] for k in ("value", "uncertainty")}, "flatness": searches["binned"]["flatness"],
                   "candidates": {
                       "within_constraints": searches["binned"]["search"]["feasible_candidates"],
                       "with_the_offline_cut_on_the_plateau": 2 * sum(cut >= t + OFFLINE_MARGIN for t in THRESHOLDS for cut in OFFLINE_CUTS),
                       "largest_input_rate_hz": max(float(true_input_rate({"threshold": t, "planes": 3}, prescales).max()) for t in THRESHOLDS)},
                   "within_bin_term": within_bin_term(points["binned"], prescales),
                   "paired_differences": {name: differences.get(points[name]["threshold"]) for name in ("efficiency_only", "mean_rate")},
                   "true_binned_yields": {name: truth[name]["binned"] for name in points}},
        "robustness": variations,
        "turn_on": {"online_resolution": ONLINE_RESOLUTION, "threshold": points["binned"]["threshold"], "points": [
            {"offline_score": points["binned"]["threshold"] + point["x"], "efficiency": point["efficiency"]} for point in turn_on_points()],
                    "mean_online_minus_offline_score": {"value": offset.mean(), "uncertainty": offset.std(ddof=1) / np.sqrt(len(offset))}},
        "closure": {**closure(CLOSURE_SEED, prescales), "high_charge_bias_check": high_charge_check(CLOSURE_SEED + 2, prescales),
                    "negative_bias_check": negative_check(CLOSURE_SEED + 3, prescales)},
        "closure_with_injected_correlation": closure(CLOSURE_SEED + 1, prescales, STRONG_CORRELATION)}
    regions = [r["independence_test"] for r in coincidences["regions"].values()]
    results["pass"] = {
        "chosen design is the best one of the generating model": points["binned"] == CHOSEN,
        "the efficiency alone chooses another point": points["efficiency_only"] != points["binned"],
        "the live fraction at the mean rate chooses another point": points["mean_rate"] != points["binned"],
        "both other points are at least 3 paired sigma worse": all(d and d["sigma"] >= 3 for d in results["search"]["paired_differences"].values()),
        "every budget holds in every orbit bin": rates["ok"] is True and chosen["evaluation"]["budgets"] == "hold",
        "rates agree with the generating model within 4 sigma": bool(all(
            abs(s["or_rate_hz"] - r) < 4 * s["or_rate_uncertainty_hz"] for s, r in zip(stages, truth["binned"]["input_rate_hz"]))),
        "within a bin the spread of the rate changes the yield by less than 0.1 of its uncertainty":
            abs(results["search"]["within_bin_term"]) < 0.1 * results["search"]["evaluation_yield_uncertainty"],
        "every variation passes": all(r["passed"] for r in variations),
        "live fractions are not below those of the sizing": bool((truth["binned"]["live_fraction"] >= PLANNING_LIVE_FRACTION).all()),
        "the pair test finds dependent planes": all(r["pair_excess_sigma"] > 5 for r in regions),
        "delayed planes give the observed accidentals within 4 sigma": bool(all(
            abs(r["accidentals_observed_hz"] - r["accidentals_from_delayed_planes_hz"]) < 4 * np.hypot(
            r["accidentals_observed_error_hz"], r["accidentals_from_delayed_planes_error_hz"]) for r in regions)),
        **bias_criteria(results)}
    write_json(project / "results.json", results)
    results = json.loads((project / "results.json").read_text(encoding="utf-8"))
    (project / "report.md").write_text(report_text(results), encoding="utf-8")
    name_folders(project / "artifacts" / "computational_run.json", project)
    design = project / "artifacts" / "trigger_design.json"
    write_json(design, design_artifact(json.loads(design.read_text(encoding="utf-8")), results, {
        "results": reference_to(project, "results.json"), "search_run": reference_to(project, "artifacts/computational_run.json"),
        "registration": reference_to(project, "decisions/objective.json"), "exposure_record": reference_to(project, "exposure.json")}))
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=HERE / "output")
    parser.add_argument("--with-samples", action="store_true", help="also write the event samples and the cut flow")
    options = parser.parse_args(argv)
    with repro.on(), tempfile.TemporaryDirectory() as name:
        project = Path(name) / "project"
        results = run(project)
        for file in [path.relative_to(project) for path in project.rglob("*") if path.is_file()] if options.with_samples else COMMITTED:
            (options.out / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project / file, options.out / file)
    for name, passed in results["pass"].items():
        print("pass" if passed else "FAIL", name)
    return 0 if all(results["pass"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
