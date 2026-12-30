"""STATS-BB-FIT-TRAPPED-START (S1): core/stats/template_fit.py bb_fit must return the maximum of the full
Barlow-Beeston likelihood, not the point where a fit started from a trapped naive fit stopped, at 5e5 and 1e6 events.

SYNTHETIC inputs: the discriminant shapes and toy recipe of tests/skills/hep_detector/test_charge_confusion_rate.py
(through the CHK-AT-08-01 oracle module below: RIGHT, WRONG, MC generated count twice the template sum, seed formula
seed * 1000 + int(rate * 1e4) + int(events)). CASES are the four toys of the H-SIMCAL-MIG Q4 reproducer that the
pre-fix bb_fit left off the maximum with status ok, one per (events, rate) class that had any: (5e5, 1e-2, 4),
(1e6, 1e-2, 1), (1e6, 5e-2, 1) and (1e6, 5e-2, 4).

Oracles: the ones of tests/skills/hep_detector/test_f_s12_chargeconf_template_maximum.py (CHARGECONF-TEMPLATE-
MAXIMUM, written for charge_confusion_rate.py before this fix), loaded from that file; neither imports
core/stats/template_fit.py:
- profile scan (basis locator, PDG Statistics eqs. 40.40, 40.41, 40.9, 40.78): the joint Poisson likelihood of data and
  MC template counts with one nuisance per bin and template, nuisances profiled per bin by exact cyclic coordinate
  descent, total yield by golden section, the rate on 1e-5..1 in eighth decades then golden section;
- third-party (scipy): scipy.stats.poisson.logpmf over data and MC counts with every yield and nuisance free (log
  parameters), minimized by scipy.optimize.minimize L-BFGS-B from three interior starts, the deepest kept;
- general result: at the MLE no point has a larger likelihood, so bb_fit's yields, put into the oracle likelihood,
  are within TOL["dnll"] of the oracle maximum (PDG sec. 40.2.2, eq. 40.9).
Property: the result is invariant under a common permutation of the bins (the likelihood is a sum over bins).
Negative control: the pre-fix sequence (naive fit, then one Barlow-Beeston fit from it, as bb_fit did before the fix)
emulated with core.stats.template_fit, rejected by the oracle.

Tolerances (fixed before the first run). The fix keeps the naive-start fit unless another start is higher by more than
BB_START_MARGIN = 0.05 in ln L, so by design bb_fit may stop up to 2 Delta ln L = 0.1 below the maximum, plus the
Nelder-Mead stopping spread (about 1e-10 (1 + |ln L|) ~ 1e-3 in ln L at |ln L| ~ 1e6-1e7, 2e-3 in 2 Delta ln L):
TOL["dnll"] = 0.12. In the quadratic approximation a 2 Delta ln L loss of 0.12 moves the rate by at most
sqrt(0.12) = 0.35 sigma of the oracle's 68% half-width: TOL["rate_sigma"] = 0.35. The pre-fix bb_fit is off by
2 Delta ln L = 11.8 to 297 and by 4.6 to 34 sigma of the rate on these toys (reproducer), far outside both.
"""
import copy
import importlib.util
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ORACLE_FILE = ROOT / "tests" / "skills" / "hep_detector" / "test_f_s12_chargeconf_template_maximum.py"

_spec = importlib.util.spec_from_file_location("bb_fit_maximum_oracle", ORACLE_FILE)
O = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(O)

CASES = [(5e5, 1e-2, 4), (1e6, 1e-2, 1), (1e6, 5e-2, 1), (1e6, 5e-2, 4)]   # (events, injected rate, seed)
TOL = {"rate_sigma": 0.35, "dnll": 0.12}
PERM = [5, 2, 7, 0, 3, 6, 1, 4]


def bb_yields(doc):
    from core.stats import template_fit as T
    bb = T.bb_fit(copy.deepcopy(doc))["barlow_beeston"]
    return {n: bb[n]["yield"] for n in ("right", "wrong")}


def rate(y):
    return y["wrong"] / (y["right"] + y["wrong"])


class BbFitMaximum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = [O.toy_bin(*case) for case in CASES]
        cls.tool = [bb_yields(doc) for doc in cls.docs]
        cls.oracle = [O.oracle_scan(doc) for doc in cls.docs]

    def sigma(self, k):
        return 0.5 * (self.oracle[k][3] - self.oracle[k][2])

    def test_rate_matches_profile_scan(self):
        for k, case in enumerate(CASES):
            with self.subTest(case=case):
                self.assertLessEqual(abs(rate(self.tool[k]) - self.oracle[k][0]), TOL["rate_sigma"] * self.sigma(k),
                                     (rate(self.tool[k]), self.oracle[k][0], self.sigma(k)))

    @unittest.skipUnless(O.HAVE_SCIPY, "scipy not installed")
    def test_rate_matches_scipy_explicit_nuisance_fit(self):
        for k, case in enumerate(CASES):
            with self.subTest(case=case):
                expected = O.scipy_rate(self.docs[k])
                self.assertLessEqual(abs(rate(self.tool[k]) - expected), TOL["rate_sigma"] * self.sigma(k),
                                     (rate(self.tool[k]), expected, self.sigma(k)))

    def test_reported_yields_are_the_maximum(self):
        for k, case in enumerate(CASES):
            with self.subTest(case=case):
                gap = 2.0 * (O.nll(self.docs[k], self.tool[k]) - self.oracle[k][1])
                self.assertLessEqual(gap, TOL["dnll"], gap)

    def test_property_bin_permutation_invariance(self):
        for k, case in enumerate(CASES):
            doc = self.docs[k]
            perm = {"data": [doc["data"][i] for i in PERM],
                    "templates": {n: [doc["templates"][n][i] for i in PERM] for n in ("right", "wrong")},
                    "mc_events": dict(doc["mc_events"])}
            with self.subTest(case=case):
                self.assertLessEqual(abs(rate(bb_yields(perm)) - rate(self.tool[k])), TOL["rate_sigma"] * self.sigma(k))

    def test_negative_control_pre_fix_start_is_rejected(self):
        """The pre-fix bb_fit (naive fit, then one Barlow-Beeston fit started there) stops below the maximum on every
        case; the oracle must see it (2 Delta ln L > 1 and the rate off by more than one sigma)."""
        from core.stats import template_fit as T
        for k, case in enumerate(CASES):
            names, counts, m, mc = T._load(copy.deepcopy(self.docs[k]))
            with mock.patch.object(T, "_polish", lambda ll, x, *rest: x, create=True):     # added later
                yn = T._fit_yields_full(counts, m, mc, "naive")[0]
                pre = dict(zip(names, T._fit_yields_full(counts, m, mc, "bb", yn)[0]))
            with self.subTest(case=case):
                self.assertGreater(2.0 * (O.nll(self.docs[k], pre) - self.oracle[k][1]), 1.0)
                self.assertGreater(abs(rate(pre) - self.oracle[k][0]), self.sigma(k))
                self.assertTrue(math.isfinite(rate(pre)))


if __name__ == "__main__":
    unittest.main()
