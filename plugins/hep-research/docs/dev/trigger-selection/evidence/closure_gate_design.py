"""C5: calibration of the closure gate (bias, shape, reported uncertainty) and the injection strengths.

An experiment is 200 replicas of B = 20 efficiency bins. The task fixes "10 bins at eps = 0.99, N = 1000" but not
the other ten; the default here is ten values from 0.50 to 0.95, and `other_bins` shows two alternatives.
"""
import math

import numpy as np
from scipy import stats

from emulation_gate_design import interval
from evidence_common import fraction, run_command_line, run_parallel

REPLICAS, BINS, LEVEL = 200, 20, 0.6827
OTHER_BINS = {"0.50 to 0.95": np.linspace(0.50, 0.95, 10), "all 0.90": np.full(10, 0.90), "all 0.50": np.full(10, 0.50)}


def efficiencies(other="0.50 to 0.95"):
    return np.concatenate((np.full(10, 0.99), OTHER_BINS[other]))


def judge(estimate, truth, sigma, covered):
    """Flags (bias, shape, coverage) for arrays of shape (experiments, replicas, bins)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        pulls = (estimate - truth) / sigma
    pulls = np.where(np.isnan(pulls), np.inf, pulls)
    replicas, bins = pulls.shape[1:]
    with np.errstate(invalid="ignore"):
        bias = ~(np.abs(pulls.mean(axis=(1, 2))) <= 3.29 / math.sqrt(replicas * bins))
    p_values = np.sort(stats.chi2.sf(np.sum(pulls ** 2, axis=2), bins), axis=1)
    grid = np.arange(replicas + 1) / replicas
    distance = np.maximum((grid[1:] - p_values).max(axis=1), (p_values - grid[:-1]).max(axis=1))
    shape = distance > stats.kstwo.isf(0.001, replicas)
    limit = stats.binom.ppf(0.001, replicas * bins, LEVEL)
    return bias, shape, covered.sum(axis=(1, 2)) < limit


def coverage_table(method, eps, trials):
    """For every bin and every count k: does the 68.27 % interval contain eps?"""
    low, high = interval(method, np.arange(trials + 1), trials, LEVEL)
    return np.array([(low <= e) & (e <= high) for e in eps])


def binomial_experiments(experiments, seed, trials, eps, method="clopper-pearson", shift=0.0, estimated=False):
    """Counts of flagged experiments per clause and in total. `shift` moves every estimate by shift*sigma_true."""
    generator = np.random.default_rng(seed)
    counts = generator.binomial(trials, eps, size=(experiments, REPLICAS, eps.size))
    sigma = np.sqrt(eps * (1 - eps) / trials)
    estimate = counts / trials + shift * sigma
    width = np.sqrt(estimate * (1 - estimate) / trials) if estimated else sigma
    covered = coverage_table(method, eps, trials)[np.arange(eps.size), counts]
    bias, shape, coverage = judge(estimate, eps, width, covered)
    return np.array([bias.sum(), shape.sum(), coverage.sum(), (bias | shape | coverage).sum()])


def summary(experiments, seed, processes, **options):
    batch = 50
    tasks = [(batch, seed * 10_000 + i, options) for i in range(experiments // batch)]
    counts = sum(run_parallel(_call, tasks, processes))
    total = len(tasks) * batch
    result = {name: fraction(int(c), total) for name, c in zip(("bias", "shape", "coverage", "any"), counts)}
    result["any_upper_95"] = float(stats.beta.isf(0.05, counts[3] + 1, total - counts[3])) if counts[3] < total else 1.0
    return result


def _call(experiments, seed, options):
    return binomial_experiments(experiments, seed, **options)


def background_subtracted(experiments, seed, eps, background_over_signal, signal=1000):
    """Tag-and-probe with a known background split evenly, judged with a plain binomial sigma."""
    generator = np.random.default_rng(seed)
    shape = (experiments, REPLICAS, eps.size)
    background = 0.5 * background_over_signal * signal
    passed = generator.poisson(signal * eps + background, shape) - background
    failed = generator.poisson(signal * (1 - eps) + background, shape) - background
    estimate = passed / (passed + failed)
    binomial = np.sqrt(eps * (1 - eps) / signal)
    inflation = 1 + (((1 - eps) ** 2 + eps ** 2) * background) / (eps * (1 - eps) * signal)
    out = {"formula_pull_width": float(np.sqrt(inflation.mean())),
           "pull_width_with_binomial_sigma": float(((estimate - eps) / binomial).std())}
    for name, sigma in (("binomial_sigma", binomial), ("formula_sigma", binomial * np.sqrt(inflation))):
        covered = np.abs(estimate - eps) <= sigma
        flags = judge(estimate, eps, sigma, covered)
        out["failed_with_" + name] = fraction(int((flags[0] | flags[1] | flags[2]).sum()), experiments)
    return out


def interval_coverage(eps, trials):
    k = np.arange(trials + 1)
    weights = stats.binom.pmf(k, trials, eps)
    return {m: float(weights[coverage_table(m, [eps], trials)[0]].sum())
            for m in ("clopper-pearson", "wilson", "jeffreys", "wald")}


def injection_arithmetic():
    """Section 10 numbers for the negative closure."""
    def power(delta, share, bins=20):
        return float(stats.norm.sf(3.29 - delta * share * math.sqrt(200 * bins)))
    single = float(stats.norm.sf(stats.norm.isf(0.005) - 6))
    return {
        "power_delta_0.20_half_the_bins": power(0.20, 0.5), "power_delta_0.18_half_the_bins": power(0.18, 0.5),
        "delta_for_power_0.999_half_the_bins": (3.29 + stats.norm.isf(0.001)) / (0.5 * math.sqrt(4000)),
        "strong_injection_power_per_replica": single,
        "strong_requirement_false_fail_at_6_sigma": float(stats.binom.cdf(197, 200, single)),
        "strong_requirement_false_fail_at_power_0.998": float(stats.binom.cdf(197, 200, 0.998)),
        "specificity_limit": 0.01 + 3 * math.sqrt(0.01 * 0.99 / 200),
        "specificity_false_fail": float(stats.binom.sf(6, 200, 0.01))}


def compute(seed, fast, processes):
    many, few = (200, 100) if fast else (20_000, 2_000)
    eps = efficiencies()
    small = {}
    for trials in (30, 100, 300, 1000):
        for name, values in (("all 20 bins at 0.99", np.full(20, 0.99)), ("10 of 20 bins at 0.99", eps)):
            small[f"N = {trials}, {name}"] = summary(few, 203, processes, trials=trials, eps=values)
    return {
        "coverage_limit": float(stats.binom.ppf(0.001, REPLICAS * BINS, LEVEL) / (REPLICAS * BINS)),
        "calibration": {name: summary(many, seed + i, processes, trials=1000, eps=efficiencies(name))
                        for i, name in enumerate(OTHER_BINS)},
        "power_common_bias_0.1_sigma": summary(few, seed + 10, processes, trials=1000, eps=eps, shift=0.1),
        "wald_intervals": {str(n): {name: summary(few, seed + 11, processes, trials=n, eps=efficiencies(name),
                                                  method="wald") for name in OTHER_BINS} for n in (200, 1000)},
        "small_counts": small,
        "sigma_from_data": {f"N = {n}, other bins {name}": summary(few, 41, processes, trials=n, eps=efficiencies(name),
                                                                   estimated=True)
                            for n in (200, 1000, 5000) for name in OTHER_BINS},
        "background_subtracted_with_binomial_sigma": {
            name: background_subtracted(100, 202, efficiencies(name), 0.1) for name in OTHER_BINS},
        "interval_coverage_0.99_N_100": interval_coverage(0.99, 100),
        "injections": injection_arithmetic(),
    }


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=301)
