#!/usr/bin/env python3
"""Honest new time stamps stored more coarsely than those of the training, in bursts of four kinds, and training stamps with noise (card rows M1 to M3).

Run: python3 coarse_stamps.py HEP_ML_FOLDER REPORT.json [PROCESSES]    HEP_ML_FOLDER: skills/hep-ml of the tree whose apply_bdt.py is judged.
Bursts and trains of the study of JN-1 are the structures from which the rule was made; "trains" and "power law" were not. SYNTHETIC."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(sys.argv[1]).resolve() / part) for part in ("scripts", "assets")] if len(sys.argv) > 1 else []
import apply_bdt  # noqa: E402

PERIOD, START = 1e6, 1.7e9
DIGITS = {"microseconds": 6, "ms": 3, "tenths": 1, "seconds": 0}
CASES = [(structure, count, size, stored, seeds) for structure, count, size, seeds, all_stored in (
    ("bursts", 100, 100_000, 40, ("ms", "tenths")), ("bursts", 30, 100_000, 40, ("ms", "tenths")), ("bursts", 300, 1_000_000, 12, ("ms", "tenths")),
    ("trains", 100, 100_000, 40, tuple(DIGITS)), ("power law", 100, 100_000, 40, tuple(DIGITS))) for stored in all_stored]


def times_of(rng, count, structure):
    """At least count times in one period, sorted by nothing."""
    if structure == "bursts":  # as in the study of JN-1: 1, 2, 3 ... events, 0.1 ms apart on average
        sizes = rng.geometric(1 / 3, count)
        return np.repeat(rng.uniform(0, PERIOD, count), sizes) + rng.exponential(1e-4, sizes.sum()) * (rng.random(sizes.sum()) > 0.3)
    if structure == "trains":  # 2 to 20 events, exactly 0.2 ms apart
        sizes = rng.integers(2, 21, count // 8)
        place = np.arange(sizes.sum()) - np.repeat(np.cumsum(sizes) - sizes, sizes)
        return np.repeat(rng.uniform(0, PERIOD, len(sizes)), sizes) + 2e-4 * place
    gaps = 1e-5 * rng.random(count) ** (-1 / 0.7)  # P(gap > g) = (g / 10 us)^-0.7: no scale of its own
    return np.cumsum(gaps) * min(1.0, PERIOD / gaps.sum())


def refused(training, sample):
    known = apply_bdt.KnownTexts([apply_bdt.canonical_key(v) for v in training.tolist()], events=True)
    column = apply_bdt.NameColumn("stamp", apply_bdt.canonical_key, known)
    for first in range(0, len(sample), 100_000):
        column.check("events", sample[first:first + 100_000])
    near = known.near_misses()
    return (False, 0) if near is None else (bool(near["clear"]), int(near["names"]))


def honest(job):
    structure, count, size, stored, seed = job
    rng = np.random.default_rng([CASES.index((structure, count, size, stored, 12 if size == 1_000_000 else 40)), seed])
    both = np.unique(np.round(START + rng.permutation(times_of(rng, count + size, structure))[:count + size], 6))
    chosen = np.zeros(len(both), dtype=bool)
    chosen[rng.permutation(len(both))[:count]] = True  # one process, divided at random
    return refused(both[chosen], np.round(both[~chosen], DIGITS[stored]))


def noisy(job):
    rows, seed = job
    rng = np.random.default_rng([99, seed])
    both = np.unique(np.round(START + rng.uniform(0, PERIOD, 101_000), 6))
    chosen = np.zeros(len(both), dtype=bool)
    chosen[rng.permutation(len(both))[:1000]] = True
    training, fresh = both[chosen], both[~chosen]
    while np.diff(training).min() < 0.01:  # else the noise is below the resolution of the numbers
        training = np.delete(training, np.diff(training).argmin())
    changed = training + rng.uniform(0.3, 0.9, len(training)) * 1e-3 * np.diff(training).min() * rng.choice([-1, 1], len(training))
    if (changed == training).any():
        raise SystemExit("noise below the resolution")
    return refused(training, np.repeat(changed, rows))[0], refused(training, np.repeat(rng.permutation(np.concatenate([changed, fresh])), rows))[0]


def main():
    good, out = True, {"honest": {}, "noisy": {}}
    with ProcessPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 2) as pool:
        for structure, count, size, stored, seeds in CASES:
            found = list(pool.map(honest, [(structure, count, size, stored, seed) for seed in range(seeds)]))
            number, limit = sum(r for r, _ in found), 0 if seeds == 12 else 1
            out["honest"][f"{structure} {count}/{size} {stored}"] = {"seeds": seeds, "refused": number, "limit": limit,
                                                                   "with_near_misses": sum(n > 0 for _, n in found), "near_misses": sum(n for _, n in found)}
            good &= number <= limit
        for rows in (1, 3):
            found = list(pool.map(noisy, [(rows, seed) for seed in range(40)]))
            out["noisy"][f"{rows} row(s) for each event"] = {"seeds": 40, "alone_refused": sum(a for a, _ in found), "among_refused": sum(b for _, b in found)}
            good &= rows == 3 or all(a and b for a, b in found)
    Path(sys.argv[2]).write_text(json.dumps({**out, "ok": bool(good)}, indent=1))
    print(json.dumps({**out, "ok": bool(good)}, indent=1))
    return int(not good)


if __name__ == "__main__":
    sys.exit(main())
