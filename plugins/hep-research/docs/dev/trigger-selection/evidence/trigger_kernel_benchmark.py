"""P1 reference kernel: the time of one candidate evaluation.

Problem: 3 samples of 1e6 events, 8 standard-normal variables per event (float32), one weight per event;
4 paths, their OR, 2 offline cuts, and weighted sums (OR rate, per-path rates, selected yield, sum of w^2).
Each evaluation uses its own thresholds, so nothing can be cached between calls. Run it alone on a quiet core;
the optimizer is timed in the same job on the same node. `evaluate_candidate` is the kernel; a variant that
fills one histogram of decision patterns gives the same sums and is timed next to it.
"""
import time

import numpy as np

from evidence_common import run_command_line

SAMPLES, EVENTS, VARIABLES = 3, 1_000_000, 8


def make_problem(seed=6, events=EVENTS):
    """List of (variables with shape (8, events), weights)."""
    generator = np.random.default_rng(seed)
    return [(generator.standard_normal((VARIABLES, events), dtype=np.float32),
             generator.exponential(1.0, events)) for _ in range(SAMPLES)]


def evaluate_candidate(problem, thresholds):
    """Weighted sums of one candidate. `thresholds` has 8 entries: 6 for the paths, 2 offline."""
    t = np.asarray(thresholds, dtype=np.float32)
    results = []
    for x, weight in problem:
        paths = (x[0] > t[0], (x[1] > t[1]) & (x[2] > t[2]), x[3] > t[3], (x[4] > t[4]) & (x[5] > t[5]))
        fired = paths[0] | paths[1] | paths[2] | paths[3]
        selected = fired & (x[6] > t[6]) & (x[7] > t[7])
        results.append({"or": float(weight @ fired), "paths": [float(weight @ path) for path in paths],
                        "selected": float(weight @ selected), "selected_w2": float((weight * weight) @ selected)})
    return results


def evaluate_candidate_by_pattern(problem, thresholds):
    """Same sums as `evaluate_candidate` from one weighted histogram of the 6-bit decision pattern."""
    t = np.asarray(thresholds, dtype=np.float32)
    bits = np.arange(64)
    fired, selected = (bits & 15) != 0, ((bits & 15) != 0) & (bits >= 48)
    results = []
    for x, weight in problem:
        pattern = (x[0] > t[0]).view(np.uint8).copy()
        for bit, mask in enumerate(((x[1] > t[1]) & (x[2] > t[2]), x[3] > t[3], (x[4] > t[4]) & (x[5] > t[5]),
                                    x[6] > t[6], x[7] > t[7]), start=1):
            pattern |= mask.view(np.uint8) << bit
        pattern = pattern.astype(np.intp)
        sums = np.bincount(pattern, weight, 64)
        squares = np.bincount(pattern, weight * weight, 64)
        results.append({"or": sums[fired].sum(), "paths": [sums[(bits >> path) & 1 == 1].sum() for path in range(4)],
                        "selected": sums[selected].sum(), "selected_w2": squares[selected].sum()})
    return results


def time_kernel(problem, repeats, seed=6, evaluate=evaluate_candidate):
    """Seconds of each evaluation, after one warm-up call."""
    generator = np.random.default_rng(seed + 1)
    seconds = []
    for i in range(repeats + 1):
        thresholds = generator.uniform(0.5, 2.0, VARIABLES)
        start = time.perf_counter()
        evaluate(problem, thresholds)
        if i:
            seconds.append(time.perf_counter() - start)
    return np.array(seconds)


def compute(seed, fast, processes):
    problem = make_problem(seed)
    milliseconds = 1e3 * time_kernel(problem, 10 if fast else 200, seed)
    variant = 1e3 * time_kernel(problem, 10 if fast else 200, seed, evaluate_candidate_by_pattern)
    fixed = [1.5, 1.0, 1.0, 2.0, 0.5, 1.5, 0.5, 0.5]
    result, by_pattern = evaluate_candidate(problem, fixed), evaluate_candidate_by_pattern(problem, fixed)
    for a, b in zip(result, by_pattern):
        np.testing.assert_allclose([a["or"], *a["paths"], a["selected"], a["selected_w2"]],
                                   [b["or"], *b["paths"], b["selected"], b["selected_w2"]], rtol=1e-11)
    return {"samples": SAMPLES, "events_per_sample": EVENTS, "variables": VARIABLES, "repeats": milliseconds.size,
            "median_ms": float(np.median(milliseconds)), "minimum_ms": milliseconds.min(),
            "percentile_90_ms": float(np.percentile(milliseconds, 90)),
            "pattern_histogram_variant_median_ms": float(np.median(variant)),
            "check_values": {"thresholds": fixed, "result": result}}


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=6)
