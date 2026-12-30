"""Fake-burst rate of a sliding multiplicity window compared with fixed time bins (Poisson hits).

At mean multiplicity lambda*tau = 2 and threshold m = 10 the task quotes a ratio of 6.5. A sliding window has
several counting rules, so each is measured:
  up_crossing     the number of hits in the last tau rises from m-1 to m (exact: lambda * P(N = m-1))
  reset           hits of a found burst are consumed, the search restarts after the completing hit
  holdoff         after a burst no new burst is counted for a time tau
`declumped_scan_statistic` is the Poisson-clumping approximation lambda * P(N = m-1) * (1 - lambda*tau/m).
"""
import math

import numpy as np
from scipy import stats

from evidence_common import run_command_line, run_parallel


def simulate_chunk(mean, threshold, hits, seed):
    """Counts for the three rules in one chunk; times are in units of tau."""
    generator = np.random.default_rng(seed)
    times = np.cumsum(generator.standard_exponential(hits)) / mean
    complete = np.flatnonzero(times[threshold - 1:] - times[:hits - threshold + 1] <= 1.0) + threshold - 1
    before = np.where(complete >= threshold, times[complete] - times[np.maximum(complete - threshold, 0)], np.inf)
    up_crossing = int(np.count_nonzero(before > 1.0))
    reset, holdoff, last_index, last_time = 0, 0, -1, -np.inf
    for index, time in zip(complete.tolist(), times[complete].tolist()):
        if index - threshold + 1 > last_index:
            reset += 1
            last_index = index
        if time > last_time + 1.0:
            holdoff += 1
            last_time = time
    return up_crossing, reset, holdoff, float(times[-1])


def compute(seed, fast, processes, mean=2.0, threshold=10):
    chunks = 4 if fast else 200
    counts = np.array(run_parallel(simulate_chunk, [(mean, threshold, 2_000_000, seed * 1000 + i)
                                                    for i in range(chunks)], processes))
    up_crossing, reset, holdoff, live = counts.sum(axis=0)
    fixed = stats.poisson.sf(threshold - 1, mean)  # per fixed bin of width tau
    exact = mean * stats.poisson.pmf(threshold - 1, mean)
    ratios = {name: {"ratio": count / live / fixed, "error": math.sqrt(count) / live / fixed}
              for name, count in (("up_crossing", up_crossing), ("reset", reset), ("holdoff", holdoff))}
    return {"mean_per_window": mean, "threshold": threshold, "windows_simulated": live,
            "probability_per_fixed_bin": fixed, "sliding_over_fixed": ratios,
            "exact_up_crossing_ratio": exact / fixed,
            "declumped_scan_statistic_ratio": exact * (1.0 - mean / threshold) / fixed}


if __name__ == "__main__":
    run_command_line(__doc__, compute, default_seed=61)
