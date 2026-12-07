"""Sci-fix F03 (audit T04/T05), discrimination: shape-limit's reported limit against a third-party profile likelihood.

F03: the fits returned a point without a verdict, so a fit that stopped at a saddle (Hessian not positive definite)
was used as a minimum. This oracle reaches that defect through the public `shape_limit` interface, which exists
unchanged in name and arguments before and after the fix, so the same test runs on the fix's parent: a result that
is not reported as failed must carry the limit an independent implementation computes.

Independent implementation: the negative log likelihood is built from scipy.stats.poisson.logpmf and
scipy.stats.norm.logpdf (each nuisance theta ~ N(0, 1), normalization factor 1 + sigma theta > 0), the global and
conditional fits are scipy.optimize.minimize (Nelder-Mead) from several starts, including asymmetric ones, and the
limit is the root of q-tilde(mu) = Phi^-1(cl)^2 found by scipy.optimize.brentq (q-tilde = 2 (NLL(mu, theta-hat-hat)
- NLL(mu-hat, theta-hat)), mu-hat >= 0, q-tilde = 0 for mu-hat > mu): the asymptotic_observed_upper_limit definition
in the shape-limit note. Nothing is imported from core/stats besides the public function under test.

Tolerance, fixed before the first run: the limit within 1e-3 max(1, limit). A converged fit has EDM <= 1e-5, so q is
known to about 4e-5 and the limit to about 4e-5 / (dq/dmu) (dq/dmu ~ 1 here); the bisection (45 halvings) and brentq
(xtol 1e-9) add less. The defect moves the limit of the two-normalization model by about 0.23 (5 %).

Two models: CONTROL (one Gaussian background normalization; well posed, every fit converges) and SADDLE (two
multiplicative background normalizations of equal width, sigma 0.9; the conditional fits started at theta = (0, 0)
stay on the symmetric line, where the profile has a saddle, not a minimum, at the mu values the limit search visits).
All inputs SYNTHETIC.
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scipy import optimize  # noqa: E402  (oracle; scipy is in the pinned CI set, a missing scipy is an error)
from scipy import stats as sps  # noqa: E402

from core.stats import likelihood_limits as ll  # noqa: E402

CL = 0.95
CONTROL = {"bins": [{"n": 9, "b": 3.0, "s": 2.0}, {"n": 5, "b": 2.0, "s": 1.0}],
           "nuisances": [{"name": "bkg", "kind": "background_norm", "sigma": 0.2}]}
# SADDLE's conditional infimum at the mu values near the limit lies on an open domain boundary (one background factor
# 1 + 0.9 theta -> 0), which Nelder-Mead only approaches: a future shape-limit that converges on SADDLE (status not
# 'failed') is compared with that near-boundary reference, and a mismatch there needs a look at the reference first.
SADDLE = {"bins": [{"n": 29, "b": 21.63, "s": 7.63}],
          "nuisances": [{"name": "bkg_a", "kind": "background_norm", "sigma": 0.9},
                        {"name": "bkg_b", "kind": "background_norm", "sigma": 0.9}]}


def third_party_limit(doc, cl=CL):
    """(mu-hat, asymptotic CLs+b-type upper limit) from scipy alone (module docstring)."""
    bins, nuis = doc["bins"], doc["nuisances"]
    k = len(nuis)

    def nll(x):
        mu, th = x[0], x[1:]
        fs = fb = 1.0
        for t, d in zip(th, nuis):
            f = 1.0 + d["sigma"] * t
            if not f > 0.0:
                return math.inf
            if d["kind"] == "signal_norm":
                fs *= f
            else:
                fb *= f
        total = 0.0
        for bn in bins:
            lam = mu * bn["s"] * fs + bn["b"] * fb
            if not lam > 0.0:
                return math.inf
            total -= float(sps.poisson.logpmf(bn["n"], lam))
        return total - sum(float(sps.norm.logpdf(t)) for t in th)

    def best(f, starts):
        opts = {"xatol": 1e-10, "fatol": 1e-12, "maxiter": 40000, "maxfev": 80000}
        return min((optimize.minimize(f, s, method="Nelder-Mead", options=opts) for s in starts), key=lambda r: r.fun)

    th_starts = [[0.0] * k, [-0.5] * k, [0.5] * k] + ([[-1.0, 0.3], [0.3, -1.0]] if k == 2 else [])
    g = best(lambda x: nll(x) if x[0] >= 0.0 else math.inf, [[m] + t for m in (0.5, 2.0, 5.0) for t in th_starts])
    mu_hat, val = max(float(g.x[0]), 0.0), float(g.fun)

    def q(mu):
        return 0.0 if mu_hat > mu else 2.0 * (float(best(lambda t: nll([mu] + list(t)), th_starts).fun) - val)

    z2 = sps.norm.ppf(cl) ** 2
    hi = mu_hat + 1.0
    while q(hi) < z2:
        hi *= 2.0
    return mu_hat, optimize.brentq(lambda m: q(m) - z2, mu_hat, hi, xtol=1e-9)


class F03LimitOracle(unittest.TestCase):
    def test_reported_limits_match_a_third_party_profile_unless_failed(self):
        """A shape-limit result whose status is not 'failed' has the third-party limit within 1e-3 max(1, limit);
        the well-posed CONTROL must be such a result. Pre-fix, results carried no status, so every one stood as
        reported: SADDLE's limit then came from saddle points taken as conditional minima."""
        reported = 0
        for name, doc in (("CONTROL", CONTROL), ("SADDLE", SADDLE)):
            with self.subTest(model=name):
                r = ll.shape_limit(doc, CL, 0, 1)
                _, ref = third_party_limit(doc)
                if r.get("status") == "failed":
                    self.assertNotEqual(name, "CONTROL", r.get("fit_diagnostics"))
                    continue
                reported += 1
                lim = r["asymptotic_observed_upper_limit"]
                self.assertLess(abs(lim - ref), 1e-3 * max(1.0, ref), (name, lim, ref))
        self.assertGreaterEqual(reported, 1)


if __name__ == "__main__":
    unittest.main()
