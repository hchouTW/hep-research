"""C6: variance inflation of background-subtracted tag-and-probe, and false-fail and power of the width checks.

A width check compares the standard deviation of 2000 toy estimates with the predicted one, within 5 %.
The false-fail is measured on many such runs. The binomial checks use N chosen for a target width, because the
false-fail depends on N at eps = 0.99 (the kurtosis of a binomial with few failures is not negligible).
"""
import math

import numpy as np
from scipy import stats

from emulation_gate_design import interval
from evidence_common import fraction, run_command_line, run_parallel

TOYS, TOLERANCE, LEVEL = 2000, 0.05, 0.6827


def variance_inflation(eps, pass_background, fail_background, sideband_ratio=None):
    """Variance over eps(1-eps)/S; backgrounds are per signal probe. A sideband multiplies them by 1 + 1/r."""
    term = ((1 - eps) ** 2 * pass_background + eps ** 2 * fail_background) / (eps * (1 - eps))
    return 1 + term * (1 if sideband_ratio is None else 1 + 1 / sideband_ratio)


def estimates(generator, shape, eps, signal, pass_background, fail_background, sideband_ratio=None, poisson=False):
    """Background-subtracted efficiencies; backgrounds are per signal probe.

    The number of signal probes is `signal` exactly, or Poisson with that mean (a fixed exposure).
    """
    probes = generator.poisson(signal, shape) if poisson else signal
    passed = generator.binomial(probes, eps, shape)
    counts = []
    for true, background in ((passed, pass_background * signal), (probes - passed, fail_background * signal)):
        if background == 0:
            counts.append(true.astype(float))
            continue
        estimate = background if sideband_ratio is None else \
            generator.poisson(sideband_ratio * background, shape) / sideband_ratio
        counts.append(true + generator.poisson(background, shape) - estimate)
    return counts[0] / (counts[0] + counts[1])


def width_ratios(runs, seed, eps, signal, fail_background, sideband_ratio, poisson):
    """Realized over predicted standard deviation for each run of 2000 toys."""
    generator = np.random.default_rng(seed)
    predicted = math.sqrt(eps * (1 - eps) / signal * variance_inflation(eps, 0.0, fail_background, sideband_ratio))
    return estimates(generator, (runs, TOYS), eps, signal, 0.0, fail_background, sideband_ratio,
                     poisson).std(axis=1, ddof=1) / predicted


def width_check(name, runs, seed, processes, eps, signal, fail_background=0.0, sideband_ratio=None,
                poisson=False):
    batch = 100
    ratios = np.concatenate(run_parallel(width_ratios, [(batch, seed * 1000 + i, eps, signal, fail_background,
                                                         sideband_ratio, poisson) for i in range(runs // batch)], processes))
    failed = int(np.count_nonzero(np.abs(ratios - 1) > TOLERANCE))
    return {"name": name, "eps": eps, "signal_probes": signal, "expected_failing_probes": signal * (1 - eps),
            "false_fail": fraction(failed, ratios.size),
            "false_fail_upper_95": float(stats.beta.isf(0.05, failed + 1, ratios.size - failed)),
            "mean_ratio": ratios.mean(), "spread_of_ratio": ratios.std(ddof=1),
            "power_sigma_10_percent_low": float(np.mean(np.abs(ratios * 1.1 - 1) > TOLERANCE)),
            "power_sigma_10_percent_high": float(np.mean(np.abs(ratios * 0.9 - 1) > TOLERANCE))}


def clopper_pearson_check(eps, trials, runs, seed):
    """Mean Clopper-Pearson half-width over 2000 toys against its expectation from the binomial law."""
    k = np.arange(trials + 1)
    low, high = interval("clopper-pearson", k, trials, LEVEL)
    half = 0.5 * (high - low)
    predicted = float(np.dot(stats.binom.pmf(k, trials, eps), half))
    counts = np.random.default_rng(seed).binomial(trials, eps, (runs, TOYS))
    ratios = half[counts].mean(axis=1) / predicted
    return {"eps": eps, "probes": trials, "half_width_at_expected_count": float(half[round(trials * eps)]),
            "mean_half_width": predicted, "spread_of_ratio": ratios.std(ddof=1),
            "false_fail": fraction(int(np.count_nonzero(np.abs(ratios - 1) > TOLERANCE)), runs)}


def _moments(toys, seed, options):
    values = estimates(np.random.default_rng(seed), toys, **options) - options["eps"]
    return np.array([np.sum(values), np.sum(values ** 2)])


def simulated_inflation(toys, seed, processes, eps, signal, pass_background, fail_background, sideband_ratio=None,
                        poisson=False):
    options = {"eps": eps, "signal": signal, "pass_background": pass_background, "fail_background": fail_background,
               "sideband_ratio": sideband_ratio, "poisson": poisson}
    batches = 20
    first, second = sum(run_parallel(_moments, [(toys // batches, seed * 1000 + i, options) for i in range(batches)],
                                     processes))
    value = (second - first ** 2 / toys) / (toys - 1) / (eps * (1 - eps) / signal)
    return {"signal_probes": signal, "probe_count": "Poisson" if poisson else "fixed", "simulated": value, "error": value * math.sqrt(2 / toys),
            "formula": variance_inflation(eps, pass_background, fail_background, sideband_ratio)}


def normal_false_fail(toys):
    """Probability that the sample standard deviation of normal estimates misses by more than 5 %."""
    freedom = toys - 1
    return float(stats.chi2.sf(freedom * (1 + TOLERANCE) ** 2, freedom)
                 + stats.chi2.cdf(freedom * (1 - TOLERANCE) ** 2, freedom))


def compute(seed, fast, processes):
    runs, toys = (200, 20_000) if fast else (100_000, 20_000_000)
    checks = [width_check(f"eps = {eps}, N = {n}", runs, seed + i, processes, eps, n) for i, (eps, n) in enumerate(
        ((0.5, 10_000), (0.9, 3_600), (0.99, 396), (0.99, 1_100), (0.99, 10_000)))]
    checks.append(width_check("fail background known, S = 1e4", runs, seed + 10, processes, 0.99, 10_000, 0.1))
    checks.append(width_check("fail background from sideband r = 2, S = 1e4", runs, seed + 11, processes, 0.99,
                              10_000, 0.1, 2.0))
    checks.append(width_check("fail background known, S = 1e4, Poisson probes", runs, seed + 12, processes, 0.99,
                              10_000, 0.1, None, True))
    checks.append(width_check("fail background from sideband r = 2, S = 1e4, Poisson probes", runs, seed + 13,
                              processes, 0.99, 10_000, 0.1, 2.0, True))
    wrong = math.sqrt(1.1)
    return {
        "inflation": {
            "even_split_0.99": simulated_inflation(toys, 201, processes, 0.99, 10_000, 0.05, 0.05),
            "all_in_fail_0.99": simulated_inflation(toys, 202, processes, 0.99, 10_000, 0.0, 0.1),
            "all_in_fail_0.99_poisson": simulated_inflation(toys, 203, processes, 0.99, 10_000, 0.0, 0.1, None, True),
            "sideband_r2": [simulated_inflation(toys, 406 + i, processes, 0.99, s, 0.0, 0.1, 2.0, poisson)
                            for i, (s, poisson) in enumerate((s, p) for p in (False, True)
                                                             for s in (1_000, 3_000, 10_000))]},
        "width_checks": checks,
        "clopper_pearson_width_checks": [clopper_pearson_check(e, n, runs // 100, seed + 20 + i) for i, (e, n) in
                                         enumerate(((0.5, 10_000), (0.9, 3_600), (0.99, 1_100)))],
        "naive_S_plus_B_over_S": {"sigma_ratio_known": math.sqrt(variance_inflation(0.99, 0, 0.1)) / wrong,
                                  "sigma_ratio_sideband": math.sqrt(variance_inflation(0.99, 0, 0.1, 2)) / wrong},
        "false_fail_for_normal_estimates": normal_false_fail(TOYS),
        "false_fail_for_normal_estimates_2500_toys": normal_false_fail(2500),
        "upper_95_for_the_expected_16_failures_in_10000": float(stats.beta.isf(0.05, 17, 9984)),
        "upper_95_for_3_failures_in_3000": float(stats.beta.isf(0.05, 4, 2997)),
    }


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=32)
