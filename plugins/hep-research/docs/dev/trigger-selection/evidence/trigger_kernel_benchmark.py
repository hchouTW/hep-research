"""P1 reference kernel: the time of one candidate evaluation.

Problem: 3 samples of 1e6 events, 8 standard-normal variables per event (float32), one weight per event;
4 paths, their OR, 2 offline cuts, and weighted sums (OR rate, per-path rates, selected yield, sum of w^2).
Each evaluation uses its own thresholds, so nothing can be cached between calls. Run it alone on a quiet core;
the optimizer is timed in the same job on the same node. `evaluate_candidate` is the kernel. It reads the events in
cache-sized blocks; the same evaluation without blocks gives the same sums and is timed next to it.
"""
import time

import numpy as np

from evidence_common import run_command_line

SAMPLES, EVENTS, VARIABLES = 3, 1_000_000, 8
BLOCK = 65_536  # events; the fastest of the sizes tried on the login node


def make_problem(seed=6, events=EVENTS):
    """List of (variables with shape (8, events), weights)."""
    generator = np.random.default_rng(seed)
    return [(generator.standard_normal((VARIABLES, events), dtype=np.float32),
             generator.exponential(1.0, events)) for _ in range(SAMPLES)]


def _block_sums(x, weight, t):
    paths = (x[0] > t[0], (x[1] > t[1]) & (x[2] > t[2]), x[3] > t[3], (x[4] > t[4]) & (x[5] > t[5]))
    fired = paths[0] | paths[1] | paths[2] | paths[3]
    selected = weight * (fired & (x[6] > t[6]) & (x[7] > t[7]))
    return np.array([weight @ fired, *(weight @ path for path in paths), selected.sum(), selected @ selected])


def evaluate_candidate(problem, thresholds, block=BLOCK):
    """Weighted sums of one candidate. `thresholds` has 8 entries: 6 for the paths, 2 offline.

    The events are read in blocks that fit into the cache; `block` = None takes each sample in one piece.
    """
    t = np.asarray(thresholds, dtype=np.float32)
    results = []
    for x, weight in problem:
        step = block or weight.size
        sums = sum(_block_sums(x[:, start:start + step], weight[start:start + step], t)
                   for start in range(0, weight.size, step))
        results.append({"or": sums[0], "paths": sums[1:5].tolist(), "selected": sums[5], "selected_w2": sums[6]})
    return results


def evaluate_candidate_unblocked(problem, thresholds):
    return evaluate_candidate(problem, thresholds, None)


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
    repeats = 10 if fast else 200
    milliseconds = 1e3 * time_kernel(problem, repeats, seed)
    unblocked = 1e3 * time_kernel(problem, repeats, seed, evaluate_candidate_unblocked)
    by_block = {str(size): float(np.median(1e3 * time_kernel(problem, repeats // 5, seed,
                                                             lambda p, t, size=size: evaluate_candidate(p, t, size))))
                for size in (4096, 8192, 16384, 32768, 65536, 131072, 262144)}
    fixed = [1.5, 1.0, 1.0, 2.0, 0.5, 1.5, 0.5, 0.5]
    result, whole = evaluate_candidate(problem, fixed), evaluate_candidate_unblocked(problem, fixed)
    difference = max(abs(p / q - 1) for a, b in zip(result, whole) for p, q in
                     zip([a["or"], *a["paths"], a["selected"], a["selected_w2"]],
                         [b["or"], *b["paths"], b["selected"], b["selected_w2"]]))
    if difference > 1e-12:
        raise RuntimeError("the blocked and the unblocked sums differ")
    return {"samples": SAMPLES, "events_per_sample": EVENTS, "variables": VARIABLES, "block": BLOCK,
            "repeats": milliseconds.size, "median_ms": float(np.median(milliseconds)), "minimum_ms": milliseconds.min(),
            "percentile_90_ms": float(np.percentile(milliseconds, 90)),
            "minutes_for_10000_evaluations": float(np.median(milliseconds)) * 1e4 / 6e4,
            "unblocked_median_ms": float(np.median(unblocked)), "median_ms_by_block": by_block,
            "largest_relative_difference_of_the_sums": difference,
            "check_values": {"thresholds": fixed, "result": result}}


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=6)
