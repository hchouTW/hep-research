"""Inverse of a bootstrap covariance (hep-measurement strengthening, WP-I2): the Hartlap factor of
references/systematics.md removes the average bias of the inverse from few replicas and leaves the scatter.
All inputs are SYNTHETIC."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAGE = ROOT / "skills" / "hep-measurement" / "references" / "systematics.md"
try:
    import numpy as np
    from scipy.stats import chi2, f
except ImportError:
    np = None

SEED = 20261224
SPECTRA = 4000


def bootstrap_rule():
    """The item of the page on a Poisson bootstrap, in one line."""
    found = re.search(r"^- A Poisson bootstrap of the observed events:.*?(?=^- |^$)", PAGE.read_text("utf-8"),
                      re.M | re.S)
    return " ".join(found.group().split())


def hartlap_factor(replicas, bins):
    """The factor as the page gives it."""
    formula = re.search(r"Hartlap factor \((R - p - \d+)\)/\((R - \d+)\)", bootstrap_rule())
    top, bottom = ([int(number) for number in re.findall(r"\d+", part)][0] for part in formula.groups())
    return (replicas - bins - top) / (replicas - bottom)


def simulate(bins, replicas):
    """Mean diagonal of S^-1 V, chi2 from S and chi2 from V for each spectrum. An event fills one bin or two
    neighbours, so the bins are correlated. V is the covariance of infinitely many replicas."""
    rng = np.random.default_rng(SEED)
    pattern = np.vstack([np.eye(bins), np.eye(bins)[:-1] + np.eye(bins)[1:]])
    expected = np.concatenate([np.linspace(900, 400, bins), np.linspace(500, 300, bins - 1)])
    trace, from_replicas, from_limit = [], [], []
    for _ in range(SPECTRA):
        observed = rng.poisson(expected)
        difference = (observed - expected) @ pattern
        limit = pattern.T @ (observed[:, None] * pattern)
        inverse = np.linalg.inv(np.cov((rng.poisson(observed, (replicas, len(observed))) @ pattern).T))
        trace.append(np.trace(inverse @ limit) / bins)
        from_replicas.append(difference @ inverse @ difference)
        from_limit.append(difference @ np.linalg.solve(limit, difference))
    return np.array(trace), np.array(from_replicas), np.array(from_limit)


@unittest.skipIf(np is None, "NumPy or SciPy is missing")
class BootstrapInverse(unittest.TestCase):
    def test_the_factor_removes_the_average_bias(self):
        trace, from_replicas, from_limit = simulate(bins=10, replicas=40)
        factor = hartlap_factor(40, 10)
        self.assertGreater(trace.mean(), 1.3)
        self.assertAlmostEqual(factor * trace.mean(), 1, delta=0.02)
        self.assertAlmostEqual(factor * from_replicas.mean() / from_limit.mean(), 1, delta=0.02)

    def test_the_factor_does_not_replace_replicas(self):
        """25 replicas for 20 bins: the corrected chi2 exceeds the 5% critical value three times too often."""
        critical = chi2.ppf(0.95, 20)
        factor = hartlap_factor(25, 20)
        exact = f.sf(critical / (factor * 24 * 20 / 5), 20, 5)
        self.assertAlmostEqual(exact, 0.1449, places=4)
        _, from_replicas, from_limit = simulate(bins=20, replicas=25)
        self.assertAlmostEqual(np.mean(from_limit > critical), 0.05, delta=0.015)
        self.assertAlmostEqual(np.mean(factor * from_replicas > critical), exact, delta=0.02)


class PageRule(unittest.TestCase):
    def test_the_page_states_the_computed_rule(self):
        rule = bootstrap_rule()
        self.assertRegex(rule, r"Hartlap factor \(R - p - 2\)/\(R - 1\) removes the average bias of the inverse")
        self.assertIn("does not replace replicas", rule)
        self.assertIn("undefined for R <= p + 2", rule)
        self.assertIn("state R", rule)
        for section in PAGE.read_text("utf-8").split("\n\n"):
            self.assertNotRegex(" ".join(section.split()),
                                r"(?i)hartlap[^.]*\b(?:not (?:apply|hold|valid)|invalid|inapplicable|only when)\b")


if __name__ == "__main__":
    unittest.main()
