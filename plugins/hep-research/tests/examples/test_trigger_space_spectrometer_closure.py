"""Truth ensembles behind the closure and the objective comparison of examples/trigger-space-spectrometer, and their fast checks.

The yields are computed here a second time, without the optimizer: an ensemble of thousands of replicas needs it, and it checks the tool.
Command line, for the registered numbers (seeds of the ensembles, never those of the gates):
  python3 -m tests.examples.test_trigger_space_spectrometer_closure objectives|closure --seed N --replicas M [--correlation X] [--processes 8]"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

try:
    import numpy as np
    from scipy import stats
    from tests.examples.trigger_closure import clopper_pearson, closure_gate
except ImportError:
    np = None

PLUGIN = Path(__file__).resolve().parents[2]
RUN = PLUGIN / "examples" / "trigger-space-spectrometer" / "run.py"
# The prescales that the sizing gives (output/results.json holds them; test_trigger_space_spectrometer.py compares).
PRESCALES = {"low_cutoff": {"negative": 1, "charge_one": 200, "high_charge": 1, "unbiased": 55, "calorimeter": 85},
             "middle_cutoff": {"negative": 1, "charge_one": 50, "high_charge": 1, "unbiased": 89, "calorimeter": 32},
             "high_cutoff": {"negative": 1, "charge_one": 20, "high_charge": 1, "unbiased": 330, "calorimeter": 10}}
OBJECTIVES = ("binned", "efficiency_only", "mean_rate")


def load_example():
    if "trigger_space_spectrometer_run" not in sys.modules:
        spec = importlib.util.spec_from_file_location("trigger_space_spectrometer_run", RUN)
        sys.modules[spec.name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[spec.name])
    return sys.modules["trigger_space_spectrometer_run"]


# ---- the three objectives, without the optimizer

def designs(example) -> list:
    """Every threshold and number of planes with the lowest offline cut on the plateau; a higher cut only loses signal at the same rate."""
    return [{"threshold": t, "planes": k, "offline_cut": t + example.OFFLINE_MARGIN} for t in example.THRESHOLDS for k in (3, 4)]


def input_rates(example, events: dict, design: dict):
    """Rate per bin, with the probability that the prescales lose an event that fired several paths as a product."""
    lost = np.ones(len(events["event"]))
    for path, fired in example.fired_paths(events, design).items():
        prescale = np.array([PRESCALES[column][path] for column in example.COLUMNS])[events["prescale_column"]]
        lost *= np.where(fired, 1 - 1 / prescale, 1.0)
    return np.bincount(events["orbit_bin"], events["weight_hz"] * (1 - lost), example.BINS)


def yields(example, rates: dict, signal: dict, design: dict) -> dict:
    kept = example.fired_paths(signal, design)["negative"] & (signal["planes_hit"] >= 3) & (signal["offline_score"] >= design["offline_cut"])
    efficiency = np.bincount(signal["orbit_bin"][kept], minlength=example.BINS) / np.bincount(signal["orbit_bin"], minlength=example.BINS)
    rate, expected = input_rates(example, rates, design), efficiency * example.SIGNAL_HZ * example.WALL_CLOCK_S
    return {"binned": float((expected / (1 + rate * example.DEAD_TIME_S)).sum()), "efficiency_only": float(expected.sum()),
            "mean_rate": float(expected.sum() / (1 + (example.TIME_SHARE * rate).sum() * example.DEAD_TIME_S))}


def objective_replica(seed) -> dict:
    """Points that the objectives choose on an optimization sample, and the binned yields of all designs on an evaluation sample."""
    example = load_example()
    menu, tables = designs(example), []
    for stream in seed.spawn(2):
        rng = np.random.default_rng(stream)
        rates, signal = example.rate_sample(rng, 0), example.signal_sample(rng, 0)
        tables.append([yields(example, rates, signal, design) for design in menu])
    return {"chosen": {o: int(np.argmax([row[o] for row in tables[0]])) for o in OBJECTIVES}, "evaluation": [row["binned"] for row in tables[1]]}


def objective_ensemble(seed: int, replicas: int, processes: int = 1) -> dict:
    example = load_example()
    menu = designs(example)
    rows = spread_over(objective_replica, np.random.SeedSequence(seed).spawn(replicas), processes)
    true = {o: int(np.argmax([example.true_yields(d, PRESCALES)[o] for d in menu])) for o in OBJECTIVES}
    values = np.array([row["evaluation"] for row in rows])
    result = {"seed": seed, "replicas": replicas, "designs": menu, "best_in_truth": {o: menu[i] for o, i in true.items()},
              "times_chosen": {o: np.bincount([row["chosen"][o] for row in rows], minlength=len(menu)).tolist() for o in OBJECTIVES}}
    for objective in OBJECTIVES[1:]:
        difference = 1 - values[:, true[objective]] / values[:, true["binned"]]       # relative, as the optimizer reports it
        margin = difference.mean() / difference.std(ddof=1)
        exact = 1 - example.true_yields(menu[true[objective]], PRESCALES)["binned"] / example.true_yields(menu[true["binned"]], PRESCALES)["binned"]
        result[objective] = {"mean_difference": difference.mean(), "paired_sigma": difference.std(ddof=1), "true_difference": exact, "margin_sigma": margin,
                             "margin_lower_95": margin - 1.645 * np.sqrt((1 + margin ** 2 / 2) / replicas),
                             "replicas_below_3_sigma": int((difference < 3 * difference.std(ddof=1)).sum())}
    return result


# ---- closure

def closure_replica(task) -> dict:
    """Efficiencies of the unbiased path in the closure bins with their intervals, and the bias check."""
    seed, correlation = task
    example = load_example()
    expected = example.expected_probes(PRESCALES)
    counts = example.replica(np.random.default_rng(seed), expected, correlation)
    probes, passed = counts["unbiased"]
    low, high = clopper_pearson(passed, probes)
    return {"estimate": passed / probes, "low": low, "high": high, "z": example.bias_check(counts, expected)["z"]}


def closure_replicas(seeds, correlation: float = 0.0, processes: int = 1) -> dict:
    rows = spread_over(closure_replica, [(seed, correlation) for seed in seeds], processes)
    return {key: np.array([row[key] for row in rows]) for key in rows[0]}


def closure_ensemble(seed: int, replicas: int, correlation: float = 0.0, processes: int = 1) -> dict:
    """Spread, correlations and bias of the pulls, and what the gate says of blocks of 200 replicas."""
    example = load_example()
    truth, sigma, expected = example.closure_truth(PRESCALES), example.sigma_true(PRESCALES), example.expected_probes(PRESCALES)
    r = closure_replicas(np.random.SeedSequence(seed).spawn(replicas), correlation, processes)
    pulls = (r["estimate"] - truth) / sigma
    blocks = [closure_gate(r["estimate"][i:i + 200], truth, sigma, r["low"][i:i + 200], r["high"][i:i + 200]) for i in range(0, replicas - 199, 200)]
    flagged = np.abs(r["z"]) > stats.norm.isf(example.ALPHA_CHECK / 2)
    correlations = np.corrcoef(pulls.T) - np.eye(len(truth))
    return {"seed": seed, "replicas": replicas, "correlation": correlation, "bins": example.CLOSURE_BINS, "truth": truth, "sigma_true": sigma,
            "expected_probes": expected["unbiased"], "smaller_side": expected["unbiased"] * np.minimum(truth, 1 - truth),
            "pull_mean": pulls.mean(axis=0), "pull_width": pulls.std(axis=0, ddof=1),
            "expected_pull_shift": example.injected_shift(PRESCALES, correlation) / sigma,
            "mean_pull_spread_times_sqrt_bins": pulls.mean(axis=1).std(ddof=1) * np.sqrt(len(truth)), "largest_bin_correlation": np.abs(correlations).max(),
            "coverage": ((r["low"] <= truth) & (truth <= r["high"])).mean(axis=0), "blocks_passed": sum(b["passed"] for b in blocks), "blocks": len(blocks),
            "sigma_check": example.check_resolution(expected), "z_mean": r["z"].mean(), "z_width": r["z"].std(ddof=1),
            "flagged": int(flagged.sum()), "flagged_per_block": flagged[:len(blocks) * 200].reshape(-1, 200).sum(axis=1)}


def expected_power(correlation: float, replicas: int = 200) -> dict:
    """Power of the mean-pull clause of the gate, and the mean of the bias check in units of sigma_check, for an injected correlation."""
    example = load_example()
    expected, shift = example.expected_probes(PRESCALES), example.injected_shift(PRESCALES, correlation)
    units = float(-(shift / example.sigma_true(PRESCALES)).sum() * np.sqrt(replicas / len(shift)))
    return {"mean_pull_units": units, "power_of_mean_pull": float(stats.norm.sf(3.29 - units)),
            "bias_check_sigma": float(-(example.check_weights(expected) @ shift[:example.BINS]) / example.check_resolution(expected))}


def spread_over(function, tasks: list, processes: int) -> list:
    if processes == 1:
        return [function(task) for task in tasks]
    with ProcessPoolExecutor(processes) as pool:
        return list(pool.map(function, tasks, chunksize=max(1, len(tasks) // (8 * processes))))


# ---- fast checks; the gates themselves are registered first and run later

SMOKE_SEED = 5150                                                 # of these checks only


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class EnsembleTest(unittest.TestCase):
    def test_yields_agree_with_the_optimizer(self):
        """The same events, both implementations: figure of merit and chosen point of each objective."""
        example = load_example()
        with tempfile.TemporaryDirectory() as name:
            files = example.draw_samples(SMOKE_SEED, Path(name))
            loaded = {role: [dict(np.load(file)) for file in pair] for role, pair in files.items()}
            for objective in OBJECTIVES:
                chosen = example.optimize(example.search_problem(files, PRESCALES, objective), Path(name))["chosen"]
                mine = [yields(example, *loaded["optimization"], design)[objective] for design in designs(example)]
                self.assertEqual(chosen["design"], designs(example)[int(np.argmax(mine))], objective)
                self.assertAlmostEqual(chosen["optimization"]["figure_of_merit"] / max(mine), 1, delta=1e-9)
                there = yields(example, *loaded["evaluation"], chosen["design"])[objective]
                self.assertAlmostEqual(chosen["evaluation"]["figure_of_merit"] / there, 1, delta=1e-9)

    def test_injected_shift_is_that_of_the_events(self):
        """The closed form of the shift against a few replicas with a strong correlation; within 4.5 standard errors in every bin."""
        example = load_example()
        r = closure_replicas(np.random.SeedSequence(SMOKE_SEED).spawn(8), 0.5)
        pulls = (r["estimate"] - example.closure_truth(PRESCALES) - example.injected_shift(PRESCALES, 0.5)) / example.sigma_true(PRESCALES)
        self.assertLess(np.abs(pulls.mean(axis=0) * np.sqrt(8)).max(), 4.5)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("study", choices=("objectives", "closure", "power"))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--replicas", type=int, default=2000)
    parser.add_argument("--correlation", type=float, default=0.0)
    parser.add_argument("--processes", type=int, default=8)
    a = parser.parse_args(argv)
    result = (objective_ensemble(a.seed, a.replicas, a.processes) if a.study == "objectives" else expected_power(a.correlation) if a.study == "power"
              else closure_ensemble(a.seed, a.replicas, a.correlation, a.processes))
    print(json.dumps(result, indent=1, default=lambda x: x.tolist()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
