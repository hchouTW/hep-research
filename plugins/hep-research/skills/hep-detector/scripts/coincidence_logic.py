#!/usr/bin/env python3
"""Coincidence and majority triggers: efficiency, accidental rate, veto losses, live fraction, burst triggers.

Every command reads --input FILE (JSON object, or CSV, .npz, ROOT columns) and --set KEY=VALUE for what the file leaves
out. A missing key is an error; "unknown" is a statement, and the result is then incomplete (exit 3). Nothing the trigger
is defined by has a default. Rates in Hz, times in s.

efficiency: required_channels (k), and efficiencies [one per channel], or efficiency with channels (n);
  correlation_model: independent, or common-loss (with probability common_loss all channels fail together, otherwise they
  are independent), with efficiency_meaning: marginal (measured per channel, common loss included) or without-common-loss.
  P(at least k of n fire), exact for these models (Poisson-binomial recursion).
accidentals [--simulate] [--seed S] [--hits N | --target-relative-error E]: required_channels (k >= 2), rates_hz and
  widths_s [one per channel], or rate_hz and width_s with channels; window_convention:
  pulse-overlap            every hit raises a gate of its channel's width, a further hit extends it; a coincidence is the
                           number of raised gates rising from k - 1 to k.
  first-hit-opens-window   a hit opens a window of its channel's width; a coincidence is k distinct channels, the opener
                           included, in the window. Counting rule: every hit opens its own window; when one is completed, all
                           hits up to the completing one are consumed and the search starts anew (reset).
  Leading order, S the subsets of k channels: pulse-overlap sum_S prod(R tau) sum(1/tau); first hit sum_S sum_j R_j tau_j^(k-1)
  prod_(i != j) R_i; identical channels C(n,k) k tau^(k-1) R^k. Its relative error is at most 2 v, v the validity variable:
  n R tau, for unequal channels sum(R tau) (pulse-overlap) or sum(R) max(tau) (first hit). The formula is used for v <= 0.01.
  Above, or with --simulate, Poisson hits are simulated; the switch is flagged. Reported rate then:
  pulse-overlap  the exact rate sum_i R_i exp(-R_i tau_i) P(k - 1 of the other gates are up), P(up) = 1 - exp(-R tau); the
                 simulation stands beside it with agrees_with_exact (within 4 standard errors; false: result incomplete).
  first hit      the simulated rate, no closed form is used. Each hit serves one coincidence at most, so a channel carries at
                 most its own hit rate; channels that may matter but have fewer than 20 expected hits in the run are named.
  An automatically sized run is lengthened for such rare channels, up to 5e7 hits.
  Channels are taken as independent Poisson processes. Real partial coincidences completed by a random hit, bursts and
  afterpulses come on top: test the independence on data.
veto: veto_rates_hz, veto_widths_s (or veto_rate_hz, veto_width_s with veto_channels), veto_required_channels: the veto is
  active while that many channels are raised by a hit in the last veto width. veto_width_s is the whole range of hit times
  that kills one event: the gate length if the event is sampled at one moment, but the sum of the veto width and the
  coincidence width if the event is lost whenever the two pulses overlap. Random loss: that probability, Poisson hits.
  Self-veto (backsplash): self_veto_probability, or self_veto_channel_probabilities [the signal's own chance to fire each veto
  channel, independent], or "unknown". With several required channels and self_veto_probability alone, signal_kept is an upper
  limit and signal_kept_range holds the possible values: the signal can also complete a veto that random hits began.
dead-time: dead_time_model, input_rates_hz [input rate per condition bin, not the recorded one], and optional durations_s
  (wall-clock time per bin; gives the time-weighted live fraction, summed over bins, never taken at the mean rate).
  non-paralyzable 1/(1 + n tau) and paralyzable exp(-n tau) need dead_time_s; simulated [--seed S] [--hits ACCEPTED] needs dead_time_s
  after each accepted event, buffer_depth (events held, the one being read out included), readout_time_s and
  readout_distribution (fixed or exponential). With fewer than 20 separate periods of a full buffer in the run the loss also has a
  95 % upper limit, and the uncertainty reaches up to it. Poisson arrivals throughout: bunched beams and spills are not described.
burst [--seed S] [--hits N] [--toys N]: window_s, minimum_multiplicity (m), window_type; background_model: poisson (background_rate_hz),
  clusters (background_rate_hz of clusters, cluster_sizes, cluster_probabilities: hits of a cluster are simultaneous), or
  recorded-times (background_times_s, live_time_s; times whose floating-point spacing is above 0.001 window_s are refused:
  subtract a start time from absolute times).
  window_type fixed: time bins of length window_s; fake rate P(N >= m) / window_s.
  window_type sliding, with burst_counting: up-crossing (the hits in the last window_s rise from below m to m or more; exact:
  cluster rate times the probability of that step), or reset (the hits of a found burst are consumed; simulated). A
  probability per fixed bin underestimates the fake rate of a sliding window.
  share_of_windows_above_threshold is P(N >= m) for a window at any time: where it is not small, the trigger is on most of the
  time and the number of its bursts per second says little.
  Efficiency, if expected_signal_hits [mean detected hits], or distances with reference_distance and signal_hits_at_reference
  (inverse square), is given: signal_time_profile {"shape": "instantaneous"}, {"shape": "exponential", "decay_time_s"} or {"shape":
  "table", "times_s", "cumulative_fraction"}. Toys: share of bursts with m hits, at least one from the signal, in a window.

Simulation: chunked and vectorized; the relative uncertainty comes from the scatter of blocks of the run, which also holds for
clustered coincidences. The number of hits is fixed before the run (from a separate pilot run). No event found gives an
upper limit. Input that a simulation cannot handle is refused or incomplete. Output: one JSON report; ok is true when every
number asked for is given and no check failed. contract holds the entries for the logic of a trigger-design. Status labels
(--status, or status_label in the file) are passed on.
Exit codes: 0 ok; 1 refused; 2 bad input; 3 incomplete or missing dependency (uproot). Needs NumPy and SciPy.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import stats

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from core.status import ARTIFACT_LABELS, exit_code  # noqa: E402
from trigger_emulation_check import (InputError, JsonArgumentParser, MissingDependency, Refusal, fraction,  # noqa: E402
                                     plain, read_input, status_labels)

LABEL = "[General method]"
VALIDITY_LIMIT, VALIDITY_ROUNDING = 0.01, 1e-9  # of the leading-order accidental rate
MAX_CHANNELS = 1024
MAX_VALIDITY = 5000.0  # hits per longest window that the simulation handles
MAX_JUMPS = 2000  # channel changes followed per window
CHUNK_HITS = 1_000_000
BLOCKS = 400
WINDOWS_PER_BLOCK = 20
MAX_HITS = 50_000_000  # of an automatically sized run
MAX_REQUESTED_HITS = 2_000_000_000
MIN_CHANNEL_HITS = 20  # expected hits below which the simulation does not sample a channel
MISSED_SHARE = 0.01  # of the coincidences on rarely sampled channels, above which the simulation does not test the exact rate
MAX_SETS = 20_000  # sets of k channels checked for overlaps too rare for the simulation
AGREEMENT = 4.0  # standard errors within which the simulation confirms the exact rate
LANES = 400  # independent copies of the read-out chain, advanced together
READOUT_EVENTS = 2_000_000  # accepted events simulated by default
TIME_RESOLUTION = 1e-3  # largest spacing of the floating-point times, in units of the burst window
SMALL_SHARE = 0.01  # of windows above the burst threshold, above which a warning is given
MAX_BUFFER_DEPTH = 64
MAX_WINDOW_MEAN = 500.0  # background clusters per burst window: exp(-mean) must stay far above the smallest double
MAX_MULTIPLICITY = 10_000
MAX_TOY_HITS = 500_000_000
UNKNOWN = "unknown"
CONVENTIONS = ("pulse-overlap", "first-hit-opens-window")
COUNTING_RULES = {
    "pulse-overlap": "a coincidence is counted when the number of raised gates rises from k-1 to k; a hit during its own channel's gate extends the gate",
    "first-hit-opens-window": "every hit opens a window of its own channel's width; when k distinct channels complete one, all hits up to the "
                              "completing hit are consumed and the search starts anew (reset)"}
RETRIGGERING = "retriggering true: a hit that arrives while a window is open extends it (pulse-overlap) or opens its own (first hit)"


# ------------------------------------------------------------------------------------------------------- input
class Inputs:
    """The keys of one command. Each one read is checked; one never read is reported as unknown to the command."""

    def __init__(self, doc: dict, settings: list):
        self.doc = dict(doc)
        for text in settings or []:
            key, found, value = text.partition("=")
            if not found or not key:
                raise InputError(f"--set {text!r}: give KEY=VALUE")
            if key in self.doc:
                raise InputError(f"'{key}' is given twice")
            try:
                self.doc[key] = json.loads(value)
            except (ValueError, RecursionError):
                self.doc[key] = value
        self.read, self.unknown = {"status_label", "note"}, []

    def has(self, key: str) -> bool:
        return key in self.doc

    def get(self, key: str, meaning: str):
        self.read.add(key)
        if key not in self.doc:
            raise InputError(f"'{key}' is missing ({meaning}); state 'unknown' if it is not known")
        value = self.doc[key]
        if isinstance(value, np.ndarray):
            value = value.item() if value.ndim == 0 else value.tolist()
        if isinstance(value, str) and value == UNKNOWN:
            self.unknown.append(key)
            return UNKNOWN
        return value

    def number(self, key, meaning, low=0.0, high=math.inf, above=False, whole=False):
        value = self.get(key, meaning)
        return value if value is UNKNOWN or value == UNKNOWN else self._checked(key, value, low, high, above, whole)

    @staticmethod
    def _checked(key, value, low, high, above, whole):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) < 1e100:
            raise InputError(f"'{key}' must be a finite number, got {str(value)[:60]!r}")
        if whole and value != int(value):
            raise InputError(f"'{key}' must be a whole number, got {value!r}")
        if value < low or value > high or (above and value == low):
            limit = f"above {low:g}" if above else f"at least {low:g}"
            raise InputError(f"'{key}' must be {limit}{f' and at most {high:g}' if high < math.inf else ''}, got {value!r}")
        return int(value) if whole else float(value)

    def numbers(self, key, meaning, low=0.0, high=math.inf, above=False, whole=False):
        values = self.get(key, meaning)
        if isinstance(values, str) and values == UNKNOWN:
            return UNKNOWN
        if not isinstance(values, list) or not values:
            raise InputError(f"'{key}' must be a list of numbers ({meaning})")
        if any(isinstance(v, str) and v == UNKNOWN for v in values):
            self.unknown.append(key)
            return UNKNOWN
        return np.array([self._checked(key, v, low, high, above, whole) for v in values])

    def choice(self, key, meaning, options):
        value = self.get(key, f"{meaning}: {', '.join(options)}")
        if value != UNKNOWN and value not in options:
            raise InputError(f"'{key}' must be one of {', '.join(options)} or unknown, got {str(value)[:60]!r}")
        return value

    def per_channel(self, plural, singular, count, meaning, **limits):
        """One value per channel, from a list or from one value and the number of channels."""
        if self.has(plural) == self.has(singular):
            raise InputError(f"give either '{plural}' (one {meaning} per channel) or '{singular}' with '{count}'")
        if self.has(plural):
            return self.numbers(plural, meaning, **limits)
        value = self.number(singular, meaning, **limits)
        size = self.number(count, "number of channels", low=1, high=MAX_CHANNELS, whole=True)
        return UNKNOWN if UNKNOWN in (value, size) else np.full(size, value)

    def finish(self) -> bool:
        """No key left over; True when every input is known."""
        left = sorted(set(self.doc) - self.read)
        if left:
            raise InputError(f"unknown or unused keys {left}")
        return not self.unknown


def _same_length(first, second, names):
    if isinstance(first, np.ndarray) and isinstance(second, np.ndarray) and first.size != second.size:
        raise InputError(f"{names[0]} and {names[1]} need the same number of channels, got {first.size} and {second.size}")


def _required(inputs, key, channels, low=1):
    k = inputs.number(key, "channels that must fire together", low=low, whole=True)
    if isinstance(channels, np.ndarray):
        if channels.size > MAX_CHANNELS:
            raise InputError(f"at most {MAX_CHANNELS} channels, got {channels.size}")
        if k != UNKNOWN and k > channels.size:
            raise InputError(f"'{key}' = {k} is larger than the number of channels, {channels.size}")
    return k


# ----------------------------------------------------------------------------------------------- k of n channels
def at_least(probabilities, k: int) -> tuple[float, float]:
    """(P(at least k), P(fewer than k)) for independent channels. The counts below k are followed one by one, and what
    reaches k is collected: only positive terms are added, so both numbers keep their relative precision."""
    below, reached = np.zeros(k), []
    below[0] = 1.0
    for p in probabilities:
        reached.append(p * below[k - 1])
        below[1:] = below[1:] * (1.0 - p) + below[:-1] * p
        below[0] *= 1.0 - p
    return min(1.0, math.fsum(reached)), min(1.0, math.fsum(below))


def run_efficiency(inputs, _args):
    efficiencies = inputs.per_channel("efficiencies", "efficiency", "channels", "efficiency", high=1.0)
    k = _required(inputs, "required_channels", efficiencies)
    model = inputs.choice("correlation_model", "how the channels fail together", ("independent", "common-loss"))
    loss, meaning = 0.0, None
    if model == "common-loss":
        loss = inputs.number("common_loss", "probability that all channels fail together", high=1.0)
        meaning = inputs.choice("efficiency_meaning", "what the channel efficiencies include", ("marginal", "without-common-loss"))
    if not inputs.finish():
        return {"efficiency": UNKNOWN, "inefficiency": UNKNOWN}, []
    conditional = efficiencies
    if meaning == "marginal":
        if np.any(efficiencies > (1.0 - loss) * (1.0 + 1e-12)):
            raise InputError(f"a marginal efficiency above 1 - common_loss = {1.0 - loss:g} contradicts the common loss")
        conditional = np.minimum(1.0, efficiencies / (1.0 - loss)) if loss < 1.0 else np.zeros(efficiencies.size)
    passing, failing = at_least(conditional, k)
    warnings = ["independent channels are assumed: a common cause of inefficiency (geometry, supply, dead time) lowers the "
                "efficiency below this value"] if model == "independent" else []
    return {"channels": int(efficiencies.size), "required_channels": k, "correlation_model": model,
            "common_loss": loss if model == "common-loss" else None, "efficiency_meaning": meaning,
            "efficiency": (1.0 - loss) * passing, "inefficiency": loss + (1.0 - loss) * failing,
            "efficiency_if_independent": at_least(efficiencies, k)[0]}, warnings


# --------------------------------------------------------------------------------------- accidentals: closed form
def leading_order(rates, widths, k: int, convention: str) -> float:
    """Leading-order accidental rate of at least k of n channels."""
    with np.errstate(over="ignore", invalid="ignore"):
        if convention == "pulse-overlap":
            # generating function prod(1 + R tau z (1 + e/tau)), its coefficient of z^k at first order in e
            zeroth, first = np.zeros(k + 1), np.zeros(k + 1)
            zeroth[0] = 1.0
            for rate, width in zip(rates, widths):
                first[1:] += rate * width * first[:-1] + rate * zeroth[:-1]
                zeroth[1:] += rate * width * zeroth[:-1]
            return float(first[k])
        # column j: sums over subsets of the other channels, each with its mean number of hits in the window of channel j
        n = rates.size
        subsets = np.zeros((k, n))
        subsets[0] = 1.0
        for i in range(n):
            subsets[1:] += subsets[:-1] * (rates[i] * widths * (np.arange(n) != i))
        return float(np.sum(rates * subsets[k - 1]))


def exact_overlap_rate(rates, widths, k: int) -> float:
    """Pulse-overlap: rate at which the number of raised gates rises from k - 1 to k, for independent Poisson channels. A gate is up while
    its channel had a hit in the last width: P(up) = 1 - exp(-R tau). A hit of channel i counts if its own gate was down and exactly k - 1
    of the others were up, and the state found by a Poisson hit is the one at any time. Only positive terms are added."""
    if np.count_nonzero(rates) < k:
        return 0.0
    raised = -np.expm1(-rates * widths)
    others = np.zeros((k, rates.size))  # [j, i]: P(exactly j gates up) among the channels other than i seen so far
    others[0] = 1.0
    for channel, chance in enumerate(raised):
        chances = np.full(rates.size, chance)
        chances[channel] = 0.0
        others[1:] = others[1:] * (1.0 - chances) + others[:-1] * chances
        others[0] *= 1.0 - chances
    return float(np.sum(rates * np.exp(-rates * widths) * others[k - 1]))


def missed_share(rates, widths, k: int, convention: str, hits: float, least: float, rate: float | None):
    """(indices of channels that a run of `hits` samples too rarely, share of the coincidences that they may carry; 0 if none)

    Pulse-overlap: while slow gates stay up together, every fast hit can complete a coincidence, so the coincidences come in clusters and
    the number of clusters counts, not that of coincidences. For each set of k channels, ordered by falling width, the 1, 2, ... k - 1
    longest gates must have come up together `least` times. First hit: a hit is used up by its coincidence, so there are no clusters, and
    channels carry at most their own hit rate."""
    live = hits / rates.sum()
    rare = np.flatnonzero(rates * live < least)
    if convention != "pulse-overlap":
        return (rare, 1.0 if rate is None else min(1.0, float(rates[rare].sum()) / rate)) if rare.size else (rare, 0.0)
    whole = exact_overlap_rate(rates, widths, k)
    if whole <= 0.0:
        return rare, 0.0
    if math.comb(rates.size, k) > MAX_SETS:  # single channels only
        kept = np.setdiff1d(np.arange(rates.size), rare)
        return (rare, 1.0 - exact_overlap_rate(rates[kept], widths[kept], k) / whole) if rare.size else (rare, 0.0)
    order = np.argsort(-widths, kind="stable")
    sets = order[np.array(list(itertools.combinations(range(rates.size), k)))]
    raised, falling = -np.expm1(-rates * widths)[sets], np.exp(-rates * widths)[sets]
    up, rises = raised[:, 0], (rates[sets] * falling)[:, 0]
    seen = np.ones(len(sets), dtype=bool)
    channels = np.zeros(rates.size, dtype=bool)
    for j in range(1, k):
        with np.errstate(divide="ignore", invalid="ignore"):
            looks = rises * live / (1.0 - up) ** 2  # independent looks at "all j gates up"; many if they are nearly always up
        short = looks < least
        channels[sets[short & seen, :j]] = True
        seen &= ~short
        rises = rises * raised[:, j] + up * rates[sets[:, j]] * falling[:, j]
        up = up * raised[:, j]
    return np.flatnonzero(channels), float(rises[~seen].sum() / rises.sum()) if rises.sum() > 0 else 0.0


def validity(rates, widths, convention: str) -> tuple[float, str]:
    if np.ptp(rates) == 0 and np.ptp(widths) == 0:
        return float(rates.size * rates[0] * widths[0]), "n R tau"
    if convention == "pulse-overlap":
        return float(np.sum(rates * widths)), "sum_i R_i tau_i"
    return float(np.sum(rates) * np.max(widths)), "(sum_i R_i) max_j tau_j"


# ----------------------------------------------------------------------------------------- accidentals: simulation
def previous_in_channel(channels):
    """For every hit the number of the preceding hit of the same channel, -1 for none."""
    order = np.argsort(channels, kind="stable")
    previous = np.full(channels.size, -1, dtype=np.int64)
    same = channels[order[1:]] == channels[order[:-1]]
    previous[order[1:][same]] = order[:-1][same]
    return previous


def gate_crossings(times, channels, widths, k):
    """Pulse-overlap: hits at which the number of raised gates rises from k - 1 to k."""
    if not times.size:
        return np.empty(0, dtype=np.int64)
    order = np.argsort(channels, kind="stable")
    ordered_times, ordered_channels = times[order], channels[order]
    raises = np.ones(times.size, dtype=bool)  # in channel order: the channel's gate was down before this hit
    raises[1:] = (ordered_channels[1:] != ordered_channels[:-1]) | (np.diff(ordered_times) > widths[ordered_channels[1:]])
    last_of_gate = np.append(raises[1:], True)
    ends = np.sort(ordered_times[last_of_gate] + widths[ordered_channels[last_of_gate]])
    starts = np.sort(order[raises])
    raised_before = np.arange(starts.size) - np.searchsorted(ends, times[starts], side="left")
    return starts[raised_before == k - 1]


def consume(completed_by):
    """Completing entries when everything up to a completed one is used up. completed_by[i]: entry that completes the
    window opened by entry i, or the size of the array. The earliest completion of the windows from i on is a running
    minimum from the end; following it needs one step per coincidence found."""
    size = completed_by.size
    earliest = np.minimum.accumulate(completed_by[::-1])[::-1]
    if size == 0 or earliest[0] == size:
        return np.empty(0, dtype=np.int64)
    following, found, position = earliest.tolist(), [], 0
    while position < size and (end := following[position]) < size:
        found.append(end)
        position = end + 1
    return np.array(found, dtype=np.int64)


def window_completions(times, channels, widths, k):
    """First-hit windows with reset: hits that complete a coincidence. A window can only gain a channel where the channel
    changes from one hit to the next, so runs of hits of one channel are skipped in one jump."""
    size = times.size
    completed_by = np.full(size, size, dtype=np.int64)
    if size < k:
        return consume(completed_by)
    deadline = times + widths[channels]
    opener = np.flatnonzero(times[k - 1:] <= deadline[:size - k + 1])
    if not opener.size:
        return np.empty(0, dtype=np.int64)
    changes = np.flatnonzero(channels[1:] != channels[:-1]) + 1
    if not changes.size:
        return np.empty(0, dtype=np.int64)
    previous = previous_in_channel(channels)[changes]
    change_times = times[changes]
    at = np.searchsorted(changes, opener, side="right")  # next change after the opener
    distinct = np.ones(opener.size, dtype=np.int64)
    while True:
        inside = at < changes.size
        inside[inside] = change_times[at[inside]] <= deadline[opener[inside]]
        opener, at, distinct = opener[inside], at[inside], distinct[inside]
        if not opener.size:
            return consume(completed_by)
        distinct += previous[at] < opener
        done = distinct == k
        completed_by[opener[done]] = changes[at[done]]
        opener, at, distinct = opener[~done], at[~done] + 1, distinct[~done]


def _block_result(counts, block_duration):
    """Rate per unit time and its relative uncertainty from the scatter of equal blocks."""
    total = int(counts.sum())
    if not total:
        return 0, 0.0, None
    return total, total / (counts.size * block_duration), float(counts.std(ddof=1) * math.sqrt(counts.size) / total)


def _run_hits(rates, widths, k, convention, generator, hits):
    """Coincidences per block. Times in units of the mean spacing of all hits; every chunk starts before its counting time
    so that no window is cut off at its beginning."""
    total_rate = float(rates.sum())
    longest = total_rate * float(widths.max())
    lead = longest if convention == "pulse-overlap" else 10.0 * longest
    chunks = max(1, math.ceil(hits / CHUNK_HITS))
    blocks = math.ceil(BLOCKS / chunks)
    duration = hits / chunks
    shares = np.cumsum(rates) / total_rate
    last = int(np.flatnonzero(rates)[-1])
    find = gate_crossings if convention == "pulse-overlap" else window_completions
    counts = []
    for _ in range(chunks):
        times = np.sort(generator.uniform(0.0, lead + duration, generator.poisson(lead + duration)))
        channels = np.minimum(np.searchsorted(shares, generator.random(times.size), side="right"), last).astype(np.int16)
        found = times[find(times, channels, total_rate * widths, k)] - lead
        block = np.floor(found[found >= 0.0] * (blocks / duration)).astype(np.int64)
        counts.append(np.bincount(np.minimum(block, blocks - 1), minlength=blocks))
    return np.concatenate(counts), duration / blocks


def simulate_accidentals(rates, widths, k, convention, *, seed, hits=None, target_relative_error=0.01):
    """Rate from simulated Poisson hits. hits: mean number of hits; without it, a pilot run sizes the run for the target."""
    active = rates > 0  # a channel without hits neither opens nor completes anything
    numbers = np.flatnonzero(active)
    rates, widths = rates[active], widths[active]
    longest = float(rates.sum() * widths.max())
    n = rates.size
    jumps = min(longest, n * sum(1.0 / i for i in range(n - k + 1, n + 1)))
    if longest > MAX_VALIDITY or jumps > MAX_JUMPS:
        raise Refusal(f"the simulation cannot run: it would follow {longest:.3g} hits per longest window ({k} of {n} channels), and it handles "
                      f"{MAX_VALIDITY:g} hits or {MAX_JUMPS} changes of channel; this limits only the simulation")
    smallest = max(100 * BLOCKS, WINDOWS_PER_BLOCK * BLOCKS * longest)
    pilot_stream, stream = (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(2))
    if hits is None:
        pilot = max(smallest, CHUNK_HITS)
        counts, _ = _run_hits(rates, widths, k, convention, pilot_stream, pilot)
        found, per_hit, spread = _block_result(counts, pilot / counts.size)
        spread = spread or 1.0
        hits = pilot * (spread / target_relative_error) ** 2
        rare, share = missed_share(rates, widths, k, convention, min(hits, MAX_HITS), 5 * MIN_CHANNEL_HITS,
                                   per_hit * float(rates.sum()) if found else None)
        if share > target_relative_error:  # give the rarest channel that is needed 5 times the least number of hits
            hits = max(hits, 5 * MIN_CHANNEL_HITS * float(rates.sum() / rates[rare].min()))
        hits = min(MAX_HITS, hits)
    hits = max(hits, smallest)
    counts, block = _run_hits(rates, widths, k, convention, stream, hits)
    found, rate, error = _block_result(counts, block)
    total_rate = float(rates.sum())
    live = counts.size * block / total_rate
    rare, share = missed_share(rates, widths, k, convention, hits, MIN_CHANNEL_HITS, rate * total_rate if found else None)
    if convention == "pulse-overlap":  # from expected numbers only: the scatter of the run itself is large just when a rare gate came up
        limit = min(MISSED_SHARE, 1.0 / math.sqrt(max(1.0, exact_overlap_rate(rates, widths, k) * live)))
    else:
        limit = error or 0.0
    unseen = numbers[rare].tolist() if share > limit else []
    return {"rate_hz": rate * total_rate if found else None, "relative_uncertainty": error, "coincidences": found,
            "upper_limit_95_hz": None if found else -math.log(0.05) / live, "mean_hits": float(hits), "live_time_s": live,
            "blocks": int(counts.size), "seed": seed, "hits_per_longest_window": longest,
            "undersampled_channels": unseen, "share_of_undersampled_channels": share if unseen else 0.0}


def compare_with_exact(simulated: dict, exact: float) -> list:
    """Pulse-overlap: adds agrees_with_exact (true, false, or null when the run cannot tell: fewer than 20 coincidences, or gates it
    samples too rarely) and takes back an upper limit that such gates make wrong: one long gate with many fast hits gives many
    coincidences at once."""
    error, rate = simulated["relative_uncertainty"], simulated["rate_hz"]
    if simulated["undersampled_channels"]:
        simulated["agrees_with_exact"] = None
    elif simulated["coincidences"] < 20:  # too few for a standard error: Poisson probability of a number so far from the expected one
        expected, found = exact * simulated["live_time_s"], simulated["coincidences"]
        tail = min(stats.poisson.cdf(found, expected), stats.poisson.sf(found - 1, expected))
        simulated["agrees_with_exact"] = False if tail < stats.norm.sf(AGREEMENT) else None
    elif exact == 0.0:  # below the smallest double: gates that are always up
        simulated["agrees_with_exact"] = False
    else:
        simulated["agrees_with_exact"] = bool(abs(rate - exact) <= AGREEMENT * error * max(rate, exact))
    warnings = []
    if simulated["undersampled_channels"]:
        warnings.append(f"the gates of the channels {simulated['undersampled_channels']} (counted from 0) are up, alone or together, fewer than "
                        f"{MIN_CHANNEL_HITS} times in the simulation, and {simulated['share_of_undersampled_channels']:.2g} of the coincidences need them: it does not "
                        "test the exact rate")
    elif simulated["agrees_with_exact"] is False:
        warnings.append(f"the simulation ({'no coincidence' if rate is None else f'{rate:.4g} Hz, relative uncertainty {error:.2g}'}) disagrees with "
                        f"the exact rate {exact:.4g} Hz by more than {AGREEMENT:g} standard errors: repeat with another --seed and more --hits, and use neither "
                        "until it is explained")
    if rate is None and (simulated["undersampled_channels"] or simulated["agrees_with_exact"] is False):
        simulated["upper_limit_95_hz"] = None
    return warnings


def run_accidentals(inputs, args):
    rates = inputs.per_channel("rates_hz", "rate_hz", "channels", "singles rate")
    widths = inputs.per_channel("widths_s", "width_s", "channels", "window width", above=True)
    _same_length(rates, widths, ("rates_hz", "widths_s"))
    k = _required(inputs, "required_channels", rates, low=2)
    convention = inputs.choice("window_convention", "what a coincidence window is", CONVENTIONS)
    independence = {"assumption": "independent Poisson channels", "test": {"method": UNKNOWN, "result": UNKNOWN}}
    if not inputs.finish():
        names = ("rate_hz", "treatment", "window_convention", "window_s", "retriggering", "validity_variable", "within_validity", "relative_bound")
        return {"rate_hz": UNKNOWN, "contract": {"accidentals": dict.fromkeys(names, UNKNOWN), "channel_independence": independence}}, []
    size, definition = validity(rates, widths, convention)
    formula = leading_order(rates, widths, k, convention)
    if not (math.isfinite(size) and math.isfinite(formula)):
        raise Refusal("the leading-order rate is not a finite number: rates and widths are far outside any coincidence trigger")
    inside = size <= VALIDITY_LIMIT * (1.0 + VALIDITY_ROUNDING)
    warnings = ["accidentals of independent Poisson channels only: a real partial coincidence with one random hit, bursts and "
                "afterpulses are not included, and the independence is not tested here"]
    possible = np.count_nonzero(rates) >= k
    exact = exact_overlap_rate(rates, widths, k) if convention == "pulse-overlap" else None if possible else 0.0
    simulated, not_run = None, None
    if (args.simulate or not inside) and not possible:
        not_run = "fewer channels with hits than required: no coincidence can occur"
    elif args.simulate or not inside:
        try:
            simulated = simulate_accidentals(rates, widths, k, convention, seed=args.seed, hits=args.hits,
                                             target_relative_error=args.target_relative_error)
        except Refusal as limit:
            if exact is None:
                raise Refusal(f"{limit}. This tool has no exact rate for this convention; the leading order, {formula:.4g} Hz, is not valid at "
                              f"{size:.4g}") from None
            not_run = str(limit)
            warnings.append(f"{limit}; the exact rate is given without that check")
    rate, treatment, bound = formula, "leading-order-formula", 2.0 * size
    notes = "bound: 2 x validity variable"
    if exact is not None and (args.simulate or not inside):
        treatment, rate, bound, notes = "exact", exact, 0.0, "exact for independent Poisson channels"
        if simulated:
            warnings += compare_with_exact(simulated, exact)
    elif simulated:
        treatment, rate = "simulated", simulated["rate_hz"]
        error = simulated["relative_uncertainty"]
        bound = None if error is None else 3.0 * error
        notes = "bound: 3 x the relative statistical uncertainty of the simulation"
        if simulated["undersampled_channels"]:
            warnings.append(f"fewer than {MIN_CHANNEL_HITS} expected hits in the channels {simulated['undersampled_channels']} (counted from 0), "
                            f"which may carry up to {simulated['share_of_undersampled_channels']:.2g} of the coincidences: their part is known only statistically; "
                            "use more --hits")
    if simulated:
        error = simulated["relative_uncertainty"]
        if not args.simulate:
            warnings.append(f"switched to simulation: the validity variable {size:.4g} is above {VALIDITY_LIMIT}, where the leading-order "
                            f"formula is not used (here {formula:.4g} Hz)" + ("; the rate given is the exact one" if exact is not None else ""))
        if args.hits is not None and simulated["mean_hits"] > args.hits:
            warnings.append(f"--hits raised to {simulated['mean_hits']:g}, the smallest run whose uncertainty can be estimated")
        if simulated["coincidences"] == 0 and exact is None:
            warnings.append("the simulation found no coincidence: only an upper limit; use more --hits")
        elif 0 < simulated["coincidences"] < 20:
            warnings.append("fewer than 20 simulated coincidences: the uncertainty itself is uncertain")
        if error is not None and args.hits is None and error > 1.5 * args.target_relative_error:
            warnings.append(f"the relative uncertainty {error:.2g} misses the target {args.target_relative_error:g}: the automatic run stops at "
                            f"{MAX_HITS:.0e} hits; set --hits")
    met = at_least(-np.expm1(-rates * widths), k)[0] if exact is not None and possible else 0.0
    if met > SMALL_SHARE:
        warnings.append(f"{k} or more gates are up for {met:.3g} of the time by accident: the rate counts only the moments at which the condition "
                        "begins, and a low rate does not mean a clean trigger")
    one_width = np.ptp(widths) == 0
    result = {"channels": int(rates.size), "required_channels": k, "window_convention": convention, "counting_rule": COUNTING_RULES[convention],
              "leading_order": {"rate_hz": formula, "validity_variable": size, "validity_definition": definition, "validity_limit": VALIDITY_LIMIT,
                                "within_validity": bool(inside), "relative_bound": 2.0 * size},
              "exact": None if exact is None else {"rate_hz": exact, "share_of_time_condition_met": met,
                                                    "method": "gates up independently, P = 1 - exp(-R tau)" if possible else "no coincidence possible"},
              "simulation": simulated, "simulation_not_run": not_run, "switched_to_simulation": bool(simulated and not args.simulate),
              "rate_hz": rate, "treatment": treatment, "relative_bound": bound,
              "contract": {"accidentals": {
                  "rate_hz": UNKNOWN if rate is None else rate, "treatment": treatment, "window_convention": convention,
                  "window_s": float(widths[0]) if one_width else UNKNOWN, "retriggering": True, "validity_variable": size,
                  "within_validity": bool(inside), "relative_bound": UNKNOWN if bound is None else bound,
                  "notes": f"{notes}; {RETRIGGERING}" + ("" if one_width else "; the channels have different widths, " + str(widths.tolist()) + " s")},
                  "channel_independence": independence}}
    return result, warnings


# -------------------------------------------------------------------------------------------------------- vetoes
def run_veto(inputs, _args):
    rates = inputs.per_channel("veto_rates_hz", "veto_rate_hz", "veto_channels", "rate")
    widths = inputs.per_channel("veto_widths_s", "veto_width_s", "veto_channels", "veto width")
    _same_length(rates, widths, ("veto_rates_hz", "veto_widths_s"))
    k = _required(inputs, "veto_required_channels", rates)
    if inputs.has("self_veto_probability") and inputs.has("self_veto_channel_probabilities"):
        raise InputError("give either 'self_veto_probability' or 'self_veto_channel_probabilities'")
    if inputs.has("self_veto_channel_probabilities"):
        channels = inputs.numbers("self_veto_channel_probabilities", "chance of the signal to fire each veto channel", high=1.0)
        _same_length(channels, rates, ("self_veto_channel_probabilities", "veto_rates_hz"))
        self_veto = UNKNOWN if UNKNOWN in (k, *([channels] if isinstance(channels, str) else [])) else at_least(channels, k)[0]
    else:
        channels = None
        self_veto = inputs.number("self_veto_probability", "share of the signal that vetoes itself", high=1.0)
    inputs.finish()
    known = not any(isinstance(v, str) for v in (rates, widths, k))
    raised = -np.expm1(-rates * widths) if known else None
    random_loss, random_kept = at_least(raised, k) if known else (UNKNOWN, UNKNOWN)
    warnings = []
    if self_veto != UNKNOWN and known:
        if channels is None:
            kept = random_kept * (1.0 - self_veto)
            kept_range = [(1.0 - self_veto) * float(np.exp(-np.sum(rates * widths))), kept] if k > 1 else None
            if k > 1:
                warnings.append(f"signal_kept is an upper limit: vetoes made of channels fired partly by the signal and partly at random are left out; the value "
                                f"is between {kept_range[0]:.4g} and {kept:.4g}. self_veto_channel_probabilities gives the value itself")
        else:  # a channel is raised by the signal or at random
            kept, kept_range = at_least(1.0 - (1.0 - raised) * (1.0 - channels), k)[1], None
    else:
        kept, kept_range = UNKNOWN, None
    return {"veto_channels": int(rates.size) if isinstance(rates, np.ndarray) else UNKNOWN, "veto_required_channels": k,
            "random_veto_loss": random_loss, "self_veto_loss": self_veto, "signal_kept": kept, "signal_kept_is_upper_limit": kept_range is not None,
            "signal_kept_range": kept_range, "veto_widths_s": widths,
            "veto_width_definition": "whole range of veto hit times that kills one event; where any overlap of two pulses kills it, "
                                     "the sum of the veto width and the coincidence width",
            "assumptions": "Poisson hits in the veto channels, independent of each other and of the signal; a further hit extends the veto",
            "contract": {"random_veto_loss": random_loss, "veto_self_inefficiency": self_veto}}, warnings


# ----------------------------------------------------------------------------------------------------- dead time
def simulate_live_fraction(rate, dead_time, depth, readout_time, exponential, generator, accepted):
    """(arrivals lost per accepted event, its uncertainty, accepted events, accepted events after which a full buffer
    kept the stage closed beyond the dead time, independent groups of these: between two groups the buffer was empty).

    The run goes from one accepted event to the next, so its length does not depend on how many arrivals are lost in between. After an
    accepted event the stage is closed until dead_time has passed and fewer than depth events are held; it is then open until the next
    arrival, an exponential time later. rate x closed time is the mean number of arrivals lost, live fraction = 1/(1 + that mean).
    LANES copies run side by side, one half from an empty and one half from a full buffer. The steady state lies between the two, so half
    their difference, added to the scatter of the copies, also covers a run too short to forget its start. Times in units of 1/rate."""
    warm_up = 200 + 10 * depth * depth
    steps = max(100, math.ceil(accepted / LANES))
    dead, service = dead_time * rate, readout_time * rate

    def readout(shape):
        return service * (generator.standard_exponential(shape) if exponential else np.ones(shape))
    finished = np.cumsum(readout((LANES, depth)), axis=1)  # end of the read-out of the last `depth` accepted events, as a ring
    finished[::2] = 0.0
    lane, oldest = np.arange(LANES), 0
    now = np.zeros(LANES)
    closed, blocked, groups = np.zeros(LANES), 0, 0
    emptied = np.ones(LANES, dtype=bool)  # since the last full buffer
    for step in range(warm_up + steps):
        opens = np.maximum(finished[:, oldest], now + (dead if step else 0.0))
        shut = np.maximum(opens - now, 0.0)
        full = finished[:, oldest] > now + dead
        if step == warm_up:
            emptied[:] = True
        now = np.maximum(opens, now) + generator.standard_exponential(LANES)
        last = finished[lane, oldest - 1]
        finished[:, oldest] = np.maximum(now, last) + readout(LANES)
        oldest = (oldest + 1) % depth
        if step >= warm_up:
            closed += shut
            blocked += int(np.count_nonzero(full))
            groups += int(np.count_nonzero(full & emptied))
        emptied = (emptied & ~full) | (last <= now)
    lost = closed / steps
    from_empty, from_full = lost[::2], lost[1::2]
    scatter = math.sqrt((from_empty.var(ddof=1) + from_full.var(ddof=1)) / LANES * 0.5)
    return float(lost.mean()), math.hypot(scatter, 0.5 * float(abs(from_full.mean() - from_empty.mean()))), LANES * steps, blocked, groups


def run_dead_time(inputs, args):
    model = inputs.choice("dead_time_model", "how the stage goes dead", ("non-paralyzable", "paralyzable", "simulated"))
    rates = inputs.numbers("input_rates_hz", "input rate per condition bin")
    dead_time = inputs.number("dead_time_s", "dead time after an event")
    durations = inputs.numbers("durations_s", "wall-clock time per condition bin") if inputs.has("durations_s") else None
    if isinstance(durations, np.ndarray) and isinstance(rates, np.ndarray) and durations.size != rates.size:
        raise InputError("durations_s and input_rates_hz need one value per condition bin")
    if model == "simulated":
        depth = inputs.number("buffer_depth", "events held, the one being read out included", low=1, high=MAX_BUFFER_DEPTH, whole=True)
        readout = inputs.number("readout_time_s", "mean read-out time per event")
        distribution = inputs.choice("readout_distribution", "spread of the read-out time", ("fixed", "exponential"))
    if not inputs.finish():
        return {"dead_time_model": model, "live_fractions": UNKNOWN}, []
    warnings, bins = [], []
    for number, rate in enumerate(rates.tolist()):
        row = {"input_rate_hz": rate}
        if model == "simulated":
            if not math.isfinite(rate * (dead_time + depth * readout) * 1e10):
                raise Refusal(f"input rate {rate:g} Hz: the numbers of lost arrivals are too large to be simulated")
            lost, error, events, blocked, groups = (0.0, 0.0, 0, 0, 0) if rate == 0 else simulate_live_fraction(
                rate, dead_time, depth, readout, distribution == "exponential",
                np.random.default_rng([args.seed, number]), args.hits or READOUT_EVENTS)
            row |= {"live_fraction": 1.0 / (1.0 + lost), "relative_uncertainty": error / (1.0 + lost), "lost_fraction": lost / (1.0 + lost),
                    "accepted_events": events, "accepted_events_followed_by_a_full_buffer": blocked}
            load = rate * readout / (1.0 + lost)  # of the read-out, by the accepted events
            if groups < 20 and load > 0 and not (distribution == "fixed" and readout <= dead_time):
                # too few full buffers for the scatter to be an uncertainty: Poisson upper limit on their groups, added to the loss from the dead
                # time alone. A full buffer closes the stage for at most one read-out (its mean, if exponential); below full load they come in
                # groups of about 1/(1 - load)
                limit = stats.chi2.isf(0.05, 2 * groups + 2) / 2 / events * load / max(1.0 - load, 1.0 / events)
                highest = min(1.0, max(row["lost_fraction"], rate * dead_time / (1.0 + rate * dead_time) + limit))
                row["relative_uncertainty"] += highest - row["lost_fraction"]
                row["lost_fraction_upper_limit_95"] = highest
                if groups:
                    warnings.append(f"input rate {rate:g} Hz: the buffer was full in fewer than 20 separate periods of the simulation: use the upper limit of "
                                    "the loss, or more --hits")
        else:
            row["live_fraction"] = 1.0 / (1.0 + rate * dead_time) if model == "non-paralyzable" else math.exp(-rate * dead_time)
        row["recorded_rate_hz"] = rate * row["live_fraction"]
        bins.append(row)
    live = np.array([row["live_fraction"] for row in bins])
    weighted = None
    if durations is not None:
        if not durations.sum() > 0:
            raise InputError("durations_s must not all be zero")
        weighted = float(np.sum(durations * live) / durations.sum())
    elif len(bins) > 1:
        warnings.append("no durations_s: the live fractions of the bins are not combined; the one at the mean rate would be biased")
    if model == "simulated":
        warnings.append("Poisson arrivals are simulated: bunched beams, spills and bursts lose more")
    return {"dead_time_model": model, "dead_time_s": dead_time, "bins": bins, "time_weighted_live_fraction": weighted,
            "contract": {"dead_time": {"model": model, "tau_s": dead_time}}}, warnings


# -------------------------------------------------------------------------------------------------------- bursts
def _count_distribution(mean, sizes, probabilities, top):
    """P(N = 0..top) hits for a Poisson number of clusters with the given sizes (Panjer's recursion, positive terms)."""
    terms = mean * sizes * probabilities
    distribution = np.zeros(top + 1)
    distribution[0] = math.exp(-mean)
    for n in range(1, top + 1):
        used = sizes <= n
        distribution[n] = np.dot(terms[used], distribution[n - sizes[used]]) / n
    return distribution


def burst_ends(times, m, window, reset):
    """Times at which a sliding window reaches m hits. Hits at the same time count together."""
    moments, multiplicity = np.unique(times, return_counts=True)
    if not moments.size:
        return moments
    total = np.concatenate(([0], np.cumsum(multiplicity)))
    if reset:
        ends = np.searchsorted(total, total[:-1] + m, side="left") - 1  # moment at which the hits from here on are m
        valid = ends < moments.size
        valid[valid] = moments[ends[valid]] - moments[valid] < window
        return moments[consume(np.where(valid, ends, moments.size))]
    after = total[1:] - total[np.searchsorted(moments, moments - window, side="right")]
    return moments[(after >= m) & (after - multiplicity < m)]


def _full_bins(times, m, window):
    """Fixed bins of the given length with at least m hits."""
    if not times.size:
        return 0
    return int(np.count_nonzero(np.unique(np.floor(times / window), return_counts=True)[1] >= m))


def _count_rate(count, live, level):
    tail = 0.5 * (1.0 - level)
    low = stats.chi2.ppf(tail, 2 * count) / 2 if count else 0.0
    return {"rate_hz": count / live if count else None, "bursts": count, "live_time_s": live, "confidence_level": level,
            "interval_hz": [low / live, stats.chi2.isf(tail, 2 * count + 2) / 2 / live], "interval_method": "central Poisson, independent bursts"}


def _draw_background(generator, rate, sizes, probabilities, duration):
    times = generator.uniform(0.0, duration, generator.poisson(rate * duration))
    if sizes.size == 1 and sizes[0] == 1:
        return times
    return np.repeat(times, generator.choice(sizes, times.size, p=probabilities))


def simulate_reset_bursts(rate, sizes, probabilities, m, window, seed, hits):
    """Sliding window whose found bursts consume their hits: (bursts, live time, rate, relative uncertainty)."""
    generator = np.random.default_rng(seed)
    hit_rate = rate * float(np.dot(sizes, probabilities))
    chunks = max(1, math.ceil(hits / (2 * CHUNK_HITS)))
    blocks = math.ceil(BLOCKS / chunks)
    duration = max(hits / hit_rate / chunks, WINDOWS_PER_BLOCK * blocks * window)
    counts = []
    for _ in range(chunks):
        found = burst_ends(_draw_background(generator, rate, sizes, probabilities, duration), m, window, True)
        counts.append(np.bincount(np.minimum((found * (blocks / duration)).astype(np.int64), blocks - 1), minlength=blocks))
    found, simulated, error = _block_result(np.concatenate(counts), duration / blocks)
    live = chunks * duration
    return {"rate_hz": simulated if found else None, "relative_uncertainty": error, "bursts": found, "live_time_s": live, "seed": seed,
            "upper_limit_95_hz": None if found else -math.log(0.05) / live}


def _resolved(times, window, name):
    """Refuse times that a double cannot hold finely enough for the window, such as seconds since 1970 with a window of 1 us."""
    spacing = float(np.spacing(np.abs(times).max()))
    if window != UNKNOWN and spacing > TIME_RESOLUTION * window:
        raise Refusal(f"'{name}': floating-point numbers near {np.abs(times).max():.6g} s are {spacing:.2g} s apart, too coarse for a window of {window:g} s. "
                      "Subtract a start time from the original clock values (as integers or text), before they become floating-point numbers")


def _profile_sampler(profile, window):
    """(inverse cumulative distribution of the signal time, description check done)"""
    if not isinstance(profile, dict) or profile.get("shape") not in ("instantaneous", "exponential", "table"):
        raise InputError("'signal_time_profile' needs a shape: instantaneous, exponential or table")
    extra = {"instantaneous": set(), "exponential": {"decay_time_s"}, "table": {"times_s", "cumulative_fraction"}}[profile["shape"]]
    if set(profile) - {"shape"} != extra:
        raise InputError(f"'signal_time_profile' of shape {profile['shape']} needs exactly {sorted(extra) or 'no further key'}")
    sub = Inputs(profile, [])
    if profile["shape"] == "instantaneous":
        return lambda u: np.zeros(u.size)
    if profile["shape"] == "exponential":
        decay = sub.number("decay_time_s", "decay time", above=True)
        if decay == UNKNOWN:
            return UNKNOWN
        return lambda u: -decay * np.log1p(-u)
    moments = sub.numbers("times_s", "times", low=-1e100)
    cumulative = sub.numbers("cumulative_fraction", "share of the signal up to each time", high=1.0)
    if isinstance(moments, str) or isinstance(cumulative, str):
        return UNKNOWN
    if moments.size != cumulative.size or moments.size < 2 or np.any(np.diff(moments) <= 0) or np.any(np.diff(cumulative) < 0) \
            or cumulative[0] != 0 or cumulative[-1] != 1:
        raise InputError("the table of 'signal_time_profile' needs increasing times and a cumulative fraction rising from 0 to 1")
    _resolved(moments, window, "times_s")
    return lambda u: np.interp(u, cumulative, moments)


def burst_passes(times, toy, is_signal, m, window, fixed_phase=None):
    """Numbers of the toys with a window that holds m hits, at least one of them from the signal. times: per toy, >= 0."""
    if fixed_phase is not None:
        cells = np.floor((times + fixed_phase[toy] * window) / window).astype(np.int64)
        width = int(cells.max()) + 1 if cells.size else 1
        cell, inverse, hits = np.unique(toy * width + cells, return_inverse=True, return_counts=True)
        signal = np.bincount(inverse, weights=is_signal, minlength=cell.size)
        return np.unique(cell[(hits >= m) & (signal > 0)] // width)
    order = np.lexsort((times, toy))
    times, toy, is_signal = times[order], toy[order], is_signal[order]
    # the window that ends at a hit holds m hits if the hit m - 1 places before is inside, and a signal hit if the last one is inside
    index = np.arange(times.size)
    last_signal = np.maximum.accumulate(np.where(is_signal > 0, index, -1)) if times.size else index

    def inside(earlier):
        return (earlier >= 0) & (toy[earlier] == toy) & (times - times[earlier] < window)
    return np.unique(toy[inside(index - m + 1) & inside(last_signal)])


def burst_efficiency(expected, sample, m, window, rate, sizes, probabilities, fixed, generator, toys):
    """Number of the simulated bursts that are found."""
    if expected * toys > MAX_TOY_HITS:
        raise Refusal(f"{expected * toys:.2g} signal hits in {toys} toys: use fewer --toys")
    found, done = 0, 0
    hit_rate = rate * float(np.dot(sizes, probabilities))
    while done < toys:
        # the length of a burst is only known once drawn: a small first batch sets the size of the next ones
        batch = min(toys - done, 100 if done == 0 else per_batch)
        size = generator.poisson(expected, batch)
        toy = np.repeat(np.arange(batch), size)
        times = sample(generator.random(toy.size))
        begin, end = np.full(batch, np.inf), np.full(batch, -np.inf)
        np.minimum.at(begin, toy, times)
        np.maximum.at(end, toy, times)
        length = np.where(size > 0, end - begin + 2.0 * window, 0.0)
        begin = np.where(size > 0, begin, 0.0)
        if hit_rate * length.sum() > MAX_TOY_HITS * batch / toys:
            raise Refusal(f"about {hit_rate * length.sum() / batch * toys:.2g} background hits in {toys} toys: use fewer --toys")
        clusters = generator.poisson(rate * length)
        where = np.repeat(np.arange(batch), clusters)
        moments = generator.random(where.size) * length[where]
        if where.size and not (sizes.size == 1 and sizes[0] == 1):
            copies = generator.choice(sizes, where.size, p=probabilities)
            where, moments = np.repeat(where, copies), np.repeat(moments, copies)
        hits = toy.size + where.size
        per_batch = int(min(toys, max(1, 2 * CHUNK_HITS // max(1.0, hits / batch, expected + hit_rate * window))))
        phase = generator.random(batch) if fixed else None
        found += burst_passes(np.concatenate([times - begin[toy] + window, moments]), np.concatenate([toy, where]),
                              np.concatenate([np.ones(toy.size, dtype=np.int64), np.zeros(where.size, dtype=np.int64)]), m, window, phase).size
        done += batch
    return found


def _burst_background(inputs):
    """(model, rate, sizes, probabilities, times, live time)"""
    model = inputs.choice("background_model", "where the background multiplicity comes from", ("poisson", "clusters", "recorded-times"))
    if model == "recorded-times":
        return model, None, None, None, inputs.numbers("background_times_s", "recorded hit times", low=-1e100), \
            inputs.number("live_time_s", "live time of the recording", above=True)
    rate = inputs.number("background_rate_hz", "rate of background hits, or of clusters", above=True)
    sizes, probabilities = np.array([1]), np.array([1.0])
    if model == "clusters":
        sizes = inputs.numbers("cluster_sizes", "hits per cluster", low=1, high=MAX_MULTIPLICITY, whole=True)
        probabilities = inputs.numbers("cluster_probabilities", "probability of each size", high=1.0)
        if not isinstance(sizes, str) and not isinstance(probabilities, str):
            if sizes.size != probabilities.size or np.unique(sizes).size != sizes.size or abs(probabilities.sum() - 1.0) > 1e-6:
                raise InputError("cluster_probabilities needs one probability per (different) cluster size, with the sum 1")
            probabilities = probabilities / probabilities.sum()
    return model, rate, sizes, probabilities, None, None


def _signal_points(inputs):
    """(rows naming each point, expected hits) or None without a signal."""
    if inputs.has("expected_signal_hits"):
        if inputs.has("distances"):
            raise InputError("give either 'expected_signal_hits' or 'distances'")
        hits = inputs.numbers("expected_signal_hits", "mean number of detected signal hits", high=1e7)
        return hits if isinstance(hits, str) else ([{} for _ in hits], hits)
    if inputs.has("distances"):
        distances = inputs.numbers("distances", "distances of the source", above=True)
        reference = inputs.number("reference_distance", "distance at which signal_hits_at_reference holds, same unit", above=True)
        at_reference = inputs.number("signal_hits_at_reference", "mean number of detected signal hits there")
        if UNKNOWN in (reference, at_reference) or isinstance(distances, str):
            return UNKNOWN
        hits = at_reference * (reference / distances) ** 2
        if np.any(hits > 1e7):
            raise InputError("more than 1e7 expected signal hits: such a burst needs no simulation")
        return [{"distance": d} for d in distances.tolist()], hits
    return None


def run_burst(inputs, args):
    window = inputs.number("window_s", "length of the burst window", above=True)
    m = inputs.number("minimum_multiplicity", "hits that make a burst", low=2, high=MAX_MULTIPLICITY, whole=True)
    window_type = inputs.choice("window_type", "how the window moves", ("sliding", "fixed"))
    counting = inputs.choice("burst_counting", "how bursts of a sliding window are counted", ("up-crossing", "reset")) if window_type == "sliding" else None
    model, rate, sizes, probabilities, times, live = _burst_background(inputs)
    points = _signal_points(inputs)
    sample = None
    if points is not None:
        profile = inputs.get("signal_time_profile", "time profile of the signal hits")
        sample = UNKNOWN if profile == UNKNOWN else _profile_sampler(profile, window)
        if model == "recorded-times":
            raise InputError("the efficiency needs a background that can be simulated: background_model poisson or clusters")
    if not inputs.finish() or isinstance(sample, str) or isinstance(points, str):
        return {"fake_burst_rate": UNKNOWN, "efficiency": UNKNOWN if points is not None else None, "unresolved": True}, []
    warnings, level = [], args.confidence_level
    if model == "recorded-times":
        _resolved(times, window, "background_times_s")
        times = np.sort(times)
        if times[-1] - times[0] > live * (1.0 + 1e-9):
            warnings.append("the recorded times span more than live_time_s: gaps in the recording are not known to this tool, and windows across "
                            "a gap miss hits")
        if window_type == "fixed":
            fake = _count_rate(_full_bins(times, m, window), live, level)
        else:
            fake = _count_rate(burst_ends(times, m, window, counting == "reset").size, live, level)
        fake["method"] = "counted in the recorded times"
        per_bin = _full_bins(times, m, window) / live
    else:
        mean = rate * window
        if mean > MAX_WINDOW_MEAN:
            raise Refusal(f"{mean:.3g} background clusters per window: this tool computes at most {MAX_WINDOW_MEAN:g}")
        mean_hits = mean * float(np.dot(sizes, probabilities))
        spread = math.sqrt(mean * float(np.dot(sizes.astype(float) ** 2, probabilities)))
        top = int(max(m, mean_hits) + 40 * spread + 40 + 40 * sizes.max()) if m > mean_hits else m
        distribution = _count_distribution(mean, sizes, probabilities, min(top, 20 * MAX_MULTIPLICITY))
        reaching = math.fsum(distribution[m:]) if m > mean_hits else 1.0 - math.fsum(distribution[:m])
        per_bin = reaching / window
        if window_type == "fixed":
            fake = {"rate_hz": per_bin, "method": "exact", "probability_per_window": reaching}
        elif counting == "up-crossing":
            below = np.concatenate(([0.0], np.cumsum(distribution[m - 1::-1])))  # P(m - x <= N < m) for x = 0..m
            fake = {"rate_hz": rate * float(np.dot(probabilities, below[np.minimum(sizes, m)])), "method": "exact"}
        else:
            fake = simulate_reset_bursts(rate, sizes, probabilities, m, window, args.seed, args.hits or 20_000_000) | {"method": "simulated"}
            if fake["rate_hz"] is None:
                warnings.append("the simulation found no fake burst: only an upper limit; up-crossing has an exact rate")
    result = {"window_s": window, "minimum_multiplicity": m, "window_type": window_type, "burst_counting": counting, "background_model": model,
              "fake_burst_rate": fake, "share_of_windows_above_threshold": per_bin * window}
    if per_bin * window > SMALL_SHARE:
        warnings.append(f"the background alone fills {per_bin * window:.3g} of all windows with {m} hits or more: the condition is met for much of "
                        "the time, and a low number of fake bursts per second does not mean a clean trigger")
    if window_type == "sliding":
        result["fixed_bins_rate_hz"] = per_bin
        warnings.append("fixed_bins_rate_hz, P(N >= m) per fixed bin, is given for comparison: it is not the fake rate of the sliding window")
    if points is not None:
        rows, hits = points
        result["efficiency"] = {"toys": args.toys, "confidence_level": level, "interval_method": "Clopper-Pearson, central", "points": []}
        for number, (row, expected) in enumerate(zip(rows, hits.tolist())):
            generator = np.random.default_rng([args.seed, 1, number])
            found = burst_efficiency(expected, sample, m, window, rate, sizes, probabilities, window_type == "fixed", generator, args.toys)
            result["efficiency"]["points"].append({**row, "expected_signal_hits": expected, "efficiency": found / args.toys,
                                                   "interval": list(clopper_pearson(found, args.toys, level))})
    return result, warnings


# ------------------------------------------------------------------------------------------------ command line
def _whole(low, high):
    def convert(text):
        value = float(text)
        if not low <= value <= high or value != int(value):
            raise argparse.ArgumentTypeError(f"must be a whole number from {low} to {high:g}")
        return int(value)
    return convert


COMMANDS = {"efficiency": run_efficiency, "accidentals": run_accidentals, "veto": run_veto, "dead-time": run_dead_time, "burst": run_burst}


def _missing_results(result) -> bool:
    if (result.get("simulation") or {}).get("agrees_with_exact") is False:
        return True
    return any(v is None or v == UNKNOWN for v in (result[k] for k in ("rate_hz", "efficiency", "signal_kept", "live_fractions") if k in result)
               if not isinstance(v, dict)) or (isinstance(result.get("fake_burst_rate"), dict) and result["fake_burst_rate"]["rate_hz"] is None) \
        or result.get("fake_burst_rate") == UNKNOWN


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = ap.add_subparsers(dest="command", required=True)
    for name in COMMANDS:
        sub = commands.add_parser(name, allow_abbrev=False, help=f"see '{name}' in the description of --help")
        sub.add_argument("--input", type=Path, help="JSON, CSV, .npz or ROOT file with the keys of the command")
        sub.add_argument("--tree", help="name of the tree in a ROOT file")
        sub.add_argument("--set", action="append", metavar="KEY=VALUE", help="a key that the file does not hold (value in JSON, or a word)")
        sub.add_argument("--status", choices=ARTIFACT_LABELS, help="status label of the result (default: that of the file, else unvalidated)")
        if name in ("accidentals", "dead-time", "burst"):
            sub.add_argument("--seed", type=_whole(0, 2**53), default=1)
            sub.add_argument("--hits", type=_whole(1, MAX_REQUESTED_HITS), help="simulated hits (default: from a pilot run, or fixed; see the report)")
        if name == "accidentals":
            sub.add_argument("--simulate", action="store_true", help="simulate also where the formula is valid")
            sub.add_argument("--target-relative-error", type=fraction, default=0.01, help="of the simulated rate, without --hits")
        if name == "burst":
            sub.add_argument("--toys", type=_whole(100, 10_000_000), default=20_000, help="signal bursts per point")
            sub.add_argument("--confidence-level", type=fraction, default=0.95)
    args = ap.parse_args(argv)
    head = {"ok": True, "status": "ok", "label": LABEL, "command": args.command}
    try:
        doc, digest = read_input(args.input, args.tree) if args.input else ({}, None)
        if args.input is None and not args.set:
            raise InputError("give --input, --set or both")
        inputs = Inputs(doc, args.set)
        head["status_label"], head["status_labels"] = status_labels(args.status, (inputs.doc,))
        head["inputs"] = {"file": str(args.input) if args.input else None, "sha256": digest, "set": args.set or []}
        result, warnings = COMMANDS[args.command](inputs, args)
        if inputs.unknown:
            head["unresolved_inputs"] = inputs.unknown
        if inputs.unknown or _missing_results(result):
            head.update(ok=False, status="incomplete")
        given = {token.split("=")[0] for token in (sys.argv[1:] if argv is None else argv)}
        head["defaults_used"] = {name: getattr(args, name) for name in ("seed", "hits", "target_relative_error", "toys", "confidence_level")
                                 if hasattr(args, name) and "--" + name.replace("_", "-") not in given}
        text = json.dumps(plain({**head, "warnings": warnings, **result}), indent=1, allow_nan=False)
    except (InputError, Refusal, MissingDependency) as exc:
        kind = {Refusal: "refused", MissingDependency: "missing-dependency"}.get(type(exc), "rejected")
        head.update(ok=False, status=kind, error=str(exc))
        text = json.dumps(plain(head), indent=1)
    print(text)
    return exit_code(head["status"])


if __name__ == "__main__":
    sys.exit(main())
