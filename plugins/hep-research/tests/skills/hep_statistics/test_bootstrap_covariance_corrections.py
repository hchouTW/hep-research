"""Finite-replica corrections for a covariance from a Poisson bootstrap of the fitted events (hep-statistics UNC-1, UNC-2).
Given the observed events the replicas are independent draws, so the Hotelling p-value and the exact parameter-error
factor hold as for replicas from the model, relative to the bootstrap covariance of infinitely many replicas.
The tool and the references say so. All inputs are SYNTHETIC."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
SKILL = ROOT / "skills" / "hep-statistics"
try:
    import numpy as np
    from scipy.stats import chi2 as chi2_law, f
except ImportError:
    np = None

SEED = 20261225
SPECTRA = 8000
BINS, REPLICAS, SEEN = 10, 30, 2


def one_line(text):
    return " ".join(text.split())


@unittest.skipIf(np is None, "NumPy or SciPy is missing")
class BootstrapOfTheFittedEvents(unittest.TestCase):
    """An event fills one bin or two neighbours, so the bins are correlated; the fit has a scale and a slope."""

    @classmethod
    def setUpClass(cls):
        from core.stats import sample_covariance as SC
        cls.SC = SC
        rng = np.random.default_rng(SEED)
        pattern = np.vstack([np.eye(BINS), np.eye(BINS)[:-1] + np.eye(BINS)[1:]])
        expected = np.concatenate([np.linspace(900, 400, BINS), np.linspace(500, 300, BINS - 1)])
        shape = expected @ pattern / np.mean(expected @ pattern)
        design = np.column_stack([shape, shape * np.linspace(-1, 1, BINS)])
        slopes, variances, chi2 = [], [], []
        for _ in range(SPECTRA):
            events = rng.poisson(expected)
            y = events @ pattern
            inverse = np.linalg.inv(np.cov((rng.poisson(events, (REPLICAS, len(events))) @ pattern).T))
            cov = np.linalg.inv(design.T @ inverse @ design)
            theta = cov @ design.T @ inverse @ y
            residual = y - design @ theta
            slopes.append(theta[1])
            variances.append(cov[1, 1])
            chi2.append(residual @ inverse @ residual)
        cls.slopes, cls.variances, cls.chi2 = map(np.array, (slopes, variances, chi2))

    def test_hotelling_p_value_is_calibrated(self):
        nu, dof = REPLICAS - 1, BINS - SEEN
        p = f.sf(self.chi2 * (nu - dof + 1) / (nu * dof), dof, nu - dof + 1)
        for level in (0.05, 0.3173):
            self.assertAlmostEqual(np.mean(p < level), level, delta=4 * (level * (1 - level) / SPECTRA) ** 0.5)
        hartlap = self.SC.hartlap_factor(REPLICAS, BINS, "estimated")
        self.assertLess(np.mean(chi2_law.sf(hartlap * self.chi2, dof) < 0.3173), 0.28)   # negative control

    def test_exact_factor_gives_the_scatter_of_the_parameter(self):
        hartlap = self.SC.hartlap_factor(REPLICAS, BINS, "estimated")
        exact = self.SC.exact_factor_vs_hartlap(REPLICAS, BINS, SEEN, "estimated")
        scatter = np.var(self.slopes)
        self.assertAlmostEqual(np.mean(self.variances) / hartlap * exact / scatter, 1, delta=0.07)
        self.assertLess(np.mean(self.variances) / scatter, 0.6)              # negative control: no correction
        self.assertLess(np.mean(self.variances) / hartlap / scatter, 0.9)    # negative control: Hartlap only


class StatedRule(unittest.TestCase):
    """No text says that the corrections fail for a bootstrap of the fitted events."""

    def test_reference_states_the_rule(self):
        text = one_line((SKILL / "references" / "resampling.md").read_text("utf-8"))
        item = re.search(r"- \*\*Downstream\.\*\*.*?(?= - \*\*)", text).group()
        self.assertNotIn("do not apply", item)
        self.assertNotIn("hold only when", item)
        for part in ("independent draws", "finite number of replicas", "do not replace replicas", "state R"):
            self.assertIn(part, item)

    def test_command_reference_and_module_agree(self):
        commands = one_line((SKILL / "references" / "core-stats-commands.md").read_text("utf-8"))
        module = one_line((ROOT / "core" / "stats" / "sample_covariance.py").read_text("utf-8"))
        self.assertNotIn("never resampled", commands)
        self.assertIn("a bootstrap of the observed events the corrections cover only the finite number of replicas",
                      commands)
        self.assertNotIn("never the original data", module)
        self.assertIn("independent draws given the data", module)

    def test_tool_condition_names_the_bootstrap(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "covariance_fit.json").read_text("utf-8"))
        reasons = re.findall(r'"id": "data-independent-of-samples".*?"reason": "(.*?)"', json.dumps(contract))
        self.assertEqual(len(reasons), 2)
        message = one_line((SKILL / "scripts" / "covariance_fit.py").read_text("utf-8").replace('"', ""))
        for text in (*reasons, message):
            self.assertNotIn("never resampled", text)
            self.assertNotIn("corrections do not hold", text)
            self.assertRegex(text, r"bootstrap of the observed events")


if __name__ == "__main__":
    unittest.main()
