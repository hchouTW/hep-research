"""efficiency.py (hep-statistics SEL-1): oracles, exact coverage, negative benchmarks, ledger propagation and
metamorphic relations (spec Part B section 6.6 SEL-1, section 7.1). All inputs SYNTHETIC.

The exact-coverage acceptance follows the pre-registration docs/dev/hep-statistics-plan/studies/SEL-1/
exact-coverage.prereg.json (development record; source repository only): its grid, n set, CL set and delta are read
from that file, and the tool's built-in grid must equal it."""
import contextlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
PREREG = PLUGIN / "docs" / "dev" / "hep-statistics-plan" / "studies" / "SEL-1" / "exact-coverage.prereg.json"

try:
    import numpy as np
    from scipy import integrate, stats
except ImportError:  # pragma: no cover
    np = integrate = stats = None


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(*args):
    cp = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, cwd=str(PLUGIN),
                        timeout=300)
    try:
        out = json.loads(cp.stdout)
    except ValueError:
        out = None
    return cp.returncode, out, cp.stderr


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


@unittest.skipIf(np is None, "NumPy and SciPy needed")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(PLUGIN) not in sys.path:
            sys.path.insert(0, str(PLUGIN))
        cls.e = load(SCRIPT, "efficiency_under_test")
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def write(self, name, doc):
        p = Path(self.tmp.name) / name
        p.write_text(json.dumps(doc))
        return p


class Oracles(Base):
    """Endpoints against their closed forms, written independently here."""

    def wilson_closed(self, k, n, cl):
        z = stats.norm.ppf(0.5 + cl / 2)
        p = k / n
        c = (p + z * z / (2 * n)) / (1 + z * z / n)
        h = z / (1 + z * z / n) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
        return max(0.0, c - h), min(1.0, c + h)

    def test_wilson_unmodified_is_the_score_formula(self):
        for n in (1, 7, 50, 51, 400):
            for k in range(n + 1):
                for cl in (0.6827, 0.95):
                    got = self.e.wilson(k, n, cl, modified=False)
                    want = self.wilson_closed(k, n, cl)
                    self.assertAlmostEqual(got[0], want[0], places=12)
                    self.assertAlmostEqual(got[1], want[1], places=12)

    def test_wilson_matches_hep_detector_private_wilson(self):
        tr = load(PLUGIN / "skills" / "hep-detector" / "scripts" / "transition_radiation.py", "tr_oracle")
        for k, n in ((0, 10), (3, 10), (10, 10), (17, 123)):
            a, b = self.e.wilson(k, n, 0.95, modified=False), tr.wilson(k, n, 0.95)
            self.assertAlmostEqual(a[0], b[0], places=10)
            self.assertAlmostEqual(a[1], b[1], places=10)

    def test_wilson_boundary_modification_closed_form(self):
        for n in (10, 50, 51, 100, 300):
            xs = 2 if n <= 50 else 3
            for cl in (0.6827, 0.95):
                alpha = 1 - cl
                for k in range(n + 1):
                    lo, hi = self.e.wilson(k, n, cl)
                    ulo, uhi = self.wilson_closed(k, n, cl)
                    want_lo = min(ulo, stats.chi2.ppf(alpha, 2 * k) / (2 * n)) if 1 <= k <= xs else ulo
                    want_hi = max(uhi, 1 - stats.chi2.ppf(alpha, 2 * (n - k)) / (2 * n)) if n - xs <= k <= n - 1 else uhi
                    self.assertAlmostEqual(lo, want_lo, places=12, msg=(n, k, cl))
                    self.assertAlmostEqual(hi, want_hi, places=12, msg=(n, k, cl))

    def test_guard_changes_nothing_at_cl_0_85_and_above(self):
        """Step-8 deviation: lo = min(Wilson, chi2 bound), hi = max(Wilson, mirrored bound). At CL 0.90, 0.95, 0.99
        the modified bounds equal the literal Brown-Cai-DasGupta rule for every n <= 1000 and x <= x* (both ends)."""
        for cl in (0.90, 0.95, 0.99):
            alpha = 1 - cl
            for n in range(1, 1001):
                xs = 2 if n <= 50 else 3
                for k in range(1, min(xs, n) + 1):
                    self.assertEqual(self.e.wilson(k, n, cl)[0], float(stats.chi2.ppf(alpha, 2 * k)) / (2 * n), (cl, n, k))
                for k in range(max(n - xs, 0), n):
                    self.assertEqual(self.e.wilson(k, n, cl)[1], 1 - float(stats.chi2.ppf(alpha, 2 * (n - k))) / (2 * n),
                                     (cl, n, k))

    def test_modified_wilson_never_inside_plain_wilson_at_68(self):
        """Regression (step 8): the literal rule narrowed Wilson for x = 2, 3 below about 85% CL."""
        narrowed_literal = 0
        for n in range(1, 1001):
            xs = 2 if n <= 50 else 3
            for k in sorted({*range(0, min(xs, n) + 1), *range(max(n - xs, 0), n + 1)}):
                lo, hi = self.e.wilson(k, n, 0.6827)
                plo, phi = self.e.wilson(k, n, 0.6827, modified=False)
                self.assertLessEqual(lo, plo, (n, k))
                self.assertGreaterEqual(hi, phi, (n, k))
                if 1 <= k <= xs and stats.chi2.ppf(0.3173, 2 * k) / (2 * n) > plo:
                    narrowed_literal += 1
        self.assertGreater(narrowed_literal, 1000)  # the literal rule would have narrowed (1947 cases, review)

    def test_jeffreys_modification_never_narrows(self):
        for cl in (0.5, 0.6827, 0.8, 0.95, 0.99):
            for n in (1, 2, 3, 10, 51, 400):
                for k in range(n + 1):
                    lo, hi = self.e.jeffreys(k, n, cl)
                    plo, phi = self.e.jeffreys(k, n, cl, modified=False)
                    self.assertLessEqual(lo, plo + 1e-15, (cl, n, k))
                    self.assertGreaterEqual(hi, phi - 1e-15, (cl, n, k))

    def test_wilson_overlap_rule_small_n(self):
        """n <= 2 x*: both replacements apply, each to its own bound (the rule declared in the SEL-1 record)."""
        alpha = 0.05
        lo, hi = self.e.wilson(2, 4, 0.95)
        self.assertAlmostEqual(lo, stats.chi2.ppf(alpha, 4) / 8, places=12)
        self.assertAlmostEqual(hi, 1 - stats.chi2.ppf(alpha, 4) / 8, places=12)

    def test_jeffreys_and_its_modification(self):
        for n in (3, 20, 200):
            for cl in (0.6827, 0.95):
                a = 1 - cl
                for k in range(n + 1):
                    lo, hi = self.e.jeffreys(k, n, cl)
                    want_lo = 0.0 if k == 0 else stats.beta.ppf(a / 2, k + 0.5, n - k + 0.5)
                    want_hi = 1.0 if k == n else stats.beta.ppf(1 - a / 2, k + 0.5, n - k + 0.5)
                    if k == 1:
                        want_lo = 0.0
                    if k == n - 1:
                        want_hi = 1.0
                    if k == 0:
                        want_hi = 1 - (a / 2) ** (1 / n)
                    if k == n:
                        want_lo = (a / 2) ** (1 / n)
                    self.assertAlmostEqual(lo, want_lo, places=12)
                    self.assertAlmostEqual(hi, want_hi, places=12)
                    if k not in (0, 1, n - 1, n):
                        ulo, uhi = self.e.jeffreys(k, n, cl, modified=False)
                        self.assertEqual((lo, hi), (ulo, uhi))

    def test_jeffreys_overlap_rule_n1(self):
        """n = 1: the x = 0 and x = n rules take precedence over x = 1 and x = n - 1."""
        for got, want in ((self.e.jeffreys(0, 1, 0.95), (0.0, 1 - 0.025)), (self.e.jeffreys(1, 1, 0.95), (0.025, 1.0))):
            self.assertAlmostEqual(got[0], want[0], places=14)
            self.assertAlmostEqual(got[1], want[1], places=14)

    def test_clopper_pearson_beta_quantiles(self):
        for k, n in ((0, 5), (2, 5), (5, 5), (13, 40)):
            lo, hi = self.e.interval_of("clopper-pearson", k, n, 0.95)
            self.assertAlmostEqual(lo, 0.0 if k == 0 else stats.beta.ppf(0.025, k, n - k + 1), places=12)
            self.assertAlmostEqual(hi, 1.0 if k == n else stats.beta.ppf(0.975, k + 1, n - k), places=12)

    def test_one_sided_bound_at_zero_and_n(self):
        out = self.e.interval(0, 20, 0.95)
        self.assertEqual(out["one_sided"]["kind"], "upper")
        self.assertAlmostEqual(out["one_sided"]["bound"], 1 - 0.05 ** (1 / 20), places=14)
        self.assertEqual(out["one_sided"]["statement"], "one-sided")
        out = self.e.interval(20, 20, 0.95, method="clopper-pearson")
        self.assertAlmostEqual(out["one_sided"]["bound"], 0.05 ** (1 / 20), places=14)
        self.assertAlmostEqual(out["interval"][0], 0.025 ** (1 / 20), places=12)  # the two-sided CP interval stays
        self.assertEqual(out["interval"][1], 1.0)
        self.assertNotIn("one_sided", self.e.interval(3, 20))

    def test_turn_on_matches_hep_detector_scurve_fit(self):
        fr = load(PLUGIN / "skills" / "hep-detector" / "scripts" / "frontend_response.py", "fr_oracle")
        rng = np.random.default_rng(11)
        xs = [float(x) for x in np.linspace(0, 10, 11)]
        ns = [150] * len(xs)
        ks = [int(rng.binomial(150, stats.norm.cdf((x - 4.2) / 1.1))) for x in xs]
        ref = fr.scurve_fit(xs, ks, ns)
        got = self.e.turn_on(xs, ks, ns)
        self.assertTrue(got["fit_converged"])
        self.assertAlmostEqual(got["parameters"]["mu"]["value"], ref["threshold"], delta=1e-6)
        self.assertAlmostEqual(got["parameters"]["sigma"]["value"], ref["noise"], delta=1e-6)
        self.assertAlmostEqual(got["parameters"]["mu"]["sigma"], ref["sigma_threshold"], delta=1e-6)
        self.assertAlmostEqual(got["parameters"]["sigma"]["sigma"], ref["sigma_noise"], delta=1e-6)
        self.assertAlmostEqual(got["goodness_of_fit"]["value"], ref["deviance"], delta=1e-6)

    def test_turn_on_free_plateau_recovers_truth(self):
        xs = [float(x) for x in np.linspace(-5, 5, 21)]
        ns = [100000] * len(xs)
        ks = [int(round(100000 * 0.9 * stats.norm.cdf((x - 0.5) / 1.3))) for x in xs]  # Asimov-like counts
        got = self.e.turn_on(xs, ks, ns, free=True)
        self.assertTrue(got["fit_converged"])
        self.assertAlmostEqual(got["parameters"]["plateau"]["value"], 0.9, delta=1e-4)
        self.assertAlmostEqual(got["parameters"]["mu"]["value"], 0.5, delta=1e-3)
        self.assertAlmostEqual(got["parameters"]["sigma"]["value"], 1.3, delta=1e-3)

    def test_corrected_yield_closed_form(self):
        doc = {"bins": [{"n_obs": 40, "efficiency": 0.8, "efficiency_sigma": 0.02},
                        {"n_obs": 10, "pass": 45, "total": 50}]}
        out = self.e.corrected_yield(doc)
        e2, v2 = 0.9, 0.9 * 0.1 / 50
        self.assertAlmostEqual(out["corrected_yield"], 40 / 0.8 + 10 / 0.9, places=12)
        self.assertAlmostEqual(out["variance_counts"], 40 / 0.64 + 10 / 0.81, places=12)
        self.assertAlmostEqual(out["variance_efficiency"], (40 / 0.64) ** 2 * 0.0004 + (10 / e2 ** 2) ** 2 * v2, places=10)
        out_b = self.e.corrected_yield(doc, "binomial")
        self.assertAlmostEqual(out_b["variance_counts"], 40 * 0.2 / 0.64 + 10 * 0.1 / 0.81, places=12)

    def test_ratio_is_pcl_fieller_and_poisson_ratio_is_batch_means(self):
        pcl = load(PLUGIN / "skills" / "hep-statistics" / "scripts" / "pcl_efficiency_ratio.py", "pcl_oracle")
        got = self.e.ratio(3, 1, 5, 1, 0.3, 0.6827, "shared")
        want = pcl.fieller(3, 1, 5, 1, 0.3, 0.6827)
        self.assertEqual(got["fieller"], want["fieller"])
        from core.stats import batch_means
        self.assertEqual(self.e.poisson_ratio(7, 20, 2.0, 3.0, 0.9)["interval"],
                         list(batch_means.rate_ratio_interval(7, 20, 0.9, 2.0, 3.0)))

    def test_unit_weights_reduce_to_clopper_pearson(self):
        """Oracle (third party): scipy's exact binomial interval at 30 of 100, and at the two ends."""
        for k in (0, 1, 30, 100):
            p = np.arange(100) < k
            out = self.e.weighted(p, np.full(100, 2.5), 0.95)
            want = stats.binomtest(k, 100).proportion_ci(0.95, "exact")
            self.assertAlmostEqual(out["interval"][0], want.low, places=9)
            self.assertAlmostEqual(out["interval"][1], want.high, places=9)

    def test_exact_coverage_with_two_weights(self):
        """Oracle (exhaustive): all 1771 outcomes of 20 events of weight 1 or `heavy`, that pass or fail, with their
        multinomial probabilities. A confidence interval must cover the true efficiency at least at its level; the
        Wilson form, the default before, does not."""
        for eff, heavy, share in ((0.1, 5.0, 0.3), (0.9, 10.0, 0.2), (0.5, 5.0, 0.3)):
            classes = (eff * (1 - share), eff * share, (1 - eff) * (1 - share), (1 - eff) * share)
            total, hit = 0.0, {}
            for a in range(21):
                for b in range(21 - a):
                    for c in range(21 - a - b):
                        numbers = (a, b, c, 20 - a - b - c)
                        chance = math.factorial(20) * math.prod(q ** m / math.factorial(m) for q, m in zip(classes, numbers))
                        total += chance
                        p, w = np.repeat([True, True, False, False], numbers), np.repeat([1.0, heavy, 1.0, heavy], numbers)
                        for name, method in (("default", ()), ("wilson", ("ess-wilson",))):
                            lo, hi = self.e.weighted(p, w, 0.6827, *method)["interval"]
                            hit[name] = hit.get(name, 0.0) + chance * (lo <= eff <= hi)
            self.assertAlmostEqual(total, 1.0, places=12)
            self.assertGreaterEqual(hit["default"], 0.6827)
            self.assertLess(hit["wilson"], 0.6827)

    def test_default_uses_the_smaller_effective_count(self):
        """Large weights on the rare failures give n_eff < Kish; large weights on the passing events the reverse."""
        for heavy_fails in (True, False):
            p = np.arange(100) >= 10
            w = np.where(p == heavy_fails, 1.0, 5.0)
            out = self.e.weighted(p, w)
            self.assertEqual(out["n_eff"] < out["n_eff_kish"], heavy_fails)
            n = min(out["n_eff"], out["n_eff_kish"])
            k, tail = out["estimate"] * n, (1 - 0.6827) / 2
            self.assertAlmostEqual(float(stats.beta.cdf(out["interval"][0], k, n - k + 1)), tail, places=9)
            self.assertAlmostEqual(float(stats.beta.sf(out["interval"][1], k + 1, n - k)), tail, places=9)
            self.assertAlmostEqual(out["n_eff_used"], n, places=12)

    def test_declared_maximum_reduces_to_clopper_pearson(self):
        """Oracle (third party): with equal weights equal to the declared maximum, scipy's exact binomial interval."""
        for n, counts in ((1, (0, 1)), (100, (0, 1, 30, 99, 100)), (20000, (3, 9000))):
            for k in counts:
                out = self.e.weighted(np.arange(n) < k, np.full(n, 2.5), 0.95, max_weight=2.5)
                want = stats.binomtest(k, n).proportion_ci(0.95, "exact")
                self.assertAlmostEqual(out["interval"][0], want.low, places=9)
                self.assertAlmostEqual(out["interval"][1], want.high, places=9)

    def test_declared_maximum_matches_drawn_gammas(self):
        """Oracle (independent implementation): the quantiles of the share of two gamma draws, by the definition."""
        p, w = np.arange(60) < 20, np.where(np.arange(60) % 7 == 0, 4.0, 1.0)
        rng = np.random.default_rng(11)

        def draw(y, v):
            return rng.gamma(y * y / v, v / y, 400000)
        y, v, top = [w[p].sum(), w[~p].sum()], [(w[p] ** 2).sum(), (w[~p] ** 2).sum()], 9.0
        low, high = self.e.weighted(p, w, 0.6827, max_weight=top)["interval"]
        a, b = draw(y[0], v[0]), draw(y[1] + top, v[1] + top ** 2)
        self.assertAlmostEqual(low, float(np.quantile(a / (a + b), 0.15865)), delta=0.001)
        a, b = draw(y[0] + top, v[0] + top ** 2), draw(y[1], v[1])
        self.assertAlmostEqual(high, float(np.quantile(a / (a + b), 0.84135)), delta=0.001)

    def test_declared_maximum_exact_coverage(self):
        """Oracle (exhaustive): all 286 outcomes of 10 events of weight 1 or `heavy`, that pass or fail. The interval with
        the declared maximum covers at its level; the default, which cannot know of the heavy class, does not."""
        for level in (0.6827, 0.95):
            for heavy, classes in ((10.0, (0.9, 0.0, 0.065, 0.035)), (30.0, (0.025, 0.025, 0.95, 0.0)),
                                   (100.0, (0.98, 0.0, 0.01, 0.01)), (5.0, (0.25, 0.25, 0.25, 0.25))):
                truth = (classes[0] + heavy * classes[1]) / (classes[0] + classes[2] + heavy * (classes[1] + classes[3]))
                total = declared = default = 0.0
                for a in range(11):
                    for b in range(11 - a):
                        for c in range(11 - a - b):
                            numbers = (a, b, c, 10 - a - b - c)
                            chance = math.factorial(10) * math.prod(q ** m / math.factorial(m) for q, m in zip(classes, numbers))
                            total += chance
                            p, w = np.repeat([True, True, False, False], numbers), np.repeat([1.0, heavy, 1.0, heavy], numbers)
                            lo, hi = self.e.weighted(p, w, level, max_weight=heavy)["interval"]
                            declared += chance * (lo <= truth <= hi)
                            lo, hi = self.e.weighted(p, w, level)["interval"]
                            default += chance * (lo <= truth <= hi)
                self.assertAlmostEqual(total, 1.0, places=12)
                self.assertGreaterEqual(declared, level, (heavy, classes))
                if heavy > 5:
                    self.assertLess(default, level - 0.1, (heavy, classes))

    def test_declared_maximum_relations(self):
        """A larger declared maximum gives a wider interval; a common factor and pass <-> fail change nothing else."""
        rng = np.random.default_rng(12)
        p, w = rng.random(80) < 0.8, rng.uniform(0.5, 2.0, 80)
        base = self.e.weighted(p, w, max_weight=3.0)["interval"]
        wider = self.e.weighted(p, w, max_weight=30.0)["interval"]
        self.assertLess(wider[0], base[0])
        self.assertGreater(wider[1], base[1])
        swapped = self.e.weighted(~p, w, max_weight=3.0)["interval"]
        for got in ([1 - swapped[1], 1 - swapped[0]], self.e.weighted(p, 1e-3 * w, max_weight=3e-3)["interval"],
                    self.e.weighted(p, 1e3 * w, max_weight=3e3)["interval"]):
            for value, want in zip(got, base):
                self.assertAlmostEqual(value, want, places=11)

    def test_declared_maximum_input(self):
        p, w = np.arange(20) < 15, np.full(20, 2.0)
        for kwargs in ({"max_weight": 1.9}, {"max_weight": float("nan")}, {"max_weight": float("inf")}, {"max_weight": 0.0},
                       {"max_weight": 5.0, "method": "ess-wilson"}, {"method": "gamma-max-weight"}):
            with self.assertRaises(self.e.EfficiencyError, msg=kwargs):
                self.e.weighted(p, w, **kwargs)
        for bad in (0.0, -1.0):
            with self.assertRaises(self.e.EfficiencyError):
                self.e.weighted(p, np.where(np.arange(20) == 3, bad, 2.0), max_weight=5.0)

    def test_declared_maximum_covers_above_the_level_of_the_plain_limits(self):
        """Oracle (sum over the binomial numbers of events): 3000 events of weight 1 that pass with 0.5, and on average 5 of
        weight 100 that fail. With the plain gamma limits the interval covers at 0.95 and does not at 0.9973; the interval
        that the tool gives covers at both."""
        n, share, heavy = 3000, 5 / 3000, 100.0
        truth = (1 - share) * 0.5 / (1 - share + share * heavy)
        for level, plain_covers in ((0.95, True), (0.9973, False)):
            total = given = plain = 0.0
            for rare in range(21):
                light = n - rare
                for k in range(light // 2 - 135, light // 2 + 136, 10):  # every tenth count: a sum with step 10
                    chance = float(stats.binom.pmf(rare, n, share) * stats.binom.pmf(k, light, 0.5)) * 10
                    p = np.arange(n) < k
                    w = np.where(np.arange(n) < light, 1.0, heavy)
                    out = self.e.weighted(p, w, level, max_weight=heavy)
                    lo, hi = out["interval"]
                    total += chance
                    given += chance * (lo <= truth <= hi)
                    lo, hi = self.e.gamma_max_weight(p, w, level, heavy, shifted=False)
                    plain += chance * (lo <= truth <= hi)
            self.assertAlmostEqual(total, 1.0, delta=1e-4)
            self.assertGreater(given, level)
            self.assertEqual(plain > level, plain_covers, (level, plain))
            if not plain_covers:
                self.assertAlmostEqual(plain, 0.9954, delta=3e-4)

    def test_wider_limit_matches_quadrature(self):
        """Oracle (independent implementation): P(G1/(G1 + s + G2) <= x) by SciPy's adaptive quadrature over the density of G2,
        s = y2 - v2 and G2 of shape v2 + 1. At the lower end it is the tail, or less where the plain gamma is wider."""
        rng = np.random.default_rng(21)
        shifted_wider = 0
        for n, heavy in ((12, 0.4), (40, 0.1), (300, 0.02), (300, 0.0), (5, 0.9)):
            p = np.arange(n) % 3 > 0
            w = np.where(rng.random(n) < heavy, 20.0, 1.0)
            for level in (0.95, 0.97, 0.99, 0.9973):
                ends = self.e.gamma_max_weight(p, w, level, 20.0)
                plain = self.e.gamma_max_weight(p, w, level, 20.0, shifted=False)
                self.assertTrue(ends[0] <= plain[0] and ends[1] >= plain[1])
                for passing, x, x_plain in ((p, ends[0], plain[0]), (~p, 1 - ends[1], 1 - plain[1])):
                    u1, u2 = w[passing] / 20, w[~passing] / 20
                    mean, shape = u1.sum(), u1.sum() ** 2 / (u1 ** 2).sum()
                    shift, b = u2.sum() - (u2 ** 2).sum(), (u2 ** 2).sum() + 1
                    first, second = stats.gamma(shape, scale=mean / shape), stats.gamma(b)
                    inner = [float(second.ppf(q)) for q in (1e-14, 0.01, 0.5, 0.99, 0.9999)] + [float(second.isf(1e-14))]
                    got = sum(integrate.quad(lambda g: first.cdf(x / (1 - x) * (shift + g)) * second.pdf(g), a, z, epsabs=1e-12)[0]
                              for a, z in zip(inner, inner[1:]))
                    tail = (1 - level) / 2
                    if x < x_plain:
                        shifted_wider += 1
                        self.assertAlmostEqual(got / tail, 1.0, delta=1e-5)      # 3e-6 at 0.95 with a shape near 1
                    else:
                        self.assertLess(got, tail * (1 + 1e-6))
        self.assertGreater(shifted_wider, 10)

    def test_shifted_probability_with_many_light_events(self):
        """Oracle (independent implementation): the same probability by adaptive quadrature over the density of the other gamma,
        for a passing sum that is almost a constant (1e8 light events) and for the opposite case."""
        for shape1, shift, b, ratio in ((1e8, 4000.0, 1.1, 1 / 4005.0), (1e4, 3.0, 4.0, 0.1), (2.0, 4000.0, 1.1, 1 / 9000.0)):
            first, second = stats.gamma(shape1, scale=1 / shape1), stats.gamma(b)
            inner = [float(first.ppf(q)) for q in (1e-15, 0.01, 0.5, 0.99)] + [float(first.isf(1e-15))]
            want = sum(integrate.quad(lambda g: second.sf(g / ratio - shift) * first.pdf(g), a, z, epsabs=1e-13, limit=200)[0]
                       for a, z in zip(inner, inner[1:]))
            self.assertAlmostEqual(self.e._shifted_below(shape1, shift, b)(ratio) / want, 1.0, places=6)

    def test_wider_limit_changes_nothing_below_its_level(self):
        rng = np.random.default_rng(22)
        for level in (0.5, 0.6827, 0.9, 0.9499):
            for _ in range(20):
                n = int(rng.integers(2, 200))
                p, w = rng.random(n) < 0.7, rng.uniform(0.01, 1.0, n)
                self.assertEqual(self.e.gamma_max_weight(p, w, level, 1.0), self.e.gamma_max_weight(p, w, level, 1.0, shifted=False))

    def test_wider_limit_is_clopper_pearson_for_equal_weights(self):
        """Oracle (third party): scipy's exact binomial interval, also far in the tails and for many events."""
        for n, counts in ((1, (0, 1)), (40, (0, 1, 13, 40)), (100000, (7, 50000))):
            for k in counts:
                for level in (0.99, 0.9973):
                    got = self.e.gamma_max_weight(np.arange(n) < k, np.full(n, 3.0), level, 3.0)
                    want = stats.binomtest(k, n).proportion_ci(level, "exact")
                    self.assertAlmostEqual(got[0], want.low, places=10)
                    self.assertAlmostEqual(got[1], want.high, places=10)

    def test_declared_maximum_far_above_the_weights(self):
        """The limits stay defined for any ratio of weights: the lower end goes as 1/W, the upper end to 1."""
        p, w = np.array([True, True, False]), np.array([1.0, 2.0, 3.0])
        near = self.e.weighted(p, w, max_weight=1e100)["interval"]
        for top in (1e160, 1e200, 1e300):
            low, high = self.e.weighted(p, w, max_weight=top)["interval"]
            self.assertAlmostEqual(low * top / (near[0] * 1e100), 1.0, places=9)
            self.assertAlmostEqual(high, 1.0, places=12)
        for small in (1e-100, 1e-170, 1e-200):
            low, high = self.e.weighted(np.array([True, False]), np.array([small, 1.0]), max_weight=1.0)["interval"]
            self.assertAlmostEqual(low, 0.0, places=12)
            self.assertAlmostEqual(high, 0.84135, places=9)

    def test_unit_weights_reduce_to_wilson_on_request(self):
        p = np.array([1] * 30 + [0] * 70, dtype=bool)
        out = self.e.weighted(p, np.ones(100), 0.95, "ess-wilson")
        self.assertAlmostEqual(out["n_eff"], 100.0, places=9)
        want = self.wilson_closed(30, 100, 0.95)
        self.assertAlmostEqual(out["interval"][0], want[0], places=10)
        self.assertAlmostEqual(out["interval"][1], want[1], places=10)

    def test_weighted_variance_is_hep_ml_formula(self):
        hm = load(PLUGIN / "skills" / "hep-ml" / "assets" / "hep_metrics.py", "hm_oracle")
        rng = np.random.default_rng(5)
        p = rng.random(300) < 0.4
        w = rng.gamma(3, 0.5, 300)
        eps, sig = hm.efficiency_with_uncertainty(p, w)
        s = self.e.weighted_summary(p, w)
        self.assertAlmostEqual(s["estimate"], eps, places=12)
        self.assertAlmostEqual(s["sigma_normal"], sig, places=12)


class ExactCoverage(Base):
    """Acceptance (pre-registered): exact binomial summation, one-sided mean criterion, minima recorded."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pre = json.loads(PREREG.read_text(encoding="utf-8"))

    def test_builtin_grid_is_the_preregistered_grid(self):
        self.assertEqual(self.e.COVERAGE_GRID, self.pre["grid"]["values"])
        self.assertEqual(len(self.e.COVERAGE_GRID), 115)
        self.assertEqual(self.e.COVERAGE_DELTA, self.pre["delta"])
        self.assertLessEqual(min(self.e.COVERAGE_GRID), 1e-4 + 1e-15)
        self.assertGreaterEqual(max(self.e.COVERAGE_GRID), 1 - 1e-4 - 1e-15)

    def test_mean_coverage_criterion(self):
        delta = self.pre["delta"]
        for cl in self.pre["cl"]:
            for method in ("wilson", "jeffreys", "clopper-pearson"):
                for n in self.pre["n"]:
                    with self.subTest(method=method, n=n, cl=cl):
                        c = self.e.coverage(n, cl, method)
                        self.assertGreaterEqual(c["mean_coverage"], cl - delta)
                        self.assertTrue(c["criterion"]["met"])

    def test_clopper_pearson_pointwise(self):
        for cl in self.pre["cl"]:
            for n in self.pre["n"]:
                rows = self.e.coverage_rows("clopper-pearson", n, cl, self.e.COVERAGE_GRID)
                self.assertGreaterEqual(min(rows), cl - 1e-12, (n, cl))

    def test_modified_wilson_pointwise_minimum_at_95(self):
        """About 0.92 with the modification, about 0.84 without (spec); here over the pre-registered n set."""
        mod = min(self.e.coverage(n, 0.95, "wilson")["min_coverage"] for n in self.pre["n"])
        unmod = min(self.e.coverage(n, 0.95, "wilson", modified=False)["min_coverage"] for n in self.pre["n"])
        self.assertGreater(mod, 0.91)
        self.assertLess(unmod, 0.86)

    def test_wald_negative_control(self):
        for cl in self.pre["cl"]:
            for n in (10, 20):
                self.assertFalse(self.e.coverage(n, cl, "wald")["criterion"]["met"], (n, cl))

    def test_coverage_is_exact_summation(self):
        """Independent recomputation at one point by a plain loop over k."""
        n, cl, eps = 13, 0.95, 0.37
        want = sum(stats.binom.pmf(k, n, eps) for k in range(n + 1)
                   if self.e.wilson(k, n, cl)[0] <= eps <= self.e.wilson(k, n, cl)[1])
        self.assertAlmostEqual(self.e.coverage_rows("wilson", n, cl, [eps])[0], want, places=14)


class WeightedToys(Base):
    """Toys only for weighted cases (fast tier, not the acceptance claim): CMB-2 pattern, delta 0.03 at 68.27% CL,
    m = 3 points, N >= z^2_{1-0.05/3} C(1 - C)/delta^2 = 1093 toys per point (1200 used)."""

    def test_ess_wilson_coverage_moderate_weights(self):
        rng = np.random.default_rng(20261207)
        cl, delta, toys = 0.6827, 0.03, 1200
        for eps in (0.2, 0.5, 0.85):
            hit = 0
            for _ in range(toys):
                w = rng.gamma(4.0, 0.25, 300)
                p = rng.random(300) < eps
                lo, hi = self.e.weighted(p, w, cl, "ess-wilson")["interval"]
                hit += lo <= eps <= hi
            self.assertGreaterEqual(hit / toys, cl - delta, eps)

    def test_corrected_yield_variance_matches_toys_and_naive_underestimates(self):
        """Events of one efficiency bin share eps_b: the toy variance of sum 1/eps_hat matches the tool; treating each
        event's 1/eps error as independent (negative benchmark) underestimates it."""
        rng = np.random.default_rng(7)
        true_n, eff, m = 400.0, 0.6, 200
        vals = []
        for _ in range(3000):
            n_obs = rng.poisson(true_n * eff)
            e_hat = rng.binomial(m, eff) / m
            vals.append(n_obs / e_hat)
        emp = float(np.var(vals, ddof=1))
        n_obs, k = int(true_n * eff), int(m * eff)
        out = self.e.corrected_yield({"bins": [{"n_obs": n_obs, "pass": k, "total": m}]})
        tool = out["sigma"] ** 2
        naive = n_obs / eff ** 2 + n_obs * (eff * (1 - eff) / m) / eff ** 4
        self.assertLess(abs(tool / emp - 1), 0.1)
        self.assertLess(naive / emp, 0.6)


class LedgerAndRoutes(Base):
    """Every declared condition fires as declared through the command line, with its ledger item and exit code."""

    def test_wald_only_on_request_with_warning(self):
        rc, out, _ = cli("interval", "--k", 0, "--n", 10, "--method", "wald")
        self.assertEqual(rc, 0)
        self.assertEqual(out["interval"], [0.0, 0.0])  # zero width at k = 0: why it is never a default
        self.assertEqual(ledger(out)["wald-requested"]["action"], "warned")
        rc, out, _ = cli("interval", "--k", 0, "--n", 10)
        self.assertEqual(out["method"], "wilson")
        self.assertEqual(ledger(out)["wald-requested"]["result"], "pass")
        self.assertNotIn("warnings", out)

    def test_dropping_the_modification_warns(self):
        rc, out, _ = cli("interval", "--k", 1, "--n", 30, "--no-boundary-modification", "--cl", 0.95)
        self.assertEqual(rc, 0)
        self.assertFalse(out["boundary_modification"])
        self.assertEqual(ledger(out)["boundary-modification"]["action"], "warned")

    def test_flip_flopping_bound_to_a_decision_record(self):
        rec = self.write("app.json", {"decision_records": [{"ref": "decision.json", "sha256": "a" * 64}]})
        rc, out, _ = cli("interval", "--k", 0, "--n", 10, "--applicability", rec)
        self.assertEqual(ledger(out)["flip-flopping"]["result"], "pass")
        rc, out, _ = cli("interval", "--k", 0, "--n", 10)
        self.assertEqual(ledger(out)["flip-flopping"]["result"], "not-checked")

    def test_coverage_summation_size_rejected(self):
        rc, out, _ = cli("coverage", "--n", 100001)
        self.assertEqual(rc, 2)
        self.assertEqual(out["status"], "rejected")
        self.assertIn("summation-size", out["error"])

    def test_signed_weights_route_to_bootstrap(self):
        f = self.write("signed.json", {"passed": [1, 0, 1, 1, 0] * 20, "weights": [1.0, -0.4, 0.8, 1.2, 0.9] * 20})
        rc, out, _ = cli("weighted", "--input", f, "--n-boot", 500)
        self.assertEqual(rc, 0)
        item = ledger(out)["event-weights-positive"]
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]), ("fail", "method-switched", "weighted-bootstrap"))
        self.assertEqual(out["method"], "poisson-bootstrap-percentile")
        self.assertEqual(ledger(out)["bootstrap-replicates"]["action"], "warned")  # 500 < 1000

    def test_few_events_of_the_rarer_outcome_warn_in_both_operations(self):
        few = self.write("few.json", {"passed": [1] * 95 + [0] * 5, "weights": [1.0] * 100})
        enough = self.write("enough.json", {"passed": [1] * 85 + [0] * 15, "weights": [1.0] * 100})
        for op, method in (("weighted", "ess-clopper-pearson"), ("weighted-bootstrap", "poisson-bootstrap-percentile")):
            rc, out, _ = cli(op, "--input", few)
            self.assertEqual((rc, out["method"]), (0, method))
            item = ledger(out).get("rarer-outcome-effective-count", {})
            self.assertEqual((item.get("result"), item.get("action")), ("fail", "warned"))
            self.assertEqual(ledger(cli(op, "--input", enough)[1])["rarer-outcome-effective-count"]["result"], "pass")
            override = self.write("ov.json", {"overrides": [{"condition": "rarer-outcome-effective-count", "value": 3,
                                                              "justification": "synthetic test"}]})
            item = ledger(cli(op, "--input", few, "--applicability", override)[1])["rarer-outcome-effective-count"]
            self.assertEqual((item["result"], item["override"]["value"]), ("pass", 3))

    def missed_class(self, operation):
        """Exhaustive: 100 events that pass with 0.9; one failing event in ten carries 30 times the weight. All 101 samples
        without a heavy event (total probability 0.366): the probability of an interval without the true efficiency 0.698
        in a run without a warning."""
        truth, silent, unseen = 0.9 / (0.9 + 0.1 * (0.1 * 30 + 0.9)), 0.0, 0.0
        for k in range(101):
            f = self.write("missed.json", {"passed": [1] * k + [0] * (100 - k), "weights": [1.0] * 100})
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                self.assertEqual(self.e.main([operation, "--input", str(f), "--n-boot", "1000"]), 0)
            out = json.loads(stream.getvalue())
            chance = math.comb(100, k) * 0.9 ** k * 0.09 ** (100 - k)
            unseen += chance
            low, high = out["interval"]
            silent += chance * (not low <= truth <= high and not out.get("warnings"))
        self.assertAlmostEqual(unseen, 0.99 ** 100, places=12)
        return silent

    def test_missed_heavy_class_never_goes_unwarned(self):
        self.assertEqual(self.missed_class("weighted"), 0.0)

    def test_missed_heavy_class_never_goes_unwarned_by_the_bootstrap(self):
        self.assertEqual(self.missed_class("weighted-bootstrap"), 0.0)

    def test_declared_maximum_replaces_the_warnings(self):
        f = self.write("declared.json", {"passed": [1] * 95 + [0] * 5, "weights": [1.0, 2.0] * 50})
        rc, out, _ = cli("weighted", "--input", f)
        self.assertEqual((rc, out["method"]), (0, "ess-clopper-pearson"))
        self.assertEqual(ledger(out)["largest-weight-declared"]["action"], "warned")
        self.assertIn("--max-weight", " ".join(out["warnings"]))
        rc, out, _ = cli("weighted", "--input", f, "--max-weight", 30)
        self.assertEqual((rc, out["method"]), (0, "gamma-max-weight"))
        self.assertEqual(out["max_weight"], {"declared": 30.0, "largest_in_sample": 2.0})
        self.assertEqual(ledger(out)["largest-weight-declared"]["result"], "pass")
        self.assertNotIn("warnings", out)
        rc, out, _ = cli("weighted", "--input", f, "--max-weight", 1.5)
        self.assertEqual((rc, out["status"]), (2, "rejected"))
        signed = self.write("declared-signed.json", {"passed": [1, 0] * 20, "weights": [1.0, -0.2] * 20})
        rc, out, _ = cli("weighted", "--input", signed, "--max-weight", 30)
        self.assertEqual((rc, out["status"]), (2, "rejected"))  # never routed with the declaration dropped

    def test_every_run_without_a_declared_maximum_warns(self):
        positive = self.write("plain.json", {"passed": [1, 0] * 50, "weights": [1.0] * 100})
        signed = self.write("one-signed.json", {"passed": [1, 0] * 50, "weights": [1.0] * 99 + [-0.2]})
        for op in ("weighted", "weighted-bootstrap"):
            for f, advice in ((positive, True), (signed, False)):
                rc, out, _ = cli(op, "--input", f, "--n-boot", 1000)
                self.assertEqual((rc, out["status"]), (0, "ok"))
                self.assertIn("largest-weight-declared: ", " ".join(out.get("warnings", [])), (op, advice))
                self.assertEqual("--max-weight" in " ".join(out["warnings"]), advice, (op, advice))
        few = self.write("few-signed.json", {"passed": [1] * 9 + [0], "weights": [1.0] * 9 + [-0.2]})
        for op in ("weighted", "weighted-bootstrap"):
            self.assertNotIn("--max-weight", json.dumps(cli(op, "--input", few)[1]))

    def test_no_advice_that_the_tool_refuses(self):
        """--max-weight is advised only where it is accepted: positive weights and a level up to 0.9973."""
        f = self.write("advice.json", {"passed": [1] * 95 + [0] * 5, "weights": [1.0, 2.0] * 50})
        for level in (0.95, 0.950001, 0.9973, 0.997301):
            accepted = cli("weighted", "--input", f, "--cl", level, "--max-weight", 2)[0] == 0
            self.assertEqual(accepted, level <= 0.9973)
            for op in ("weighted", "weighted-bootstrap"):
                rc, out, _ = cli(op, "--input", f, "--cl", level, "--n-boot", 1000)
                self.assertEqual((rc, ledger(out)["largest-weight-declared"]["action"]), (0, "warned"))
                self.assertEqual("--max-weight" in json.dumps(out), accepted, (op, level))

    def test_declared_maximum_refused_above_the_studied_levels(self):
        f = self.write("level.json", {"passed": [1, 0] * 50, "weights": [1.0, 2.0] * 50})
        for level, usable in ((0.6827, True), (0.95, True), (0.950001, True), (0.99, True), (0.9973, True), (0.997301, False), (0.9999, False)):
            rc, out, _ = cli("weighted", "--input", f, "--max-weight", 30, "--cl", level)
            self.assertEqual((rc, out["status"]), (0, "ok") if usable else (1, "refused"))
            self.assertEqual("not_used" in out, not usable)
            self.assertEqual(out["interval"] is None, not usable)
            item = ledger(out)["declared-maximum-level"]
            self.assertEqual(item["result"], "pass" if usable else "fail")
            self.assertEqual(item["evidence"]["threshold"], self.e.MAX_WEIGHT_LEVEL)
            one_end = out["method_note"].split("Studied", 1)[1]  # one end alone kept its nominal miss from 0.95 on
            self.assertEqual("do not quote one end" in one_end, level < 0.95, level)
        for text in ("0.6827", "0.95", "0.9973"):
            self.assertIn(text, item["note"])
        self.assertEqual(cli("weighted", "--input", f, "--cl", 0.9999)[0], 0)  # the default has its own warning
        for change in ({"holds": True}, {"value": 0.99999}):
            lift = self.write("lift.json", {"overrides": [{"condition": "declared-maximum-level", "justification": "test", **change}]})
            self.assertEqual(cli("weighted", "--input", f, "--max-weight", 30, "--cl", 0.9999, "--applicability", lift)[0], 2)

    def test_normal_approximation_warns(self):
        f = self.write("w.json", {"passed": [1, 0] * 50, "weights": [1.0, 2.0] * 50})
        rc, out, _ = cli("weighted", "--input", f, "--method", "normal")
        self.assertEqual(ledger(out)["normal-approximation-requested"]["action"], "warned")
        self.assertFalse(out["binomial_likelihood"])

    def test_bootstrap_counts_nonpositive_total_weight_replicates(self):
        f = self.write("np.json", {"passed": [1, 0, 0], "weights": [1.0, 1.0, -0.9]})
        rc, out, _ = cli("weighted-bootstrap", "--input", f, "--n-boot", 1000)
        self.assertEqual(rc, 0)
        self.assertGreater(out["bootstrap"]["nonpositive_total_weight"], 0)
        self.assertEqual(out["bootstrap"]["used"] + out["bootstrap"]["nonpositive_total_weight"], 1000)
        self.assertEqual(ledger(out)["bootstrap-total-weight-positive"]["action"], "warned")
        f = self.write("pos.json", {"passed": [1, 0] * 50, "weights": [1.0, 2.0] * 50})
        rc, out, _ = cli("weighted-bootstrap", "--input", f, "--n-boot", 1000)
        self.assertEqual(out["bootstrap"]["nonpositive_total_weight"], 0)
        self.assertEqual(ledger(out)["bootstrap-total-weight-positive"]["result"], "pass")

    def test_chi2_own_conditions(self):
        """turn-on-chi2 checks scan-crosses-midpoint and fit-converged itself when it does not route."""
        f = self.write("lowbig.json", {"points": [{"x": x, "k": k, "n": 1000} for x, k in ((1, 50), (2, 100), (3, 200))]})
        rc, out, _ = cli("turn-on-chi2", "--input", f)
        self.assertEqual(rc, 2)
        self.assertIn("scan-crosses-midpoint", out["error"])
        import argparse
        from unittest import mock
        xs = [3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 6.5]
        big = self.write("big2.json", {"points": [{"x": x, "k": int(round(5000 * stats.norm.cdf((x - 5) / 1.5))),
                                                   "n": 5000} for x in xs]})
        args = argparse.Namespace(input=str(big), cl=0.6827, plateau=1.0, free_plateau=False)
        real = self.e.turn_on

        def unconverged(*a, **k):
            res = real(*a, **k)
            res["fit_converged"] = False
            return res
        opts = self.e._applicability().read_options(None)
        with mock.patch.object(self.e, "turn_on", unconverged):
            out = self.e.run_turn_on(args, opts, "chi2")
        lg = ledger(out)
        self.assertEqual(lg["chi2-large-counts"]["result"], "pass")
        self.assertEqual(lg["fit-converged"]["result"], "fail")
        self.assertEqual(out["status"], "failed")

    def test_bootstrap_interval_outside_unit_is_not_clipped(self):
        f = self.write("neg.json", {"passed": [1] * 10 + [0] * 10, "weights": [1.0] * 10 + [-0.6] * 10})
        rc, out, _ = cli("weighted-bootstrap", "--input", f, "--n-boot", 2000)
        self.assertEqual(rc, 0)
        self.assertGreater(out["interval"][1], 1.0)
        self.assertEqual(ledger(out)["interval-inside-unit"]["action"], "warned")

    def turn_on_file(self, n):
        xs = list(range(11))
        ks = [int(round(n * stats.norm.cdf((x - 5) / 1.5))) for x in xs]
        return self.write(f"to{n}.json", {"points": [{"x": x, "k": k, "n": n} for x, k in zip(xs, ks)]})

    def test_chi2_routes_to_binomial_with_small_counts(self):
        rc, out, _ = cli("turn-on-chi2", "--input", self.turn_on_file(200))
        self.assertEqual(rc, 0)
        self.assertEqual(ledger(out)["chi2-large-counts"]["method_switched_to"], "turn-on")
        self.assertEqual(out["method"], "binomial maximum likelihood")

    def test_chi2_kept_when_every_point_is_large(self):
        xs = [3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 6.5]
        ks = [int(round(5000 * stats.norm.cdf((x - 5) / 1.5))) for x in xs]
        f = self.write("big.json", {"points": [{"x": x, "k": k, "n": 5000} for x, k in zip(xs, ks)]})
        rc, out, _ = cli("turn-on-chi2", "--input", f)
        self.assertEqual(rc, 0)
        self.assertEqual(ledger(out)["chi2-large-counts"]["result"], "pass")
        self.assertEqual(out["method"], "Neyman chi2 on efficiency points")
        rc, ref, _ = cli("turn-on", "--input", f)
        self.assertAlmostEqual(out["parameters"]["mu"]["value"], ref["parameters"]["mu"]["value"], delta=0.01)

    def test_deviance_p_value_withheld_at_small_expected_counts(self):
        rc, out, _ = cli("turn-on", "--input", self.turn_on_file(200))
        self.assertEqual(ledger(out)["deviance-gof-asymptotic"]["action"], "warned")
        self.assertIsNone(out["goodness_of_fit"]["p_value_asymptotic"])

    def test_scan_not_crossing_rejected(self):
        f = self.write("low.json", {"points": [{"x": x, "k": 1, "n": 100} for x in (1, 2, 3, 4)]})
        rc, out, _ = cli("turn-on", "--input", f)
        self.assertEqual(rc, 2)
        self.assertIn("scan-crosses-midpoint", out["error"])

    def test_fit_not_converged_fails(self):
        f = self.write("nc.json", {"points": [{"x": 0, "k": 0, "n": 10}, {"x": 1, "k": 10, "n": 10},
                                               {"x": 2, "k": 10, "n": 10}]})
        rc, out, _ = cli("turn-on", "--input", f)  # a step: sigma runs to 0, the information matrix degenerates
        self.assertEqual(rc, 1)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(ledger(out)["fit-converged"]["result"], "fail")

    def test_corrected_yield_conditions(self):
        f = self.write("cy.json", {"bins": [{"n_obs": 5, "efficiency": 0.5, "efficiency_sigma": 0.1},
                                            {"n_obs": 3, "pass": 10, "total": 10}]})
        rc, out, _ = cli("corrected-yield", "--input", f)
        lg = ledger(out)
        self.assertEqual(lg["efficiency-relative-precision"]["action"], "warned")  # 0.2 > 0.1
        self.assertEqual(lg["efficiency-variance-positive"]["action"], "warned")  # pass = total
        self.assertEqual(lg["efficiency-sample-independent"]["action"], "warned")
        dec = self.write("dec.json", {"declarations": [{"name": "efficiency-sample-independent",
                                                         "justification": "efficiency from an independent MC sample"}]})
        rc, out, _ = cli("corrected-yield", "--input", f, "--applicability", dec)
        self.assertEqual(ledger(out)["efficiency-sample-independent"]["action"], "declared")
        z = self.write("z.json", {"bins": [{"n_obs": 5, "pass": 0, "total": 10}]})
        rc, out, _ = cli("corrected-yield", "--input", z)
        self.assertEqual(rc, 2)
        self.assertIn("efficiency-positive", out["error"])

    def test_ratio_shared_events_without_rho_refused(self):
        rc, out, _ = cli("ratio", "--x", 3, "--sx", 1, "--y", 5, "--sy", 1, "--overlap", "shared")
        self.assertEqual(rc, 1)
        self.assertEqual(out["status"], "refused")
        rc, out, _ = cli("ratio", "--x", 3, "--sx", 1, "--y", 5, "--sy", 1, "--overlap", "shared", "--rho", 0.4)
        self.assertEqual(rc, 0)
        self.assertEqual(ledger(out)["correlation-stated"]["result"], "pass")

    def test_ratio_unbounded_set_warns(self):
        rc, out, _ = cli("ratio", "--x", 3, "--sx", 1, "--y", 0.5, "--sy", 1, "--overlap", "disjoint")
        self.assertEqual(rc, 0)
        self.assertNotEqual(out["fieller"]["kind"], "bounded")
        self.assertEqual(ledger(out)["fieller-bounded"]["action"], "warned")

    def test_poisson_ratio_conditions(self):
        rc, out, _ = cli("poisson-ratio", "--n1", 0, "--n2", 0)
        self.assertEqual(rc, 0)
        self.assertEqual(ledger(out)["counts-present"]["action"], "warned")
        self.assertEqual(ledger(out)["independent-poisson-counts"]["action"], "warned")
        ov = self.write("cp.json", {"overrides": [{"condition": "counts-present", "value": 0}]})
        rc, out, _ = cli("poisson-ratio", "--n1", 0, "--n2", 0, "--applicability", ov)
        self.assertEqual(rc, 2)  # the threshold is not overridable

    def test_malformed_inputs_are_json_exit_2(self):
        for args in (("interval", "--k", 5, "--n", 3), ("interval", "--k", 1, "--n", 3, "--cl", "nan"),
                     ("ratio", "--x", 1, "--sx", 1, "--y", 1, "--sy", 1), ("weighted", "--input", self.write("l.json", [1]))):
            rc, out, err = cli(*args)
            self.assertEqual(rc, 2, args)
            self.assertEqual(out["status"], "rejected")
            self.assertNotIn("Traceback", err)


class Metamorphic(Base):
    """Relations that must hold whatever the input (spec section 7.3)."""

    def test_mirror_symmetry(self):
        for method in ("wilson", "jeffreys", "clopper-pearson"):
            for n in (1, 2, 9, 60):
                for k in range(n + 1):
                    lo, hi = self.e.interval_of(method, k, n, 0.9)
                    mlo, mhi = self.e.interval_of(method, n - k, n, 0.9)
                    self.assertAlmostEqual(lo, 1 - mhi, places=12, msg=(method, n, k))
                    self.assertAlmostEqual(hi, 1 - mlo, places=12, msg=(method, n, k))

    def test_weights_scale_and_permutation_invariance(self):
        rng = np.random.default_rng(3)
        p = rng.random(200) < 0.3
        w = rng.gamma(2, 1, 200)
        base = self.e.weighted(p, w)
        scaled = self.e.weighted(p, 7.5 * w)
        perm = rng.permutation(200)
        permuted = self.e.weighted(p[perm], w[perm])
        for other in (scaled, permuted):
            self.assertAlmostEqual(base["n_eff"], other["n_eff"], places=8)
            self.assertAlmostEqual(base["interval"][0], other["interval"][0], places=10)
            self.assertAlmostEqual(base["interval"][1], other["interval"][1], places=10)

    def test_turn_on_shift_equivariance(self):
        xs = [float(x) for x in np.linspace(0, 10, 11)]
        ks = [int(round(300 * stats.norm.cdf((x - 5) / 2))) for x in xs]
        a = self.e.turn_on(xs, ks, [300] * 11)
        b = self.e.turn_on([x + 3.25 for x in xs], ks, [300] * 11)
        self.assertAlmostEqual(b["parameters"]["mu"]["value"], a["parameters"]["mu"]["value"] + 3.25, delta=1e-6)
        self.assertAlmostEqual(b["parameters"]["sigma"]["value"], a["parameters"]["sigma"]["value"], delta=1e-6)

    def test_splitting_a_bin_with_shared_efficiency(self):
        """One bin of 30 events at eps = 0.75 +- 0.05 equals two bins of 10 and 20 with fully correlated eps."""
        one = self.e.corrected_yield({"bins": [{"n_obs": 30, "efficiency": 0.75, "efficiency_sigma": 0.05}]})
        two = self.e.corrected_yield({"bins": [{"n_obs": 10, "efficiency": 0.75}, {"n_obs": 20, "efficiency": 0.75}],
                                      "efficiency_covariance": [[0.0025, 0.0025], [0.0025, 0.0025]]})
        self.assertAlmostEqual(one["corrected_yield"], two["corrected_yield"], places=10)
        self.assertAlmostEqual(one["sigma"], two["sigma"], places=10)
        events = self.e.corrected_yield({"bins": [{"efficiency": 0.75, "efficiency_sigma": 0.05}], "events": [0] * 30})
        self.assertAlmostEqual(one["sigma"], events["sigma"], places=12)


if __name__ == "__main__":
    unittest.main()
