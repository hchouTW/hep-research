"""Independent reference simulator for accidental k-of-n coincidences of Poisson channels.

Channel i has singles rate R_i (Hz) and its own width tau_i (s). Hits are streamed in chunks.

Window conventions
  pulse-overlap     every hit raises a gate of width tau_i on its channel (a hit during the gate extends it).
                    A coincidence is an upward step of the number of raised gates from k-1 to k.
  first-hit-window  a hit of channel j opens a window of width tau_j; a coincidence needs k distinct
                    channels (the opener included) inside the window.
Counting rule of first-hit-window (the leading order is the same, the correction of order n*R*tau is not)
  sliding-reset     every hit opens its own window, windows may overlap; when one completes, all hits up to
                    the completing hit are consumed. Default.
  fixed-window      no new window opens while one is open, and it stays open for its full width.

Closed forms: `leading_order_rate` (the formulas under test) and `exact_rate`, for pulse-overlap, for fixed-window
and, at k = 2 only, for sliding-reset. The exact forms check the simulator itself. This module shares no code with the tool it judges.

Each chunk starts with no window open; the bias is of order max(tau)/(chunk duration), below 1e-4 here.
"""
import math

import numpy as np

CONVENTIONS = ("pulse-overlap", "first-hit-window")
COUNTING_RULES = ("sliding-reset", "fixed-window")
MAX_CHANNELS = 64  # one bit per channel in a uint64 mask
BLOCKS = 400  # equal blocks of hits whose scatter gives the simulation error


def _check(rates, widths, k, convention, counting):
    rates = np.asarray(rates, dtype=float)
    widths = np.asarray(widths, dtype=float)
    if rates.ndim != 1 or rates.shape != widths.shape:
        raise ValueError("rates and widths must be one-dimensional and of equal length")
    if not (np.all(np.isfinite(rates)) and np.all(np.isfinite(widths)) and np.all(rates > 0) and np.all(widths > 0)):
        raise ValueError("rates and widths must be finite and positive")
    if not 2 <= k <= rates.size <= MAX_CHANNELS:
        raise ValueError(f"need 2 <= k <= n <= {MAX_CHANNELS}")
    if convention not in CONVENTIONS or counting not in COUNTING_RULES:
        raise ValueError("unknown convention or counting rule")
    return rates, widths


def _elementary_symmetric(values, degree):
    """Sum over all subsets of the given size of the product of their values."""
    sums = [1.0] + [0.0] * degree
    for value in values:
        for m in range(degree, 0, -1):
            sums[m] += value * sums[m - 1]
    return sums[degree]


def _poisson_binomial(probabilities):
    """Distribution of the number of successes of independent trials."""
    distribution = np.array([1.0])
    for p in probabilities:
        distribution = np.convolve(distribution, [1.0 - p, p])
    return distribution


def leading_order_rate(rates, widths, k, convention):
    """Pulse-overlap: sum_S prod(R tau) sum(1/tau). First-hit: sum_S sum_j R_j prod_{i!=j}(R_i) tau_j^(k-1)."""
    rates, widths = _check(rates, widths, k, convention, "sliding-reset")
    total = 0.0
    for j in range(rates.size):
        others = np.arange(rates.size) != j
        occupancy = rates[others] * (widths[others] if convention == "pulse-overlap" else widths[j])
        total += rates[j] * _elementary_symmetric(occupancy, k - 1)
    return total


def validity_variable(rates, widths, convention):
    """Sum(R_i tau_i) for pulse-overlap, (sum R_i) max(tau) for first-hit-window; n*R*tau for equal channels."""
    rates, widths = np.asarray(rates, float), np.asarray(widths, float)
    return float(np.sum(rates * widths) if convention == "pulse-overlap" else rates.sum() * widths.max())


def exact_rate(rates, widths, k, convention, counting="sliding-reset"):
    """Exact stationary rate, or None for sliding-reset with k > 2, which has no closed form here.

    Sliding-reset, k = 2: before a coincidence every live window belongs to the channel of the last hit, so that
    channel is the state of a Markov chain over hits. `hits[i]` is the mean number of further hits to a coincidence.
    """
    rates, widths = _check(rates, widths, k, convention, counting)
    n = rates.size
    if convention == "pulse-overlap":
        raised = -np.expm1(-rates * widths)
        return float(sum(rates[i] * (1.0 - raised[i]) * _poisson_binomial(np.delete(raised, i))[k - 1]
                         for i in range(n)))
    if counting == "fixed-window":
        opener = rates / rates.sum()
        complete = [1.0 - _poisson_binomial(-np.expm1(-np.delete(rates, j) * widths[j]))[:k - 1].sum()
                    for j in range(n)]
        return float(np.dot(opener, complete) / (1.0 / rates.sum() + np.dot(opener, widths)))
    if k == 2:
        share = rates / rates.sum()
        stay = np.exp(-rates.sum() * widths)[:, None] * share
        np.fill_diagonal(stay, share)
        hits = np.linalg.solve(np.eye(n) - stay, np.ones(n))
        return float(rates.sum() / (1.0 + np.dot(share, hits)))
    return None


def completion_index(times, channels, widths, k):
    """For the window opened by each hit: index of the hit that completes k distinct channels, or -1."""
    completion = np.full(times.size, -1, dtype=np.int64)
    active = np.arange(times.size)
    mask = np.left_shift(np.uint64(1), channels.astype(np.uint64))
    seen = mask.copy()
    deadline = times + widths[channels]
    step = 0
    while active.size:
        step += 1
        active = active[active + step < times.size]
        active = active[times[active + step] <= deadline[active]]
        seen[active] |= mask[active + step]
        done = np.bitwise_count(seen[active]) >= k
        completion[active[done]] = active[done] + step
        active = active[~done]
    return completion


def _sliding_reset(completion):
    """Completing hits, earliest completion first; openers up to the last completing hit are consumed."""
    openers = np.flatnonzero(completion >= 0)
    ends = completion[openers]
    order = np.argsort(ends, kind="stable")
    found, consumed = [], -1
    for opener, end in zip(openers[order].tolist(), ends[order].tolist()):
        if opener > consumed:
            found.append(end)
            consumed = end
    return found


def _fixed_window(times, channels, widths, completion):
    """Follow the chain of windows, but only in the clusters that contain a completed window."""
    starts = np.flatnonzero(np.concatenate(([True], np.diff(times) > widths.max())))
    candidates = np.flatnonzero(completion >= 0)
    clusters = np.unique(np.searchsorted(starts, candidates, side="right") - 1)
    stops = np.append(starts[1:], times.size)
    found = []
    for cluster in clusters.tolist():
        hit, stop = int(starts[cluster]), int(stops[cluster])
        while hit < stop:
            if completion[hit] >= 0:
                found.append(int(completion[hit]))
            hit = int(np.searchsorted(times, times[hit] + widths[channels[hit]], side="right"))
    return found


def _pulse_overlap_times(times, channels, widths, k):
    rises, falls = [], []
    for channel, width in enumerate(widths):
        own = times[channels == channel]
        if own.size:
            separated = np.diff(own) > width
            rises.append(own[np.concatenate(([True], separated))])
            falls.append(own[np.concatenate((separated, [True]))] + width)
    rises, falls = np.concatenate(rises), np.concatenate(falls)
    edges = np.concatenate((rises, falls))
    order = np.argsort(edges)
    signs = np.concatenate((np.ones(rises.size, np.int32), -np.ones(falls.size, np.int32)))[order]
    return edges[order][(np.cumsum(signs) == k) & (signs > 0)]


def coincidence_times(times, channels, widths, k, convention, counting="sliding-reset"):
    """Completion times of the coincidences in one sorted hit list."""
    if convention == "pulse-overlap":
        return _pulse_overlap_times(times, channels, widths, k)
    completion = completion_index(times, channels, widths, k)
    found = (_fixed_window(times, channels, widths, completion) if counting == "fixed-window"
             else _sliding_reset(completion))
    return times[np.array(found, dtype=np.int64)]


def simulate(rates, widths, k, convention, *, seed, counting="sliding-reset",
             target_coincidences=20_000, max_hits=50_000_000, chunk_hits=1_000_000):
    """Simulate until about `target_coincidences` are expected (leading order) or `max_hits` is reached.

    Returns counts, live time, rate, delta = simulated / leading order - 1, and sigma_sim, the relative standard
    error of the rate. sigma_sim comes from the scatter of BLOCKS equal blocks of hits, so it is also right when
    coincidences come in clusters; `sigma_poisson` = 1/sqrt(coincidences) is only right without clusters. The
    scatter estimate is itself uncertain by about 1/sqrt(2 BLOCKS) = 3.5 %, more below BLOCKS coincidences (12 % at
    20), and infinite for none. The number of hits is fixed before the run, so it cannot bias the rate.
    """
    rates, widths = _check(rates, widths, k, convention, counting)
    total_rate = rates.sum()
    formula = leading_order_rate(rates, widths, k, convention)
    hits_wanted = min(max_hits, target_coincidences * total_rate / formula)
    block_hits = max(100, int(hits_wanted // BLOCKS))
    blocks_per_chunk = max(1, min(BLOCKS, chunk_hits // block_hits))
    generator = np.random.default_rng(seed)
    cumulative = np.cumsum(rates / total_rate)
    cumulative[-1] = 1.0
    equal = bool(np.all(rates == rates[0]))
    counts, durations = [], []
    for first in range(0, BLOCKS, blocks_per_chunk):
        blocks = min(blocks_per_chunk, BLOCKS - first)
        times = np.cumsum(generator.standard_exponential(blocks * block_hits)) / total_rate
        if equal:
            channels = generator.integers(0, rates.size, times.size)
        else:
            channels = np.searchsorted(cumulative, generator.random(times.size), side="right")
        found = coincidence_times(times, channels, widths, k, convention, counting)
        ends = times[block_hits - 1::block_hits]
        counts.append(np.bincount(np.searchsorted(ends, found), minlength=blocks))
        durations.append(np.diff(ends, prepend=0.0))
    counts, durations = np.concatenate(counts), np.concatenate(durations)
    coincidences, live_time = int(counts.sum()), float(durations.sum())
    rate = coincidences / live_time
    scatter = math.sqrt(BLOCKS / (BLOCKS - 1) * float(np.sum((counts - rate * durations) ** 2)))
    return {"convention": convention, "counting": counting if convention == "first-hit-window" else "up-crossing",
            "n": int(rates.size), "k": int(k), "seed": seed, "hits": BLOCKS * block_hits,
            "coincidences": coincidences, "live_time_s": live_time, "rate_hz": rate,
            "leading_order_hz": formula, "delta": rate / formula - 1.0,
            "sigma_sim": scatter / coincidences if coincidences else math.inf,
            "sigma_poisson": 1.0 / math.sqrt(coincidences) if coincidences else math.inf,
            "validity": validity_variable(rates, widths, convention)}


def equal_channels(n, validity, width=1e-7):
    """Rates and widths of n equal channels with n*R*tau = validity."""
    return np.full(n, validity / (n * width)), np.full(n, width)


def _brute_force_count(times, channels, widths, k, convention, counting):
    """Per-hit loop with no shared code path, for the self-test only."""
    count = 0
    if convention == "pulse-overlap":
        until = np.full(len(widths), -np.inf)
        for time, channel in zip(times, channels):
            was_raised = until[channel] >= time
            count += (not was_raised) and int(np.sum(until >= time)) == k - 1
            until[channel] = time + widths[channel]
        return count
    first, closed_until = 0, -np.inf
    if counting == "fixed-window":
        for i, (time, channel) in enumerate(zip(times, channels)):
            if time > closed_until:
                closed_until = time + widths[channel]
                count += len({c for t, c in zip(times[i:], channels[i:]) if t <= closed_until}) >= k
        return count
    for j in range(len(times)):
        for i in range(first, j + 1):
            inside = times[j] - times[i] <= widths[channels[i]]
            if inside and len(set(channels[i:j + 1])) >= k:
                count += 1
                first = j + 1
                break
    return count


def self_test(seed=1):
    """Vectorized counts equal the per-hit loop exactly; simulated rates agree with the exact ones."""
    generator = np.random.default_rng(seed)
    for _ in range(60):
        n = int(generator.integers(2, 7))
        k = int(generator.integers(2, n + 1))
        rates, widths = generator.uniform(0.2, 2, n), generator.uniform(0.05, 1.0, n)
        times = np.sort(generator.uniform(0, 100, 150))
        channels = generator.choice(n, 150, p=rates / rates.sum())
        for convention, counting in (("pulse-overlap", "sliding-reset"), ("first-hit-window", "sliding-reset"),
                                     ("first-hit-window", "fixed-window")):
            fast = coincidence_times(times, channels, widths, k, convention, counting).size
            slow = _brute_force_count(times, channels, widths, k, convention, counting)
            if fast != slow:
                raise AssertionError((convention, counting, n, k, fast, slow))
    pulls = []
    for number, (convention, counting, k) in enumerate((
            ("pulse-overlap", "sliding-reset", 2), ("pulse-overlap", "sliding-reset", 3),
            ("first-hit-window", "fixed-window", 2), ("first-hit-window", "fixed-window", 3),
            ("first-hit-window", "sliding-reset", 2))):
        rates, widths = np.array([1.0, 2.0, 4.0, 8.0]), np.array([0.04, 0.02, 0.01, 0.005])
        result = simulate(rates, widths, k, convention, counting=counting, seed=1000 * seed + number)
        exact = exact_rate(rates, widths, k, convention, counting)
        pulls.append((result["rate_hz"] / exact - 1.0) / result["sigma_sim"])
    if max(map(abs, pulls)) > 4:
        raise AssertionError(pulls)
    return {"loop_cases_equal": 180, "pulls_against_exact_rate": pulls}


if __name__ == "__main__":
    import json
    print(json.dumps(self_test(), indent=1))
