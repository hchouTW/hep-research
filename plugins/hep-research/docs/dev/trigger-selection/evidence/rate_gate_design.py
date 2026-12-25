"""C1: acceptance intervals, false-fail and power of the bias and reported-uncertainty checks of the rate estimator.

One check averages `toys` toys. Toy: a Poisson number of accepted events with weights u (u = w for the rate,
u = w*size for the bandwidth). Estimate S1 = sum u, reported variance S2 = sum u^2, true variance E[S2].
Both averages depend only on the sums over all toys, so one check is one draw of (S1, S2) of a compound Poisson law.

A check is a list of event classes (expected events per toy, weight, weight law, mean size). The limits of the
variance ratio are quantiles of S2 from its characteristic function (no simulation error). The false-fail of the two
parts together, and the power, come from draws of (S1, S2): classes with few events are drawn event by event, large
ones by a bivariate normal with a third-cumulant (Cornish-Fisher) correction, constant u by its Poisson count.

Check fails if |mean pull| > 0.11 (true sigma in the pull) or the variance ratio leaves its interval.
"""
import math

import numpy as np
from scipy import optimize, special, stats

from evidence_common import run_command_line, run_parallel

TOYS, BIAS_LIMIT, SIDE = 1000, 0.11, 0.0005
EXTRA_TOYS, EXTRA_SIDE = 1200, 0.0002  # the two checks with independent prescales, which the task does not have
SIZE_SHAPE = 4.0  # event size ~ Gamma(shape 4, mean 1): kurtosis 3 + 6/4 = 4.5
REGISTERED_HEAVY_EVENTS = 25  # per toy; 10 leaves the bandwidth check with a power of only about 0.6
FEW_EVENTS = 60_000  # classes with fewer events in all toys together are drawn one by one
NODES = 80

# Three overlapping paths with one common prescale: raw share of the events that fire m paths, and their mean size.
PRESCALE = 10
MULTIPLICITY = {1: (0.5, 0.9), 2: (0.3, 1.05), 3: (0.2, 1.175)}
ACCEPTED_FRACTION = 0.05  # smallest registered share of the generated events that is accepted


def independent_weight(multiplicity, prescale=PRESCALE):
    """1/P(kept by at least one of the fired paths) for independent random prescales."""
    return 1.0 / (1.0 - (1.0 - 1.0 / prescale) ** multiplicity)


def size_moment(order, shape):
    """E[size^order] of the Gamma distribution with mean 1; shape None means size = 1."""
    if shape is None:
        return 1.0
    return math.exp(math.lgamma(shape + order) - math.lgamma(shape) - order * math.log(shape))


def event_class(events, weight=1.0, law="constant", mean_size=1.0, paths=1):
    return {"events": events, "weight": weight, "law": law, "mean_size": mean_size, "paths": paths}


def make_check(name, classes, size_shape=None, toys=TOYS, side=SIDE):
    """Moments sum(n E[u^m]) per toy, and the derived sizes of one check."""
    for c in classes:
        c["moments"] = [c["events"] * (c["weight"] * (c["mean_size"] if size_shape else 1.0)) ** m
                        * (math.factorial(m) if c["law"] == "exponential" else 1.0) * size_moment(m, size_shape)
                        for m in range(7)]
    total = [sum(c["moments"][m] for c in classes) for m in range(7)]
    return {"name": name, "classes": classes, "size_shape": size_shape, "toys": toys, "side": side, "moments": total,
            "mean_events": total[0], "effective_events": total[1] ** 2 / total[2],
            "s": math.sqrt(total[4] / toys) / total[2],
            "reported_pull_shift_times_sqrt_effective_events": -total[3] * total[1] / (2 * total[2] ** 2)}


def scaled_to_effective_events(name, classes, effective_events=1000, **options):
    """The same mixture with all event numbers scaled to the wanted expected Kish size."""
    factor = effective_events / make_check(name, classes, options.get("size_shape"))["effective_events"]
    return make_check(name, [{**c, "events": c["events"] * factor} for c in classes], **options)


def enhanced_bias(name, heavy_per_toy, heavy_weight, mean_events, size_shape=None):
    return make_check(name, [event_class(mean_events - heavy_per_toy),
                             event_class(heavy_per_toy, heavy_weight)], size_shape)


def mean_events_for(effective_events, heavy_per_toy, heavy_weight, size_shape=None):
    """Smallest mean number of events with the wanted Kish size at a fixed number of heavy events."""
    def excess(events):
        return enhanced_bias("", heavy_per_toy, heavy_weight, events, size_shape)["effective_events"] - effective_events
    return math.ceil(optimize.brentq(excess, 10 * effective_events ** 0.5 + heavy_per_toy, 1e7))


def coherent_prescale_check(name, accepted, size_shape=None):
    """All paths kept or dropped together: every accepted event has the weight d, whatever it fired."""
    return make_check(name, [event_class(accepted * share, PRESCALE, paths=m) for m, (share, _) in MULTIPLICITY.items()],
                      size_shape)


def independent_prescale_check(name, size_shape=None):
    """Each fired path is prescaled on its own: one weight class per number of fired paths."""
    classes = [event_class(share / independent_weight(m), independent_weight(m), mean_size=size, paths=m)
               for m, (share, size) in MULTIPLICITY.items()]
    return scaled_to_effective_events(name, classes, size_shape=size_shape, toys=EXTRA_TOYS, side=EXTRA_SIDE)


def variance_ratio_cdf(check):
    """P(variance ratio <= x) by numerical inversion of the characteristic function of S2 (Gil-Pelaez)."""
    moments, toys = check["moments"], check["toys"]
    width = math.sqrt(toys * moments[4])
    values, rates = [], []
    for c in check["classes"]:
        u, p = np.array([c["weight"]]), np.array([1.0])
        if check["size_shape"]:
            nodes, node_weights = special.roots_genlaguerre(NODES, check["size_shape"] - 1)
            u = np.outer(u, c["mean_size"] * nodes / check["size_shape"]).ravel()
            p = np.outer(p, node_weights / node_weights.sum()).ravel()
        if c["law"] == "exponential":
            nodes, node_weights = special.roots_laguerre(NODES)
            u, p = np.outer(u, nodes).ravel(), np.outer(p, node_weights).ravel()
        values.append(u ** 2 / width)
        rates.append(toys * c["events"] * p)
    values, rates = np.concatenate(values), np.concatenate(rates)
    t = (np.arange(4000) + 0.5) * 0.005  # to 20 standard deviations of the transform
    exponent = np.array([np.sum(rates * (np.expm1(1j * step * values) - 1j * step * values)) for step in t])
    transform = np.exp(exponent)

    def cdf(x):
        z = (x - 1.0) * toys * moments[2] / width
        return 0.5 - 0.005 / math.pi * float(np.sum(np.imag(np.exp(-1j * t * z) * transform) / t))
    return cdf


def variance_interval(check):
    """Quantiles of the variance ratio at `side` and 1 - `side`."""
    if check["size_shape"] is None and {(c["weight"], c["law"]) for c in check["classes"]} == {(check["classes"][0]["weight"], "constant")}:
        law = stats.poisson(check["toys"] * check["mean_events"])
        return [float(law.ppf(q) / law.mean()) for q in (check["side"], 1 - check["side"])]
    if min(c["events"] for c in check["classes"]) * check["toys"] < 10:  # a few discrete steps: no smooth law
        ratio = draw_statistics(check, 1_000_000, 7)[1]
        return [float(q) for q in np.quantile(ratio, (check["side"], 1 - check["side"]))]
    cdf, s = variance_ratio_cdf(check), check["s"]
    return [optimize.brentq(lambda x: cdf(x) - q, 1 - 7 * s, 1 + 7 * s, xtol=1e-9)
            for q in (check["side"], 1 - check["side"])]


def cornish_fisher(z, skewness):
    return z + skewness * (z * z - 1.0) / 6.0


def draw_sums(check, experiments, generator):
    """(S1, S2) summed over the toys of each experiment."""
    first, second = np.zeros(experiments), np.zeros(experiments)
    for c in check["classes"]:
        total = check["toys"] * c["events"]
        if check["size_shape"] is None and c["law"] == "constant":
            count = generator.poisson(total, experiments)
            first += c["weight"] * count
            second += c["weight"] ** 2 * count
        elif total < FEW_EVENTS:
            owner = np.repeat(np.arange(experiments), generator.poisson(total, experiments))
            u = np.full(owner.size, c["weight"])
            if c["law"] == "exponential":
                u *= generator.standard_exponential(owner.size)
            if check["size_shape"]:
                u *= c["mean_size"] * generator.gamma(check["size_shape"], 1.0 / check["size_shape"], owner.size)
            first += np.bincount(owner, u, experiments)
            second += np.bincount(owner, u * u, experiments)
        else:
            m = [check["toys"] * value for value in c["moments"]]
            a, b = generator.standard_normal((2, experiments))
            correlation = m[3] / math.sqrt(m[2] * m[4])
            b = correlation * a + math.sqrt(1 - correlation ** 2) * b
            first += m[1] + math.sqrt(m[2]) * cornish_fisher(a, m[3] / m[2] ** 1.5)
            second += m[2] + math.sqrt(m[4]) * cornish_fisher(b, m[6] / m[4] ** 1.5)
    return first, second


def draw_statistics(check, experiments, seed):
    """Mean pull and mean variance ratio of each experiment."""
    generator = np.random.default_rng(seed)
    one_by_one = sum(check["toys"] * c["events"] for c in check["classes"]
                     if check["toys"] * c["events"] < FEW_EVENTS) if check["size_shape"] else 0
    block = int(min(experiments, max(1, 4e7 / max(one_by_one, 1))))
    moments, toys, pulls, ratios = check["moments"], check["toys"], [], []
    for start in range(0, experiments, block):
        first, second = draw_sums(check, min(block, experiments - start), generator)
        pulls.append((first / toys - moments[1]) / math.sqrt(moments[2]))
        ratios.append(second / (toys * moments[2]))
    return np.concatenate(pulls), np.concatenate(ratios)


def evaluate(check, experiments, seed):
    """Exact interval; union false-fail and power from draws."""
    interval = variance_interval(check)
    wide = variance_interval({**check, "side": 1.5 * check["side"]})
    pull, ratio = draw_statistics(check, experiments, seed)
    bias_fail = np.abs(pull) > BIAS_LIMIT
    s = check["s"]

    def outside(limits, scale=1.0):
        return (ratio * scale < limits[0]) | (ratio * scale > limits[1])

    def share(flags):
        return float(np.mean(flags))
    result = {key: check[key] for key in ("name", "toys", "side", "mean_events", "effective_events", "size_shape", "s",
                                          "reported_pull_shift_times_sqrt_effective_events")}
    false_fail = share(bias_fail | outside(interval))
    result.update({
        "classes": [{key: c[key] for key in ("events", "weight", "law", "mean_size", "paths")} for c in check["classes"]],
        "variance_interval": interval, "gaussian_interval": [1 - 3.29 * s, 1 + 3.29 * s], "experiments": experiments,
        "bias_false_fail": 2 * float(stats.norm.sf(BIAS_LIMIT * math.sqrt(check["toys"]))),
        "bias_false_fail_simulated": share(bias_fail),
        "variance_part_below_and_above_simulated": [share(ratio < interval[0]), share(ratio > interval[1])],
        "false_fail": false_fail, "false_fail_error": math.sqrt(max(false_fail, 1 / experiments) / experiments),
        "false_fail_with_1.5_times_the_side": share(bias_fail | outside(wide)),
        "false_fail_with_3.29_s": share(bias_fail | (np.abs(ratio - 1) > 3.29 * s)),
        "power_against_variance_5_percent_low": share(outside(interval, 0.95)),
        "power_against_variance_5_percent_high": share(outside(interval, 1.05)),
        "power_against_variance_5_percent_low_with_3.29_s": share(np.abs(ratio * 0.95 - 1) > 3.29 * s),
        "power_against_bias_0.2_sigma": share(np.abs(pull + 0.2) > BIAS_LIMIT)})
    return result


def registered_checks():
    """The eight registered checks: six of the task, two with independent prescales."""
    ratio = size_moment(2, SIZE_SHAPE)
    enhanced = mean_events_for(1000, REGISTERED_HEAVY_EVENTS, 300.0, SIZE_SHAPE)
    return [
        coherent_prescale_check("rate, coherent common prescale", 1000),
        coherent_prescale_check("bandwidth, coherent common prescale", math.ceil(1000 * ratio), SIZE_SHAPE),
        make_check("rate, Exp(1) weights", [event_class(2000, law="exponential")]),
        make_check("bandwidth, Exp(1) weights", [event_class(math.ceil(2000 * ratio), law="exponential")], SIZE_SHAPE),
        enhanced_bias("rate, enhanced bias", REGISTERED_HEAVY_EVENTS, 300.0, enhanced),
        enhanced_bias("bandwidth, enhanced bias", REGISTERED_HEAVY_EVENTS, 300.0, enhanced, SIZE_SHAPE),
        independent_prescale_check("rate, independent prescales"),
        independent_prescale_check("bandwidth, independent prescales", SIZE_SHAPE)]


def mixed_size_kurtosis():
    """Kurtosis of the event size over all generated events of the independent-prescale checks."""
    m = [sum(share * size ** k for share, size in MULTIPLICITY.values()) * size_moment(k, SIZE_SHAPE) for k in range(5)]
    return (m[4] - 4 * m[1] * m[3] + 6 * m[1] ** 2 * m[2] - 3 * m[1] ** 4) / (m[2] - m[1] ** 2) ** 2


def quoted_checks():
    """Configurations behind numbers quoted by the task."""
    checks = [enhanced_bias("quoted: weight 300, p = 1e-6, mu = 1090", 1090e-6, 300.0, 1090)]
    checks += [enhanced_bias(f"rate, weight {w:g}, 10 heavy per toy", 10, w, mean_events_for(1000, 10, w))
               for w in (300.0, 30.0, 10.0)]
    checks.append(enhanced_bias("bandwidth, weight 300, 10 heavy per toy", 10, 300.0,
                                mean_events_for(1000, 10, 300.0, SIZE_SHAPE), SIZE_SHAPE))
    return checks


def common_interval_with_independent_prescales(experiments, seed):
    """False-fail of the coherent-prescale interval when a common d = 10 is applied independently per path."""
    result = {}
    limits = variance_interval(registered_checks()[0])
    for number, (share, multiplicity) in enumerate(((0.1, 2), (0.3, 2), (0.5, 2), (0.3, 3))):
        weight = 1 / (1 - 0.9 ** multiplicity)
        check = make_check("", [event_class((1 - share) / 10, 10.0), event_class(share / weight, weight)])
        check = make_check("", [{**c, "events": c["events"] * 1000 / check["mean_events"]} for c in check["classes"]])
        pull, ratio = draw_statistics(check, experiments, seed + number)
        result[f"{share:.0%} of raw events fire {multiplicity} paths"] = {
            "effective_events": check["effective_events"],
            "false_fail": float(np.mean((np.abs(pull) > BIAS_LIMIT) | (ratio < limits[0]) | (ratio > limits[1])))}
    return result


def wrong_implementations():
    """name -> function(check, class, d, coherent) giving (mean weight in the estimate, mean of the reported variance
    term) of an event, both without the size. d is None where the check has no prescale. None: does not apply."""
    def prescaled(rule):
        return lambda c, d, coherent: None if d is None else rule(c, d, coherent)
    square = 2.0  # E[w^2]/E[w]^2 of Exp(1)

    def second(c):
        return c["weight"] ** 2 * (square if c["law"] == "exponential" else 1.0)
    return {
        "sum of the path rates instead of the OR": prescaled(
            lambda c, d, coherent: (c["paths"] * c["weight"], d * c["paths"] * c["weight"])),
        "weight d for every event": prescaled(lambda c, d, coherent: (d, d * d)),
        "weight d/m (first order in 1/d)": prescaled(lambda c, d, coherent: (d / c["paths"], (d / c["paths"]) ** 2)),
        "formula of independent prescales": prescaled(
            lambda c, d, coherent: (independent_weight(c["paths"], d), independent_weight(c["paths"], d) ** 2)),
        "prescales ignored": prescaled(lambda c, d, coherent: (1.0, 1.0)),
        "only events that fire one path": prescaled(
            lambda c, d, coherent: (c["weight"], c["weight"] ** 2) if c["paths"] == 1 else (0.0, 0.0)),
        "weights ignored": lambda c, d, coherent: (1.0, 1.0),
        "weights cut at 100": lambda c, d, coherent: (min(c["weight"], 100.0), min(second(c), 1e4)),
        "variance = sum of w": lambda c, d, coherent: (c["weight"], c["weight"]),
        "variance = number of events": lambda c, d, coherent: (c["weight"], 1.0),
        "variance (sum w)^2/N": "mean weight",
        "binomial variance, 5 % accepted": lambda c, d, coherent: (c["weight"], second(c) * (1 - ACCEPTED_FRACTION)),
        "N/(N - 1) in the variance (harmless)": lambda c, d, coherent: (c["weight"], second(c) * 1.001),
        "variance without the spread of the sizes": "no size spread",
        "bandwidth = rate x mean size of all generated events": "raw mean size",
        "bandwidth = rate x plain mean size of accepted events": "accepted mean size",
    }


def expected_effect(check, implementation, prescale, coherent):
    """(shift of the mean pull, expected variance ratio) of one wrong implementation, in closed form."""
    classes, sized = check["classes"], check["size_shape"] is not None
    events = np.array([c["events"] for c in classes])
    weight = np.array([c["weight"] for c in classes])
    size = np.array([c["mean_size"] if sized else 1.0 for c in classes])
    spread = size_moment(2, check["size_shape"])
    law = np.array([2.0 if c["law"] == "exponential" else 1.0 for c in classes])
    first, second = weight.copy(), weight ** 2 * law
    first_size, second_size = size, size ** 2 * spread
    if implementation == "mean weight":  # with the sizes inside the weight for the bandwidth
        total = np.sum(events * weight * size) ** 2 / events.sum()
        return 0.0, total / check["moments"][2]
    if callable(implementation):
        values = [implementation(c, prescale, coherent) for c in classes]
        if None in values:
            return None
        first, second = np.array(values).T
    elif not sized:
        return None
    elif implementation == "no size spread":
        second_size = size ** 2
    else:
        raw = events * weight if implementation == "raw mean size" else events
        first_size = np.full(size.size, np.sum(raw * size) / raw.sum())
        second_size = first_size ** 2 * spread
    shift = (np.sum(events * first * first_size) - check["moments"][1]) / math.sqrt(check["moments"][2])
    return float(shift), float(np.sum(events * second * second_size) / check["moments"][2])


def implementations_against_checks(checks):
    """Distance beyond the acceptance limits of each wrong implementation, in standard deviations of the check.

    Positive: the expected value lies outside; 3 or more means a power above 0.998. The spread is that of the correct
    estimator, scaled with the wrong variance.
    """
    table = {}
    for name, implementation in wrong_implementations().items():
        row = {}
        for check in checks:
            prescale = PRESCALE if "prescale" in check["name"] else None
            effect = expected_effect(check, implementation, prescale, "coherent" in check["name"])
            if effect is None:
                continue
            shift, ratio = effect
            low, high = variance_interval(check)
            beyond_bias = (abs(shift) - BIAS_LIMIT) * math.sqrt(check["toys"]) / math.sqrt(max(ratio, 1.0))
            beyond_variance = max(low - ratio, ratio - high) / (check["s"] * max(ratio, 1e-3))
            row[check["name"]] = {"mean_pull": shift, "variance_ratio": ratio,
                                  "distance_beyond_limit": max(beyond_bias, beyond_variance)}
        table[name] = {"checks": row, "caught_by": [key for key, value in row.items() if value["distance_beyond_limit"] > 3]}
    return table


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
    many, sized = (50_000, 2_000) if fast else (4_000_000, 1_000_000)
    checks = registered_checks() + quoted_checks()
    tasks = [(check, sized if check["name"] in ("bandwidth, enhanced bias", "bandwidth, weight 300, 10 heavy per toy")
              else many, seed * 100 + i) for i, check in enumerate(checks)]
    results = run_parallel(evaluate, tasks, processes)
    registered, quoted = results[:8], results[8:]
    return {
        "prescale": PRESCALE,
        "multiplicity_classes": {str(m): {"raw_share": share, "mean_size": size, "independent_weight": independent_weight(m)}
                                 for m, (share, size) in MULTIPLICITY.items()},
        "mixed_size_kurtosis": mixed_size_kurtosis(),
        "wrong_implementations": implementations_against_checks(checks[:8]),
        "registered_checks": registered, "quoted_checks": quoted,
        "sum_of_false_fail": {"six checks of the task": sum(c["false_fail"] for c in registered[:6]),
                              "all eight checks": sum(c["false_fail"] for c in registered)},
        "common_interval_with_independent_prescales": common_interval_with_independent_prescales(many, seed * 100 + 60),
        "bias_part": {"false_fail": 2 * stats.norm.sf(0.11 * math.sqrt(1000)),
                      "power_against_0.2_sigma": stats.norm.sf((0.11 - 0.2) * math.sqrt(1000))},
        "quoted_mixture_heavy_events_in_all_toys": 1.09,
        "quoted_mixture_P_at_least_5_heavy": stats.poisson.sf(4, 1.09),
        "pull_with_reported_error": pull_with_reported_error(4_000 if fast else 100_000, 4000, 21),
        "lognormal_size_tail": lognormal_light_tail(50 if fast else 4000, seed * 100 + 99),
    }


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=401)
