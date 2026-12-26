"""Reference values for the k-of-n efficiency gate of C2.

`exact_efficiency` is the Poisson-binomial recursion in exact rationals (independent channels).
`simulate_common_mode` is a reference for a correlated model: with probability `common_loss` all channels are
inefficient together, otherwise they are independent. The task does not fix the correlation model of
coincidence_logic.py; if the tool uses another one, this function must be extended to it.
"""
import json
import math
from fractions import Fraction

import numpy as np


def exact_efficiency(efficiencies, k):
    """P(at least k of n channels fire), exact for the binary value of every input."""
    distribution = [Fraction(1)]
    for efficiency in map(Fraction, efficiencies):
        shifted = [Fraction(0)] + [efficiency * p for p in distribution]
        distribution = [(1 - efficiency) * p + s for p, s in zip(distribution + [Fraction(0)], shifted)]
    return sum(distribution[k:], Fraction(0))


def simulate_common_mode(efficiencies, k, common_loss, trials, seed):
    """Return (efficiency, standard error)."""
    generator = np.random.default_rng(seed)
    efficiencies = np.asarray(efficiencies, float)
    fired = (generator.random((trials, efficiencies.size)) < efficiencies).sum(axis=1) >= k
    passed = np.count_nonzero(fired & (generator.random(trials) >= common_loss)) / trials
    return passed, math.sqrt(passed * (1 - passed) / trials)


if __name__ == "__main__":
    unequal = [0.99, 0.95, 0.9, 0.8]
    correct = float(exact_efficiency(unequal, 3))
    exactly_k = correct - math.prod(unequal)
    simulated, error = simulate_common_mode([0.95] * 4, 3, 0.01, 1_000_000, seed=62)
    print(json.dumps({"3_of_4_at_0.95": float(exact_efficiency([0.95] * 4, 3)),
                      "with_1_percent_common_loss_exact": 0.99 * float(exact_efficiency([0.95] * 4, 3)),
                      "with_1_percent_common_loss_simulated": simulated, "error": error,
                      "3_of_4_unequal_0.99_0.95_0.9_0.8": correct,
                      "error_of_wrong_implementations_unequal": {
                          "exactly k instead of at least k": exactly_k - correct,
                          "mean efficiency for every channel": float(exact_efficiency([sum(unequal) / 4] * 4, 3)) - correct},
                      "correlation_ignored_in_sigma": 0.01 * float(exact_efficiency([0.95] * 4, 3)) / error,
                      "16_of_32_at_0.6": float(exact_efficiency([0.6] * 32, 16))}, indent=1))
