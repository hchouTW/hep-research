"""C3: coverage of the 99%-of-plateau threshold interval, and the numbers T0 registers for the turn-on gate.

The task fixes 30 bins, at least 500 events per bin and plateau 0.97. It does not fix the range, mu or sigma, so
REGISTERED is a proposal, and ALTERNATIVES show how far the coverage depends on that choice. "sigma" in the
deterministic clause is read as the standard error of the fitted threshold (see README.md).
"""
import math

import numpy as np
from scipy import stats

from evidence_common import fraction, run_command_line, run_parallel
from turn_on_profile_reference import (endpoints_by_direct_search, fit, fit_with_falling_edge, free_model,
                                       log_shape, profile_delta, profile_interval, threshold)

BINS, PLATEAU, EVENTS = 30, 0.97, 500
REGISTERED = {"low": 0.0, "high": 60.0, "mu": 30.0, "sigma": 5.0}
ALTERNATIVES = ({"low": 0.0, "high": 60.0, "mu": 20.0, "sigma": 5.0},
                {"low": 10.0, "high": 50.0, "mu": 20.0, "sigma": 4.0},
                {"low": 0.0, "high": 100.0, "mu": 40.0, "sigma": 8.0})
GOMPERTZ = {"low": 0.0, "high": 60.0, "mu": 28.0, "sigma": 4.0}
FALLING = {"low": 0.0, "high": 60.0, "mu": 15.0, "sigma": 4.0, "mu_high": 48.0, "sigma_high": 4.0}
BATCH = 4000


def bin_centres(design):
    edges = np.linspace(design["low"], design["high"], BINS + 1)
    return 0.5 * (edges[1:] + edges[:-1])


def generate(design, shape, events, toys, seed):
    x = bin_centres(design)
    efficiency = PLATEAU * np.exp(log_shape(shape, (x - design["mu"]) / design["sigma"]))
    passed = np.random.default_rng(seed).binomial(events, efficiency, size=(toys, BINS)).astype(float)
    truth = float(threshold(shape, design["mu"], design["sigma"], design["high"]))
    return x, passed, truth


def coverage_batch(design, events, toys, seed, with_interval):
    """Counts for one batch: profile coverage for Delta(2 NLL) of 1, 2 and 1/2, Hessian coverage, failures."""
    x, passed, truth = generate(design, "erf", events, toys, seed)
    result = fit(x, passed, float(events), x_max=design["high"])
    q, _, converged = profile_delta(x, passed, float(events), result, np.full(toys, truth))
    counts = {"toys": toys, "failed": int(np.count_nonzero(~(result["converged"] & converged))),
              "profile": int(np.count_nonzero(q <= 1)), "threshold_doubled": int(np.count_nonzero(q <= 2)),
              "threshold_halved": int(np.count_nonzero(q <= 0.5)),
              "hessian": int(np.count_nonzero(np.abs(result["threshold"] - truth) <= result["hessian_error"]))}
    if with_interval:
        interval = profile_interval(x, passed, float(events), result)
        counts["interval_failed"] = int(np.count_nonzero(interval["failed"]))
        counts["interval"] = int(np.count_nonzero((interval["low"] <= truth) & (truth <= interval["high"])))
    return counts


def coverage(design, events, toys, seed, processes, with_interval=False):
    batches = [(design, events, min(BATCH, toys), seed * 10_000 + i, with_interval)
               for i in range(max(1, toys // BATCH))]
    parts = run_parallel(coverage_batch, batches, processes)
    total = {key: sum(part[key] for part in parts) for key in parts[0]}
    result = {"design": design, "events_per_bin": events, "seed": seed, "not_converged": total["failed"]}
    for key in ("profile", "hessian", "threshold_doubled", "threshold_halved", "interval"):
        if key in total:
            result[key] = fraction(total[key], total["toys"])
    if with_interval:
        result["interval_root_failures"] = total["interval_failed"]
    return result


def registered_gate(c_ref):
    """Band, stop rule and power of the C3 coverage gate for a registered c_ref."""
    band = 3.29 * math.sqrt(c_ref * (1 - c_ref) * (1 / 2000 + 1 / 4000))

    def rejection(c):
        width = math.sqrt(c * (1 - c) / 2000)
        return float(stats.norm.sf((c_ref + band - c) / width) + stats.norm.cdf((c_ref - band - c) / width))
    upper99 = c_ref + 2.58 * math.sqrt(c_ref * (1 - c_ref) / 4000)
    return {"c_ref": c_ref, "half_width": band, "false_fail": float(2 * stats.norm.sf(3.29)),
            "upper_99_bound": upper99, "stop_for_undercoverage": upper99 < 0.65,
            "power_against_coverage_0.843": rejection(0.843), "power_against_coverage_0.520": rejection(0.520)}


def deterministic_clause(toys, seed, processes):
    """Self-agreement of the reference across optimizers, and the miss of Hessian endpoints, on the same toys."""
    x, passed, _ = generate(REGISTERED, "erf", EVENTS, toys, seed)
    result = fit(x, passed, float(EVENTS), x_max=REGISTERED["high"])
    interval = profile_interval(x, passed, float(EVENTS), result)
    second = np.array(run_parallel(endpoints_by_direct_search,
                                   [(x, passed[i], float(EVENTS), "erf", REGISTERED["high"]) for i in range(toys)],
                                   processes))
    first = np.stack([interval["low"], interval["high"]], axis=1)
    error = result["hessian_error"]
    hessian = np.stack([result["threshold"] - error, result["threshold"] + error], axis=1)
    miss = np.abs(hessian - first)
    return {"toys": toys, "seed": seed, "root_failures": int(interval["failed"].sum()),
            "largest_disagreement_of_two_optimizers_in_threshold_errors":
                float(np.max(np.abs(second - first) / error[:, None])),
            "mean_signed_shift_in_threshold_errors": {
                "low": float(np.mean((first[:, 0] - hessian[:, 0]) / error)),
                "high": float(np.mean((first[:, 1] - hessian[:, 1]) / error))},
            "hessian_miss_in_threshold_errors": {
                "low_side_mean": float(np.mean(miss[:, 0] / error)), "high_side_mean": float(np.mean(miss[:, 1] / error)),
                "smallest_of_larger_side": float(np.min(miss.max(axis=1) / error)),
                "toys_missing_by_more_than_1e-3": int(np.count_nonzero(miss.max(axis=1) / error > 1e-3)),
                "toys_missing_by_more_than_3e-3": int(np.count_nonzero(miss.max(axis=1) / error > 3e-3))},
            "hessian_miss_in_turn_on_widths": {
                "largest": float(np.max(miss) / REGISTERED["sigma"]),
                "toys_missing_by_more_than_1e-3": int(np.count_nonzero(miss.max(axis=1) / REGISTERED["sigma"] > 1e-3))},
            "threshold_error_over_turn_on_width": float(np.mean(error) / REGISTERED["sigma"])}


def out_of_family_batch(toys, seed):
    x, passed, truth = generate(GOMPERTZ, "gompertz", EVENTS, toys, seed)
    fits = {shape: fit(x, passed, float(EVENTS), shape, GOMPERTZ["high"]) for shape in ("erf", "logistic", "gompertz")}
    interval = profile_interval(x, passed, float(EVENTS), fits["erf"])
    centre = fits["erf"]["threshold"]
    spreads = {"statistical_only": 0.0,
               "largest_deviation_all_shapes": np.maximum(np.abs(fits["logistic"]["threshold"] - centre),
                                                          np.abs(fits["gompertz"]["threshold"] - centre)),
               "deviation_of_logistic_only": np.abs(fits["logistic"]["threshold"] - centre)}
    ok = ~interval["failed"] & fits["logistic"]["converged"] & fits["gompertz"]["converged"]
    counts = {"toys": toys, "failed": int(np.count_nonzero(~ok))}
    for name, spread in spreads.items():
        low = centre - np.hypot(centre - interval["low"], spread)
        high = centre + np.hypot(interval["high"] - centre, spread)
        counts[name] = int(np.count_nonzero((low <= truth) & (truth <= high)))
    counts["bias_sum"] = float(np.sum(centre - truth))
    counts["error_sum"] = float(np.sum(fits["erf"]["hessian_error"]))
    return counts


def out_of_family(toys, seed, processes):
    batches = max(1, toys // 1000)
    parts = run_parallel(out_of_family_batch, [(min(1000, toys), seed * 10_000 + i) for i in range(batches)], processes)
    total = {key: sum(part[key] for part in parts) for key in parts[0]}
    result = {"truth": GOMPERTZ, "fit": "erf", "seed": seed, "failures": total["failed"],
              "mean_bias": total["bias_sum"] / total["toys"], "mean_statistical_error": total["error_sum"] / total["toys"]}
    for name in ("statistical_only", "largest_deviation_all_shapes", "deviation_of_logistic_only"):
        c = fraction(total[name], total["toys"])
        c["gate_lower_limit"] = c["value"] - 3 * math.sqrt(c["value"] * (1 - c["value"]) / 2000)
        result[name] = c
    ratio = math.sqrt(1 / 2000) / math.sqrt(1 / 2000 + 1 / total["toys"])
    result["false_fail_including_reference_error"] = float(stats.norm.sf(3 * ratio))
    return result


def falling_edge_batch(toys, seed):
    x = bin_centres(FALLING)
    theta = np.array([[PLATEAU, FALLING["mu"], math.log(FALLING["sigma"]), FALLING["mu_high"],
                       math.log(FALLING["sigma_high"])]])
    efficiency = free_model("erf", x, falling=True)(theta, slice(None))[0][0]
    passed = np.random.default_rng(seed).binomial(EVENTS, efficiency, size=(toys, BINS)).astype(float)
    result = fit_with_falling_edge(x, passed, float(EVENTS))
    return result["mu_high"], int(np.count_nonzero(~result["converged"]))


def falling_edge(fast, seed):
    """Pull of the fitted high-edge position; sigma_true comes from its own ensemble of 4000 toys."""
    width_toys, bias_toys = (500, 500) if fast else (4000, 40_000)
    positions, failures = falling_edge_batch(width_toys, seed * 10 + 1)
    sigma_true = positions.std(ddof=1)
    many, more_failures = falling_edge_batch(bias_toys, seed * 10 + 2)
    intrinsic = (many.mean() - FALLING["mu_high"]) / sigma_true
    width = many.std(ddof=1) / sigma_true / math.sqrt(2000)

    def rejection(bias):
        return float(stats.norm.sf((0.11 - bias - intrinsic) / width) + stats.norm.cdf((-0.11 - bias - intrinsic) / width))
    return {"truth": FALLING, "not_converged": failures + more_failures, "sigma_true": sigma_true,
            "intrinsic_mean_pull": intrinsic, "error_of_intrinsic_mean_pull": 1 / math.sqrt(bias_toys),
            "false_fail": rejection(0.0),
            "power_against_edge_bias_in_sigma": {str(b): min(rejection(b), rejection(-b)) for b in (0.15, 0.2, 0.25)}}


def compute(seed, fast, processes):
    toys = 1000 if fast else 100_000
    scan = [coverage(REGISTERED, events, toys, seed + i, processes) for i, events in enumerate((50, 200, 500))]
    scan += [coverage(design, EVENTS, toys, seed + 3 + i, processes) for i, design in enumerate(ALTERNATIVES)]
    scan += [coverage(design, 50, toys, seed + 6 + i, processes) for i, design in enumerate(ALTERNATIVES)]
    reference = coverage(REGISTERED, EVENTS, 1000 if fast else 4000, 403, processes, with_interval=True)
    c = 0.67
    band = 2.58 * math.sqrt(0.6827 * 0.3173 / 2000)
    spread = math.sqrt(0.662 * 0.338 / 2000)
    return {
        "coverage_scan": scan,
        "registered_reference": reference, "registered_gate": registered_gate(reference["interval"]["value"]),
        "deterministic_clause": deterministic_clause(20 if fast else 200, 6101, processes),
        "out_of_family": out_of_family(1000 if fast else 20_000, 405, processes),
        "falling_edge": falling_edge(fast, 408),
        "arithmetic": {
            "coverage_for_doubled_threshold": 2 * stats.norm.cdf(math.sqrt(2)) - 1,
            "coverage_for_halved_threshold": 2 * stats.norm.cdf(math.sqrt(0.5)) - 1,
            "spurious_stop_if_point_estimate_rule_and_true_0.66":
                stats.norm.cdf((0.65 - 0.66) / math.sqrt(0.66 * 0.34 / 4000)),
            "fail_of_2.58_sigma_band_around_0.6827_if_true_0.662":
                stats.norm.cdf((0.6827 - band - 0.662) / spread) + stats.norm.sf((0.6827 + band - 0.662) / spread),
            "false_fail_of_out_of_family_clause_with_4000_reference_toys":
                stats.norm.sf(3 / math.sqrt(1.5)),
            "band_half_width_at_0.67": 3.29 * math.sqrt(c * (1 - c) * (1 / 2000 + 1 / 4000))},
    }


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=31)
