"""E2 and E3: false-fail of the design-comparison gates, the truth-ensemble margin, and the f_live identities."""
import math

import numpy as np
from scipy import optimize, stats

from evidence_common import run_command_line

SIGNIFICANCE_NEEDED = 3.0


def margin_error(expected, replicas):
    """Standard error of (mean difference)/(its spread) estimated from an ensemble of replicas."""
    return math.sqrt((1 + expected ** 2 / 2) / replicas)


def required_estimate(lower_limit, replicas):
    """Smallest ensemble estimate whose 95 % lower bound reaches `lower_limit`."""
    return optimize.brentq(lambda z: z - 1.645 * margin_error(z, replicas) - lower_limit, lower_limit, lower_limit + 3)


def orbit_check(seed):
    """Section 6 and 10 identities on a synthetic orbit: binned minus mean-rate objective."""
    generator = np.random.default_rng(seed)
    time = generator.uniform(0.5, 1.5, 40)
    weight = time / time.sum()
    rate = np.geomspace(200, 4000, 40)
    signal = 1.0 / (1.0 + rate / 800.0)          # eps_c * A_c, falling with the input rate
    tau = 2e-4
    live = 1 / (1 + rate * tau)
    recorded = rate * live
    binned = float(np.sum(signal * live * time))
    mean_signal, mean_rate = np.dot(weight, signal), np.dot(weight, rate)
    at_mean_input = mean_signal / (1 + mean_rate * tau) * time.sum()
    at_mean_recorded = mean_signal * (1 - np.dot(weight, recorded) * tau) * time.sum()
    covariance = np.dot(weight, signal * recorded) - mean_signal * np.dot(weight, recorded)
    linear = -tau * time.sum() * covariance
    jensen = time.sum() * mean_signal * (np.dot(weight, live) - 1 / (1 + mean_rate * tau))
    return {"binned_minus_mean_recorded": binned - at_mean_recorded, "covariance_term": linear,
            "binned_minus_mean_input": binned - at_mean_input, "covariance_plus_jensen_term": linear + jensen,
            "jensen_term": jensen}


def compute(seed, fast, processes):
    tail = stats.norm.sf
    generator = np.random.default_rng(seed)
    replicas = 2000
    ensembles = 200 if fast else 5000
    draws = generator.normal(5.6, 1.0, (ensembles, replicas))
    estimates = draws.mean(axis=1) / draws.std(axis=1, ddof=1)
    return {
        "E2_false_fail_2.6_sigma": tail(2.6), "E2_false_fail_2_sigma": tail(2.0),
        "E3_false_fail_one_test": {str(z): tail(z - SIGNIFICANCE_NEEDED) for z in (3.0, 5.33, 5.4, 5.58, 5.65)},
        "E3_false_fail_two_tests_at_most": {str(z): 2 * tail(z - SIGNIFICANCE_NEEDED) for z in (5.33, 5.4, 5.58, 5.65)},
        "expected_margin_for_0.5_percent_per_test": SIGNIFICANCE_NEEDED + stats.norm.isf(0.005),
        "required_ensemble_estimate": {f"lower bound {low}": {str(m): required_estimate(low, m) for m in (500, 2000, 10_000)}
                                       for low in (5.33, 5.58)},
        "replicas_for_5.4_with_lower_bound_5.33": math.ceil((1.645 / 0.07) ** 2 * (1 + 5.4 ** 2 / 2)),
        "margin_error_formula": margin_error(5.6, replicas), "margin_error_simulated": estimates.std(ddof=1),
        "live_fraction_identities": orbit_check(seed)}


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=501)
