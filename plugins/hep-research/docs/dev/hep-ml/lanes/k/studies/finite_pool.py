#!/usr/bin/env python3
"""Why row E2 of card.md is not met at 500 runs: tests redrawn from one pool of 4,500 runs share the chance deviations of this pool.
Share of tests at 1% that reject when the pool itself is perfectly good (independent normal z). Usage: finite_pool.py [--out FILE]"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy import stats

LEVEL = 0.01 / 3  # each of the three tests of weak_supervision_tests.py


def rejected(pool, size, tests, rng):
    """The mean, Kolmogorov-Smirnov and spread tests; the last one with the normal limit of the drawn signs."""
    reference, null = pool[:, rng.integers(0, pool.shape[1], (tests, size))]
    z = null / reference.std(1, ddof=1)[:, None]
    p_mean = stats.t.sf(z.mean(1) * size ** 0.5, size - 1)
    p, steps = np.sort(stats.t.sf(z, size - 1), 1), np.arange(1, size + 1) / size
    p_uniform = stats.kstwo.sf(np.maximum((steps - p).max(1), (p - steps + 1 / size).max(1)), size)
    more = (null - null.mean(1)[:, None]) ** 2 - (reference - reference.mean(1)[:, None]) ** 2
    p_spread = stats.norm.sf(more.sum(1) / (more ** 2).sum(1) ** 0.5)
    return float((np.minimum(np.minimum(p_mean, p_uniform), p_spread) < LEVEL).mean())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rng, results = np.random.default_rng(33020), {}
    for size in (100, 200, 500):
        small = [rejected(rng.normal(size=(2, 4500)), size, 2000, rng) for _ in range(60)]
        large = [rejected(rng.normal(size=(2, 400_000)), size, 2000, rng) for _ in range(10)]
        results[size] = {"pools of 4500 runs, mean": float(np.mean(small)), "pools of 4500 runs, 95% quantile": float(np.quantile(small, 0.95)), "pools of 400000 runs, mean": float(np.mean(large))}
    text = json.dumps(results, indent=1)
    if args.out:
        args.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
