"""C6: closed form of the reference sizing, the points at which it is compared exactly, and planted wrong formulas.

One bin has columns c with S_c signal probes, B_pass,c and B_fail,c background probes and an integer prescale d_c.
With S = sum S_c/d_c and B likewise (the probes that are kept), the variance of the efficiency is

  V = k * { eps(1-eps)/S + f * [(1-eps)^2 B_pass + eps^2 B_fail]/S^2 } + V_fit * d

  k      N/N_eff of the probe weights (Kish), for signal and background alike
  f      1 for a known background, 1 + 1/r for a sideband of width ratio r, 1 for a fitted one
  V_fit  variance that a background fit adds, stated for the sample without prescale; it grows like d. A tool that
         takes the value of the kept sample instead must be given V_fit * d. Only used with one column.

Largest prescale: the largest integer d >= 1 with sigma(d) <= target * (1 + 1e-12) in every bin. The margin is for
rounding only and is that of the validator (rule TD2): a target that equals sigma(d) must return d. A fraction that is not an integer prescale has no edge. No such d: no prescale is allowed (None), not 1.
With several columns one prescale is searched and the others are fixed. Everything here is deterministic except
`simulated_over_predicted`, which checks the closed form itself with toys.
"""
import math

import numpy as np

from evidence_common import run_command_line, run_parallel

EDGE_MARGIN = 1e-12        # relative, on sigma
FORMULA_TOLERANCE = 1e-12  # relative, tool against closed form


def column(signal, background_pass, background_fail, prescale=1):
    return {"signal": signal, "pass": background_pass, "fail": background_fail, "prescale": prescale}


def make_bin(eps, columns, target=None, kish=1.0, ratio=None, fitted=0.0):
    return {"eps": eps, "columns": columns, "target": target, "kish": kish, "ratio": ratio, "fitted": fitted}


def sigma(b):
    """Predicted standard deviation at the prescales of the columns."""
    signal, passing, failing = (math.fsum(c[key] / c["prescale"] for c in b["columns"])
                                for key in ("signal", "pass", "fail"))
    eps = b["eps"]
    factor = 1.0 if b["ratio"] is None else 1.0 + 1.0 / b["ratio"]
    variance = eps * (1 - eps) / signal + factor * ((1 - eps) ** 2 * passing + eps ** 2 * failing) / signal ** 2
    return math.sqrt(b["kish"] * variance + b["fitted"] * b["columns"][0]["prescale"])


def with_prescale(b, d, searched=0):
    return {**b, "columns": [{**c, "prescale": d} if i == searched else c for i, c in enumerate(b["columns"])]}


def largest_prescale(bins, searched=0, largest=10 ** 7, margin=EDGE_MARGIN):
    """Largest allowed integer for all bins, by bisection on sigma(d), which must rise with d; None if d = 1 fails."""
    def allowed(d):
        return all(sigma(with_prescale(b, d, searched)) <= b["target"] * (1 + margin) for b in bins)
    if not allowed(1):
        return None
    low, high = 1, 2
    while high <= largest and allowed(high):
        low, high = high, 2 * high
    if high > largest:
        raise ValueError("the target is met at any prescale")
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if allowed(middle) else (low, middle)
    return low


def smallest_fraction(bins):
    """Smallest unreduced fraction x (one column): V is proportional to 1/x, so x = sigma(1)^2/target^2. Above 1: none."""
    return max(sigma(with_prescale(b, 1)) ** 2 / b["target"] ** 2 for b in bins)


# Fixed prescales: the predicted sigma is compared.
POINTS = {
    "a: known, all in the pass category": make_bin(0.5, [column(10_000, 3_000, 0, 1)]),
    "b: known, both categories, prescale 4": make_bin(0.6, [column(40_000, 12_000, 4_000, 4)]),
    "c: sideband r = 0.5, weights 2, prescale 10": make_bin(0.7, [column(200_000, 60_000, 30_000, 10)], kish=2.0, ratio=0.5),
    "d: sideband r = 3, weights 1.5, near the plateau": make_bin(0.95, [column(30_000, 9_000, 1_500, 3)], kish=1.5, ratio=3.0),
    "e: fitted, weights 1.5, prescale 5": make_bin(0.7, [column(50_000, 10_000, 5_000, 5)], kish=1.5, fitted=4e-6),
    "f: two columns, prescales 3 and 20": make_bin(0.6, [column(9_000, 1_800, 900, 3), column(100_000, 50_000, 10_000, 20)]),
    "g: two columns, sideband r = 0.5, weights 2": make_bin(0.8, [column(20_000, 4_000, 1_000, 2), column(60_000, 24_000, 9_000, 15)],
                                                            kish=2.0, ratio=0.5)}

# Searched prescale: (bins, index of the searched column).
EDGES = {
    "h: known, pass and fail": ([make_bin(0.6, [column(400_000, 120_000, 40_000)], target=0.012)], 0),
    "i: sideband r = 0.5, weights 2": ([make_bin(0.7, [column(200_000, 60_000, 30_000)], target=0.01, kish=2.0, ratio=0.5)], 0),
    "j: fitted, weights 1.5": ([make_bin(0.7, [column(500_000, 100_000, 50_000)], target=0.01, kish=1.5, fitted=4e-6)], 0),
    "k: second of two columns, the first fixed at 3": (
        [make_bin(0.6, [column(9_000, 1_800, 900, 3), column(100_000, 50_000, 10_000)], target=0.008)], 1),
    "l: three bins, the middle one decides": (
        [make_bin(0.5, [column(300_000, 30_000, 30_000)], target=0.02), make_bin(0.8, [column(60_000, 18_000, 6_000)], target=0.015),
         make_bin(0.95, [column(200_000, 20_000, 20_000)], target=0.01)], 0),
    "m: target equal to sigma(25)": ([make_bin(0.5, [column(10_000, 0, 0)], target=0.025)], 0),
    "n: target equal to sigma(33), but above it by rounding": ([make_bin(0.7, [column(7_700, 0, 0)], target=0.03)], 0),
    "o: target not reached without prescale": ([make_bin(0.6, [column(1_000, 300, 100)], target=0.01)], 0),
    "p: large prescale": ([make_bin(0.6, [column(300_000_000, 90_000_000, 30_000_000)], target=0.012)], 0)}


def wrong_formulas():
    """name -> sigma of a tool with one defect."""
    def total(b, key, prescaled=True):
        return sum(c[key] / (c["prescale"] if prescaled else 1) for c in b["columns"])

    def general(b, pass_factor=None, fail_factor=None, factor=None, kish=None, signal_kish=None, fitted=1.0, scale_background=True):
        eps, signal = b["eps"], total(b, "signal")
        f = (1.0 if b["ratio"] is None else 1 + 1 / b["ratio"]) if factor is None else factor
        k = b["kish"] if kish is None else kish
        a = (1 - eps) ** 2 if pass_factor is None else pass_factor
        c = eps ** 2 if fail_factor is None else fail_factor
        background = f * (a * total(b, "pass", scale_background) + c * total(b, "fail", scale_background)) / signal ** 2
        return math.sqrt((signal_kish or k) * eps * (1 - eps) / signal + k * background
                         + fitted * b["fitted"] * b["columns"][0]["prescale"])

    def s_plus_b(b):
        s = total(b, "signal")
        return math.sqrt(b["kish"] * b["eps"] * (1 - b["eps"]) / s * (s + total(b, "pass") + total(b, "fail")) / s
                         + b["fitted"] * b["columns"][0]["prescale"])

    def common_prescale(b):
        mean = sum(c["prescale"] for c in b["columns"]) / len(b["columns"])
        return sigma({**b, "columns": [{**c, "prescale": mean} for c in b["columns"]],
                      "fitted": b["fitted"] * b["columns"][0]["prescale"] / mean})

    def sideband_or_one(b, value):
        return None if b["ratio"] is None else value
    return {
        "pass background dropped": lambda b: general(b, pass_factor=0.0),
        "fail background dropped": lambda b: general(b, fail_factor=0.0),
        "eps and 1 - eps exchanged in the background term": lambda b: general(b, b["eps"] ** 2, (1 - b["eps"]) ** 2),
        "(S + B)/S": s_plus_b,
        "sideband factor left out": lambda b: general(b, factor=1.0),
        "sideband factor 1 + r": lambda b: general(b, factor=sideband_or_one(b, 1 + (b["ratio"] or 0))),
        "sideband ratio fixed at 2": lambda b: general(b, factor=sideband_or_one(b, 1.5)),
        "Kish factor left out": lambda b: general(b, kish=1.0),
        "Kish factor inverted, N_eff/N": lambda b: general(b, kish=1 / b["kish"]),
        "Kish factor on the signal term only": lambda b: general(b, kish=1.0, signal_kish=b["kish"]),
        "Kish factor on sigma instead of the variance": lambda b: math.sqrt(b["kish"]) * sigma(b) if not b["fitted"]
            else math.sqrt(general(b, fitted=0.0) ** 2 * b["kish"] + b["fitted"] * b["columns"][0]["prescale"]),
        "fitted variance left out": lambda b: general(b, fitted=0.0),
        "fitted variance not scaled with the prescale": lambda b: general(b, fitted=1 / b["columns"][0]["prescale"]),
        "fitted term added to sigma": lambda b: general(b, fitted=0.0) + math.sqrt(b["fitted"] * b["columns"][0]["prescale"]),
        "fitted variance multiplied by the Kish factor": lambda b: general(b, fitted=b["kish"]),
        "background fluctuation left out with a fit": lambda b: general(b, factor=0.0 if b["fitted"] else None),
        "prescales ignored": lambda b: sigma({**b, "columns": [{**c, "prescale": 1} for c in b["columns"]]}),
        "background not prescaled": lambda b: general(b, scale_background=False),
        "mean prescale for all columns": common_prescale,
        "first column only": lambda b: sigma({**b, "columns": b["columns"][:1]})}


def wrong_prescales():
    """name -> prescale returned by a tool with a correct sigma but a wrong choice of the integer."""
    def one_bin(b, searched, rounding):
        # continuous solution of sigma(d) = target by bisection on the correct formula
        low, high = 1e-6, 1e9
        for _ in range(200):
            middle = math.sqrt(low * high)
            low, high = (middle, high) if sigma(with_prescale(b, middle, searched)) <= b["target"] else (low, middle)
        return rounding(low)

    def every_bin(bins, searched, rounding, choose=min):
        return choose(one_bin(b, searched, rounding) for b in bins)

    def strict(bins, searched):
        d = largest_prescale(bins, searched) or 1
        while d > 1 and any(sigma(with_prescale(b, d, searched)) >= b["target"] * (1 - EDGE_MARGIN) for b in bins):
            d -= 1
        return d
    return {
        "one less than allowed": lambda bins, i: (largest_prescale(bins, i) or 2) - 1,
        "rounded up": lambda bins, i: every_bin(bins, i, math.ceil),
        "rounded to nearest": lambda bins, i: every_bin(bins, i, round),
        "power of two": lambda bins, i: 2 ** int(math.log2(largest_prescale(bins, i) or 1)),
        "floor of target^2/sigma(1)^2 without a margin": lambda bins, i: min(
            math.floor(b["target"] ** 2 / sigma(with_prescale(b, 1, i)) ** 2) for b in bins),
        "sigma(d) <= target without a margin": lambda bins, i: largest_prescale(bins, i, margin=0.0),
        "margin of 1e-3": lambda bins, i: largest_prescale(bins, i, margin=1e-3),
        "sigma(d) < target, strictly": strict,
        "first bin only": lambda bins, i: largest_prescale(bins[:1], i),
        "loosest bin": lambda bins, i: max(largest_prescale([b], i) or 0 for b in bins),
        "1 when no prescale is allowed": lambda bins, i: largest_prescale(bins, i) or 1}


def compare_formulas():
    """Relative difference of each wrong sigma at every point, and the prescale it returns at every edge."""
    table = {}
    for name, wrong in wrong_formulas().items():
        differences = {point: wrong(b) / sigma(b) - 1 for point, b in POINTS.items()}
        rejected = [point for point, value in differences.items() if abs(value) > FORMULA_TOLERANCE]
        largest = max(differences, key=lambda point: abs(differences[point]))
        smallest = min(rejected, key=lambda point: abs(differences[point]))
        table[name] = {"relative_difference": differences, "rejected_at": [p[0] for p in rejected],
                       "largest": differences[largest], "largest_at": largest[0],
                       "smallest_rejected": differences[smallest], "smallest_rejected_at": smallest[0]}
    return table


def compare_edges():
    """Correct prescale and the margins at d and d + 1; the integer that each wrong choice returns."""
    result = {}
    for name, (bins, searched) in EDGES.items():
        d = largest_prescale(bins, searched)

        def worst(value):
            return max(sigma(with_prescale(b, value, searched)) / b["target"] for b in bins)
        returned = {wrong: rule(bins, searched) for wrong, rule in wrong_prescales().items()}
        fraction = smallest_fraction(bins) if len(bins[0]["columns"]) == 1 else None
        result[name] = {"largest_prescale": d, "smallest_fraction": fraction, "sigma_over_target_at_d": worst(d or 1), "sigma_over_target_at_d_plus_1": worst((d or 1) + 1),
                        "returned_by_wrong_choices": returned, "wrong_choices_rejected": [w for w, v in returned.items() if v != d]}
    return result


def simulated_over_predicted(b, toys, seed):
    """Standard deviation of toy estimates over the closed form, weights 1 and a in equal numbers with N/N_eff = kish."""
    generator = np.random.default_rng(seed)
    spread = math.sqrt(b["kish"] - 1.0)  # weights 1 +- spread: E[w^2]/E[w]^2 = kish
    totals = np.zeros((2, toys))
    for c in b["columns"]:
        for weight in ((1 - spread, 1 + spread) if spread else (1.0,)):
            share = 0.5 if spread else 1.0
            signal = round(share * c["signal"] / c["prescale"])
            passed = generator.binomial(signal, b["eps"], toys)
            for row, (true, key) in enumerate(((passed, "pass"), (signal - passed, "fail"))):
                background = share * c[key] / c["prescale"]
                estimate = background if b["ratio"] is None else generator.poisson(b["ratio"] * background, toys) / b["ratio"]
                totals[row] += weight * (true + generator.poisson(background, toys) - estimate)
    ratio = (totals[0] / totals.sum(axis=0)).std(ddof=1) / sigma({**b, "fitted": 0.0})
    return {"simulated_over_predicted": float(ratio), "error": float(ratio / math.sqrt(2 * toys))}


def compute(seed, fast, processes):
    toys = 20_000 if fast else 1_000_000
    simulated = run_parallel(simulated_over_predicted, [(b, toys, seed + i) for i, b in enumerate(POINTS.values())], processes)
    return {"formula_tolerance": FORMULA_TOLERANCE, "edge_margin": EDGE_MARGIN,
            "points": {name: {**b, "sigma": sigma(b), "toys_without_fitted_term": check}
                       for (name, b), check in zip(POINTS.items(), simulated)},
            "wrong_formulas": compare_formulas(),
            "edges": compare_edges(), "edge_inputs": {name: {"bins": bins, "searched_column": i} for name, (bins, i) in EDGES.items()}}


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=47)
