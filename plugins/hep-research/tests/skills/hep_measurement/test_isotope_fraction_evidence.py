"""ISOTOPE-FRACTION-TRAPPED-START and ISOTOPE-FRACTION-BOUNDARY-HESSIAN-ERROR (S1): isotope_fraction.py fit_bin must
return the maximum of the Barlow-Beeston likelihood, and an uncertainty that describes the fraction when it sits at 0
or 1 or the isotope templates nearly coincide.

SYNTHETIC inputs. TRAPPED: the four toys of tests/core/test_stats_bb_fit_maximum.py read as two isotopes. INTERVAL:
two templates of the same isotope mass that differ only by their MC statistics (NEAR_IDENTICAL, frozen from
isotope_fraction.build_templates), and data of pure A with well-separated templates. DISJOINT: pure A, the two isotopes
in different bins.

Oracles; none imports isotope_fraction.py or core/stats/template_fit.py, and each has its own likelihood:
- third party (scipy): scipy.stats.poisson.logpmf over the data and the MC template counts, every yield and nuisance
  free, minimized by scipy.optimize.minimize L-BFGS-B. For the maximum it is scipy_rate of
  tests/skills/hep_detector/test_f_s12_chargeconf_template_maximum.py; for the interval (scipy_interval here) the
  fraction is fixed, the rest minimized, and each end found by scipy.optimize.brentq where 2 Delta ln L = 1;
- profile scan of the same file (PDG Statistics eqs. 40.40, 40.41, 40.9, 40.78), by exact coordinate descent;
- general result: at the maximum no point has a larger likelihood (PDG sec. 40.2.2, eq. 40.9);
- analytic (closed_form_lower_end): with the isotopes in different bins and no data in B's bins, the profile
  likelihood of the fraction has a closed form. With n data and a MC counts in A's bins, b MC counts in B's bins,
  s = y_A / G_A and t = y_B / G_B = s k, k = (1 - f) G_A / (f G_B), minimizing over the true template contents gives
      -ln L = (n + a) ln(1 + s) - n ln s + b ln(1 + s k) + const,
  and d/ds = 0 is k (a + b) s^2 + (a + k (b - n)) s - n = 0, whose positive root is the minimum.
Properties: a permutation of the bins, and the order in which the isotopes are named, change nothing.
Negative controls: the code before each fix (one Barlow-Beeston fit from the naive point; the Hessian error kept at a
boundary), emulated here, is rejected by the oracles.

Tolerances (fixed before the first comparison). TRAPPED: those of test_stats_bb_fit_maximum.py, for the reasons given
there. INTERVAL_TOL: each end within 2 % of the oracle's interval width; the tool locates an end to 1e-5 in the
fraction, at most 0.5 % of the widths used here.
"""
import importlib.util
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
ISOTOPE = ROOT / "skills" / "hep-measurement" / "scripts" / "isotope_fraction.py"
ORACLE_FILE = ROOT / "tests" / "skills" / "hep_detector" / "test_f_s12_chargeconf_template_maximum.py"

try:
    import numpy as np
    from scipy import optimize, stats
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover - scipy is a core requirement
    HAVE_SCIPY = False


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


O = _load("isotope_evidence_oracle", ORACLE_FILE)
iso = _load("isotope_fraction_evidence", ISOTOPE)

TRAPPED = [(5e5, 1e-2, 4), (1e6, 1e-2, 1), (1e6, 5e-2, 1), (1e6, 5e-2, 4)]   # (events, injected fraction, seed)
TRAPPED_TOL = {"sigma": 0.35, "dnll": 0.12}
PERM = [5, 2, 7, 0, 3, 6, 1, 4]
INTERVAL_TOL = 0.02

# the 8.39 GeV templates and data of tests/core/test_fault_injection.py _isotope_degenerate, bin 1
NEAR_IDENTICAL = ([0, 0, 0, 0, 1, 9, 76, 3530, 13275, 3029, 72, 7, 1, 0, 0],
                  [0, 0, 0, 1, 1, 14, 67, 3518, 13231, 3081, 83, 4, 0, 0, 0],
                  [0, 0, 1, 0, 1, 11, 68, 3442, 13467, 2927, 77, 4, 0, 2, 0], 20000, 20000)
_P, _Q = [200, 100, 30, 5, 1, 1], [1, 1, 5, 30, 100, 200]
INTERVAL = {"near-identical templates": NEAR_IDENTICAL, "pure A": (_P, _P, _Q, 1000, 1000)}
# (data, A counts, B counts, generated A, generated B); A in the first three bins, B in the last three
DISJOINT = {"220 events": ([40, 120, 60, 0, 0, 0], [100, 300, 150, 0, 0, 0], [0, 0, 0, 150, 300, 100], 1100, 1100),
            "25 events": ([5, 12, 8, 0, 0, 0], [100, 300, 150, 0, 0, 0], [0, 0, 0, 150, 300, 100], 1100, 1100),
            "few MC events": ([10, 30, 20, 0, 0, 0], [10, 30, 15, 0, 0, 0], [0, 0, 0, 4, 9, 3], 110, 40)}


def fit(case, order=("A", "B")):
    d, a, b, ga, gb = case
    t, g = {"A": a, "B": b}, {"A": ga, "B": gb}
    return iso.fit_bin([float(x) for x in d], {n: t[n] for n in order}, {n: g[n] for n in order}, {})


def reported_interval(result, name="A"):
    """The 68% interval a reader takes from the output: the profile interval, or value +- error where there is none
    (the only form before the fix), cut to [0, 1]; None without an uncertainty."""
    fr = result["fractions"][name]
    if "profile_interval_68" in fr:
        return tuple(fr["profile_interval_68"])
    if fr["value"] is None or fr["error"] is None:
        return None
    return max(0.0, fr["value"] - fr["error"]), min(1.0, fr["value"] + fr["error"])


def scipy_interval(case):
    """(lower, upper) end of the fraction of A where 2 Delta ln L = 1, every other parameter free."""
    d, a, b, ga, gb = case
    d, m, gen = np.array(d, float), np.array([a, b], float), np.array([ga, gb], float)
    nb = len(d)

    def profile(f):
        share = np.array([f, 1.0 - f]) / gen

        def fun(x):
            nuis = np.exp(x[1:]).reshape(2, nb)
            part = math.exp(x[0]) * share[:, None] * nuis
            nu = part.sum(0)
            val = -(stats.poisson.logpmf(d, nu).sum() + stats.poisson.logpmf(m, nuis).sum())
            w = 1.0 - d / nu
            return val, np.concatenate([[(part * w).sum()], (part * w + nuis - m).ravel()])
        total = d.sum() / (share * m.sum(1)).sum()
        return min(optimize.minimize(fun, np.concatenate([[math.log(k * total)], np.log(np.maximum(m, 0.5)).ravel()]),
                                     jac=True, method="L-BFGS-B", bounds=[(None, None)] + [(-40, None)] * (2 * nb),
                                     options={"maxiter": 20000, "maxfun": 20000, "ftol": 1e-15, "gtol": 1e-8,
                                              "maxcor": 40}).fun for k in (1.0, 0.7))
    grid = [k / 20 for k in range(21)]
    vals = [profile(f) for f in grid]
    k = min(range(21), key=lambda i: vals[i])
    lo, hi = grid[max(k - 1, 0)], grid[min(k + 1, 20)]
    inner = optimize.minimize_scalar(profile, bounds=(lo, hi), method="bounded", options={"xatol": 1e-7})
    f_hat, best = min(((inner.x, inner.fun), (grid[k], vals[k])), key=lambda p: p[1])

    def end(edge):
        def excess(f):
            return 2.0 * (profile(f) - best) - 1.0
        return edge if excess(edge) < 0 else optimize.brentq(excess, edge, f_hat, xtol=1e-7)
    return end(0.0), end(1.0)


def closed_form_lower_end(case):
    d, a, b, ga, gb = case
    n, a, b = sum(d), sum(a), sum(b)

    def profile(f):
        k = (1.0 - f) * ga / (f * gb)
        qa, qb = k * (a + b), a + k * (b - n)
        s = 2.0 * n / (qb + math.sqrt(qb * qb + 4.0 * qa * n))   # the positive root, also for k = 0
        return (n + a) * math.log1p(s) - n * math.log(s) + b * math.log1p(s * k)
    lo, hi, best = 1e-6, 1.0, profile(1.0)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if 2.0 * (profile(mid) - best) > 1.0 else (lo, mid)
    return 0.5 * (lo + hi)


def before_trapped_fix(case_doc):
    """fit_bin with one Barlow-Beeston fit from the naive point, as before ISOTOPE-FRACTION-TRAPPED-START's fix."""
    tf = iso.template_fit
    with mock.patch.object(tf, "_fit_bb", lambda d, m, mc, y0: tf._fit_yields_full(d, m, mc, "bb", y0)), \
            mock.patch.object(tf, "_polish", lambda ll, x, data, probs: x, create=True):
        return fit_toy(case_doc)


def before_boundary_fix(case):
    """fit_bin without the profile scan, so that the Hessian error stays, as before the boundary fix."""
    with mock.patch.object(iso, "fraction_identifiability", lambda *a: {"identifiability": {"scans": {}}}):
        return fit(case)


def fit_toy(doc):
    return iso.fit_bin([float(v) for v in doc["data"]], doc["templates"], doc["mc_events"], {})


def rate(yields):
    return yields["wrong"] / (yields["right"] + yields["wrong"])


@unittest.skipUnless(HAVE_SCIPY, "numpy and scipy not installed")
class FractionMaximum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = [O.toy_bin(*case) for case in TRAPPED]
        cls.tool = [fit_toy(doc)["yields"] for doc in cls.docs]
        cls.oracle = [O.oracle_scan(doc) for doc in cls.docs]
        cls.sigma = [0.5 * (o[3] - o[2]) for o in cls.oracle]

    def test_fraction_matches_scipy_explicit_nuisance_fit(self):
        for k, case in enumerate(TRAPPED):
            with self.subTest(case=case):
                self.assertAlmostEqual(rate(self.tool[k]), O.scipy_rate(self.docs[k]),
                                       delta=TRAPPED_TOL["sigma"] * self.sigma[k])

    def test_fraction_matches_profile_scan(self):
        for k, case in enumerate(TRAPPED):
            with self.subTest(case=case):
                self.assertAlmostEqual(rate(self.tool[k]), self.oracle[k][0],
                                       delta=TRAPPED_TOL["sigma"] * self.sigma[k])

    def test_reported_yields_are_the_maximum(self):
        for k, case in enumerate(TRAPPED):
            with self.subTest(case=case):
                self.assertLessEqual(2.0 * (O.nll(self.docs[k], self.tool[k]) - self.oracle[k][1]), TRAPPED_TOL["dnll"])

    def test_fraction_is_invariant_under_a_bin_permutation(self):
        for k, case in enumerate(TRAPPED):
            doc = self.docs[k]
            moved = {"data": [doc["data"][i] for i in PERM], "mc_events": doc["mc_events"],
                     "templates": {n: [row[i] for i in PERM] for n, row in doc["templates"].items()}}
            with self.subTest(case=case):
                self.assertAlmostEqual(rate(fit_toy(moved)["yields"]), rate(self.tool[k]),
                                       delta=TRAPPED_TOL["sigma"] * self.sigma[k])

    def test_negative_control_the_single_start_is_rejected(self):
        for k, case in enumerate(TRAPPED):
            old = before_trapped_fix(self.docs[k])["yields"]
            with self.subTest(case=case):
                self.assertGreater(2.0 * (O.nll(self.docs[k], old) - self.oracle[k][1]), 1.0)
                self.assertGreater(abs(rate(old) - self.oracle[k][0]), self.sigma[k])


@unittest.skipUnless(HAVE_SCIPY, "numpy and scipy not installed")
class FractionInterval(unittest.TestCase):
    def assert_interval(self, result, expected):
        got = reported_interval(result)
        self.assertIsNotNone(got, result["fractions"])
        for g, e in zip(got, expected):
            self.assertAlmostEqual(g, e, delta=INTERVAL_TOL * (expected[1] - expected[0]), msg=(got, expected))

    def test_interval_matches_scipy_explicit_nuisance_profile(self):
        for name, case in INTERVAL.items():
            with self.subTest(case=name):
                self.assert_interval(fit(case), scipy_interval(case))

    def test_interval_matches_the_closed_form_for_disjoint_isotopes(self):
        for name, case in DISJOINT.items():
            with self.subTest(case=name):
                self.assert_interval(fit(case), (closed_form_lower_end(case), 1.0))

    def test_the_two_interval_oracles_agree(self):
        case = DISJOINT["few MC events"]
        lo, hi = scipy_interval(case)
        self.assertAlmostEqual(lo, closed_form_lower_end(case), delta=1e-5)
        self.assertEqual(hi, 1.0)

    def test_interval_is_invariant_under_the_order_of_the_isotopes(self):
        for name, case in {**INTERVAL, **DISJOINT}.items():
            one, two = fit(case), fit(case, ("B", "A"))
            for isotope in ("A", "B"):
                with self.subTest(case=name, isotope=isotope):
                    p, q = reported_interval(one, isotope), reported_interval(two, isotope)
                    for x, y in zip(p, q):
                        self.assertAlmostEqual(x, y, delta=INTERVAL_TOL * (p[1] - p[0]))

    def test_negative_control_the_hessian_error_is_rejected(self):
        oracles = {name: scipy_interval(case) for name, case in INTERVAL.items()}
        oracles.update({name: (closed_form_lower_end(case), 1.0) for name, case in DISJOINT.items()})
        for name, case in {**INTERVAL, **DISJOINT}.items():
            with self.subTest(case=name), self.assertRaises(AssertionError):
                self.assert_interval(before_boundary_fix(case), oracles[name])


if __name__ == "__main__":
    unittest.main()
