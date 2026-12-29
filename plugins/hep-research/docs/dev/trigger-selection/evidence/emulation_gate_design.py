"""C4: exact coverage of intervals for a small disagreement rate, and the power of the online-input test.

The Kolmogorov-Smirnov study draws, per toy, 1e5 data values and 1e6 emulated values and flags the toy at
alpha = 1 % with the critical value scipy.stats.ks_2samp uses for large samples. Values are compared after the
emulated distribution's own transformation to a uniform variable, which leaves the statistic unchanged; both
sorted samples are generated directly as normalized cumulative sums of exponentials. Log-normal values have
log-width 1 (the task does not state it; a log-width s has the power of a shift (1 + shift)^(1/s) - 1 here).
"""
import math

import numpy as np
from scipy import optimize, special, stats

from evidence_common import fraction, run_command_line, run_parallel

DATA_EVENTS, EMULATED_EVENTS, ALPHA, GATE_TOYS = 100_000, 1_000_000, 0.01, 2000
SHIFT_GRID = (0.0, 0.005, 0.010, 0.015, 0.020, 0.025, 0.030)  # fixed in advance, steps of 0.5 %
EXPONENTIAL_SHIFT = 0.020


def interval(method, k, n, level):
    """Two-sided central interval for a binomial fraction, vectorized in k."""
    k = np.asarray(k, float)
    tail = 0.5 * (1 - level)
    z = stats.norm.isf(tail)
    p = k / n
    if method == "clopper-pearson":
        return (np.where(k == 0, 0.0, special.betaincinv(np.maximum(k, 0.5), n - k + 1, tail)),
                np.where(k == n, 1.0, special.betaincinv(k + 1, np.maximum(n - k, 0.5), 1 - tail)))
    if method == "jeffreys":
        return special.betaincinv(k + 0.5, n - k + 0.5, tail), special.betaincinv(k + 0.5, n - k + 0.5, 1 - tail)
    if method == "wilson":
        centre = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z / (1 + z * z / n) * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
        return centre - half, centre + half
    if method == "wald":
        half = z * np.sqrt(p * (1 - p) / n)
        return p - half, p + half
    raise ValueError(method)


def exact_coverage(method, p, n, level):
    k = np.arange(n + 1)
    low, high = interval(method, k, n, level)
    return float(stats.binom.pmf(k, n, p)[(low <= p) & (p <= high)].sum())


def ks_critical_value(n, m, alpha):
    effective = round(n * m / (n + m))
    return optimize.brentq(lambda d: stats.kstwo.sf(d, effective) - alpha, 1e-6, 0.5)


def sorted_uniforms(generator, size):
    sums = np.cumsum(generator.standard_exponential(size + 1))
    return sums[:-1] / sums[-1]


def flagged_toys(toys, seed):
    """Flagged toys: one count per log-normal shift, then the exponential at EXPONENTIAL_SHIFT; same toys for all."""
    generator = np.random.default_rng(seed)
    critical = ks_critical_value(DATA_EVENTS, EMULATED_EVENTS, ALPHA)
    steps = np.arange(DATA_EVENTS + 1) / DATA_EVENTS
    counts = np.zeros(len(SHIFT_GRID) + 1, dtype=int)
    for _ in range(toys):
        emulated, measured = sorted_uniforms(generator, EMULATED_EVENTS), sorted_uniforms(generator, DATA_EVENTS)
        normal = special.ndtri(measured)
        moved = [special.ndtr(normal + math.log1p(shift)) for shift in SHIFT_GRID]
        moved.append(-np.expm1((1 + EXPONENTIAL_SHIFT) * np.log1p(-measured)))
        for i, values in enumerate(moved):
            below = np.searchsorted(emulated, values) / EMULATED_EVENTS
            distance = max(np.max(steps[1:] - below), np.max(below - steps[:-1]))
            counts[i] += distance > critical
    return counts


def lower_95(successes, trials):
    return float(special.betaincinv(successes, trials - successes + 1, 0.05)) if successes else 0.0


def binned_chi2_power(shift, bins, exponential=False):
    """Two-sample chi-square in equal-probability bins (noncentral chi-square approximation)."""
    edges = np.linspace(0, 1, bins + 1)
    moved = 1 - (1 - edges) ** (1 / (1 + shift)) if exponential else special.ndtr(special.ndtri(edges) - math.log1p(shift))
    noncentrality = DATA_EVENTS * EMULATED_EVENTS / (DATA_EVENTS + EMULATED_EVENTS) * np.sum((np.diff(moved) - 1 / bins) ** 2 * bins)
    return float(stats.ncx2.sf(stats.chi2.isf(ALPHA, bins - 1), bins - 1, noncentrality))


def gate_failure(p):
    """P(fewer than 99 % of 2000 toys flagged) for a per-toy power p."""
    return float(stats.binom.cdf(math.ceil(0.99 * GATE_TOYS) - 1, GATE_TOYS, p))


def compute(seed, fast, processes):
    toys, batch = (80, 20) if fast else (20_000, 200)
    counts = sum(run_parallel(flagged_toys, [(batch, seed * 1000 + i) for i in range(toys // batch)], processes))
    scan = []
    cases = [("log-normal, log-width 1", shift) for shift in SHIFT_GRID] + [("exponential", EXPONENTIAL_SHIFT)]
    for (name, shift), flagged in zip(cases, counts):
        entry = {"distribution": name, "shift": shift, "flagged": fraction(flagged, toys),
                 "lower_95_bound": lower_95(int(flagged), toys)}
        entry["gate_failure_at_lower_bound"] = gate_failure(entry["lower_95_bound"])
        entry["registrable"] = shift > 0 and entry["gate_failure_at_lower_bound"] <= 0.007
        scan.append(entry)
    registrable = [e["shift"] for e in scan if e["registrable"] and e["distribution"].startswith("log")]
    coverage = {m: exact_coverage(m, 1e-3, 10_000, 0.95) for m in ("clopper-pearson", "wilson", "wald", "jeffreys")}
    limit = 0.95 - 3 * math.sqrt(0.95 * 0.05 / GATE_TOYS)

    def passes(needed):
        """Probability that at least `needed` of the gate's toys are covered."""
        return {m: float(stats.binom.sf(needed - 1, GATE_TOYS, c)) for m, c in coverage.items()}
    p_needed = optimize.brentq(lambda p: gate_failure(p) - 0.007, 0.99, 0.999)
    null_rate = counts[0] / toys
    return {
        "coverage_at_rate_1e-3_n_1e4": coverage, "coverage_gate_limit": limit,
        "covered_toys_needed": math.ceil(limit * GATE_TOYS), "probability_to_pass": passes(math.ceil(limit * GATE_TOYS)),
        "probability_to_pass_with_rounded_limit_0.935": passes(1870),
        "ks_critical_distance": ks_critical_value(DATA_EVENTS, EMULATED_EVENTS, ALPHA), "ks_scan": scan,
        "smallest_registrable_shift": min(registrable, default=None),
        "specificity": {"limit": ALPHA + 3 * math.sqrt(ALPHA * (1 - ALPHA) / GATE_TOYS),
                        "false_fail_at_nominal_alpha": float(stats.binom.sf(33, GATE_TOYS, ALPHA)),
                        "false_fail_at_measured_null_rate": float(stats.binom.sf(33, GATE_TOYS, null_rate))},
        "power_needed_for_0.7_percent": p_needed,
        "gate_failure_at_0.9943": gate_failure(0.9943), "gate_failure_at_0.99": gate_failure(0.99),
        "smallest_point_estimate_from_20000_toys":
            next(k for k in range(19_800, 20_000) if lower_95(k, 20_000) >= p_needed) / 20_000,
        "binned_chi2_power_2_percent": {name: {str(b): binned_chi2_power(0.02, b, name == "exponential")
                                               for b in (20, 50, 100, 200, 500)} for name in ("log-normal", "exponential")},
    }


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=204)
