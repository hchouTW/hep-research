"""hep-statistics audit T20: weighted and signed-weight Monte Carlo templates. SYNTHETIC.

The effective-count Barlow-Beeston likelihood of template_fit.py treats sumw^2/sumw2 as Poisson counts, valid for
positive weights only: a template declared signed, with a negative bin sum (a negative-weight component split into its
own template) or with sumw2 > sumw^2 (which only signed weights produce) is refused. For signed-weight MC the Gaussian
MC-statistics term of shape-limit (mc_stat = sqrt(sumw2), Barlow-Beeston-lite) is validated against the known truth:
background MC with 20% negative weights is drawn event by event, the 68.27% two-sided profile-likelihood interval of mu
covers mu_true at nominal with the term, and undercovers without it (the negative baseline). Criteria fixed before
the run: |coverage - 0.6827| <= 4 standard errors; the baseline below by more than 4 standard errors.

Independent evidence for the refusal (BAYES-T24-WBB). The effective-count likelihood is the scaled Poisson
approximation (SPD) of the compound Poisson sum of weights, defined for positive weights w > 0 (Bohm and Zech, NIM A
748 (2014) 1, arXiv:1309.1287v1, p. 3; eqs. (12), (14), p. 5); for positive weights the SPD skewness never exceeds the
true one (eq. (19), p. 6; the Appendix, pp. 13-14, derives (sum w^2)^2 <= sum w^3 sum w from Hoelder's inequality).
That positive weights give sumw2 <= sumw^2 is elementary, not from the source: (sum w)^2 - sum w^2 is twice the sum of
the non-negative cross terms w_i w_j. PublishedScaledPoisson checks the transcription of eqs. (15)-(18) against the
source's Table 1 (p. 8, printed values), shows eq. (19) fails for signed weights, and asserts the located rule w > 0
on the loader; ExactSignedSum (supporting, not an oracle of the verdict) takes the exact distribution of a +-W0 weight
sum from scipy.stats (Skellam and Poisson) and shows the sums the fix refuses have a non-zero probability for signed
Monte Carlo (its expected verdicts come from the in-test witness, the same criterion as the fix); ExhaustiveWeightMultisets enumerates every
multiset of 1 to 5 weights from {-2, -1, -1/2, 1/2, 1, 2, 3} in one bin. RefusalInvariants: random positive templates
are never refused, and the verdict does not change when every weight is scaled. The negative control emulates the
pre-fix rule (non-negative sums, sumw2 positive where sumw is) inside the test. Tolerances fixed before the first run:
Table 1 prints the moments to 0.001 from 10^6 simulated experiments, so the closed forms must agree to 0.002 (its
lambda~ column is not compared, see PublishedScaledPoisson); probabilities from scipy to 1e-12 against their own sums."""
import itertools
import math
import random
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import template_fit as tf  # noqa: E402
from core.stats._poisson import ppf  # noqa: E402

B = [40.0, 25.0, 15.0, 8.0]
S = [2.0, 4.0, 6.0, 4.0]
F_NEG, W0, TOYS, NOMINAL = 0.2, 0.5, 600, 0.6827


def signed_template(rng):
    """Per bin: Poisson number of MC events, weight -W0 with probability F_NEG else +W0; E[sumw] = B."""
    sumw, sumw2 = [], []
    for b in B:
        lam = b / ((1 - 2 * F_NEG) * W0)
        k = ppf(rng.random(), lam)
        neg = sum(rng.random() < F_NEG for _ in range(k))
        sumw.append((k - 2 * neg) * W0)
        sumw2.append(k * W0 * W0)
    return sumw, sumw2


def covers(rng, with_mc):
    sumw, sumw2 = signed_template(rng)
    if min(sumw) <= 0:
        return None
    n = [ppf(rng.random(), s + b) for s, b in zip(S, B)]
    bins = [{"n": k, "b": w, "s": s} for k, w, s in zip(n, sumw, S)]
    if with_mc:
        for x, w2 in zip(bins, sumw2):
            x["mc_stat"] = math.sqrt(w2)
    m = ll._ShapeModel(*ll._load_shape({"bins": bins}))
    aux = m.aux_obs()
    mu_hat, _, best = m.glob(m.n, aux)
    t = 2.0 * (m.cond(1.0, m.n, aux)[1] - best)
    if m.log.summary()["observed"]["failed"]:
        return "failed"
    return t <= 1.0


class SignedWeightTemplates(unittest.TestCase):
    def test_effective_count_likelihood_refuses_signed_weights(self):
        rng = random.Random(1)
        sumw, sumw2 = signed_template(rng)
        base = {"data": [42, 30, 20, 11], "templates": {"sig": S}}
        for tmpl, why in (({"sumw": sumw, "sumw2": sumw2, "weights": "signed"}, "not supported"),
                          ({"sumw": [-1.0, 2.0, 3.0, 1.0], "sumw2": [1.0, 4.0, 9.0, 1.0]}, "negative sum"),
                          ({"sumw": [10.0, 5.0, 3.0, 2.0], "sumw2": [150.0, 5.0, 3.0, 2.0]}, "exceeds sumw")):
            with self.assertRaisesRegex(tf.ToyError, why):
                tf.wbb_fit(dict(base, templates={"sig": S, "bkg": tmpl}))
        ok = tf.wbb_fit(dict(base, templates={"sig": S, "bkg": {"sumw": B, "sumw2": [b * 0.5 for b in B]}}))
        self.assertIn(ok["status"], ("ok", "failed"))

    def test_gaussian_mc_term_covers_and_ignoring_it_does_not(self):
        se = math.sqrt(NOMINAL * (1 - NOMINAL) / TOYS)
        result = {}
        for with_mc in (True, False):
            rng = random.Random(2026)
            outcomes = [covers(rng, with_mc) for _ in range(TOYS)]
            self.assertNotIn("failed", outcomes)
            usable = [o for o in outcomes if o is not None]
            self.assertGreater(len(usable), 0.99 * TOYS)              # a non-positive bin sum is rare and counted
            result[with_mc] = sum(usable) / len(usable)
        self.assertLess(abs(result[True] - NOMINAL), 4 * se, result)
        self.assertLess(result[False], NOMINAL - 4 * se, result)


def _refused(sumw, sumw2, weights="positive"):
    """The verdict of the fix's loader on one template bin (the second bin is a fixed positive bin); any ToyError
    counts as a refusal (the parent refused a negative bin sum by its range check)."""
    tmpl = {"sumw": [float(sumw), 1.0], "sumw2": [float(sumw2), 1.0]}
    if weights != "positive":
        tmpl["weights"] = weights
    try:
        tf._load_w({"data": [5, 5], "templates": {"sig": [2.0, 3.0], "bkg": tmpl}})
    except tf.ToyError:
        return True
    return False


def _pre_fix_accepts(sumw, sumw2):
    """Negative control: the pre-fix rule (bb0774f0), sums in range and sumw2 positive exactly where sumw is."""
    return sumw >= 0 and sumw2 >= 0 and (sumw > 0) == (sumw2 > 0)


def _positive_witness(s1, s2):
    """Positive weights with these sums, when any exist: n - 1 equal weights a and one weight b, n = ceil(s1^2/s2).
    Returns the list or None (s1 <= 0, or s2 > s1^2: no positive multiset has these sums)."""
    if s1 <= 0 or s2 <= 0 or s2 > s1 * s1 * (1 + 1e-12):
        return None
    n = max(1, math.ceil(s1 * s1 / s2 - 1e-12))
    if n == 1:
        return [s1]
    disc = max(0.0, (n - 1) ** 2 * s1 * s1 - n * (n - 1) * (s1 * s1 - s2))
    a = ((n - 1) * s1 - math.sqrt(disc)) / (n * (n - 1))
    if a <= 0:
        a = ((n - 1) * s1 + math.sqrt(disc)) / (n * (n - 1))
    b = s1 - (n - 1) * a
    return [a] * (n - 1) + [b] if a > 0 and b > 0 else None


def _spd_moments(lam, ew, ew2, ew3, ew4):
    """Bohm and Zech eqs. (12), (15)-(18): lambda~, gamma1, gamma2 of the compound Poisson sum and of the SPD."""
    lt = lam * ew * ew / ew2
    return (lt, ew3 / (math.sqrt(lam) * ew2 ** 1.5), ew4 / (lam * ew2 * ew2), 1 / math.sqrt(lt), 1 / lt)


class PublishedScaledPoisson(unittest.TestCase):
    """Bohm and Zech 2014 (arXiv:1309.1287v1): Table 1, p. 8 (lambda = 50), printed lambda~, gamma1, gamma2,
    gamma1~, gamma2~; eq. (19), p. 6. These printed values check the closed forms written here (eqs. (15)-(18)), not
    the code under test. Rows with a closed form for the moments: u[a, b] uniform, exp(-w), and weights 1 and 10 with
    probability 0.5 or 0.8 for weight 1. The Nt(1, 1) row is not used: its weight law (a unit normal truncated at 0,
    described as having mean and variance 1, which the truncated law does not) has no closed form here. The p = 0.8
    row was first left out because its printed lambda~ (19.01) differs from eq. (12) (18.85); it was added after the
    V-H-BAYES-WBB-1 review once the lambda~ column was no longer compared (its gamma columns within 0.0014)."""

    TABLE1 = (  # name, E(w), E(w^2), E(w^3), E(w^4), printed lambda~, gamma1, gamma2, gamma1~, gamma2~
        ("u[0,1]", 1 / 2, 1 / 3, 1 / 4, 1 / 5, 37.50, 0.184, 0.036, 0.163, 0.027),
        ("u[1,2]", 3 / 2, 7 / 3, 15 / 4, 31 / 5, 48.21, 0.149, 0.023, 0.144, 0.021),
        ("u[2,3]", 5 / 2, 19 / 3, 65 / 4, 211 / 5, 49.34, 0.144, 0.021, 0.142, 0.020),
        ("exp(-w)", 1.0, 2.0, 6.0, 24.0, 25.00, 0.300, 0.120, 0.200, 0.040),
        ("1 (p=0.5), 10", 5.5, 50.5, 500.5, 5000.5, 29.94, 0.197, 0.039, 0.182, 0.033),
        ("1 (p=0.8), 10", 2.8, 20.8, 200.8, 2000.8, 19.01, 0.299, 0.092, 0.229, 0.052),
    )

    def test_table1_reproduced_and_signed_weights_break_eq19_and_are_refused(self):
        for name, ew, ew2, ew3, ew4, *printed in self.TABLE1:
            got = _spd_moments(50.0, ew, ew2, ew3, ew4)
            # the printed lambda~ column is not compared: the first run (tolerance 0.01) failed on the p = 0.5 row,
            # printed 29.94 against eq. (12) 29.95 (0.0105); the column is further from eq. (12) in rows not compared
            # then (p = 0.8: 19.01 against 18.85, 0.164; Nt(1, 1): 36.48 against 36.24, 0.243). It was dropped, not
            # widened; the gamma columns are compared below at the fixed 0.002
            for g, p in zip(got[1:], printed[1:]):
                self.assertLess(abs(g - p), 0.002, (name, got, printed))
            self.assertGreaterEqual(printed[1] / printed[3], 1.0, name)          # eq. (19) as printed: gamma1 >= gamma1~
            self.assertGreaterEqual(ew3 * ew / ew2 ** 2, 1.0, name)
        # signed weights +-W0, a fraction f negative: E(w^k) = W0^k for even k, (1 - 2f) W0^k for odd k, so the ratio
        # of eq. (19) is (1 - 2f)^2 < 1: the source's guarantee, proved for non-negative terms, fails
        for f in (0.05, F_NEG, 0.4):
            ratio = ((1 - 2 * f) * W0 ** 3) * ((1 - 2 * f) * W0) / W0 ** 4
            self.assertLess(ratio, 1.0, f)
        # the fix's verdict: a declared signed template is refused even when its sums look positive, and a bin with
        # sumw2 > sumw^2 (lambda~ < 1 event for a single observed sum) is refused
        self.assertFalse(_refused(6.0, 9.0))
        self.assertTrue(_refused(6.0, 9.0, weights="signed"))
        self.assertTrue(_refused(2.0, 10.0))


class ExactSignedSum(unittest.TestCase):
    """Weights +W0 with Poisson count k+ (mean lam (1 - f)) and -W0 with k- (mean lam f) (Bohm and Zech eq. (10),
    p. 4): sumw = W0 (k+ - k-), sumw2 = W0^2 (k+ + k-). scipy.stats gives the exact law (Skellam for the difference)."""

    CASES = ((3.0, 0.2), (10.0, 0.2), (26.7, 0.2), (5.0, 0.4))

    def setUp(self):
        try:
            from scipy import stats
        except ImportError:  # scipy is a core requirement
            self.fail("scipy is required (requirements-core.txt)")
        self.stats = stats

    def _outcomes(self, lam, f, kmax=80):
        pos, neg = self.stats.poisson(lam * (1 - f)), self.stats.poisson(lam * f)
        for kp in range(kmax):
            for km in range(kmax):
                pr = pos.pmf(kp) * neg.pmf(km)
                if pr > 1e-14 and kp + km > 0:
                    yield kp, km, pr

    def test_refused_sums_have_zero_probability_for_positive_weights_and_not_for_signed(self):
        for lam, f in self.CASES:
            mp, mm = lam * (1 - f), lam * f
            sk = self.stats.skellam(mp, mm)
            p_nonpos = float(sk.cdf(0))                                   # P(sumw <= 0), scipy's Skellam
            self.assertGreater(p_nonpos, 0.0, (lam, f))
            # skewness: the SPD fitted to the first two moments (eqs. (12)-(14)) versus scipy's Skellam skewness
            mean, var, skew = (float(v) for v in sk.stats(moments="mvs"))
            spd_skew = 1.0 / math.sqrt(mean * mean / var)
            self.assertLess(skew, spd_skew, (lam, f))                     # eq. (19) reversed: not a positive-weight sum
            p_refused, p_cs, n_checked = 0.0, 0.0, 0
            for kp, km, pr in self._outcomes(lam, f):
                s1, s2 = W0 * (kp - km), W0 * W0 * (kp + km)
                impossible = _positive_witness(s1, s2) is None and not (s1 == 0 and s2 == 0)
                if s2 > s1 * s1 or s1 <= 0:
                    p_cs += pr
                refused = _refused(s1, s2)
                n_checked += 1
                if refused:
                    p_refused += pr
                    self.assertTrue(impossible, (kp, km))                 # never refuses sums a positive sample gives
                elif impossible:
                    self.fail(f"sums {s1}, {s2} (k+ = {kp}, k- = {km}) have no positive-weight sample but are accepted")
            self.assertGreater(n_checked, 10)
            self.assertGreater(p_refused, 0.0, (lam, f))
            self.assertAlmostEqual(p_refused, p_cs, delta=1e-12)

    def test_negative_control_pre_fix_rule_accepts_sums_no_positive_sample_gives(self):
        lam, f = 10.0, 0.2
        accepted_impossible = 0.0
        for kp, km, pr in self._outcomes(lam, f):
            s1, s2 = W0 * (kp - km), W0 * W0 * (kp + km)
            if _pre_fix_accepts(s1, s2) and _positive_witness(s1, s2) is None:
                accepted_impossible += pr
        self.assertGreater(accepted_impossible, 1e-3)                     # the oracle tells the pre-fix rule apart


class ExhaustiveWeightMultisets(unittest.TestCase):
    """Every multiset of 1 to 5 weights from {-2, -1, -1/2, 1/2, 1, 2, 3} (791 multisets, exact sums): no multiset of
    positive weights is refused; a signed multiset is accepted exactly when a positive-weight sample with the same
    sums exists (constructed and checked here), so its sums cannot betray it; every other signed multiset is refused."""

    WEIGHTS = tuple(Fraction(x) for x in ("-2", "-1", "-1/2", "1/2", "1", "2", "3"))

    def test_every_multiset_refused_exactly_when_no_positive_sample_has_its_sums(self):
        counts = {"positive": 0, "signed_refused": 0, "signed_indistinguishable": 0}
        total = 0
        for size in range(1, 6):
            for ms in itertools.combinations_with_replacement(self.WEIGHTS, size):
                total += 1
                s1, s2 = sum(ms), sum(w * w for w in ms)
                refused = _refused(float(s1), float(s2))
                if all(w > 0 for w in ms):
                    self.assertFalse(refused, ms)
                    self.assertLessEqual(s2, s1 * s1, ms)                 # exact: non-negative cross terms
                    counts["positive"] += 1
                    continue
                wit = _positive_witness(float(s1), float(s2))
                if wit is not None:
                    self.assertTrue(all(w > 0 for w in wit), ms)
                    self.assertAlmostEqual(sum(wit), float(s1), delta=1e-9 * max(1.0, abs(float(s1))))
                    self.assertAlmostEqual(sum(w * w for w in wit), float(s2), delta=1e-9 * max(1.0, float(s2)))
                    self.assertFalse(refused, (ms, wit))
                    counts["signed_indistinguishable"] += 1
                else:
                    self.assertTrue(refused, ms)
                    counts["signed_refused"] += 1
        self.assertEqual(total, 791)
        self.assertGreater(counts["signed_refused"], 0, counts)
        self.assertGreater(counts["signed_indistinguishable"], 0, counts)


class RefusalInvariants(unittest.TestCase):
    """Property checks (invariants, not oracles): seeded positive-weight templates drawn from the weight laws of
    Bohm and Zech Table 1 are never refused; the verdict on any sums is unchanged when every weight is scaled by k > 0
    (sumw by k, sumw2 by k^2)."""

    def test_positive_templates_never_refused_and_verdict_scale_free(self):
        rng = random.Random(20261130)
        laws = (lambda: rng.uniform(0.0, 1.0) or 1e-3, lambda: rng.expovariate(1.0) or 1e-3,
                lambda: 1.0 if rng.random() < 0.5 else 10.0, lambda: 0.37)
        for trial in range(400):
            law = laws[trial % len(laws)]
            n = 1 + rng.randrange(30)
            ws = [law() for _ in range(n)]
            s1, s2 = sum(ws), sum(w * w for w in ws)
            self.assertFalse(_refused(s1, s2), (trial, ws))
        for _ in range(300):
            ws = [rng.choice((-1.0, 1.0)) * rng.uniform(0.1, 3.0) for _ in range(1 + rng.randrange(6))]
            s1, s2 = sum(ws), sum(w * w for w in ws)
            if s1 == 0:
                continue
            base = _refused(s1, s2)
            for k in (0.01, 0.5, 7.0, 1e3):
                self.assertEqual(_refused(k * s1, k * k * s2), base, (ws, k))


if __name__ == "__main__":
    unittest.main()
