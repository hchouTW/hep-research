"""Accidental-coincidence numbers quoted by the task, and the C2 grid run with the reference simulator.

Sections of the result
  quoted_points    high-statistics relative error of the leading-order formula, for every counting convention
  seed_spread      2-of-32 at n*R*tau = 0.02 over six seeds
  gate_grid        every C2 grid point: |delta| <= 2 v + 3 sigma_sim, with the statistics C2 allows
  gate_false_fail  probability that a correct tool fails the accidental-rate gate, per rule and for all points
  wrong_formulas, wrong_flags, wrong_simulations  plausible defects of the tool, and how far each lies outside the gate
  error_calibration  scatter of repeated runs over the returned sigma_sim
  unequal_channels formula ratio of the two conventions, coincidences under the hit cap, the busy fast channel
"""
import math

import numpy as np
from scipy import stats

from accidental_coincidence_simulator import (BLOCKS, coincidence_times, completion_index, equal_channels, exact_rate,
                                              leading_order_rate, self_test, simulate, validity_variable)
from evidence_common import run_command_line, run_parallel

RULES = (("pulse-overlap", "sliding-reset"), ("first-hit-window", "sliding-reset"),
         ("first-hit-window", "fixed-window"))
QUOTED = (  # k, n, n R tau, quoted delta, quoted error (None: not stated)
    (2, 2, 0.01, -0.010, 0.006), (2, 2, 0.02, -0.020, 0.006), (2, 32, 0.02, -0.0270, 0.0015),
    (2, 16, 0.1, -0.131, None), (3, 16, 0.1, -0.119, None))
SPREAD_RATES = np.geomspace(1.0, 10.0, 4)      # a factor 10 between the slowest and the busiest channel
SPREAD_WIDTHS = np.geomspace(10.0, 1.0, 4)     # opposite order: the busy channel has the short width
# One more point has the widths in the same order as the rates: only there does the first-hit formula with the mean
# width for every channel miss the bound (it is 8 % off in the opposite order, 49 % in the same order).
# k = 3 with clusters: while the slow gates overlap in pairs, every hit of the fast channel is a coincidence
CLUSTER_RATES, CLUSTER_WIDTHS = (100.0, 0.1, 0.2, 0.3), (10e-6, 0.3, 0.3, 0.2)
VALIDITY_LIMIT = 0.01
BUSY_RATES, BUSY_WIDTHS = (100.0, 0.01), (10e-6, 0.3)


def scaled_to_validity(rates, widths, convention, validity):
    rates, widths = np.asarray(rates, float), np.asarray(widths, float)
    return rates * validity / validity_variable(rates, widths, convention), widths


def _point(rates, widths, k, convention, counting, seed, target, cap):
    result = simulate(rates, widths, k, convention, counting=counting, seed=seed, target_coincidences=target,
                      max_hits=cap)
    exact = exact_rate(rates, widths, k, convention, counting)
    result["delta_exact"] = None if exact is None else exact / result["leading_order_hz"] - 1.0
    result["bound"] = 2.0 * result["validity"] + 3.0 * result["sigma_sim"]
    result["within_bound"] = abs(result["delta"]) <= result["bound"]
    return result


def true_deviation(point, target, cap):
    """(delta, its error) of the leading-order formula: exact, or a high-statistics run where no closed form exists."""
    if point["delta_exact"] is not None:
        return point["delta_exact"], 0.0
    result = simulate(point["rates"], point["widths"], point["k"], point["convention"], seed=point["seed"] + 500_000,
                      target_coincidences=target, max_hits=cap)
    return result["delta"], result["sigma_sim"]


def point_false_fail(point, delta, delta_error):
    """P(|delta_sim| > 2 v + 3 sigma_sim) for a correct tool; Student law for the error estimated from BLOCKS.

    An uncertain delta is moved by 2 of its errors towards the nearer limit, separately for each side. delta is
    also taken as formula/simulation - 1, and the larger of the two results counts.
    """
    results = []
    for value, sigma in ((delta, point["sigma_sim"] * (1 + delta)), (1 / (1 + delta) - 1, point["sigma_sim"] / (1 + delta))):
        margins = [2 * point["validity"] - side * value - 2 * delta_error for side in (1, -1)]
        results.append(sum(stats.t.sf(3 + margin / sigma, BLOCKS - 1) for margin in margins))
    return float(max(results))


def _repeat(rates, widths, k, convention, counting, seed, target, cap):
    result = simulate(rates, widths, k, convention, counting=counting, seed=seed, target_coincidences=target, max_hits=cap)
    return result["delta"], result["sigma_sim"], result["sigma_poisson"], result["coincidences"]


def error_calibration(repeats, seeds, processes):
    """True scatter / mean sigma_sim for clustered, ordinary and sparse points."""
    busy = (np.array(BUSY_RATES), np.array(BUSY_WIDTHS), 2)
    spread = (*scaled_to_validity(SPREAD_RATES, SPREAD_WIDTHS, "first-hit-window", 0.1), 3)
    cases = [("busy fast channel, pulse-overlap", *busy, *RULES[0], 1e9, 2_000_000),
             ("busy fast channel, first hit, reset", *busy, *RULES[1], 1e9, 2_000_000),
             ("3-of-4, busy fast channel and three slow ones, pulse-overlap", np.array(CLUSTER_RATES),
              np.array(CLUSTER_WIDTHS), 3, *RULES[0], 1e9, 2_000_000)]
    for rule in RULES:
        cases.append((f"2-of-32 at 0.02, {rule[0]}, {rule[1]}", *equal_channels(32, 0.02), 2, *rule, 20_000, 10**8))
        cases.append((f"2-of-2 at 0.1, {rule[0]}, {rule[1]}", *equal_channels(2, 0.1), 2, *rule, 20_000, 10**8))
    cases.append(("3-of-4 spread 10, first hit, reset, 100 coincidences", *spread, *RULES[1], 100, 10**8))
    cases.append(("3-of-3 at 0.02, first hit, reset, 20 coincidences", *equal_channels(3, 0.02), 3, *RULES[1], 20, 10**8))
    tables = []
    for name, *arguments in cases:
        runs = np.array(run_parallel(_repeat, [(*arguments[:5], next(seeds), *arguments[5:]) for _ in range(repeats)],
                                     processes))
        scatter = runs[:, 0].std(ddof=1)
        rate = 1 + runs[:, 0]
        expected = math.sqrt(np.mean((runs[:, 1] * rate) ** 2))  # sigma_sim is relative to the simulated rate
        tables.append({"point": name, "repeats": repeats, "mean_coincidences": runs[:, 3].mean(), "scatter": scatter,
                       "scatter_over_sigma_sim": scatter / expected,
                       "scatter_over_sigma_poisson": scatter / math.sqrt(np.mean((runs[:, 2] * rate) ** 2)),
                       "error_of_ratios": 1 / math.sqrt(2 * repeats),
                       "spread_of_sigma_sim": runs[:, 1].std(ddof=1) / runs[:, 1].mean()})
    return tables


def wrong_formulas(points):
    """Smallest over the definitions of delta, largest over the points: distance beyond the bound in sigma_sim."""
    def rate(p, rates=None, widths=None, convention=None):
        return leading_order_rate(p["rates"] if rates is None else rates, p["widths"] if widths is None else widths,
                                  p["k"], convention or p["convention"])

    def level(values, statistic=np.mean):
        return np.full(len(values), statistic(values))
    other = {"pulse-overlap": "first-hit-window", "first-hit-window": "pulse-overlap"}
    variants = {
        "correct": rate,
        "no C(n,k)": lambda p: rate(p) / math.comb(p["n"], p["k"]),
        "ordered subsets, n!/(n-k)!": lambda p: rate(p) * math.factorial(p["k"]),
        "no factor k": lambda p: rate(p) / p["k"],
        "other window convention": lambda p: rate(p, convention=other[p["convention"]]),
        "mean width for every channel": lambda p: rate(p, widths=level(p["widths"])),
        "largest width for every channel": lambda p: rate(p, widths=level(p["widths"], np.max)),
        "mean rate for every channel": lambda p: rate(p, rates=level(p["rates"])),
        "mean rate and mean width": lambda p: rate(p, rates=level(p["rates"]), widths=level(p["widths"])),
        "widths in the wrong channel order": lambda p: rate(p, widths=np.asarray(p["widths"])[::-1])}
    table = {}
    for name, variant in variants.items():
        table[name] = {}
        for convention in other:
            distances = []
            for p in points:
                if p["convention"] == convention and p["counting"] != "fixed-window":
                    ratio = variant(p) / (p["leading_order_hz"] * (1 + p["true_delta"]))
                    deviation = min(abs(ratio - 1), abs(1 / ratio - 1))
                    distances.append(((deviation - 2 * p["validity"]) / p["sigma_sim"] - 3, p))
            largest, p = max(distances, key=lambda item: item[0])
            table[name][convention] = {
                "largest_distance_in_sigma": largest, "points_beyond_3_sigma": sum(d > 3 for d, _ in distances),
                "points": len(distances), "at": f"{p['k']}-of-{p['n']} at {p['validity']:.3g}"
                                                + (", unequal" if len(set(p["rates"])) > 1 else "")}
    return table


def wrong_flags(points):
    """Points where a wrong validity variable or limit gives another flag than the registered one."""
    def flag(value, limit=VALIDITY_LIMIT):
        return value <= limit * (1 + 1e-9)
    variants = {
        "correct, limit without rounding margin": lambda p: validity_variable(p["rates"], p["widths"], p["convention"]) <= VALIDITY_LIMIT,
        "sum(R tau) for both conventions": lambda p: flag(validity_variable(p["rates"], p["widths"], "pulse-overlap")),
        "(sum R) max tau for both conventions": lambda p: flag(validity_variable(p["rates"], p["widths"], "first-hit-window")),
        "k instead of n": lambda p: flag(p["k"] / p["n"] * p["validity"]),
        "n x mean rate x mean width": lambda p: flag(p["n"] * np.mean(p["rates"]) * np.mean(p["widths"])),
        "limit 0.02": lambda p: flag(p["validity"], 0.02)}
    table = {}
    for name, variant in variants.items():
        wrong = sorted({f"{p['k']}-of-{p['n']} at {p['validity']:.3g}, {p['convention']}" for p in points
                        if bool(variant(p)) != flag(p["validity"])})
        table[name] = {"points_with_wrong_flag": len(wrong), "examples": wrong[:4]}
    return table


def simulation_points():
    """The three points at which the tool's own simulation is compared with the reference: channels, k, hits."""
    return {"2-of-16 at 0.1": (*equal_channels(16, 0.1), 2, 25_000_000),
            "3-of-4 spread 10, same order, at 0.1": (*scaled_to_validity(SPREAD_RATES, SPREAD_WIDTHS[::-1], "first-hit-window", 0.1),
                                                      3, 50_000_000),
            "busy fast channel": (np.array(BUSY_RATES), np.array(BUSY_WIDTHS), 2, 50_000_000)}


def _count(times, channels, widths, k, convention, counting, defect):
    """Coincidences found by a simulation with one defect."""
    if defect == "other window convention":
        convention = "first-hit-window" if convention == "pulse-overlap" else "pulse-overlap"
    elif defect == "other counting rule":
        counting = "fixed-window" if counting == "sliding-reset" else "sliding-reset"
    elif defect == "mean width for every channel":
        widths = np.full(widths.size, widths.mean())
    elif defect == "hits not consumed":
        return np.count_nonzero(completion_index(times, channels, widths, k) >= 0)
    elif defect == "hits of one channel counted as distinct":
        inside = times[k - 1:] <= times[:1 - k] + widths[channels[:1 - k]]
        count, free = 0, 0
        for opener in np.flatnonzero(inside).tolist():
            if opener >= free:
                count, free = count + 1, opener + k
        return count
    return coincidence_times(times, channels, widths, k, convention, counting).size


DEFECTS = ("other window convention", "other counting rule", "mean width for every channel", "hits not consumed",
           "hits of one channel counted as distinct", "leading-order formula returned as simulation")


def simulation_defects(point, rule, hits, seed):
    """Relative difference of each defect from the correct rate, on the same hits, with the errors of the gate."""
    rates, widths, k, registered_hits = simulation_points()[point]
    convention, counting = rule
    reference = simulate(rates, widths, k, convention, counting=counting, seed=seed, target_coincidences=1e12, max_hits=registered_hits
                         if hits is None else hits)
    exact = exact_rate(rates, widths, k, convention, counting)
    tool_error = reference["sigma_sim"]
    reference_error = 0.0 if exact is not None else tool_error
    generator = np.random.default_rng(seed + 1)
    applicable = [d for d in DEFECTS[:-1] if convention == "first-hit-window" or d in ("other window convention", "mean width for every channel")]
    counts = dict.fromkeys(["correct", *applicable], 0)
    for _ in range(max(1, (registered_hits if hits is None else hits) // 5_000_000)):
        times = np.cumsum(generator.standard_exponential(1_000_000)) / rates.sum()
        channels = np.searchsorted(np.cumsum(rates / rates.sum())[:-1], generator.random(times.size), side="right")
        for defect in counts:
            counts[defect] += _count(times, channels, widths, k, convention, counting, defect)
    differences = {d: counts[d] / counts["correct"] - 1 for d in applicable}
    differences[DEFECTS[-1]] = (reference["leading_order_hz"] / (exact or reference["rate_hz"])) - 1
    gate_error = math.hypot(tool_error, reference_error)
    return {"point": point, "convention": convention, "counting": counting, "hits": reference["hits"],
            "coincidences": reference["coincidences"], "exact_rate_known": exact is not None,
            "reference_rate_hz": exact or reference["rate_hz"], "tool_error": tool_error, "gate_error": gate_error,
            "limit": 4 * gate_error,
            "defects": {d: {"relative_difference": v, "distance_beyond_limit_in_sigma": abs(v) / gate_error - 4}
                        for d, v in differences.items()}}


def compute(seed, fast, processes):
    target, cap = (20_000, 2_000_000) if fast else (400_000, 100_000_000)
    gate_target, gate_cap = (2_000, 1_000_000) if fast else (20_000, 50_000_000)
    seeds = iter(range(seed * 1000, seed * 1000 + 1000))
    seeds_calibration = iter(range(seed * 1_000_000, seed * 1_000_000 + 100_000))

    tasks, labels = [], []
    for k, n, validity, quoted, quoted_error in QUOTED:
        for convention, counting in RULES:
            tasks.append((*equal_channels(n, validity), k, convention, counting, next(seeds), target, cap))
            labels.append((quoted, quoted_error))
    quoted_points = []
    for point, (quoted, quoted_error) in zip(run_parallel(_point, tasks, processes), labels):
        point.update(quoted_delta=quoted, quoted_error=quoted_error)
        quoted_points.append(point)

    spread_target = 70_000  # the statistics at which six seeds scatter by about 0.37 %
    runs = run_parallel(_point, [(*equal_channels(32, 0.02), 2, *rule, s, spread_target, cap)
                                 for rule in RULES for s in range(501, 507)], processes)
    seed_spread = []
    for i, rule in enumerate(RULES):
        values = 100 * np.array([run["delta"] for run in runs[6 * i:6 * i + 6]])
        seed_spread.append({"rule": rule, "seeds": "501-506", "deltas_percent": values.round(2),
                            "mean_percent": values.mean(), "spread_percent": values.std(ddof=1),
                            "error_of_mean_percent": 100 / math.sqrt(6 * spread_target)})

    tasks = []
    for k, sizes, validities in ((2, (2, 4, 8, 16, 32), (0.01, 0.02, 0.05, 0.1)), (3, (3, 4, 16), (0.05, 0.1))):
        for n in sizes:
            for validity in validities:
                for rule in RULES:
                    tasks.append((*equal_channels(n, validity), k, *rule, next(seeds), gate_target, gate_cap))
    for rule in RULES:
        for widths in ((10.0, 1.0), (1.0, 10.0)):
            tasks.append((*scaled_to_validity((1.0, 10.0), widths, rule[0], 0.01), 2, *rule, next(seeds),
                          gate_target, gate_cap))
        for validity in (0.05, 0.1):
            tasks.append((*scaled_to_validity(SPREAD_RATES, SPREAD_WIDTHS, rule[0], validity), 3, *rule,
                          next(seeds), gate_target, gate_cap))
        tasks.append((*scaled_to_validity(SPREAD_RATES, SPREAD_WIDTHS[::-1], rule[0], 0.1), 3, *rule,
                      next(seeds), gate_target, gate_cap))
        tasks.append((np.array(BUSY_RATES), np.array(BUSY_WIDTHS), 2, *rule, next(seeds), 1e9, gate_cap))
    grid = run_parallel(_point, tasks, processes)
    for point, task in zip(grid, tasks):
        point["rates"], point["widths"] = task[0], task[1]
        point["tests"] = "accuracy and flag" if point["validity"] < 1 else "flag only"  # bound 2 v > 1 says nothing
    accuracy = [p for p in grid if p["tests"] != "flag only"]
    for point, (delta, error) in zip(accuracy, run_parallel(true_deviation, [(p, target, cap) for p in accuracy], processes)):
        point["true_delta"], point["true_delta_error"] = delta, error
        point["false_fail"] = point_false_fail(point, delta, error)
    by_rule = {}
    for p in accuracy:
        by_rule.setdefault(p["convention"] + ", " + p["counting"], []).append(p["false_fail"])
    gate_false_fail = {rule: {"points": len(v), "sum": sum(v), "largest": max(v)} for rule, v in by_rule.items()}
    gate_false_fail["all rules"] = {"points": len(accuracy), "sum": sum(p["false_fail"] for p in accuracy)}
    # defects: (tool value / correct value) - 1 at the registered points, against the bound
    combinations = [(p, math.comb(p["n"], p["k"])) for p in accuracy if p["n"] > p["k"]]
    defects = {"no_combinatorial_factor_smallest_distance_in_sigma": min(
        (1 - (1 + p["true_delta"]) ** -1 / c - 2 * p["validity"]) / p["sigma_sim"] - 3 for p, c in combinations)}

    pulse = leading_order_rate(SPREAD_RATES, SPREAD_WIDTHS, 3, "pulse-overlap")
    first = leading_order_rate(SPREAD_RATES, SPREAD_WIDTHS, 3, "first-hit-window")
    under_cap = {}
    for convention in ("pulse-overlap", "first-hit-window"):
        rates, widths = scaled_to_validity(SPREAD_RATES, SPREAD_WIDTHS, convention, 0.01)
        under_cap[convention] = 5e7 * leading_order_rate(rates, widths, 3, convention) / rates.sum()
    busy = [_point(np.array(BUSY_RATES), np.array(BUSY_WIDTHS), 2, convention, "sliding-reset", 4602, 1e9,
                   2_000_000 if fast else 50_000_000) for convention in ("first-hit-window", "pulse-overlap")]
    return {
        "simulator_self_test": self_test(),
        "error_calibration": error_calibration(20 if fast else 400, seeds_calibration, processes),
        "gate_false_fail": gate_false_fail, "defects": defects,
        "wrong_formulas": wrong_formulas(accuracy), "wrong_flags": wrong_flags(grid),
        "wrong_simulations": run_parallel(simulation_defects, [(point, rule, 1_000_000 if fast else None, seed * 1000 + 900 + 10 * i + j)
                                                               for i, point in enumerate(simulation_points())
                                                               for j, rule in enumerate(RULES)], processes),
        "one_4_sigma_comparison_false_fail": 2 * float(stats.t.sf(4, BLOCKS - 1)),
        "one_3_sigma_comparison_false_fail": 2 * float(stats.norm.sf(3)),
        "quoted_points": quoted_points, "seed_spread": seed_spread, "gate_grid": grid,
        "gate_grid_failures": [p for p in grid if not p["within_bound"]],
        "three_of_three_coincidences_at_0.05": max(p["coincidences"] for p in grid
                                                    if (p["n"], p["k"]) == (3, 3) and p["validity"] < 0.06),
        "unequal_channels": {
            "first_hit_over_pulse_overlap_3_of_4": first / pulse,
            "pulse_overlap_over_first_hit_3_of_4": pulse / first,
            "coincidences_3_of_4_at_validity_0.01_under_cap": under_cap,
            "busy_fast_channel": busy,
            "busy_fast_channel_formula_over_simulation": 1.0 / (1.0 + busy[0]["delta"])},
    }


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=46)
