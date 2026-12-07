"""Sci-fix regression of skills/hep-statistics/scripts/sensitivity_and_gof.py fit_yields (the yield fit of gof):
a yield whose maximum-likelihood value is 0 must not stall the others (hep-statistics TST-3). SYNTHETIC, seeded.

Tolerances, fixed before the first run: EXACT_REL 1e-9 (fitted total = observed total after a fit that stops at a
relative step of 1e-10); the SciPy L-BFGS-B oracle within 1e-4 events (its own accuracy at ftol 1e-15).
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import numpy as np
    import sensitivity_and_gof as sg
    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False
try:
    from scipy import optimize
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover
    HAVE_SCIPY = False

EXACT_REL = 1e-9


def falling(k, slope=1.0):
    x = (np.arange(k) + 0.5) / k
    t = np.exp(-slope * x)
    return t / t.sum()


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py fit needs numpy")
class BoundaryFit(unittest.TestCase):
    def test_fit_yields_reaches_the_maximum_with_a_yield_at_zero(self):
        """fit_yields (also the fit of gof): a template whose ML yield is 0 must not stall the others. At the
        maximum the score equation gives fitted total = observed total, so a fit flagged converged must meet it.
        Before TST-3 the Newton step of every yield was shortened by the yield heading to zero, the relative step
        fell below the tolerance and the fit was flagged converged up to 0.3% (here) short of the observed total."""
        rng = np.random.default_rng(15)
        k = 20
        t1, t2 = falling(k, 2.0), np.full(k, 1.0 / k)
        A = np.stack([t1, t2], 1)
        n = rng.poisson(0.5 * k * (0.5 * t1 + 0.5 * t2), size=(300, k)).astype(float)
        n = n[n.sum(axis=1) > 0]
        y, c = sg.fit_yields(n, A)
        self.assertTrue(np.any(y.min(axis=1) < 1e-9 * y.sum(axis=1)))  # boundary maxima are present
        self.assertTrue(c.all())
        np.testing.assert_allclose(y.sum(axis=1), n.sum(axis=1), rtol=EXACT_REL)

    @unittest.skipUnless(HAVE_SCIPY, "SciPy oracle of the bounded Poisson fit")
    def test_boundary_fits_match_scipy_bounded_minimization(self):
        """Independent implementation: SciPy's L-BFGS-B on the Poisson -ln L written out here, with the bound y >= 0,
        on the boundary cases of the data sets above. The yields agree within 1e-4 events (L-BFGS-B's own accuracy
        at ftol 1e-15, pgtol 1e-12) and -ln L of fit_yields is never above SciPy's by more than 1e-9."""
        rng = np.random.default_rng(15)
        k = 20
        t1, t2 = falling(k, 2.0), np.full(k, 1.0 / k)
        A = np.stack([t1, t2], 1)
        n = rng.poisson(0.5 * k * (0.5 * t1 + 0.5 * t2), size=(300, k)).astype(float)
        n = n[n.sum(axis=1) > 0]
        y, c = sg.fit_yields(n, A)
        boundary = np.where(y.min(axis=1) < 1e-9 * y.sum(axis=1))[0]
        self.assertGreater(len(boundary), 5)
        for r in boundary:
            nr = n[r]

            def nll(v):
                nu = A @ v
                return float(np.sum(nu - np.where(nr > 0, nr * np.log(np.maximum(nu, 1e-300)), 0.0)))

            def grad(v):
                nu = np.maximum(A @ v, 1e-300)
                return A.T @ (1.0 - nr / nu)
            res = optimize.minimize(nll, np.full(2, nr.sum() / 2), jac=grad, method="L-BFGS-B",
                                    bounds=[(0.0, None)] * 2, options={"ftol": 1e-15, "gtol": 1e-12,
                                                                      "maxiter": 10000})
            with self.subTest(dataset=int(r)):
                np.testing.assert_allclose(y[r], res.x, atol=1e-4)
                self.assertLessEqual(nll(y[r]), res.fun + 1e-9)


if __name__ == "__main__":
    unittest.main()
