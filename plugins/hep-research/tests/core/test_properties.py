"""Property-based tests (T08), with hypothesis, an optional test-only dependency: the module is skipped without it.

Invariants: upper limits are non-decreasing in n and non-increasing in b; intervals are nested in the confidence
level; covariance tools give the same verdict when the matrix is scaled by 1e-12 or 1e12; a GLS fit does not depend
on the order of its inputs; a partitioned merge does not depend on the chunking or on the order chunks finish; and
the validators never raise on arbitrary JSON. Runs are derandomized, so a failure reproduces.
hep-statistics T1 (task specification Part B §7.2) adds: a likelihood-ratio-ordered (Feldman-Cousins) interval
contains the constrained MLE; a CLs upper limit is not below the CLs+b limit of the same statistic and ensemble; a
tightly constrained nuisance approaches the result with the nuisance fixed; an assembled covariance is positive
semidefinite or refused; the same seed gives the same result and different seeds are distributed as expected. The
cutflow property runs on cutflow/1 (R10b; its efficiency half on cutflow_stats.py, SEL-2; see CutflowProperties). The metamorphic tests of
§7.3 are in tests/core/test_metamorphic.py.
Run from the plugin root with `python3 -m unittest discover -s tests -t .`.
"""
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    from hypothesis import HealthCheck, Phase, example, given, settings
    from hypothesis import strategies as st
    HAVE = True
except ImportError:  # pragma: no cover - the skip below reports it
    HAVE = False

from contracts.comparison import gate as gate_mod  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from core.evidence.ledger import check_ledger  # noqa: E402
from core.partition import engine  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import poisson_diagnostics as pd  # noqa: E402
from core.stats import tail_estimation as te  # noqa: E402
from core.stats import statistical_toys as toys  # noqa: E402
from core.stats import toy_ensemble as tens  # noqa: E402
from core.stats._linalg import cholesky, jacobi_eigh  # noqa: E402
from core.stats.validate_covariance import validate_covariance  # noqa: E402
from core.stats.validate_response import validate_response  # noqa: E402

SKIP = "hypothesis not installed (test-only dependency: pip install hypothesis)"


def fast(n=40, shrink=True):
    """shrink=False leaves out the shrink phase, for slow tests (each example of an FC test takes about a second), so
    a failure is reported at once with the example that failed."""
    phases = None if shrink else [Phase.explicit, Phase.reuse, Phase.generate]
    return settings(max_examples=n, deadline=None, derandomize=True, database=None,  # no .hypothesis/ folder
                    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
                    **({} if phases is None else {"phases": phases}))


if HAVE:
    counts = st.integers(min_value=0, max_value=30)
    backgrounds = st.floats(min_value=0.0, max_value=12.0, allow_nan=False)
    levels = st.sampled_from([0.6827, 0.80, 0.90, 0.95, 0.99])
    json_values = st.recursive(
        st.none() | st.booleans() | st.integers(-10**6, 10**6) | st.floats(allow_nan=True, allow_infinity=True) | st.text(max_size=8),
        lambda kids: st.lists(kids, max_size=4) | st.dictionaries(st.text(max_size=12), kids, max_size=5), max_leaves=25)

    @st.composite
    def pd_matrices(draw, max_n=6):
        n = draw(st.integers(min_value=1, max_value=max_n))
        a = [[draw(st.floats(-3, 3, allow_nan=False)) for _ in range(n)] for _ in range(n)]
        return [[sum(a[i][k] * a[j][k] for k in range(n)) + (1.0 if i == j else 0.0) for j in range(n)] for i in range(n)]
else:  # keep the decorators below importable without hypothesis; the classes are skipped
    class _Placeholder:
        def __getattr__(self, _name):
            return lambda *_a, **_k: None

    st = _Placeholder()

    def given(*_a, **_k):
        return lambda f: f

    example = given

    def fast(n=40, shrink=True):
        return lambda f: f
    counts = backgrounds = levels = json_values = None

    def pd_matrices():
        return None


@unittest.skipUnless(HAVE, SKIP)
class LimitProperties(unittest.TestCase):
    @fast(60)
    @given(counts, backgrounds, levels)
    def test_classical_upper_limit_monotone(self, n, b, cl):
        a, more_n, more_b = pd.upper_limit(n, b, cl), pd.upper_limit(n + 1, b, cl), pd.upper_limit(n, b + 0.5, cl)
        self.assertGreaterEqual(more_n["upper_limit_on_total_mean"], a["upper_limit_on_total_mean"] - 1e-9)
        s, s_b = a["upper_limit_on_signal"], more_b["upper_limit_on_signal"]
        if s is not None and s_b is not None:
            self.assertLessEqual(s_b, s + 1e-9)

    @fast(8, shrink=False)
    @given(st.integers(0, 6), st.floats(0.0, 4.0, allow_nan=False), st.sampled_from([0.90, 0.95]))
    def test_feldman_cousins_upper_end_monotone(self, n, b, cl):
        """Non-decreasing in n and non-increasing in b, within one grid step (the stated accuracy)."""
        step = 0.01
        here = pd.fc_interval(n, b, cl, step)["upper"]
        self.assertGreaterEqual(pd.fc_interval(n + 1, b, cl, step)["upper"], here - step)
        self.assertLessEqual(pd.fc_interval(n, b + 0.37, cl, step)["upper"], here + step)

    @fast(60)
    @given(counts, levels, levels)
    def test_garwood_intervals_nested_in_cl(self, n, cl1, cl2):
        lo_cl, hi_cl = sorted((cl1, cl2))
        a, b = pd.central_interval(n, lo_cl), pd.central_interval(n, hi_cl)
        self.assertLessEqual(b["lower"], a["lower"] + 1e-9)
        self.assertGreaterEqual(b["upper"], a["upper"] - 1e-9)

    @fast(6, shrink=False)
    @given(st.integers(0, 6), st.floats(0.0, 3.0, allow_nan=False))
    def test_feldman_cousins_nested_in_cl(self, n, b):
        a, c = pd.fc_interval(n, b, 0.90, 0.01), pd.fc_interval(n, b, 0.95, 0.01)
        self.assertLessEqual(c["lower"], a["lower"] + 0.01)
        self.assertGreaterEqual(c["upper"], a["upper"] - 0.01)


@unittest.skipUnless(HAVE, SKIP)
class CovarianceProperties(unittest.TestCase):
    @fast(50)
    @given(pd_matrices(), st.sampled_from([1e-12, 1e12]))
    def test_cholesky_scales_with_the_matrix(self, c, k):
        l, _ = cholesky(c, "c")
        lk, _ = cholesky([[v * k for v in row] for row in c], "c")
        for i in range(len(c)):
            for j in range(i + 1):
                self.assertAlmostEqual(lk[i][j] / math.sqrt(k), l[i][j], delta=1e-9 * max(1.0, abs(l[i][j])))

    @fast(40)
    @given(pd_matrices(), st.sampled_from([1e-12, 1e12]))
    def test_validator_verdict_does_not_depend_on_units(self, c, k):
        doc = lambda m: {"kind": "absolute", "units": "x^2", "labels": [f"b{i}" for i in range(len(m))], "matrix": m}  # noqa: E731
        a, b = validate_covariance(doc(c)), validate_covariance(doc([[v * k for v in row] for row in c]))
        self.assertEqual(a["status"], b["status"])
        self.assertEqual(sorted(e["code"] for e in a["errors"]), sorted(e["code"] for e in b["errors"]))

    @fast(50)
    @given(pd_matrices(), st.randoms(use_true_random=False))
    def test_gls_does_not_depend_on_input_order(self, c, rnd):
        n = len(c)
        r = [1.0 + 0.1 * rnd.uniform(-1, 1) for _ in range(n)]
        perm = list(range(n))
        rnd.shuffle(perm)
        a = toys._gls_constant(r, c)
        b = toys._gls_constant([r[p] for p in perm], [[c[p][q] for q in perm] for p in perm])
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, delta=1e-9 * max(1.0, abs(x)))


@unittest.skipUnless(HAVE, SKIP)
class PartitionProperties(unittest.TestCase):
    @fast(25)
    @given(st.integers(1, 60), st.integers(1, 25), st.integers(0, 2**31 - 1))
    def test_merge_independent_of_chunking_and_finish_order(self, n_items, chunk_size, seed):
        def worker(ch):  # an integer histogram: summation is exact, so results must match exactly
            hist = [0] * 4
            for i in range(ch["start"], ch["stop"]):
                hist[(i * 7 + seed) % 4] += 1
            return {"hist": hist, "n": ch["stop"] - ch["start"]}

        rng = random.Random(seed)
        with tempfile.TemporaryDirectory() as td:
            single = engine.merge(*self._run(Path(td) / "one", n_items, n_items, worker))
            manifest, state = self._run(Path(td) / "many", n_items, chunk_size, worker, rng)
            many = engine.merge(manifest, state)
        self.assertEqual(single["status"], "complete")
        self.assertEqual(many["status"], "complete", many["problems"])
        self.assertEqual(single["merged"], many["merged"])
        self.assertEqual(many["merged"]["n"], n_items)

    @staticmethod
    def _run(state, n_items, chunk_size, worker, rng=None):
        manifest = engine.make_manifest("prop", n_items, chunk_size, 1)
        if rng is None:
            engine.run(manifest, state, worker)
            return manifest, state
        pending = {c["id"] for c in manifest["chunks"]}
        while pending:  # chunks finish in a random order: the others fail and are retried in a later pass
            done_now = set(rng.sample(sorted(pending), max(1, len(pending) // 2)))

            def flaky(ch):
                if ch["id"] not in done_now:
                    raise RuntimeError("not this pass")
                return worker(ch)
            engine.run(manifest, state, flaky)
            engine.reset(state, sorted(pending - done_now), "property test: next pass")
            pending -= done_now
        return manifest, state


@unittest.skipUnless(HAVE, SKIP)
class ValidatorsNeverRaise(unittest.TestCase):
    @fast(150)
    @given(json_values, json_values, json_values)
    def test_contracts_and_gate(self, a, b, plan):
        validate_artifact(a)
        gate_mod.check(a, b, plan)

    @fast(150)
    @given(json_values, json_values)
    def test_ledger(self, sources, claims):
        check_ledger(sources, claims)

    @fast(150)
    @given(json_values)
    def test_covariance_and_response_validators(self, doc):
        validate_covariance(doc)
        validate_response(doc)



@unittest.skipUnless(HAVE, SKIP)
class SciFixProperties(unittest.TestCase):
    """Property tests that are sci-fix evidence (docs/evidence/sci-fixes.json, axis C); each oracle is written here."""

    @fast(200)
    @given(st.integers(0, 60), st.floats(-50.0, 200.0, allow_nan=False))
    def test_f01_poisson_log_likelihood_against_its_closed_form(self, n, mu):
        """F01: ln L = n ln(mu) - mu (no n! term) for mu > 0; mu = 0 only with n = 0; a negative mean is outside the
        model. Negative control: the pre-fix rule (any mu <= 0 with n = 0 read as an empty bin) accepts mu < 0."""
        got = ll._lnl(n, mu)
        if mu > 0.0:
            self.assertAlmostEqual(got, n * math.log(mu) - mu, delta=1e-12 * max(1.0, abs(got)))
        elif mu == 0.0:
            self.assertEqual(got, 0.0 if n == 0 else ll.NEG)
        else:
            self.assertLessEqual(got, ll.NEG)
            old = 0.0 if n == 0 else ll.NEG  # the pre-fix value for mu <= 0
            if n == 0:
                self.assertNotEqual(old, got)

    @fast(100)
    @given(st.integers(1, 200), st.data(), st.sampled_from([0.6827, 0.90, 0.95]))
    def test_f02_clopper_pearson_ends_solve_the_binomial_tail_equations(self, n, data, cl):
        """F02: the Clopper-Pearson ends are the p where P(X >= k | p) = a (lower) and P(X <= k | p) = a (upper), with
        a = (1 - cl) / 2; checked with exact binomial sums at 40 digits (mpmath), so the interval always holds k / n,
        is [0, ...] at k = 0 and [..., 1] at k = n. Negative control: the Wald interval is [0, 0] at k = 0 and fails
        the upper-end equation."""
        import mpmath
        k = data.draw(st.integers(0, n))
        lo, hi = te.clopper_pearson(k, n, cl)
        a = (1.0 - cl) / 2.0

        def binom_sum(p, js):  # sum of binomial probabilities P(X = j | n, p) over js, exact to 40 digits
            with mpmath.workdps(40):
                p = mpmath.mpf(p)
                return float(mpmath.fsum(mpmath.binomial(n, j) * p ** j * (1 - p) ** (n - j) for j in js))
        self.assertLessEqual(lo, k / n)
        self.assertGreaterEqual(hi, k / n)
        if k == 0:
            self.assertEqual(lo, 0.0)
        else:
            self.assertAlmostEqual(binom_sum(lo, range(k, n + 1)), a, delta=1e-9)   # P(X >= k | lo) = a
        if k == n:
            self.assertEqual(hi, 1.0)
        else:
            self.assertAlmostEqual(binom_sum(hi, range(0, k + 1)), a, delta=1e-9)   # P(X <= k | hi) = a
            if k == 0:  # negative control: the Wald upper end at k = 0 is 0, where P(X <= 0 | 0) = 1, not a
                self.assertGreater(abs(binom_sum(0.0, range(0, 1)) - a), 0.5)


# ------------------------------------------------------------------------------------- hep-statistics T1 (§7.2)
HAVE_NUMPY = __import__("importlib.util").util.find_spec("numpy") is not None


@unittest.skipUnless(HAVE, SKIP)
class IntervalLimitProperties(unittest.TestCase):
    @fast(5, shrink=False)
    @given(st.integers(0, 8), st.floats(0.0, 5.0, allow_nan=False), st.sampled_from([0.6827, 0.90, 0.95]))
    def test_feldman_cousins_interval_contains_the_constrained_mle(self, n, b, cl):
        """The likelihood-ratio ordering ranks n first in the acceptance region of s = s-hat = max(0, n - b), so the
        interval holds s-hat, within one grid step (the stated accuracy)."""
        step = 0.05
        r = pd.fc_interval(n, b, cl, step)
        s_hat = max(0.0, n - b)
        self.assertLessEqual(r["lower"], s_hat + step)
        self.assertGreaterEqual(r["upper"], s_hat - step)

    @fast(60)
    @given(st.integers(0, 15), st.floats(0.0, 10.0, allow_nan=False), levels)
    def test_cls_limit_not_below_the_classical_limit(self, n, b, cl):
        """Known background, statistic n: CLs+b(s) = P(N <= n | s + b) and CLs = CLs+b / CLb with CLb <= 1, so the
        CLs limit is at least the classical (CLs+b) limit; both are bisected to far below 1e-9."""
        cls = pd.cls_limit(n, b, cl)["observed_upper_limit"]
        classical = pd.upper_limit(n, b, cl)["upper_limit_on_signal"]   # None when the classical limit is <= 0
        self.assertGreaterEqual(cls, (classical if classical is not None else 0.0) - 1e-9)

    @fast(30)
    @given(st.lists(st.tuples(st.integers(0, 12), st.floats(0.3, 8.0, allow_nan=False), st.floats(0.2, 3.0, allow_nan=False)),
                    min_size=1, max_size=4), levels,
           st.sampled_from(["none", "independent", "common_scale"]))
    def test_asymptotic_cls_limits_not_below_the_signal_plus_background_limits(self, rows, cl, kind):
        """multibin-limit: the asymptotic observed CLs limit and every expected CLs band are at least their CLs+b
        counterparts (same q-tilde, same Asimov data), within the 1e-7 root tolerance."""
        doc = {"bins": [{"n": n, "b": b, "s": s} for n, b, s in rows], "cl": cl}
        if kind == "independent":
            doc["background_uncertainty"] = {"kind": kind, "sigma": [0.2 * b for _, b, _ in rows]}
        elif kind == "common_scale":
            doc["background_uncertainty"] = {"kind": kind, "sigma": 0.15}
        r = ll.multibin_limit(doc, cl, 0, 1)
        tol = lambda v: 1e-6 * max(1.0, abs(v))  # noqa: E731
        self.assertGreaterEqual(r["asymptotic_observed_cls_upper_limit"],
                                r["asymptotic_observed_upper_limit"] - tol(r["asymptotic_observed_upper_limit"]))
        bands = r["asymptotic_expected_limits"]
        for band, v in bands["cls"].items():
            self.assertGreaterEqual(v, bands["clsb"][band] - tol(v), band)

    @fast(25)
    @given(st.integers(1, 12), st.floats(1.0, 10.0, allow_nan=False), st.sampled_from([0.90, 0.95]))
    def test_tight_nuisance_approaches_the_fixed_nuisance_limit(self, n, b, cl):
        """CLs limit with a Gaussian background uncertainty (Cousins-Highland) and the multi-bin profile limit with an
        independent background nuisance: as sigma_b / b goes 0.3, 0.03, 0.003 the distance to the sigma_b = 0 result
        does not grow, and at 0.003 it is below 1e-4 of the limit (the expected distance is O(sigma_b^2)). At 0.3 the
        distance must exceed NUISANCE_EFFECT_FLOOR of the limit, so a tool that ignores sigma_b fails. Domain n >= 1
        (at n = 0 the CLs limit, -ln(1 - cl), does not depend on b, nor the profiled limit on the nuisance) and b >= 1;
        on a grid over this domain (n 1-12, b 1-10 in steps of 0.25, cl 0.90 and 0.95) the smallest relative distance
        at 0.3 is 8.2e-4 (CLs) and 1.1e-4 (multi-bin), both at n = 12, b = 1, cl = 0.90."""
        fixed = pd.cls_limit(n, b, cl)["observed_upper_limit"]
        dist = [abs(pd.cls_limit(n, b, cl, sigma_b=f * b)["observed_upper_limit"] - fixed) for f in (0.3, 0.03, 0.003)]
        self._approaches(dist, fixed)
        bins = [{"n": n, "b": b, "s": 1.0}, {"n": max(0, n - 2), "b": 0.6 * b, "s": 0.4}]
        key = "asymptotic_observed_upper_limit"
        fixed = ll.multibin_limit({"bins": bins, "cl": cl}, cl, 0, 1)[key]
        dist = [abs(ll.multibin_limit({"bins": bins, "cl": cl, "background_uncertainty": {
            "kind": "independent", "sigma": [f * x["b"] for x in bins]}}, cl, 0, 1)[key] - fixed) for f in (0.3, 0.03, 0.003)]
        self._approaches(dist, fixed)

    NUISANCE_EFFECT_FLOOR = 1e-5   # a tenth of the smallest grid value above (1.1e-4)

    def _approaches(self, dist, fixed):
        self.assertGreater(dist[0], self.NUISANCE_EFFECT_FLOOR * max(1.0, fixed), "sigma_b has no effect")
        for a, b in zip(dist, dist[1:]):
            self.assertLessEqual(b, a + 1e-9 * max(1.0, fixed))
        self.assertLessEqual(dist[-1], 1e-4 * max(1.0, fixed))


def covariance_sources():
    """A build_covariance input: 1-4 sources on 2-5 bins, with correlation models that are PSD by construction
    and user correlation matrices that often are not (symmetric, unit diagonal, |r| <= 1). None without hypothesis."""
    if not HAVE:
        return None

    @st.composite
    def strategy(draw):
        n = draw(st.integers(2, 5))
        sigma = st.lists(st.floats(0.0, 3.0, allow_nan=False), min_size=n, max_size=n)
        sources = []
        for k in range(draw(st.integers(1, 4))):
            model = draw(st.sampled_from(["none", "full", "ar1", "antisymmetric", "length", "matrix"]))
            src = {"name": f"s{k}", "model": model, "sigma": draw(sigma)}
            if model == "ar1":
                src["rho"] = draw(st.floats(-0.95, 0.95, allow_nan=False))
            elif model == "antisymmetric":
                src["pivot"] = draw(st.floats(0.5, n + 0.5, allow_nan=False))
            elif model == "length":
                src["length"] = draw(st.floats(0.1, 5.0, allow_nan=False))
            elif model == "matrix":
                r = [[1.0] * n for _ in range(n)]
                for i in range(n):
                    for j in range(i):
                        r[i][j] = r[j][i] = draw(st.floats(-1.0, 1.0, allow_nan=False))
                src["correlation"] = r
            sources.append(src)
        return {"x": [float(i + 1) for i in range(n)], "sources": sources}
    return strategy()


def expected_correlations(doc):
    """The correlation matrices R_ij of a build_covariance input, recomputed here from the correlation models (standard
    library, independent of the tool's code), for the models covariance_sources draws."""
    x = doc["x"]
    n = len(x)
    out = {}
    for src in doc["sources"]:
        model, sig = src["model"], src["sigma"]
        if model == "none":
            r = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
        elif model == "full":
            r = [[1.0] * n for _ in range(n)]
        elif model == "ar1":
            r = [[src["rho"] ** abs(i - j) for j in range(n)] for i in range(n)]
        elif model == "antisymmetric":
            sign = [1.0 if v < src["pivot"] else -1.0 for v in x]
            r = [[sign[i] * sign[j] for j in range(n)] for i in range(n)]
        elif model == "length":
            r = [[math.exp(-abs(math.log(x[i]) - math.log(x[j])) / src["length"]) for j in range(n)] for i in range(n)]
        else:
            r = src["correlation"]
        out[src["name"]] = r
    return out


def expected_blocks(doc):
    """The blocks sigma_i sigma_j R_ij of a build_covariance input."""
    return {src["name"]: [[a * b * v for b, v in zip(src["sigma"], row)] for a, row in zip(src["sigma"], r)]
            for src, r in zip(doc["sources"], expected_correlations(doc).values())}


def scaled_blocks(doc):
    """[(rows without an error, matrix)] for the total and every block: each matrix divided by its declared sigmas
    (the total: by their root sum of squares) before they are multiplied, without the rows whose sigma is 0."""
    out, parts = [], [(src["sigma"], r) for src, r in zip(doc["sources"], expected_correlations(doc).values())]
    for group in [parts] + [[p] for p in parts]:
        size = [math.hypot(*(sig[i] for sig, _ in group)) for i in range(len(doc["x"]))]
        on = [i for i, v in enumerate(size) if v > 0]
        out.append(([i for i in range(len(size)) if i not in on],
                    [[math.fsum(sig[i] / size[i] * (sig[j] / size[j]) * r[i][j] for sig, r in group) for j in on] for i in on]))
    return out


def _uniform(a):
    """3 x 3 correlation with every off-diagonal entry a: eigenvalues 1 + 2a and 1 - a (twice)."""
    return [[1.0 if i == j else a for j in range(3)] for i in range(3)]


def _one_source(sigma, model="full", correlation=None):
    src = {"name": "s", "model": model, "sigma": sigma}
    return {"x": [float(i + 1) for i in range(len(sigma))], "sources": [dict(src, correlation=correlation) if correlation else src]}


NEAR_THRESHOLD = 5e-7   # a = -0.5 -+ 5e-7: smallest eigenvalue -+1e-6 of the largest entry, far past the tool's 1e-10


def _one_matrix(a, extra=None):
    srcs = [{"name": "u", "model": "matrix", "sigma": [1.0, 1.0, 1.0], "correlation": _uniform(a)}]
    if extra:
        srcs.append({"name": "big", "model": "none", "sigma": [extra] * 3})
    return {"x": [1.0, 2.0, 3.0], "sources": srcs}


@unittest.skipUnless(HAVE and HAVE_NUMPY, SKIP + "; build_covariance needs NumPy")
class CovarianceAssemblyProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scripts = str(ROOT / "skills" / "hep-statistics" / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import build_covariance
        cls.bc = build_covariance

    @fast(80)
    @example(_one_matrix(-0.5 - NEAR_THRESHOLD))          # min eigenvalue -1e-6: refused
    @example(_one_matrix(-0.5 + NEAR_THRESHOLD))          # min eigenvalue +1e-6: accepted
    @example(_one_matrix(-0.5 - NEAR_THRESHOLD, 10.0))    # the total is PSD, the block is not: refused
    @example(_one_source([1.0, 4.9e-276]))                # the square of the second error is 0: accepted
    @example(_one_source([1.0, 2.0, 1e-5], "matrix", [[1.0, 0.0, 1.0], [0.0, 1.0, 0.5], [1.0, 0.5, 1.0]]))   # det -1/4: refused
    @example(_one_source([1.0, 1e-6, 1e-6, 1e-6], "matrix",       # a small bad block, accepted by 0.93.0: refused
                         [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.9, -0.9], [0.0, 0.9, 1.0, 0.9], [0.0, -0.9, 0.9, 1.0]]))
    @given(covariance_sources())
    def test_assembled_covariance_is_psd_or_refused(self, doc):
        """build_covariance: every block and the total equal sum sigma sigma^T R recomputed here from the models (so a
        clipped or regularized matrix fails, accepted or not); an accepted build has every block and the total positive
        semidefinite (checked by the independent Jacobi eigensolver of core/stats/_linalg, not by NumPy); a refused
        build has a block or a total with a clearly negative eigenvalue. The eigenvalues are those of the matrices
        divided by their declared sigmas: on the raw scale a block between small errors is hidden by a large one, which
        is the defect of SFA-2026-175 and which this test had shared (it called a matrix of determinant -1/4 positive).
        For an accepted build the raw matrices are checked as well. A row with sigma 0 is exactly zero. The first
        examples sit 1e-6 on either side of the PSD boundary, so a loosened threshold is caught."""
        res = self.bc.build(doc)
        want = expected_blocks(doc)
        total = [[sum(m[i][j] for m in want.values()) for j in range(len(doc["x"]))] for i in range(len(doc["x"]))]
        for name, got in [("total", res["total"].tolist())] + [(k, v.tolist()) for k, v in res["blocks"].items()]:
            ref = total if name == "total" else want[name]
            scale = max(1.0, max(abs(v) for row in ref for v in row))
            for i, row in enumerate(ref):
                for j, v in enumerate(row):
                    self.assertLessEqual(abs(got[i][j] - v), 1e-12 * scale, f"{name}[{i}][{j}] was changed")
        for (off, _), got in zip(scaled_blocks(doc), [res["total"]] + list(res["blocks"].values())):
            for i in off:
                self.assertTrue(all(v == 0.0 for v in list(got[i]) + list(got[:, i])), f"row {i} without an error is not zero")
        lows = [min(jacobi_eigh(m)[0]) for _, m in scaled_blocks(doc) if m]
        if self.bc._ok(res):
            self.assertGreaterEqual(min(lows, default=0.0), -1e-9, "accepted, but a block or the total has a negative eigenvalue")
            for m in [total] + list(want.values()):
                scale = max(1.0, max(abs(v) for row in m for v in row))
                self.assertGreaterEqual(min(jacobi_eigh(m)[0]) / scale, -1e-9, "accepted with a negative raw eigenvalue")
        else:
            self.assertLess(min(lows, default=0.0), -1e-11, "refused, but every matrix is positive semidefinite")

    def test_refused_build_writes_nothing(self):
        """A user correlation that is not PSD: the CLI reports status failed and writes no --out matrix."""
        import json
        import subprocess
        doc = {"x": [1.0, 2.0, 3.0], "sources": [{"name": "u", "model": "matrix", "sigma": [1.0, 1.0, 1.0],
                                                  "correlation": [[1, 0.9, -0.9], [0.9, 1, 0.9], [-0.9, 0.9, 1]]}]}
        with tempfile.TemporaryDirectory() as td:
            inp, out = Path(td) / "in.json", Path(td) / "cov.json"
            inp.write_text(json.dumps(doc), encoding="utf-8")
            p = subprocess.run([sys.executable, "-I", self.bc.__file__,
                                "build", "--input", str(inp), "--out", str(out)], capture_output=True, text=True, timeout=120)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertEqual(json.loads(p.stdout)["status"], "failed")
            self.assertFalse(out.exists())


@unittest.skipUnless(HAVE, SKIP)
class SeedProperties(unittest.TestCase):
    @fast(10)
    @given(st.integers(0, 2**31 - 1))
    def test_same_seed_same_result(self, seed):
        """Seeded tools repeat bit for bit: toy coverage, the toy-calibrated profile limit, the boundary toys and a
        model-spec toy ensemble run through toy_ensemble."""
        self.assertEqual(pd.coverage(3.0, 0.6827, 100, seed), pd.coverage(3.0, 0.6827, 100, seed))
        self.assertEqual(ll.profile_limit(4, 2.0, 0.5, 0.9, 100, seed), ll.profile_limit(4, 2.0, 0.5, 0.9, 100, seed))
        self.assertEqual(toys.boundary(3, 1.5, 100, seed), toys.boundary(3, 1.5, 100, seed))
        card = {"poi": "mu", "ensemble": "conditional-fluctuated-aux",
                "channels": [{"name": "c", "role": "signal-region", "observed": [12, 8]}],
                "samples": [{"name": "s", "channel": "c", "yields": [3.0, 5.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                            {"name": "b", "channel": "c", "yields": [9.0, 4.0],
                             "modifiers": [{"type": "constrained-normalization", "parameter": "nb", "hi": 1.1, "lo": 0.9}]}],
                "constraints": [{"parameter": "nb", "kind": "auxiliary-measurement", "aux_id": "nb-aux", "form": "gaussian"}]}
        model = ms.from_document(card)
        runs = [tens.run(tens.EnsembleSpec("conditional-fluctuated-aux", seed, 20), model.toy_generator(
            "conditional-fluctuated-aux", [1.0, 0.0]), lambda toy, i: (toy.main, toy.aux)) for _ in range(2)]
        self.assertEqual(runs[0]["rows"], runs[1]["rows"])

    def test_different_seeds_are_distributed_as_expected(self):
        """40 seeds x 400 toys of the Garwood coverage at mu = 3.7, cl 0.6827: the covered counts are Binomial(400,
        p) with p the exact coverage (Poisson sum over the n whose interval holds mu). Their mean is within 4 standard
        errors of p, and the dispersion statistic sum (k - 400 p)^2 / (400 p (1 - p)) has a two-sided chi2(40)
        p-value above 1e-4 (identical seeds would give a statistic near 0, correlated seeds an inflated one). The
        seeds are fixed, so the result is the same on every run."""
        mu, cl, n_toys, seeds = 3.7, 0.6827, 400, range(1, 41)
        p = math.fsum(math.exp(k * math.log(mu) - mu - math.lgamma(k + 1)) for k in range(60)
                      if pd.central_interval(k, cl)["lower"] <= mu <= pd.central_interval(k, cl)["upper"])
        hits = [round(pd.coverage(mu, cl, n_toys, s)["coverage"] * n_toys) for s in seeds]
        self.assertGreater(len(set(hits)), 1)
        mean = sum(hits) / len(hits)
        self.assertLess(abs(mean - n_toys * p), 4.0 * math.sqrt(n_toys * p * (1 - p) / len(hits)))
        stat = sum((k - n_toys * p) ** 2 for k in hits) / (n_toys * p * (1 - p))
        upper = toys.chi2_sf(stat, len(hits))
        self.assertGreater(min(upper, 1.0 - upper), 0.5e-4, f"dispersion statistic {stat:.2f} for 40 seeds")


@unittest.skipUnless(HAVE, SKIP)
class CutflowProperties(unittest.TestCase):
    """§7.2 cutflow property on cutflow/1 (hep-statistics R10b, contracts/cutflow.py): the unweighted counts of any
    nested cutflow aggregated from events are non-increasing along every edge and the document validates ok, also with
    steps of zero count; raising one count above its parent's is rejected (CF-03). The second half of the property
    (after a step with zero count the conditional efficiencies are null with a reason, never NaN) belongs to the
    cutflow efficiencies of SEL-2 (cutflow_stats.py)."""

    EFFICIENCIES = "skills/hep-statistics/scripts/cutflow_stats.py"

    @fast(60)
    @given(seed=st.integers(0, 10 ** 6), n=st.integers(0, 60), depth=st.integers(1, 6), bump=st.integers(1, 5))
    def test_counts_non_increasing_and_rise_rejected(self, seed, n, depth, bump):
        from contracts import cutflow
        from tests.contracts import cutflow_fixtures as fx
        rng = random.Random(seed)
        steps = fx.chain_steps([f"s{i}" for i in range(depth)])
        events = fx.random_events(rng, steps, n)
        y = fx.aggregate(events, steps)
        names = [s["name"] for s in steps]
        for parent, child in zip(names, names[1:]):
            self.assertLessEqual(y[child]["n"], y[parent]["n"])
        report, _ = cutflow.read_cutflow(fx.document(steps, [fx.mc_sample("mc", y)]))
        self.assertEqual(report["status"], "ok", report["findings"])
        if depth > 1:
            k = rng.randrange(1, depth)
            y[names[k]]["n"] = y[names[k - 1]]["n"] + bump
            report, _ = cutflow.read_cutflow(fx.document(steps, [fx.mc_sample("mc", y)]))
            self.assertEqual(report["status"], "rejected")
            self.assertIn("cutflow.cf03_count_rises", [f["code"] for f in report["findings"]])

    @fast(40)
    @given(seed=st.integers(0, 10 ** 6), n=st.integers(0, 8), depth=st.integers(2, 6))
    def test_efficiencies_after_a_zero_count_are_null_with_a_reason(self, seed, n, depth):
        """hep-statistics SEL-2: after a step with zero count every following conditional efficiency is null with the
        reason 'undefined: n_parent=0' (no NaN, no division by zero); defined ones equal n_k / n_parent; the JSON
        output holds no NaN or infinity."""
        import importlib.util
        import json
        from contracts import cutflow
        from tests.contracts import cutflow_fixtures as fx
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("cutflow_stats.py needs NumPy and SciPy")
        spec = importlib.util.spec_from_file_location("cutflow_stats_property", ROOT / self.EFFICIENCIES)
        cs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cs)
        rng = random.Random(seed)
        steps = fx.chain_steps([f"s{i}" for i in range(depth)])
        events = fx.random_events(rng, steps, n, signed=False)
        y = fx.aggregate(events, steps, weights="unit")
        report, view = cutflow.read_cutflow(fx.document(steps, [fx.mc_sample("mc", y, weights="unit")]))
        self.assertEqual(report["status"], "ok", report["findings"])
        table = cs.efficiency_table(cs.SampleModel(view, view.samples[0], None))
        json.dumps(table, allow_nan=False)
        for row in table["conditional"]:
            parent_n = y[row["parent"]]["n"]
            if parent_n == 0:
                self.assertIsNone(row["estimate"])
                self.assertEqual(row["reason"], "undefined: n_parent=0")
            else:
                self.assertEqual(row["estimate"], y[row["step"]]["n"] / parent_n)

if __name__ == "__main__":
    unittest.main()
