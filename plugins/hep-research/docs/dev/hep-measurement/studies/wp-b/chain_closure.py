#!/usr/bin/env python3
"""Study D of WP-B: closure of a synthetic correction chain (card docs/dev/hep-measurement/tasks/wp-b.md).

The chain follows its own ledger of corrections (CHAIN): counts minus background, unfolded with the response matrix,
divided by the efficiency and by the acceptance. All corrections come from one simulated sample; the test sample is
independent. The closure decision is the chi-square of recovered minus truth with the full covariance, together with one
directed test per defect: a_hat = d^T V^-1 r / (d^T V^-1 d) for the shift vector d, z = a_hat (d^T V^-1 d)^(1/2).
Everything is SYNTHETIC. Run: chain_closure.py [--toys N] [--seed S] [--out FILE]
"""
import argparse
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

EDGES = np.geomspace(10.0, 1000.0, 9)
FINE = 40  # cells per bin: the corrections vary within a bin, so their bin averages depend on the spectrum
GRID = np.geomspace(EDGES[0], EDGES[-1], FINE * 8 + 1)
CENTERS = np.sqrt(GRID[:-1] * GRID[1:])
WIDTH = 0.10  # Gaussian response in ln x
CHAIN = ("unfolding", "efficiency", "acceptance")  # order in which the ledger applies them after the subtraction
LEVEL, LEVEL_CHI2, MISS = 0.05, 0.025, 0.05
EVENTS_CORRECTIONS, EVENTS_CHECK = 400_000, 4_000_000
BACKGROUND_FRACTION = 0.0115  # small, so that its two defects lie just above the threshold and test the power


def threshold(level_directed: float, miss: float, defects: int) -> float:
    """Expected significance above which a defect is testable: z(1 - alpha_d/2) + z(1 - beta/K)."""
    normal = NormalDist()
    return normal.inv_cdf(1 - level_directed / 2) + normal.inv_cdf(1 - miss / defects)


def _smearing():
    cumulative = 0.5 * (1 + np.vectorize(math.erf)((np.log(EDGES)[:, None] - np.log(CENTERS)) / WIDTH / math.sqrt(2)))
    return np.diff(cumulative, axis=0)  # [reconstructed bin, true cell]; the rest leaves the range


SMEARING = _smearing()
ACCEPTANCE = 0.75 - 0.45 * np.exp(-np.log(CENTERS / 10) / 1.2)
EFFICIENCY = 0.88 - 0.09 * np.log(CENTERS / 10)


def spectrum(index: float) -> np.ndarray:
    """Fraction of the generated events in each cell for a power law."""
    share = np.abs(np.diff(GRID ** (1 - index)))
    return share / share.sum()


def per_bin(cells: np.ndarray) -> np.ndarray:
    return cells.reshape(*cells.shape[:-1], 8, FINE).sum(axis=-1)


def expected(events: float, index: float) -> dict:
    """Expected content of a simulated sample. The spectrum is flattened by biased generation: every bin holds the same
    number of generated events, with the shape of the power law inside the bin."""
    cells = spectrum(index)
    cells = (cells.reshape(8, FINE) / per_bin(cells)[:, None]).ravel() * events / 8
    accepted = cells * ACCEPTANCE
    selected = accepted * EFFICIENCY
    return {"generated": per_bin(cells), "accepted": per_bin(accepted), "migration": per_bin(SMEARING * selected)}


def draw(content: dict, rng) -> dict:
    """One sample: accepted out of generated, then the reconstructed bin (or none) of each accepted event."""
    accepted = rng.binomial(np.rint(content["generated"]).astype(int), content["accepted"] / content["generated"])
    share = content["migration"] / content["accepted"]
    table = np.array([rng.multinomial(n, [*share[:, j], 1 - share[:, j].sum()])[:-1] for j, n in enumerate(accepted)]).T
    return {"generated": np.rint(content["generated"]), "accepted": accepted.astype(float), "migration": table.astype(float)}


def corrections(sample: dict) -> dict:
    """Factors that divide the counts, and the response matrix normalized to the events in the range."""
    found = sample["migration"].sum(axis=0)
    return {"acceptance": sample["accepted"] / sample["generated"], "efficiency": found / sample["accepted"],
            "response": sample["migration"] / found, "sample": sample}


def recover(counts, background, factors, times=None) -> np.ndarray:
    """The chain. times gives how often each step is applied (default once), which is how a defect is injected."""
    times = {"background": 1, "efficiency": 1, "acceptance": 1, **(times or {})}
    result = counts - times["background"] * background
    for step in CHAIN:
        if step == "unfolding":
            result = np.linalg.solve(factors["response"], result)
        else:
            result = result / factors[step] ** times[step]
    return result


def covariances(counts, background, factors) -> tuple[np.ndarray, np.ndarray]:
    """(test sample, correction sample) covariance of the recovered values, first order."""
    inverse = np.linalg.inv(factors["response"])
    divide = 1 / (factors["efficiency"] * factors["acceptance"])
    transfer = divide[:, None] * inverse
    unfolded = inverse @ (counts - background)
    recovered = unfolded * divide
    sample, found = factors["sample"], factors["sample"]["migration"].sum(axis=0)
    relative = (1 - factors["efficiency"]) / found + (1 - factors["acceptance"]) / sample["accepted"]
    built = np.diag(recovered ** 2 * relative)
    for j in range(8):
        column = factors["response"][:, j]
        built += transfer @ ((np.diag(column) - np.outer(column, column)) / found[j]) @ transfer.T * unfolded[j] ** 2
    return transfer @ np.diag(counts) @ transfer.T, built


def shift_vectors(truth, background, factors) -> dict:
    """Expected shift of the recovered values for each defect; the factors divide the counts."""
    subtracted = recover(background, np.zeros(8), factors)
    shifts = {}
    for name in ("acceptance", "efficiency"):
        shifts[f"{name} twice"] = (1 / factors[name] - 1) * truth
        shifts[f"{name} dropped"] = (factors[name] - 1) * truth
    return {**shifts, "background twice": -subtracted, "background dropped": subtracted}


INJECTED = {"acceptance twice": {"acceptance": 2}, "acceptance dropped": {"acceptance": 0},
            "efficiency twice": {"efficiency": 2}, "efficiency dropped": {"efficiency": 0},
            "background twice": {"background": 2}, "background dropped": {"background": 0}}


def decision(difference, covariance, shifts, level=LEVEL, level_chi2=LEVEL_CHI2) -> dict:
    """The closure decision of level alpha: chi-square at alpha_chi2, each directed test at (alpha - alpha_chi2)/m."""
    from scipy.stats import chi2
    weight = np.linalg.inv(covariance)
    p_chi2 = float(chi2.sf(difference @ weight @ difference, len(difference)))
    critical = NormalDist().inv_cdf(1 - (level - level_chi2) / len(shifts) / 2)
    z = {name: float(d @ weight @ difference / math.sqrt(d @ weight @ d)) for name, d in shifts.items()}
    return {"p_chi2": p_chi2, "z": z, "critical": critical,
            "closes": p_chi2 >= level_chi2 and all(abs(v) < critical for v in z.values())}


def check_sample(rng, index=2.7) -> dict:
    """Independent sample with its truth and its background; both backgrounds have a known expectation."""
    content = expected(EVENTS_CHECK, index)
    sample = draw(content, rng)
    background = BACKGROUND_FRACTION * content["migration"].sum(axis=1)
    return {"truth": sample["generated"], "background": background,
            "counts": sample["migration"].sum(axis=1) + rng.poisson(background)}


def testable(factors, check) -> dict:
    """Expected significance of each defect: with the correction samples alone, and with the full covariance."""
    from_check, built = covariances(check["counts"], check["background"], factors)
    out = {}
    for name, d in shift_vectors(check["truth"], check["background"], factors).items():
        out[name] = [float(math.sqrt(d @ np.linalg.solve(v, d))) for v in (built, from_check + built)]
    return out


def close(factors, check, times=None, extra=None) -> dict:
    v = sum(covariances(check["counts"], check["background"], factors))
    difference = recover(check["counts"], check["background"], factors, times) - check["truth"]
    shifts = shift_vectors(check["truth"], check["background"], factors)
    return decision(difference, v if extra is None else v + extra, shifts)


def spectral_shift(index: float, nominal=2.7) -> np.ndarray:
    """Relative deviation of the recovered values, without fluctuations, when the truth has another index."""
    factors, content = corrections(expected(EVENTS_CORRECTIONS, nominal)), expected(EVENTS_CHECK, index)
    return recover(content["migration"].sum(axis=1), np.zeros(8), factors) / content["generated"] - 1


def study(toys: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    directed = (LEVEL - LEVEL_CHI2) / len(INJECTED)
    nominal = expected(EVENTS_CORRECTIONS, 2.7)
    significance = testable(corrections(nominal), check_sample(np.random.default_rng(seed + 1)))
    defects = [name for name, (limit, _) in significance.items() if limit > threshold(directed, MISS, len(INJECTED))]
    needed = threshold(directed, MISS, max(1, len(defects)))
    systematic, second = spectral_shift(3.0), spectral_shift(2.85)
    single, rejected, accepted_second = None, dict.fromkeys(["nominal", *defects], 0), 0
    for number in range(toys):
        factors, check = corrections(draw(nominal, rng)), check_sample(rng)
        results = {"nominal": close(factors, check), **{d: close(factors, check, INJECTED[d]) for d in defects}}
        for name, result in results.items():
            rejected[name] += not result["closes"]
        if number == 0:
            single = {name: result["closes"] for name, result in results.items()}
        other = check_sample(rng, 2.85)
        size = systematic * other["truth"]
        accepted_second += close(factors, other, extra=np.outer(size, size))["p_chi2"] >= 0.01
    rates = {name: count / toys for name, count in rejected.items()}
    power = 1 - MISS / len(defects)
    slack = lambda p: 3 * math.sqrt(p * (1 - p) / toys)  # noqa: E731
    checks = {
        "at least 5 testable defects": len(defects) >= 5,
        "test sample large enough": all(significance[d][1] > needed for d in defects),
        "level": rates["nominal"] <= LEVEL + slack(LEVEL),
        "power": all(rates[d] >= power - slack(power) for d in defects),
        "single run": single["nominal"] and not any(single[d] for d in defects),
        "second truth below the systematic": bool((np.abs(second) <= np.abs(systematic)).all()),
        "second truth with fluctuations": accepted_second / toys >= 0.975,
        "thresholds 3.6 and 4.45": [round(threshold(0.05, 0.05, 1), 2), round(threshold(0.005, 0.05, 1), 2)] == [3.60, 4.45]}
    return {"label": "SYNTHETIC", "toys": toys, "seed": seed, "expected_significance": significance, "testable": defects,
            "threshold": needed, "rejection_rate": rates, "single_run_closes": single,
            "systematic": systematic.tolist(), "second_truth": second.tolist(),
            "second_truth_accepted": accepted_second / toys, "checks": checks, "passed": all(checks.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--toys", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=20261226)
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()
    text = json.dumps(study(options.toys, options.seed), indent=1)
    if options.out:
        options.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    sys.exit(0 if json.loads(text)["passed"] else 1)
