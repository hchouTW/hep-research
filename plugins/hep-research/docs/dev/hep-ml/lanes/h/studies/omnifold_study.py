#!/usr/bin/env python3
"""Study of omnifold_train.py: the rows of the card with toys.

  omnifold_study.py run ROW --toys FIRST STOP --out FILE [--processes N]   toys of one row; numbers, no verdict
  omnifold_study.py judge FOLDER --out FILE                                adds the parts and applies the conditions of the card
Seed of a toy: the base seed of the row plus the number of the toy.
"""
import argparse
import json
import resource
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import omnifold_toys as toys  # noqa: E402

PRIOR, TRUTH, TRUTH_UNMATCHED = (0.0, 1.0), (0.2, 0.8), (0.3, 0.9)
BIN_EDGES = [-9.0, -1.0, -0.4, 0.0, 0.4, 1.0, 9.0]
SEEN = 10 ** 6  # first id of the measured events
SELECTIONS = {"id": "id", "group": "id", "particle_selection": "pass_particle", "detector_selection": "pass_detector"}
NORMAL = 1.0


def contents(result) -> list:
    return [entry["contents"] for entry in result["histograms"]["iterations"]]


def moments(weight, t) -> list:
    """Yield, mean and width per iteration."""
    t, total = np.nan_to_num(t)[:, None], weight.sum(axis=0)
    mean = (weight * t).sum(axis=0) / total
    return [total.tolist(), mean.tolist(), np.sqrt((weight * (t - mean) ** 2).sum(axis=0) / total).tolist()]


INCONCLUSIVE = []  # reasons of the runs of this toy that were not ok


def checked(result) -> dict:
    """Every finished run is compared, whatever its verdict: a choice by the verdict would bias the comparison."""
    if not result["written"] or result["code"] not in (0, 3):
        raise RuntimeError(json.dumps(result["stdout"])[:2000])
    if result["code"]:
        INCONCLUSIVE.append([reason[:200] for reason in result["stdout"]["reasons"]])
    return result


def gaussian_pair(seed: int, events: int, truth):
    rng = np.random.default_rng(seed)
    return toys.gaussian_events(rng, events, *PRIOR, 0), toys.gaussian_events(rng, events, *truth, SEEN)


def closure_same_rows(seed: int) -> dict:
    simulation, _ = gaussian_pair(seed, 10_000, PRIOR)
    result = checked(toys.run_tool(simulation, toys.as_measured(simulation), toys.configuration(training={"subsample": 1.0}, seed=seed)))
    return {"largest_change": float(np.abs(result["arrays"]["weight"] - 1).max())}


def closure_other_events(seed: int, backend: str, events: int) -> dict:
    simulation, measured = gaussian_pair(seed, events, PRIOR)
    result = checked(toys.run_tool(simulation, toys.as_measured(measured), toys.configuration(backend=backend, seed=seed)))
    weight = result["arrays"]["weight"]
    return {"contents": (np.array(contents(result)) / events).tolist(), "weight_spread": weight.std(axis=0).tolist()}


def shifted_gaussian(seed: int, backend: str, events: int) -> dict:
    simulation, measured = gaussian_pair(seed, events, TRUTH)
    result = checked(toys.run_tool(simulation, toys.as_measured(measured), toys.configuration(backend=backend, seed=seed)))
    return {"moments": moments(result["arrays"]["weight"], simulation["t"])}


def binned_limit(seed: int) -> dict:
    simulation, measured = gaussian_pair(seed, 20_000, TRUTH)
    expected = toys.matrix_iterations(simulation, measured, BIN_EDGES, BIN_EDGES, 5)
    names = range(len(BIN_EDGES) - 1)
    found = {}
    for name, folds, rounds in (("converged", 1, 200), ("cross-fitted", 5, 200), ("50 trees", 1, 50)):
        config = toys.configuration(particle_features=[f"t{j}" for j in names], detector_features=[f"r{j}" for j in names], folds=folds, seed=seed, stopping="early",  # compared iteration by iteration
                                    training={"rounds": rounds, "rounds_of_averages": rounds, "subsample": 1.0}, histograms={"t": {"column": "t", "edges": BIN_EDGES}})
        result = checked(toys.run_tool(toys.one_hot_table(simulation, BIN_EDGES, True), toys.one_hot_table(measured, BIN_EDGES, False), config))
        found[name] = np.abs((np.array(contents(result)) - expected) / np.sqrt(expected)).max(axis=1).tolist()
    return found


def unmatched(seed: int, backend: str = "xgboost") -> dict:
    events, found = 20_000, {}
    for kind in ("learned", "prior"):
        rng = np.random.default_rng([seed, ("learned", "prior").index(kind)])
        simulation = toys.unmatched_events(rng, events, *PRIOR, 0, kind)
        measured = toys.as_measured(toys.unmatched_events(rng, events, *TRUTH_UNMATCHED, SEEN, kind))
        matched = (simulation["pass_particle"] == 1) & (simulation["pass_detector"] == 1)
        for inefficiency in ("learned", "prior", "left out"):
            left = inefficiency == "left out"
            table = {k: v[matched] for k, v in simulation.items()} if left else simulation
            config = toys.configuration(fakes="none" if left else kind, inefficiency="none" if left else inefficiency, simulation=SELECTIONS, backend=backend, seed=seed)
            result = checked(toys.run_tool(table, measured, config))
            yields, mean, _ = moments(result["arrays"]["weight"], table["t"])
            found[f"fakes {kind}, inefficiency {inefficiency}"] = [(np.array(yields) / events).tolist(), mean]
    return found


def with_background(seed: int) -> dict:
    """The fakes with a fixed density play the background; its simulation has five times the events with weight 0.2."""
    events, found = 20_000, {}
    rng = np.random.default_rng(seed)
    simulation = toys.unmatched_events(rng, events, *PRIOR, 0, "prior")
    simulation = {k: v[simulation["pass_particle"] == 1] for k, v in simulation.items()}
    measured = toys.as_measured(toys.unmatched_events(rng, events, *TRUTH_UNMATCHED, SEEN, "prior"))
    number = rng.poisson(5 * 0.15 * events)
    background = {"id": np.arange(3 * SEEN, 3 * SEEN + number), "r": rng.normal(-1, 0.7, number), "w": np.full(number, 0.2)}
    for treatment in ("add-to-simulation", "subtract-from-data"):
        config = toys.configuration(inefficiency="learned", simulation=SELECTIONS, negative_weights="signed", seed=seed, background={
            "treatment": treatment, "file": "background.npz", "id": "id", "group": "id", "weight": "w"})
        result = checked(toys.run_tool(simulation, measured, config, background=background))
        yields, mean, _ = moments(result["arrays"]["weight"], simulation["t"])
        found[treatment] = [(np.array(yields) / events).tolist(), mean]
    return found


def signed_weights(seed: int) -> dict:
    """4,000 events of weight -1 and 4,000 of weight +1 from another density cancel in the simulation."""
    events, extra = 20_000, 4_000
    simulation, measured = gaussian_pair(seed, events, TRUTH)
    other = toys.gaussian_events(np.random.default_rng([seed, 1]), 2 * extra, 0.5, 0.7, 2 * SEEN)
    table = {k: np.concatenate([simulation[k], other[k]]) for k in simulation}
    table["w"] = np.concatenate([np.ones(events + extra), -np.ones(extra)])
    config = toys.configuration(negative_weights="signed", simulation={"id": "id", "group": "id", "weight": "w"}, seed=seed)
    result = checked(toys.run_tool(table, toys.as_measured(measured), config))
    return {"moments": moments(result["arrays"]["weight"], table["t"])}


def other_prior(seed: int) -> dict:
    """The prior weight turns the simulation into the truth: no bias is left at any iteration."""
    simulation, measured = gaussian_pair(seed, 20_000, TRUTH)
    t = simulation["t"]
    simulation["v"] = np.exp(0.5 * t ** 2 - 0.5 * ((t - TRUTH[0]) / TRUTH[1]) ** 2) / TRUTH[1]
    result = checked(toys.run_tool(simulation, toys.as_measured(measured), toys.configuration(seed=seed), "--prior-weights", "v"))
    return {"moments": moments(result["arrays"]["prior_variation_weight"][:, 0], t)}


def coverage(seed: int) -> dict:
    events = 5_000
    simulation, measured = gaussian_pair(seed, events, TRUTH)
    result = checked(toys.run_tool(simulation, toys.as_measured(measured), toys.configuration(
        seed=seed, bootstrap={"replicas": 25}, limits={"effective_events": 10})))
    entries = [result["histograms"]["iterations"][i] for i in (0, 2, 4)]
    return {"contents": [e["contents"] for e in entries], "error": [np.sqrt(np.diag(e["replica_covariance"])).tolist() for e in entries]}


def large_input(seed: int) -> dict:
    events, rng = 1_000_000, np.random.default_rng([seed, 1])  # not the stream of gaussian_pair: tb would be a copy of t
    simulation, measured = gaussian_pair(seed, events, TRUTH)
    for name in ("b", "c", "d"):
        for table in (simulation, measured):
            table[f"t{name}"] = rng.normal(size=events)
            table[f"r{name}"] = table[f"t{name}"] + rng.normal(0, 0.5, events)
    seen = {k: v for k, v in measured.items() if not k.startswith("t")}
    start = time.time()
    config = toys.configuration(particle_features=["t", "tb", "tc", "td"], detector_features=["r", "rb", "rc", "rd"], seed=seed)
    result = checked(toys.run_tool(simulation, seen, config, "--threads", "4"))
    return {"seconds": time.time() - start, "trainings": result["stdout"]["trainings"], "peak_gb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6}


ROWS = {  # row: (function, toys, base seed)
    "A1": (closure_same_rows, 5, 410_000), "A2": (partial(closure_other_events, backend="xgboost", events=10_000), 40, 420_000),
    "A2-torch": (partial(closure_other_events, backend="torch", events=5_000), 16, 425_000),
    "B1": (partial(shifted_gaussian, backend="xgboost", events=50_000), 40, 430_000),
    "B1-torch": (partial(shifted_gaussian, backend="torch", events=20_000), 16, 435_000),
    "C1": (binned_limit, 20, 440_000), "D1": (unmatched, 20, 450_000), "D2": (with_background, 20, 460_000), "D3": (signed_weights, 20, 470_000),
    "D4": (other_prior, 20, 475_000), "E1": (coverage, 200, 480_000), "F1": (large_input, 1, 490_000)}


def one_toy(row: str, number: int) -> dict:
    function, _, base = ROWS[row]
    INCONCLUSIVE.clear()
    found = function(base + number)
    return {"toy": number, "seed": base + number, **found, "inconclusive": list(INCONCLUSIVE)}


# ---------------------------------------------------------------- conditions

def near(values, expected, allowance: float) -> tuple[bool, list]:
    """|mean over toys - expected| <= 3.5 standard errors + allowance, everywhere. Also the differences."""
    values = np.asarray(values, dtype=float)
    difference = values.mean(axis=0) - np.asarray(expected)
    error = values.std(axis=0, ddof=1) / np.sqrt(len(values))
    return bool((np.abs(difference) <= 3.5 * error + allowance).all()), [difference.tolist(), error.tolist()]


def expected_shares(truth, edges) -> np.ndarray:
    from math import erf, sqrt
    return np.diff([0.5 * (1 + erf((e - truth[0]) / (truth[1] * sqrt(2)))) for e in edges])


def judge(parts: dict) -> dict:
    """The conditions of the card. parts: row -> list of toys."""
    found = {}

    def add(row, passed, **numbers):
        found[row] = {"toys": len(parts[row]), "passed": bool(passed), **numbers}
    sizes = [t["largest_change"] for t in parts["A1"]]
    add("A1", max(sizes) <= 1e-5, largest_change=max(sizes), limit=1e-5)
    for row, allowance in (("A2", 0.005), ("A2-torch", 0.01)):
        shares = expected_shares(PRIOR, toys.EDGES)
        ok, numbers = near([np.array(t["contents"]) / shares - 1 for t in parts[row]], 0.0, allowance)
        add(row, ok, relative_difference_and_error=numbers, allowance=allowance, weight_spread=np.mean([t["weight_spread"] for t in parts[row]], axis=0).tolist())
    closed = np.array(toys.gaussian_iterations(PRIOR, TRUTH, 5)).T
    for row, key, expected, allowance in (("B1", "moments", closed, 0.01), ("B1-torch", "moments", closed, 0.02), ("D3", "moments", closed, 0.01),
                                          ("D4", "moments", np.array([[TRUTH[0]] * 5, [TRUTH[1]] * 5]), 0.01)):
        values = np.array([t[key][1:] for t in parts[row]])
        ok, numbers = near(values, expected, allowance)
        bias = values.mean(axis=0) - np.array(TRUTH)[:, None]
        if row.startswith("B1"):
            ok = ok and bool((np.abs(bias[:, 4]) < np.abs(bias[:, 0]) / 2).all())
        add(row, ok, residual_bias_of_mean=bias[0].tolist(), residual_bias_of_width=bias[1].tolist(), closed_form_bias=(expected - np.array(TRUTH)[:, None]).tolist(),
            difference_and_error=numbers, allowance=allowance)
    largest = {name: np.max([t[name] for t in parts["C1"]], axis=0).tolist() for name in ("converged", "cross-fitted", "50 trees")}
    add("C1", max(largest["converged"]) <= 0.1 and max(largest["cross-fitted"]) <= 1.0, largest_difference_in_statistical_errors=largest,
        limits={"converged": 0.1, "cross-fitted": 1.0})
    ok, entries = True, {}
    for name in (k for k in parts["D1"][0] if k.startswith("fakes")):
        kind, inefficiency = name.removeprefix("fakes ").split(", inefficiency ")
        left = inefficiency == "left out"
        expected = np.array(toys.density_iterations(PRIOR, TRUTH_UNMATCHED, 5, "none" if left else kind, "none" if left else inefficiency, kind)).T
        values = np.array([t[name] for t in parts["D1"]])
        good, numbers = near(values, expected, 0.01)
        last = values.mean(axis=0)[:, 4] - np.array([1.0, TRUTH_UNMATCHED[0]])
        if left:
            good = good and abs(last[0]) >= 0.08
        elif inefficiency == "learned":
            good = good and abs(last[0]) <= 0.02 and abs(last[1]) <= 0.03
        entries[name] = {"passed": bool(good), "bias_of_yield_and_mean_at_5": last.tolist(), "difference_and_error": numbers}
        ok = ok and good
    add("D1", ok, cases=entries)
    ok, entries = True, {}
    for treatment, fakes, seen in (("add-to-simulation", "prior", "prior"), ("subtract-from-data", "none", "none")):
        expected = np.array(toys.density_iterations(PRIOR, TRUTH_UNMATCHED, 5, fakes, "learned", seen)).T
        good, numbers = near([t[treatment] for t in parts["D2"]], expected, 0.01)
        entries[treatment] = {"passed": good, "difference_and_error": numbers}
        ok = ok and good
    add("D2", ok, cases=entries)
    truth = expected_shares(TRUTH, toys.EDGES) * 5_000
    value, error = (np.array([t[k] for t in parts["E1"]]) for k in ("contents", "error"))
    spread, mean_error = value.std(axis=0, ddof=1), np.sqrt((error ** 2).mean(axis=0))
    covered = np.abs(value - truth) <= NORMAL * error
    ratio = mean_error / spread
    add("E1", bool((ratio >= 0.75).all() and (ratio <= 1.5).all()), iterations=[1, 3, 5], replica_error_over_spread=ratio.tolist(), limits=[0.75, 1.5],
        coverage_of_one_standard_error=covered.mean(axis=0).tolist(), bias_over_spread=((value.mean(axis=0) - truth) / spread).tolist(),
        note="a study, no coverage claim; the condition is on the replica errors only")
    add("F1", True, **{k: v for k, v in parts["F1"][0].items() if k not in ("toy", "seed", "inconclusive")}, note="reported, no condition")
    for row, entry in found.items():
        reasons = [r for t in parts[row] for r in t.get("inconclusive", [])]
        entry["runs_not_ok"] = {"runs": len(reasons), "first": reasons[:3]}
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "judge"))
    parser.add_argument("what", help="a row, or the folder of the parts")
    parser.add_argument("--toys", nargs=2, type=int, metavar=("FIRST", "STOP"))
    parser.add_argument("--processes", type=int, default=1)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.action == "run":
        first, stop = args.toys or (0, ROWS[args.what][1])
        with ProcessPoolExecutor(args.processes) as pool:
            result = {"row": args.what, "toys": list(pool.map(one_toy, [args.what] * (stop - first), range(first, stop)))}
        Path(args.out).write_text(json.dumps(result))
        return 0
    parts: dict = {row: [] for row in ROWS}
    for path in sorted(Path(args.what).rglob("part-*.json")):
        part = json.loads(path.read_text())
        parts[part["row"]] += part["toys"]
    for row, (_, wanted, _) in ROWS.items():
        numbers = sorted(t["toy"] for t in parts[row])
        if numbers != list(range(wanted)):
            raise SystemExit(f"row {row}: need the toys 0 to {wanted - 1} once each, got {len(numbers)}")
    found = judge(parts)
    result = {"passed": all(r["passed"] for r in found.values()), "not_met": [k for k, r in found.items() if not r["passed"]], "rows": found}
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: result[k] for k in ("passed", "not_met")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
