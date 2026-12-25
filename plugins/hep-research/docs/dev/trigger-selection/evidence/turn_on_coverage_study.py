"""C3: coverage of the 99%-of-plateau threshold interval, and the numbers T0 registers for the turn-on gate.

The task fixes 30 bins, at least 500 events per bin and plateau 0.97. It does not fix the range, mu or sigma, so
REGISTERED is a proposal, and ALTERNATIVES show how far the coverage depends on that choice. "sigma" in the
deterministic clause is read as the standard error of the fitted threshold (see README.md).
"""
import math

import numpy as np
from scipy import optimize, stats

from evidence_common import fraction, run_command_line, run_parallel
from turn_on_profile_reference import (SHAPES, direct_search, endpoints_by_constrained_optimization,
                                       endpoints_by_direct_search, fisher_scoring, fit, fit_with_falling_edge, free_model,
                                       location_at_threshold, log_shape, negative_log_likelihood, profile_delta,
                                       profile_interval, shape_spread, starting_values, threshold)

BINS, PLATEAU, EVENTS = 30, 0.97, 500
REGISTERED = {"low": 0.0, "high": 60.0, "mu": 30.0, "sigma": 5.0}
ALTERNATIVES = ({"low": 0.0, "high": 60.0, "mu": 20.0, "sigma": 5.0},
                {"low": 10.0, "high": 50.0, "mu": 20.0, "sigma": 4.0},
                {"low": 0.0, "high": 100.0, "mu": 40.0, "sigma": 8.0})
# The curve is still rising at the upper end, so the plateau value (maximum over the range) is not the asymptote A.
UNREACHED = {"low": 0.0, "high": 60.0, "mu": 45.0, "sigma": 6.0}
TOLERANCE = 1e-3  # of the deterministic clause, in standard errors of the threshold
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


def _exceeding(difference):
    """Per-toy distance in threshold errors: how a wrong definition shows up against TOLERANCE."""
    failed = np.isnan(difference)  # a wrong implementation without a result is rejected, too
    result = {"smallest": float(np.nanmin(difference)), "median": float(np.nanmedian(difference)),
              "largest": float(np.nanmax(difference)), "toys_rejected": int(np.count_nonzero(~(difference <= TOLERANCE)))}
    return {**result, "toys_without_result": int(failed.sum())} if failed.any() else result


def _direct_threshold(x, passed, shape, x_max):
    return direct_search(x, passed, float(EVENTS), shape, x_max)[0]


def _smallest_failing(function, centre, step):
    """Endpoints where 2*(NLL - NLL_min) of `function(t)` reaches 1, by bisection for all toys together."""
    ends = []
    for sign in (-1.0, 1.0):
        low, high = np.zeros(centre.size), step.copy()
        for _ in range(60):  # widen where the end is not yet outside
            inside = function(centre + sign * high) < 1.0
            if not inside.any():
                break
            high = np.where(inside, 1.3 * high, high)
        for _ in range(50):
            middle = 0.5 * (low + high)
            inside = function(centre + sign * middle) < 1.0
            low, high = np.where(inside, middle, low), np.where(inside, high, middle)
        ends.append(centre + sign * 0.5 * (low + high))
    return np.stack(ends, axis=1)


def _least_squares_threshold(x, passed, trials, start, x_max):
    """Threshold of a chi-square fit to the efficiencies with errors from the data (wrong at low counts)."""
    ratio, smooth = passed / trials, (passed + 1) / (trials + 2)
    error = np.sqrt(smooth * (1 - smooth) / trials)

    def residual(p):
        return (p[0] * np.exp(log_shape("erf", (x - p[1]) / p[2])) - ratio) / error
    p = optimize.least_squares(residual, start, bounds=([0, -np.inf, 1e-3], [1, np.inf, np.inf]), xtol=1e-12).x
    return float(threshold("erf", p[1], p[2], x_max))


def wrong_implementations(x, passed, trials, design, result, first, spread):
    """Distance per toy, in threshold errors, between the reference and plausible wrong implementations."""
    x_max, error, centre = design["high"], result["hessian_error"], result["threshold"]
    start = starting_values(x, passed, trials)
    toys = len(passed)

    def fixed_nuisance(t):
        mu, _ = location_at_threshold("erf", t, result["sigma"], x_max)
        curve = result["amplitude"][:, None] * np.exp(log_shape("erf", (x - mu[:, None]) / result["sigma"][:, None]))
        return 2.0 * (negative_log_likelihood(passed, trials, curve) - result["nll"])

    def bin_average(theta, rows):
        parts = [free_model("erf", x + shift)(theta, rows) for shift in np.sqrt(0.6) * 0.5 * (x[1] - x[0]) * np.array([-1, 0, 1])]
        return tuple(sum(w * part[i] for w, part in zip((5 / 18, 8 / 18, 5 / 18), parts)) for i in (0, 1))
    averaged = fisher_scoring(bin_average, start, passed, trials, upper=[1.0, np.inf, np.inf])[0]
    last_bin = profile_interval(x, passed, trials, fit(x, passed, trials, "erf", float(x[-1])))
    unbounded = {}
    for shape in SHAPES:
        theta = fisher_scoring(free_model(shape, x), start, passed, trials)[0]
        unbounded[shape] = threshold(shape, theta[:, 1], np.exp(theta[:, 2]), x_max)
    unbounded_spread = np.maximum(np.abs(unbounded["logistic"] - unbounded["erf"]), np.abs(unbounded["gompertz"] - unbounded["erf"]))
    chi_square = np.array([_least_squares_threshold(x, passed[i], trials, (min(result["amplitude"][i], 0.999), result["mu"][i],
                                                                         result["sigma"][i]), x_max) for i in range(toys)])
    statistical = np.abs(first - centre[:, None])

    def ends(low_high):
        return np.max(np.abs(low_high - first), axis=1) / error
    quadrature = np.hypot(statistical, spread[:, None])
    return {
        "endpoints": {"nuisance parameters fixed at the best fit": _exceeding(ends(_smallest_failing(fixed_nuisance, centre, 0.5 * error))),
                      "Delta(2 NLL) = 2": _exceeding(ends(_scaled_interval(x, passed, trials, result, 2.0))),
                      "Delta(2 NLL) = 0.5": _exceeding(ends(_scaled_interval(x, passed, trials, result, 0.5))),
                      "plateau at the last bin centre": _exceeding(ends(np.stack([last_bin["low"], last_bin["high"]], axis=1)))},
        "central_threshold": {"efficiency averaged over the bin": _exceeding(
                                  np.abs(threshold("erf", averaged[:, 1], np.exp(averaged[:, 2]), x_max) - centre) / error),
                              "chi-square fit": _exceeding(np.abs(chi_square - centre) / error),
                              "amplitude without its bound": _exceeding(np.abs(unbounded["erf"] - centre) / error)},
        "shape_spread": {"amplitude without its bound": _exceeding(np.abs(unbounded_spread - spread) / error)},
        "combined_interval": {"linear sum of the two parts": _exceeding(
                                  np.max(np.abs(statistical + spread[:, None] - quadrature), axis=1) / error),
                              "spread left out": _exceeding(np.max(np.abs(statistical - quadrature), axis=1) / error)}}


def _scaled_interval(x, passed, trials, result, delta):
    interval = profile_interval(x, passed, trials, result, delta=delta)
    return np.stack([interval["low"], interval["high"]], axis=1)


def deterministic_clause(design, truth_shape, toys, seed, processes):
    """Per-toy comparison of interval endpoints and shape spread: self-agreement of the reference across two
    optimizers, and the distance of the wrong definitions the clause must reject. All in threshold errors."""
    x, passed, _ = generate(design, truth_shape, EVENTS, toys, seed)
    trials, x_max = float(EVENTS), design["high"]
    spread, fits = shape_spread(x, passed, trials, x_max)
    result = fits["erf"]
    error = result["hessian_error"]
    interval = profile_interval(x, passed, trials, result)
    first = np.stack([interval["low"], interval["high"]], axis=1)
    second = np.array(run_parallel(endpoints_by_direct_search,
                                   [(x, passed[i], trials, "erf", x_max) for i in range(toys)], processes))
    hessian = np.stack([result["threshold"] - error, result["threshold"] + error], axis=1)
    asymptote_fit = fit(x, passed, trials, "erf", 1e6)  # so far beyond the range that G = 1: plateau value = A
    asymptote = profile_interval(x, passed, trials, asymptote_fit)

    def distance(endpoints):
        return np.max(np.abs(endpoints - first), axis=1) / error
    direct = np.array(run_parallel(_direct_threshold, [(x, passed[i], shape, x_max) for shape in SHAPES
                                                       for i in range(toys)], processes)).reshape(3, toys)
    direct_spread = np.maximum(np.abs(direct[1] - direct[0]), np.abs(direct[2] - direct[0]))
    values = np.stack([fits[shape]["threshold"] for shape in SHAPES])
    alternatives = {"logistic only": np.abs(values[1] - values[0]),
                    "half range": 0.5 * (values.max(axis=0) - values.min(axis=0)),
                    "standard deviation": values.std(axis=0, ddof=1)}
    return {"design": design, "truth": truth_shape, "toys": toys, "seed": seed, "tolerance": TOLERANCE,
            "reference_failures": {"interval": int(interval["failed"].sum()),
                                   **{shape + " fit": int(np.count_nonzero(~fits[shape]["converged"]))
                                      for shape in SHAPES}},
            "toys_with_amplitude_at_its_bound": {shape: int(np.count_nonzero(fits[shape]["amplitude"] >= 1.0))
                                                 for shape in SHAPES},
            "mean_threshold_error": float(error.mean()),
            "endpoints": {"second_optimizer": _exceeding(distance(second)), "hessian_interval": _exceeding(distance(hessian)),
                          "asymptote_as_plateau": _exceeding(distance(np.stack([asymptote["low"], asymptote["high"]], axis=1))),
                          "asymptote_failures": int(asymptote["failed"].sum())},
            "mean_signed_shift_of_profile_endpoints": ((first - hessian) / error[:, None]).mean(axis=0),
            "toys_with_hessian_miss_above_1e-3_turn_on_widths":
                int(np.count_nonzero(np.max(np.abs(hessian - first), axis=1) / design["sigma"] > 1e-3)),
            "wrong_implementations": wrong_implementations(x, passed, trials, design, result, first, spread),
            "shape_spread": {"mean_in_threshold_errors": float(np.mean(spread / error)),
                             "second_optimizer": _exceeding(np.abs(direct_spread - spread) / error),
                             **{name: _exceeding(np.abs(value - spread) / error) for name, value in alternatives.items()}}}


def out_of_family_batch(toys, seed):
    x, passed, truth = generate(GOMPERTZ, "gompertz", EVENTS, toys, seed)
    spread, fits = shape_spread(x, passed, float(EVENTS), GOMPERTZ["high"])
    interval = profile_interval(x, passed, float(EVENTS), fits["erf"])
    centre = fits["erf"]["threshold"]
    spreads = {"statistical_only": 0.0,
               "largest_deviation_all_shapes": spread,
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


def generate_falling(toys, seed):
    x = bin_centres(FALLING)
    theta = np.array([[PLATEAU, FALLING["mu"], math.log(FALLING["sigma"]), FALLING["mu_high"],
                       math.log(FALLING["sigma_high"])]])
    efficiency = free_model("erf", x, falling=True)(theta, slice(None))[0][0]
    return x, np.random.default_rng(seed).binomial(EVENTS, efficiency, size=(toys, BINS)).astype(float)


def deterministic_falling_edge(toys, seed, processes):
    """Design D: the plateau is a maximum inside the range. Distances in standard errors, as in the other designs."""
    (x, passed), trials = generate_falling(toys, seed), float(EVENTS)
    x_min, x_max = FALLING["low"], FALLING["high"]
    result = fit_with_falling_edge(x, passed, trials, x_min=x_min, x_max=x_max)
    interval = profile_interval(x, passed, trials, result)
    error, centre = result["hessian_error"], result["threshold"]
    first = np.stack([interval["low"], interval["high"]], axis=1)
    second = np.array(run_parallel(endpoints_by_constrained_optimization,
                                   [(x, passed[i], trials, x_min, x_max) for i in range(toys)], processes))
    edge, parameters = result["edge"], [result[name] for name in ("mu", "sigma", "mu_high", "sigma_high")]
    top = edge.maximum(*parameters)

    def crossing(level, low, high, rising):
        for _ in range(70):
            middle = 0.5 * (low + high)
            below = (edge.parts(middle, *parameters)[0] < level + np.log(0.99)) == rising
            low, high = np.where(below, middle, low), np.where(below, high, middle)
        return 0.5 * (low + high)
    start = result["mu"] - 40 * result["sigma"]
    end_value = edge.parts(np.full(toys, x_max), *parameters)[0]
    last_bin_value = edge.parts(np.full(toys, x[-1]), *parameters)[0]
    with np.errstate(all="ignore"):  # this model does not describe the data; some fits run away
        rising_only = fit(x, passed, trials, "erf", x_max)
    hessian = np.stack([centre - error, centre + error], axis=1)
    position_error = result["mu_high_error"]
    wrong = {"plateau = value at the upper end of the range": crossing(end_value, start, top, True),
             "plateau = value at the last bin centre": crossing(last_bin_value, start, top, True),
             "plateau = asymptote A": crossing(np.zeros(toys), start, top, True),
             "crossing on the falling side": crossing(edge.parts(top, *parameters)[0], top, np.full(toys, x_max), False),
             "falling edge left out of the fit": np.where(rising_only["converged"], rising_only["threshold"], np.nan)}
    return {"design": FALLING, "truth": "erf with a falling edge", "toys": toys, "seed": seed, "tolerance": TOLERANCE,
            "true_threshold": float(edge.threshold(*[np.array([FALLING[k]]) for k in ("mu", "sigma", "mu_high", "sigma_high")])[0][0]),
            "reference_failures": {"interval": int(interval["failed"].sum()), "fit": int(np.count_nonzero(~result["converged"]))},
            "toys_with_amplitude_at_its_bound": int(np.count_nonzero(result["amplitude"] >= 1.0)),
            "mean_threshold_error": float(error.mean()),
            "endpoints": {"second_optimizer": _exceeding(np.max(np.abs(second[:, :2] - first), axis=1) / error),
                          "hessian_interval": _exceeding(np.max(np.abs(hessian - first), axis=1) / error)},
            "falling_edge_position": {"second_optimizer": _exceeding(np.abs(second[:, 5] - result["mu_high"]) / position_error)},
            "falling_edge_width": {"second_optimizer": _exceeding(np.abs(second[:, 6] - result["sigma_high"])
                                                                  / result["sigma_high_error"])},
            "central_threshold": {name: _exceeding(np.abs(value - centre) / error) for name, value in wrong.items()}}


def falling_edge_batch(toys, seed):
    x, passed = generate_falling(toys, seed)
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
        "deterministic_clause": [deterministic_clause(design, shape, 10 if fast else 200, clause_seed, processes)
                                 for design, shape, clause_seed in ((REGISTERED, "erf", 6101), (UNREACHED, "erf", 6102),
                                                                    (GOMPERTZ, "gompertz", 6103))],
        "deterministic_clause_falling_edge": deterministic_falling_edge(10 if fast else 200, 6104, processes),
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
