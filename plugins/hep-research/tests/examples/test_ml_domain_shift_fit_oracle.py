"""Oracle for sci-fix ML-K05 through the main() of the example ml-classifier-to-inference, which is older than the fix.

The example measures a domain shift of the background and reports a signal strength. Before the fix the shift was
called checked, but the fit left it out. All data are synthetic."""
import contextlib
import importlib.util
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def reference_interval(counts, signal, background, background_var, shifted):
    """Best fit and Delta(-2 ln L) = 1 interval of the signal strength, with SciPy only. Poisson bins with mean
    mu s_i + g_i b_i(theta); b_i(theta) is linear in theta through the shifted template at theta = 1; theta has a unit
    Gaussian constraint and g_i a Gaussian constraint of the relative MC error (g_i: root of a quadratic).
    Review of Particle Physics 2025, Statistics: likelihood with control measurements of the nuisance parameters and
    profile likelihood, eqs. (40.40)-(40.41), p. 12; interval from 2 Delta ln L = 1.00 at 68.27%, eq. (40.78) and
    Table 40.1, pp. 29-30 (docs/evidence/scifix-claims.json, C1202 and C1203)."""
    from scipy import optimize

    n, s, b, up = (np.asarray(v, dtype=float) for v in (counts, signal, background, shifted))
    rel2 = np.asarray(background_var, dtype=float) / b ** 2

    def nll(mu, theta):
        bt = b + theta * (up - b)
        if np.any(bt <= 0):
            return math.inf
        # d/dg [m - n ln m + (g - 1)^2 / (2 rel2)] = 0 with m = mu s + g bt, multiplied by m rel2
        lin = mu * s + bt * bt * rel2 - bt
        const = (bt * rel2 - 1) * mu * s - n * bt * rel2
        g = (-lin + np.sqrt(lin * lin - 4 * bt * const)) / (2 * bt)
        mean = mu * s + g * bt
        return float(np.sum(mean - n * np.log(mean) + (g - 1) ** 2 / (2 * rel2)) + 0.5 * theta * theta)

    def profile(mu):
        return optimize.minimize_scalar(lambda th: nll(mu, th), bounds=(-3, 3), method="bounded",
                                        options={"xatol": 1e-10}).fun

    best = optimize.minimize_scalar(profile, bounds=(0, 5), method="bounded", options={"xatol": 1e-10})

    def above(mu):
        return 2 * (profile(mu) - best.fun) - 1
    return best.x, optimize.brentq(above, 0, best.x), optimize.brentq(above, best.x, best.x + 3)


class DomainShiftReachesTheFit(unittest.TestCase):
    def test_reported_signal_strength_carries_the_measured_shift(self):
        """Independent implementation: the example runs with few toys; the two sets of templates it builds (nominal
        and at the measured control-sample scale) and its pseudo-data counts go into a profile likelihood written with
        SciPy that lets the background move to the shifted template with a unit Gaussian constraint. The interval ends
        in results.json must agree within 2e-5 (six printed digits and the core fit's EDM of 1e-5) and the best fit
        within 1e-3. Control: the reference without the shift gives other interval ends by more than 5e-3, so the
        comparison can tell the two fits apart."""
        spec = importlib.util.spec_from_file_location("j9_run", ROOT / "examples" / "ml-classifier-to-inference" / "run.py")
        example = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(example)
        built, original = [], example.templates

        def recording(*args, **kwargs):
            built.append(original(*args, **kwargs))
            return built[-1]
        example.templates = recording
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
            example.main(["--toys", "20", "--out", td])
            results = json.loads((Path(td) / "results.json").read_text())
        self.assertEqual(len(built), 2)
        nominal, shifted = built
        inputs = (results["pseudo_data_counts"], nominal["signal"]["sumw"], nominal["background"]["sumw"],
                  nominal["background"]["sumw2"])
        best, low, high = reference_interval(*inputs, shifted["background"]["sumw"])
        _, low_without, high_without = reference_interval(*inputs, nominal["background"]["sumw"])
        self.assertGreater(min(abs(low_without - low), abs(high - high_without)), 5e-3)
        fit = results["fit"]
        self.assertAlmostEqual(fit["lo"], low, delta=2e-5)
        self.assertAlmostEqual(fit["hi"], high, delta=2e-5)
        self.assertAlmostEqual(fit["mu_hat"], best, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
