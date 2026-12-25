"""C1: false-fail and power of the bias and reported-uncertainty checks of the rate estimator.

One check averages 1000 toys. Toy: a Poisson(mu) number of accepted events with weights u (u = w for the rate,
u = w*size for the bandwidth). Estimate S1 = sum u, reported variance S2 = sum u^2, true variance mu*E[u^2].
Both averages depend only on the sums over all 1000 toys, so one check is one draw of (S1, S2) of a compound
Poisson with mean 1000*mu. Heavy events are drawn one by one; light events by a bivariate normal with a
third-cumulant (Cornish-Fisher) correction, or exactly when the light weight is constant.

Check fails if |mean pull| > 0.11 (true sigma in the pull) or the variance ratio leaves its interval.
"""
import math

import numpy as np
from scipy import stats

from evidence_common import run_command_line, run_parallel

TOYS, BIAS_LIMIT = 1000, 0.11
SIZE_SHAPE = 4.0  # event size ~ Gamma(shape 4, mean 1): kurtosis 3 + 6/4 = 4.5
REGISTERED_HEAVY_EVENTS = 25  # per toy; 10 leaves the bandwidth check with a power of only about 0.6


def size_moment(order, shape):
    """E[size^order] of the Gamma distribution with mean 1; shape None means size = 1."""
    if shape is None:
        return 1.0
    return math.exp(math.lgamma(shape + order) - math.lgamma(shape) - order * math.log(shape))


def constant_moment(order):
    return 1.0


def exponential_moment(order):
    return math.factorial(order)


def configuration(name, mean_events, light_moment, heavy_fraction=0.0, heavy_weight=0.0, size_shape=None):
    """Light weights with moments `light_moment`, plus a fraction of events with one large weight."""
    light = [(1 - heavy_fraction) * light_moment(m) * size_moment(m, size_shape) for m in range(7)]
    heavy = [heavy_fraction * heavy_weight ** m * size_moment(m, size_shape) for m in range(7)]
    total = [a + b for a, b in zip(light, heavy)]
    return {"name": name, "mean_events": mean_events, "light": light, "moments": total,
            "exact_light": light_moment is constant_moment and size_shape is None,
            "heavy_fraction": heavy_fraction, "heavy_weight": heavy_weight, "size_shape": size_shape,
            "effective_events": mean_events * total[1] ** 2 / total[2],
            "heavy_events_per_toy": mean_events * heavy_fraction,
            "reported_pull_shift_times_sqrt_effective_events": -total[3] * total[1] / (2 * total[2] ** 2),
            "relative_error_of_variance_ratio":
                math.sqrt(total[4] / (mean_events * total[2] ** 2) / TOYS)}


def mean_events_for(effective_events, heavy_per_toy, heavy_weight, size_shape=None):
    """Smallest mean number of events with the wanted Kish size and expected heavy events per toy."""
    ratio = size_moment(2, size_shape)
    events = effective_events * ratio
    for _ in range(200):
        p = heavy_per_toy / events
        first, second = 1 + p * (heavy_weight - 1), (1 + p * (heavy_weight ** 2 - 1)) * ratio
        events = 0.5 * events + 0.5 * effective_events * second / first ** 2
    return math.ceil(events)


def cornish_fisher(z, skewness):
    return z + skewness * (z * z - 1.0) / 6.0


def draw_sums(setup, experiments, generator):
    """(S1, S2) summed over the 1000 toys of each experiment."""
    events = TOYS * setup["mean_events"]
    light = setup["light"]
    if setup["exact_light"]:
        count = generator.poisson(events * light[0], experiments).astype(float)
        first, second = count, count.copy()
    else:
        a, b = generator.standard_normal((2, experiments))
        correlation = light[3] / math.sqrt(light[2] * light[4])
        b = correlation * a + math.sqrt(1 - correlation ** 2) * b
        first = events * light[1] + math.sqrt(events * light[2]) * cornish_fisher(
            a, light[3] / light[2] ** 1.5 / math.sqrt(events))
        second = events * light[2] + math.sqrt(events * light[4]) * cornish_fisher(
            b, light[6] / light[4] ** 1.5 / math.sqrt(events))
    if setup["heavy_fraction"]:
        heavy = generator.poisson(events * setup["heavy_fraction"], experiments)
        weight, shape = setup["heavy_weight"], setup["size_shape"]
        if shape is None:
            first += weight * heavy
            second += weight ** 2 * heavy
        else:
            owner = np.repeat(np.arange(experiments), heavy)
            sizes = generator.gamma(shape, 1.0 / shape, owner.size)
            first += weight * np.bincount(owner, sizes, experiments)
            second += weight ** 2 * np.bincount(owner, sizes ** 2, experiments)
    return first, second


def draw_statistics(setup, experiments, seed):
    """Mean pull and mean variance ratio of each experiment."""
    generator = np.random.default_rng(seed)
    block = max(1, min(experiments, int(4e7 / max(1.0, TOYS * setup["heavy_events_per_toy"]))
                       if setup["size_shape"] and setup["heavy_fraction"] else experiments))
    pulls, ratios = [], []
    remaining = experiments
    while remaining > 0:
        size = min(block, remaining)
        first, second = draw_sums(setup, size, generator)
        moments, events = setup["moments"], TOYS * setup["mean_events"]
        pulls.append((first - events * moments[1]) / math.sqrt(setup["mean_events"] * moments[2]) / TOYS)
        ratios.append(second / (events * moments[2]))
        remaining -= size
    return np.concatenate(pulls), np.concatenate(ratios)


def evaluate(setup, experiments, seed):
    """Acceptance interval from one half of the experiments; false-fail and power from the other half."""
    pull, ratio = draw_statistics(setup, 2 * experiments, seed)
    low, high = np.quantile(ratio[:experiments], [0.0005, 0.9995], method="median_unbiased")
    pull, ratio = pull[experiments:], ratio[experiments:]
    bias_fail = np.abs(pull) > BIAS_LIMIT
    wide = np.quantile(ratio, [0.00075, 0.99925])
    s = setup["relative_error_of_variance_ratio"]
    out = {key: setup[key] for key in ("name", "mean_events", "effective_events", "heavy_fraction", "heavy_weight",
                                       "heavy_events_per_toy", "size_shape", "reported_pull_shift_times_sqrt_effective_events")}

    def failed(limits, scale=1.0):
        return float(np.mean(bias_fail | (ratio * scale < limits[0]) | (ratio * scale > limits[1])))
    joint = failed((low, high))
    out.update({
        "s": s, "variance_interval": [low, high], "gaussian_interval": [1 - 3.29 * s, 1 + 3.29 * s],
        "experiments": experiments, "bias_false_fail": float(bias_fail.mean()),
        "false_fail": joint, "false_fail_error": math.sqrt(max(joint, 1 / experiments) / experiments),
        "false_fail_with_0.075_percent_per_side": failed(wide),
        "false_fail_with_3.29_s": failed((1 - 3.29 * s, 1 + 3.29 * s)),
        "power_against_variance_5_percent_low": float(np.mean((ratio * 0.95 < low) | (ratio * 0.95 > high))),
        "power_against_variance_5_percent_low_with_3.29_s":
            float(np.mean(np.abs(ratio * 0.95 - 1) > 3.29 * s)),
        "power_against_variance_5_percent_high": float(np.mean((ratio * 1.05 < low) | (ratio * 1.05 > high))),
        "power_against_bias_0.2_sigma": float(np.mean(np.abs(pull + 0.2) > BIAS_LIMIT))})
    return out


def mixed_weight_acceptance(mean_counts, weights, experiments, seed, size_shape=None):
    """Variance interval and false-fail when accepted events carry several known weights.

    Use: with prescales, an event accepted by the paths of pattern p has the weight 1/P(kept | p), for example d for
    a single path of prescale d and 1/(1 - prod(1 - 1/d_i)) for independent prescales. `mean_counts` are the
    expected numbers of accepted events per toy with each of the `weights`. Counts are drawn exactly; sizes, if any,
    enter each class through the normal limit with the third-cumulant correction. One weight reproduces the
    unweighted row, whatever that weight is.
    """
    generator = np.random.default_rng(seed)
    mean_counts, weights = np.asarray(mean_counts, float), np.asarray(weights, float)
    size = [size_moment(m, size_shape) for m in range(7)]
    moment = [float(np.sum(mean_counts * weights ** m)) * size[m] for m in range(7)]
    first, second = np.zeros((2, 2 * experiments))
    for count, weight in zip(mean_counts, weights):
        if size_shape is None:
            accepted = generator.poisson(TOYS * count, 2 * experiments)
            a, b = weight * accepted, weight ** 2 * accepted
        else:
            light = [size[m] * weight ** m for m in range(7)]
            a, b = draw_sums({"mean_events": count, "light": light, "exact_light": False, "heavy_fraction": 0.0},
                             2 * experiments, generator)
        first += a
        second += b
    pull = (first / TOYS - moment[1]) / math.sqrt(moment[2])
    ratio = second / (TOYS * moment[2])
    low, high = np.quantile(ratio[:experiments], [0.0005, 0.9995], method="median_unbiased")
    pull, ratio = pull[experiments:], ratio[experiments:]
    bias_fail = np.abs(pull) > BIAS_LIMIT
    unweighted_s = math.sqrt(size[4] / (1000 * size[2] ** 3) / TOYS)
    return {"mean_counts": mean_counts, "weights": weights, "size_shape": size_shape,
            "effective_events": moment[1] ** 2 / moment[2], "s": math.sqrt(moment[4] / TOYS) / moment[2],
            "variance_interval": [low, high],
            "false_fail": float(np.mean(bias_fail | (ratio < low) | (ratio > high))),
            "false_fail_with_the_unweighted_interval": float(np.mean(np.abs(ratio - 1) > 3.29 * unweighted_s)),
            "power_against_variance_5_percent_low": float(np.mean((ratio * 0.95 < low) | (ratio * 0.95 > high))),
            "power_against_variance_5_percent_high": float(np.mean((ratio * 1.05 < low) | (ratio * 1.05 > high)))}


def mixed_prescale_examples(experiments, seed):
    """Common prescale 10; one tenth and one half of the accepted events at prescale 10; all with N_eff = 1000."""
    examples = {}
    for number, (name, share) in enumerate((("common prescale 10", 1.0), ("10 % of accepted events at 10", 0.1),
                                            ("50 % of accepted events at 10", 0.5))):
        accepted = 1000 * (1 - share + 100 * share) / (1 - share + 10 * share) ** 2
        counts, weights = ([accepted], [10.0]) if share == 1 else ([accepted * (1 - share), accepted * share], [1.0, 10.0])
        examples[name] = {"rate": mixed_weight_acceptance(counts, weights, experiments, seed + 2 * number)}
        scale = size_moment(2, SIZE_SHAPE)
        examples[name]["bandwidth"] = mixed_weight_acceptance([c * scale for c in counts], weights, experiments,
                                                               seed + 2 * number + 1, SIZE_SHAPE)
    return examples


def pull_with_reported_error(toys, mean_events, seed):
    """Skew of the pull that uses the reported sigma, for Exp(1) weights (compound sums drawn event by event)."""
    generator = np.random.default_rng(seed)
    pulls, controls = [], []
    for _ in range(max(1, toys // 2000)):
        counts = generator.poisson(mean_events, 2000)
        weights = generator.standard_exponential(counts.sum())
        owner = np.repeat(np.arange(2000), counts)
        first, second = np.bincount(owner, weights, 2000), np.bincount(owner, weights ** 2, 2000)
        pulls.append((first - mean_events) / np.sqrt(second))
        controls.append((first - mean_events) / math.sqrt(2 * mean_events))  # true sigma: mean exactly 0
    pulls, difference = np.concatenate(pulls), np.concatenate(pulls) - np.concatenate(controls)
    mean, width = difference.mean(), pulls.std(ddof=1)
    effective = mean_events / 2
    scale = width / math.sqrt(TOYS)
    return {"weights": "Exp(1)", "effective_events": effective, "mean_pull": mean,
            "mean_pull_error": difference.std(ddof=1) / math.sqrt(pulls.size),
            "mean_pull_times_sqrt_effective_events": mean * math.sqrt(effective),
            "false_fail_of_mean_within_0.11": stats.norm.sf((0.11 - mean) / scale) + stats.norm.cdf((-0.11 - mean) / scale)}


def lognormal_light_tail(experiments, seed, sigma=1.0, mean_events=1000):
    """Tail of the light-event variance ratio for log-normal sizes beyond the nominal 0.05 % normal quantile."""
    generator = np.random.default_rng(seed)
    moment = [math.exp(0.5 * (m * sigma) ** 2) for m in range(9)]
    events = TOYS * mean_events
    width = math.sqrt(moment[4] / events) / moment[2]
    ratios = np.array([np.mean(np.exp(2 * sigma * generator.standard_normal(generator.poisson(events)))) / moment[2]
                       for _ in range(experiments)])
    skewness = moment[6] / moment[4] ** 1.5 / math.sqrt(events)
    limit = stats.norm.isf(0.0005)
    # Gamma law with the same first three cumulants, for a tail that simulation cannot reach
    shape = 4 / skewness ** 2
    tail = stats.gamma.sf(shape + limit * math.sqrt(shape), shape)
    return {"skewness": skewness, "upper_tail_beyond_nominal_0.0005_matched_gamma": tail,
            "upper_tail_simulated": float(np.mean(ratios > 1 + limit * width)), "simulated_experiments": experiments}


def compute(seed, fast, processes):
    experiments = 50_000 if fast else 4_000_000
    sized = 2_000 if fast else 100_000
    setups = [
        (configuration("quoted: weight 300, p = 1e-6, mu = 1090", 1090, constant_moment, 1e-6, 300.0), experiments),
        (configuration("rate, unweighted", 1000, constant_moment), experiments),
        (configuration("rate, Exp(1) weights", 2000, exponential_moment), experiments)]
    for weight in (300.0, 30.0, 10.0):
        events = mean_events_for(1000, 10, weight)
        setups.append((configuration(f"rate, enhanced bias, weight {weight:g}, 10 heavy per toy", events, constant_moment,
                                     10 / events, weight), experiments))
    ratio = size_moment(2, SIZE_SHAPE)
    setups.append((configuration("bandwidth, unweighted", math.ceil(1000 * ratio), constant_moment,
                                 size_shape=SIZE_SHAPE), experiments))
    setups.append((configuration("bandwidth, Exp(1) weights", math.ceil(2000 * ratio), exponential_moment,
                                 size_shape=SIZE_SHAPE), experiments))
    for heavy_per_toy in (10, REGISTERED_HEAVY_EVENTS):
        events = mean_events_for(1000, heavy_per_toy, 300.0, SIZE_SHAPE)
        setups.append((configuration(f"bandwidth, enhanced bias, weight 300, {heavy_per_toy} heavy per toy", events,
                                     constant_moment, heavy_per_toy / events, 300.0, SIZE_SHAPE), sized))
    events = mean_events_for(1000, REGISTERED_HEAVY_EVENTS, 300.0, SIZE_SHAPE)  # the same sample as the bandwidth
    setups.append((configuration(f"rate, enhanced bias, weight 300, {REGISTERED_HEAVY_EVENTS} heavy per toy", events,
                                 constant_moment, REGISTERED_HEAVY_EVENTS / events, 300.0), experiments))
    checks = run_parallel(evaluate, [(setup, n, seed * 100 + i) for i, (setup, n) in enumerate(setups)], processes)
    names = ["rate, unweighted", "rate, Exp(1) weights", "bandwidth, unweighted", "bandwidth, Exp(1) weights"]
    names += [f"{kind}, enhanced bias, weight 300, {REGISTERED_HEAVY_EVENTS} heavy per toy" for kind in ("rate", "bandwidth")]
    registered = [c for c in checks if c["name"] in names]
    heavy = stats.poisson(1.09)
    pull = pull_with_reported_error(4_000 if fast else 100_000, 4000, 21)
    return {
        "registered_checks": names, "checks": checks,
        "mixed_prescales": mixed_prescale_examples(experiments // 4, seed * 100 + 50),
        "sum_of_false_fail_over_six_registered_checks": sum(c["false_fail"] for c in registered),
        "bias_part": {"false_fail": 2 * stats.norm.sf(0.11 * math.sqrt(1000)),
                      "power_against_0.2_sigma": stats.norm.sf((0.11 - 0.2) * math.sqrt(1000))},
        "quoted_mixture_heavy_events_in_all_toys": 1.09, "quoted_mixture_P_at_least_5_heavy": heavy.sf(4),
        "pull_with_reported_error": pull,
        "lognormal_size_tail": lognormal_light_tail(50 if fast else 4000, seed * 100 + 99),
    }


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=401)
