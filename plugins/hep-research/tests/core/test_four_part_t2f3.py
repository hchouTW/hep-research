"""T2-F3 (hep-statistics T2 follow-up F3, p-value size and calibration; Part B section 7.1 item 2 read as the size of
a test, plan section T2-F3, user decisions D1-D4 of 2026-12-10): default-tier size tests by exact summation (no toys)
and fast-tier checks of the T2-F3 Slurm study scripts. Every threshold, configuration and seed below was fixed in
this docstring before the module's first run.

Size rule (plan, "Toy-count rules used"; INF-4 nonnested_size reading, C = 1 - alpha): the rejection probability
P(p <= alpha) under H0 is at most alpha + delta, delta = min(0.03, 0.3 alpha), so 0.05 + 0.015 and
0.00135 + 0.000405 (alpha = 0.00135 is the 3 sigma level of the plan). One-sided: a conservative p-value passes. The
sums run over the counts up to mean + 12 sqrt(mean) + 30 (profile-significance: 15 sqrt(mean)); the Poisson mass
beyond is added to every rejection probability (an upper bound, below 1e-15).

li_ma_significance.py (OnOffSignificanceSize):
- Asymptotic p = 1 - Phi(S) of the tool's li_ma_significance(), exact double Poisson sum over (N_on, N_off) with
  N_off ~ Poisson(mu_off), N_on ~ Poisson(alpha_onoff mu_off). Graded where both means are at least the tool's
  asymptotic-counts threshold 10: (alpha_onoff, mu_off) = (1, 10), (1, 100), (0.2, 100), at both levels (6 tests).
  (0.2, 10) has a mean ON count of 2, outside the domain: recorded (printed), no verdict.
- --exact-conditional: P(p <= alpha | N_on + N_off = T) <= alpha for every T up to the summation limit, at both
  alpha_onoff values and both levels (exact binomial sums with SciPy; the tool's exact_conditional_p is checked against
  scipy.stats.binom.sf at the boundary count of every T, relative 1e-9), and the unconditional size <= alpha at all
  four configurations.
- Negative control: the naive known-background form Z = (N_on - alpha_onoff N_off) / sqrt(alpha_onoff N_off) (the
  OFF fluctuation ignored), at (1, 100) and 3 sigma, has a rejection probability above alpha + delta (rejected).
  Li-Ma eq. 5, (N_on - alpha N_off) / sqrt(N_on + alpha^2 N_off), and eq. 9, (N_on - alpha N_off) / sqrt(alpha (N_on +
  N_off)), are recorded at all four configurations with no verdict: at H0 both denominators estimate the variance
  without bias to first order, so their direction is not known in advance (plan deviation, see the T2-F3 record).

likelihood_limits.py profile-significance (ProfileSignificanceSize):
- Half-chi2 asymptotic p = 1 - Phi(sqrt(q0)) with q0 the tool's statistic (_q0, the q0_observed it reports): exact
  sum over n ~ Poisson(b) and an integral over the auxiliary measurement b0 ~ Normal(b, sigma_b) truncated to the
  tool's input range (0, 200] (as the T2-F1 cls-limit coverage truncates at 0). For each n the rejection region is
  b0 < t(n): sqrt(q0) is checked to be non-increasing in b0 on 200 points of (0, n) for every n (a precondition, not
  assumed), t(n) is found by bisection, and the region's probability is a normal-CDF difference. Graded in the
  asymptotic-counts domain (b >= 10): b in {20, 100} x sigma_b / b in {0.1, 0.3} at both levels (8 tests); b = 5
  (below the threshold, where the tool calibrates the asymptotic p-value with its toys) recorded with no verdict; its
  toy p-value is the preregistered study studies/T2-F3/profile_significance_toy_size.
- sigma_b = 0: the exact Poisson p-value p_value_exact_poisson has P(p <= alpha) <= alpha at b in {5, 20, 100} and
  both levels (exact; the tool's value is checked against scipy.stats.poisson.sf at the boundary count, relative 1e-9).
- Negative control: the naive (n - b) / sqrt(b) at b = 5 and 3 sigma: rejection probability above alpha + delta.
- Oracle of q0: the tool's q0 equals an independent profile with scipy.optimize (bounded b >= 0) within 1e-6 at 40
  points (n, b0, sigma_b) drawn from random.Random(202662905).

Study scripts (StudyScripts; A9.6 fast tier, never the acceptance criterion): every study at a small N with a smoke
seed outside the study streams (202662901-202662904, and 202662908 for the crash path; the streams are 202662101-103,
202662201-202, 202662301-302, 202662401-403 of the first preregistrations and 202662501-503, 202662601-602,
202662701-702, 202662801-803 of the replacements):
every key in every chunk, only additive integer counts, two partial runs merge to the one-run counts, the same seed
gives the same counts, and an incomplete merge gives the verdict inconclusive. The verdict rules on hand-made counts
(no study output). Recentering: the T2-F3 copy of the T2-F2 recentering keeps the tool's likelihood (relative 1e-9,
20 random points per card, random.Random(202662906)).
"""
import copy
import importlib.util
import json
import math
import random
import sys
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
sys.path.insert(1, str(SCRIPTS))

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats.poisson_diagnostics import log_poisson_sf  # noqa: E402
import li_ma_significance as lm  # noqa: E402

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:  # pragma: no cover - the declared environment has both
    np = None

STUDIES = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "T2-F3"
LEVELS = (0.05, 0.00135)
PHI = NormalDist()


def bound(alpha):
    return alpha + min(0.03, 0.3 * alpha)


def pmf_list(mean, top):
    return [math.exp(k * math.log(mean) - mean - math.lgamma(k + 1)) for k in range(top + 1)]


def limit(mean, width=12):
    return math.ceil(mean + width * math.sqrt(mean) + 30)


def onoff_rates(a_r, mu_off, pvalue):
    """Exact P(p <= alpha) for alpha in LEVELS over N_off ~ Poisson(mu_off), N_on ~ Poisson(a_r mu_off)."""
    mu_on = a_r * mu_off
    pon, poff = pmf_list(mu_on, limit(mu_on)), pmf_list(mu_off, limit(mu_off))
    outside = max(0.0, 1.0 - math.fsum(pon) * math.fsum(poff))
    acc = {a: [outside] for a in LEVELS}
    for i, wi in enumerate(pon):
        for j, wj in enumerate(poff):
            p = pvalue(i, j, a_r)
            for a in LEVELS:
                if p <= a:
                    acc[a].append(wi * wj)
    return {a: math.fsum(v) for a, v in acc.items()}, outside


def p_onoff_likelihood_ratio(i, j, a_r):
    return lm._sf_normal(lm.li_ma_significance(i, j, a_r)["significance"])


def _p_of(num, den2):
    if den2 <= 0.0:
        return 0.0 if num > 0 else 0.5
    return 1.0 - PHI.cdf(num / math.sqrt(den2))


def p_known_background(i, j, a_r):
    return _p_of(i - a_r * j, a_r * j)


def p_eq5(i, j, a_r):
    return _p_of(i - a_r * j, i + a_r * a_r * j)


def p_eq9(i, j, a_r):
    return _p_of(i - a_r * j, a_r * (i + j))


GRADED_ONOFF = ((1.0, 10.0), (1.0, 100.0), (0.2, 100.0))
RECORDED_ONOFF = ((0.2, 10.0),)


class OnOffSignificanceSize(unittest.TestCase):
    def test_asymptotic_size_in_the_domain(self):
        for a_r, mu_off in GRADED_ONOFF:
            rates, outside = onoff_rates(a_r, mu_off, p_onoff_likelihood_ratio)
            self.assertLess(outside, 1e-15)
            for a in LEVELS:
                print(f"\nli-ma asymptotic alpha_onoff={a_r} mu_off={mu_off} alpha={a}: P(p<=alpha) = {rates[a]:.6g} "
                      f"(bound {bound(a):.6g})")
                with self.subTest(alpha_onoff=a_r, mu_off=mu_off, alpha=a):
                    self.assertLessEqual(rates[a], bound(a))
        for a_r, mu_off in RECORDED_ONOFF:
            rates, _ = onoff_rates(a_r, mu_off, p_onoff_likelihood_ratio)
            print(f"\nli-ma asymptotic alpha_onoff={a_r} mu_off={mu_off} (outside the domain, recorded): "
                  + ", ".join(f"alpha={a}: {rates[a]:.6g}" for a in LEVELS))

    @unittest.skipIf(np is None, "NumPy and SciPy needed")
    def test_exact_conditional_is_super_uniform(self):
        for a_r in (1.0, 0.2):
            pi = a_r / (1.0 + a_r)
            for mu_off in (10.0, 100.0):
                mu_tot = mu_off * (1.0 + a_r)
                top = limit(mu_tot)
                weights = pmf_list(mu_tot, top)
                acc = {a: [max(0.0, 1.0 - math.fsum(weights))] for a in LEVELS}
                for t in range(top + 1):
                    ks = np.arange(t + 1)
                    sf = stats.binom.sf(ks - 1, t, pi)
                    for a in LEVELS:
                        rej = np.nonzero(sf <= a)[0]
                        if rej.size == 0:
                            continue
                        x = int(rej[0])
                        self.assertTrue(np.all(sf[x:] <= a))
                        tool = lm.exact_conditional_p(x, t - x, a_r)
                        self.assertAlmostEqual(tool, float(sf[x]), delta=1e-9 * float(sf[x]))
                        self.assertLessEqual(tool, a)
                        if x > 0:
                            self.assertGreater(lm.exact_conditional_p(x - 1, t - x + 1, a_r), a)
                        cond = float(stats.binom.sf(x - 1, t, pi))
                        with self.subTest(alpha_onoff=a_r, total=t, alpha=a):
                            self.assertLessEqual(cond, a * (1.0 + 1e-12))
                        acc[a].append(weights[t] * cond)
                for a in LEVELS:
                    rate = math.fsum(acc[a])
                    print(f"\nli-ma exact-conditional alpha_onoff={a_r} mu_off={mu_off} alpha={a}: {rate:.6g}")
                    with self.subTest(alpha_onoff=a_r, mu_off=mu_off, alpha=a):
                        self.assertLessEqual(rate, a)

    def test_naive_known_background_form_is_rejected(self):
        rates, _ = onoff_rates(1.0, 100.0, p_known_background)
        print(f"\nli-ma negative control (known-background form) at (1, 100), 3 sigma: {rates[0.00135]:.6g}")
        self.assertGreater(rates[0.00135], bound(0.00135))

    def test_eq5_and_eq9_forms_are_recorded(self):
        for a_r, mu_off in GRADED_ONOFF + RECORDED_ONOFF:
            for name, fn in (("eq5", p_eq5), ("eq9", p_eq9)):
                rates, _ = onoff_rates(a_r, mu_off, fn)
                print(f"\nli-ma {name} alpha_onoff={a_r} mu_off={mu_off} (recorded): "
                      + ", ".join(f"alpha={a}: {rates[a]:.6g}" for a in LEVELS))
                for a in LEVELS:
                    self.assertTrue(0.0 <= rates[a] <= 1.0)


def truncated_mass(b, sig, lo, hi):
    return PHI.cdf((hi - b) / sig) - PHI.cdf((lo - b) / sig)


B_MAX = 200.0   # the tool's input range of b (likelihood_limits._inputs1)


def asymptotic_rates(b, r):
    """Exact P(p_half_chi2 <= alpha) for alpha in LEVELS: n ~ Poisson(b), b0 ~ Normal(b, r b) truncated to
    (0, B_MAX]."""
    sig = r * b
    norm = truncated_mass(b, sig, 0.0, B_MAX)
    top = limit(b, 15)
    weights = pmf_list(b, top)
    acc = {a: [max(0.0, 1.0 - math.fsum(weights))] for a in LEVELS}
    for n in range(1, top + 1):
        grid = [n * (k + 0.5) / 200.0 for k in range(200)]
        roots = [math.sqrt(ll._q0(n, x, sig)) for x in grid]
        if any(v2 > v1 + 1e-9 for v1, v2 in zip(roots, roots[1:])):
            raise AssertionError(f"sqrt(q0) not monotone in b0 at n = {n}, b = {b}, sigma_b = {sig}")
        for a in LEVELS:
            z = PHI.inv_cdf(1.0 - a)
            lo, hi = 1e-12, float(n)
            if math.sqrt(ll._q0(n, lo, sig)) < z:
                continue
            for _ in range(200):
                mid = 0.5 * (lo + hi)
                if math.sqrt(ll._q0(n, mid, sig)) >= z:
                    lo = mid
                else:
                    hi = mid
            acc[a].append(weights[n] * truncated_mass(b, sig, 0.0, min(lo, B_MAX)) / norm)
    return {a: math.fsum(v) for a, v in acc.items()}


class ProfileSignificanceSize(unittest.TestCase):
    def test_half_chi2_size_in_the_domain(self):
        for b in (20.0, 100.0):
            for r in (0.1, 0.3):
                rates = asymptotic_rates(b, r)
                for a in LEVELS:
                    print(f"\nprofile-significance half-chi2 b={b} sigma_b/b={r} alpha={a}: {rates[a]:.6g} "
                          f"(bound {bound(a):.6g})")
                    with self.subTest(b=b, r=r, alpha=a):
                        self.assertLessEqual(rates[a], bound(a))
        for r in (0.1, 0.3):
            rates = asymptotic_rates(5.0, r)
            print(f"\nprofile-significance half-chi2 b=5 sigma_b/b={r} (below the asymptotic-counts threshold, "
                  "recorded): " + ", ".join(f"alpha={a}: {rates[a]:.6g}" for a in LEVELS))

    @unittest.skipIf(np is None, "NumPy and SciPy needed")
    def test_exact_poisson_p_is_super_uniform(self):
        for b in (5.0, 20.0, 100.0):
            for a in LEVELS:
                n = 0
                while math.exp(log_poisson_sf(n, b)) > a:
                    n += 1
                rate = math.exp(log_poisson_sf(n, b))
                tool = ll.profile_significance(n, b, 0.0, 100, 1)["p_value_exact_poisson"]
                self.assertAlmostEqual(tool, float(stats.poisson.sf(n - 1, b)), delta=1e-9 * tool)
                self.assertGreater(ll.profile_significance(n - 1, b, 0.0, 100, 1)["p_value_exact_poisson"], a)
                print(f"\nprofile-significance exact Poisson b={b} alpha={a}: n* = {n}, P(p<=alpha) = {rate:.6g}")
                with self.subTest(b=b, alpha=a):
                    self.assertLessEqual(rate, a)

    def test_naive_form_is_rejected(self):
        b, a = 5.0, 0.00135
        n = math.ceil(b + PHI.inv_cdf(1.0 - a) * math.sqrt(b))
        rate = math.exp(log_poisson_sf(n, b))
        print(f"\nprofile-significance negative control (n - b)/sqrt(b) at b=5, 3 sigma: {rate:.6g}")
        self.assertGreater(rate, bound(a))

    @unittest.skipIf(np is None, "NumPy and SciPy needed")
    def test_q0_against_an_independent_profile(self):
        rng = random.Random(202662905)
        for _ in range(40):
            b0 = rng.uniform(1.0, 60.0)
            sig = b0 * rng.uniform(0.05, 0.5)
            n = rng.randint(0, int(2 * b0 + 10))

            def nll(s, bb):
                mu = s + bb
                return mu - (n * math.log(mu) if n > 0 else 0.0) + (bb - b0) ** 2 / (2 * sig * sig)
            cond = optimize.minimize_scalar(lambda bb: nll(0.0, bb), bounds=(1e-12, b0 + 20 * sig + n + 10),
                                            method="bounded", options={"xatol": 1e-12})
            best = optimize.minimize(lambda v: nll(max(v[0], 0.0), max(v[1], 1e-12)), [max(n - b0, 0.0), b0],
                                     method="Nelder-Mead", options={"xatol": 1e-10, "fatol": 1e-12, "maxiter": 20000})
            q0 = max(0.0, 2.0 * (cond.fun - min(best.fun, cond.fun)))
            with self.subTest(n=n, b0=b0, sig=sig):
                self.assertAlmostEqual(ll._q0(n, b0, sig), q0, delta=1e-6 * max(1.0, q0))


def load(name):
    spec = importlib.util.spec_from_file_location(f"t2f3_{name}", STUDIES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prereg(name):
    return json.loads((STUDIES / f"{name}.prereg.json").read_text(encoding="utf-8"))


def model_of(doc):
    bins, nuis, chol = ll._load_shape(doc)
    return ll._ShapeModel(bins, nuis, chol)


@unittest.skipUnless(STUDIES.is_dir(), "development records are absent (installed package)")
class Recentering(unittest.TestCase):
    def test_recentered_card_has_the_same_likelihood(self):
        common = load("size_study_common")
        rng = random.Random(202662906)
        for name in ("shape_significance_asymptotic_size2", "shape_significance_toy_size2"):
            for card in prereg(name)["models"]:
                doc = card["doc"]
                k = len(doc["nuisances"])
                for _ in range(20):
                    counts = [rng.randint(0, 40) for _ in doc["bins"]]
                    aux = [rng.gauss(0.0, 1.0) for _ in range(k)]
                    theta = [rng.gauss(0.0, 0.7) for _ in range(k)]
                    mu = rng.uniform(0.0, 4.0)
                    want = model_of(copy.deepcopy(doc)).nll(mu, [t + a for t, a in zip(theta, aux)], counts, aux)
                    got = model_of(common.recentered(doc, counts, aux)).nll(mu, theta, counts, [0.0] * k)
                    with self.subTest(model=card["name"], mu=mu):
                        self.assertAlmostEqual(got, want, delta=1e-9 * max(1.0, abs(want)))


@unittest.skipUnless(STUDIES.is_dir(), "development records are absent (installed package)")
class StudyScripts(unittest.TestCase):
    def small(self, name, per, seed, **extra):
        p = prereg(name + "2")   # the replacement preregistrations (2026-12-13) are the ones run
        p.update(seed=seed, toys_per_configuration=per, items=per * len(p["configurations"]), **extra)
        return p

    def check(self, name, p):
        study = load(name)
        whole = study.run(p, 0, p["items"])
        cut = p["items"] // 2
        parts = [study.run(p, 0, cut), study.run(p, cut, p["items"])]
        self.assertEqual(set(parts[0]), set(whole))
        self.assertEqual(set(parts[1]), set(whole))
        self.assertEqual({k: parts[0][k] + parts[1][k] for k in whole}, whole)
        self.assertEqual(study.run(p, 0, cut), parts[0])
        for key in whole:
            self.assertFalse(any(w in key for w in ("seed", "mean", "median")), key)
            self.assertIsInstance(whole[key], int)
        self.assertEqual(sum(whole[f"{c['name']}_toys"] for c in p["configurations"]), p["items"])
        # every smoke run is a real run of the tool (ok, with a p-value), not a refused input
        self.assertEqual(sum(whole[f"{c['name']}_ok"] for c in p["configurations"]), p["items"])
        self.assertEqual(sum(whole[f"{c['name']}_p_missing"] for c in p["configurations"]), 0)
        self.assertEqual(study.verdict(p, parts[0])["verdict"], "inconclusive")

    def test_profile_significance_script(self):
        self.check("profile_significance_toy_size",
                   self.small("profile_significance_toy_size", 2, 202662901, tool_arguments=["--toys", "100"]))

    def test_shape_asymptotic_script(self):
        self.check("shape_significance_asymptotic_size", self.small("shape_significance_asymptotic_size", 2, 202662902))

    def test_shape_toy_script(self):
        self.check("shape_significance_toy_size",
                   self.small("shape_significance_toy_size", 2, 202662903, tool_arguments=["--toys", "100"]))

    @unittest.skipIf(np is None, "NumPy and SciPy needed")
    def test_gof_script(self):
        self.check("gof_size", self.small("gof_size", 2, 202662904, tool_arguments=["--toys", "49"]))

    def test_a_tool_crash_is_a_counted_failed_run(self):
        """Harness fix of 2026-12-13 (job 8374406: an OverflowError inside shape-significance ended three chunks): a
        tool exception is caught per run and tallied as failed with no p-value (a rejection at every level) and as
        crashed_<type>; the other runs of the chunk are still counted. Smoke seed 202662908, 2 runs per card, the
        first call of the tool made to raise, --toys 100."""
        common = load("size_study_common")
        self.assertEqual(common.run_main(lambda argv: 1 / 0, []), (1, {"crashed": "ZeroDivisionError"}))
        p = self.small("shape_significance_toy_size", 2, 202662908, tool_arguments=["--toys", "100"])
        real, calls = common.ll.main, []

        def flaky(argv):
            calls.append(argv)
            if len(calls) == 1:
                raise OverflowError("math range error")
            return real(argv)
        common.ll.main = flaky
        try:
            out = common.run_shape_toys(p, 0, p["items"])
        finally:
            common.ll.main = real
        self.assertEqual(len(calls), 4)
        self.assertEqual((out["S_crashed"], out["S_crashed_OverflowError"], out["S_crashed_other"]), (1, 1, 0))
        self.assertEqual((out["S_failed"], out["S_p_missing"], out["S_reject_a05"] >= 1), (1, 1, True))
        self.assertEqual((out["S_ok"], out["F_ok"], out["F_p_missing"]), (1, 2, 0))
        self.assertEqual((out["S_toys"], out["F_toys"], out["F_crashed"]), (2, 2, 0))
        row = common.verdict(p, out)["rows"][0]
        self.assertEqual((row["outcomes"]["crashed"], row["outcomes"]["crashed_OverflowError"]), (1, 1))

    def test_verdict_rules_on_hand_made_counts(self):
        common = load("size_study_common")
        p = {"study": "x", "m": 9, "size_rule": "size", "toys_per_configuration": 1000, "alphas": [0.05],
             "configurations": [{"name": "c"}]}
        self.assertEqual(common.verdict(p, {"c_toys": 1000, "c_reject_a05": 64})["verdict"], "pass")
        self.assertEqual(common.verdict(p, {"c_toys": 1000, "c_reject_a05": 66})["verdict"], "fail")
        self.assertEqual(common.verdict(p, {"c_toys": 999, "c_reject_a05": 0})["verdict"], "inconclusive")
        p["size_rule"] = "tst1-one-sided"
        tol = common.binomial_tolerance(0.05, 9, 1000)
        self.assertEqual(common.verdict(p, {"c_toys": 1000, "c_reject_a05": math.floor(1000 * (0.05 + tol))}
                                        )["verdict"], "pass")
        self.assertEqual(common.verdict(p, {"c_toys": 1000, "c_reject_a05": math.floor(1000 * (0.05 + tol)) + 1}
                                        )["verdict"], "fail")
        self.assertEqual(common.size_toy_count(0.00135, 6), 47107)
        self.assertEqual(common.size_toy_count(0.01, 9), 7093)
        self.assertEqual(common.size_toy_count(0.05, 6), 1210)


if __name__ == "__main__":
    unittest.main()
