"""Exhaustive and third-party oracles for the numerical-guard verdicts of hep-statistics R7b (sci-fix evidence).

tests/core/test_fault_injection.py pins one or two inputs per guard. Here every case of a stated finite domain goes
through the same interface the parent commit has, and the expected verdict comes from the guard's stated rule, applied
to a quantity computed in the test without the plugin: exact rational arithmetic (fractions), SymPy eigenvalues, SciPy
binomial bounds and scipy.optimize.brute. The thresholds of the rules marked [Proposal] (10 background events, 10
effective entries, p < 1e-3, condition number 1e6, the binomial error of the failed-toy fraction) are taken as given:
these tests check the verdict and the quantity it judges, not that a threshold is well chosen. No case of a domain
lies exactly on a threshold unless the test says so. All inputs SYNTHETIC."""
import contextlib
import importlib.util
import io
import itertools
import json
import math
import random
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False
try:
    import scipy  # noqa: F401
    HAVE_SCIPY = True
except ImportError:
    HAVE_SCIPY = False
try:
    import sympy  # noqa: F401
    HAVE_SYMPY = True
except ImportError:
    HAVE_SYMPY = False

from core.stats import template_fit as tf  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_main(main, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(argv)
    return code, json.loads(buf.getvalue())


def _show(wrong, total):
    return f"{len(wrong)} of {total} cases wrong, first: {wrong[:5]}"


@unittest.skipUnless(HAVE_NUMPY and HAVE_SYMPY, "combine_measurements.py needs numpy; the oracle needs sympy")
class NearSingularVerdict(unittest.TestCase):
    """combine_measurements.combine: warned exactly when the condition number of the correlation matrix exceeds 1e10."""

    @staticmethod
    def _doc(rho, n, scales):
        obs = {"quantity": "differential-cross-section",
               "variables": [{"name": "x", "unit": "1", "edges": [-1.0, -0.5]}],
               "phase_space": {"definition": "synthetic", "fiducial": False}, "level": "parton", "frame": "rest",
               "normalization": {"kind": "integrated-luminosity", "value": "not-applicable"},
               "bin_semantics": "bin-averaged", "unit": "pb", "conventions": {"energy_variable": "sqrt_s"}}
        ids = ["alpha:A", "beta:B", "gamma:C"][:n]
        assume = {"justification": "synthetic test assumption", "scope": "this test only"}
        return {"datasets": [{"id": i, "observable": obs, "covariance": "present", "auxiliary": [], "uncertainties": [],
                              "values": [10.0 + 0.5 * k]} for k, i in enumerate(ids)],
                "correlations": [{"between": list(p), "assumption": assume, "source": "alpha:norm"}
                                 for p in itertools.combinations(ids, 2)],
                "joint_covariance": [[scales[i] * scales[j] * (1.0 if i == j else rho) for j in range(n)]
                                     for i in range(n)]}

    def test_every_correlation_against_sympy_eigenvalues(self):
        """Domain: rho = +-(1 - 10^-e), e = 1..13, for two measurements and rho = 1 - 10^-e for three equally
        correlated ones, each with equal and with unequal errors (1, 2^-10, 2^7: powers of two, so the correlation
        matrix is exact): 78 matrices. Oracle: SymPy's exact eigenvalues of the correlation matrix whose off-diagonal
        entry is the exact rational value of the double rho."""
        import combine_measurements as cm
        import sympy
        cases = [(s * (1.0 - 10.0 ** -e), n, sc) for e in range(1, 14) for n, signs in ((2, (1, -1)), (3, (1,)))
                 for s in signs for sc in ((1.0, 1.0, 1.0), (1.0, 2.0 ** -10, 2.0 ** 7))]
        self.assertEqual(len(cases), 78)
        wrong, warned, outs = [], 0, []
        for rho, n, scales in cases:
            r = Fraction(rho)
            q = sympy.Rational(r.numerator, r.denominator)
            ev = sympy.Matrix(n, n, lambda i, j: 1 if i == j else q).eigenvals()
            cond = max(ev) / min(ev)
            want = bool(cond > 10 ** 10)
            warned += want
            out = cm.combine(self._doc(rho, n, scales))
            got = any("near-singular" in w for w in out.get("warnings", []))
            outs.append((rho, n, scales, float(cond), out))
            if (out["status"], got) != ("combined", want):
                wrong.append((rho, n, scales, out["status"], got, float(cond)))
        self.assertEqual(warned, 24)   # e = 10..13: both verdicts occur in the domain
        self.assertEqual(wrong, [], _show(wrong, len(cases)))   # the verdict, before the number a parent lacks
        for rho, n, scales, cond, out in outs:
            # rounding of the double-precision eigenvalues: about n eps on lambda_min, so n eps cond relative
            rel = out["joint_covariance_conditioning"]["condition_number"] / cond - 1.0
            self.assertLessEqual(abs(rel), 1e-14 * cond + 1e-12, (rho, n, scales))


@unittest.skipUnless(HAVE_NUMPY, "look_elsewhere.py needs numpy")
class LowCountVerdict(unittest.TestCase):
    """look_elsewhere.py: warned exactly when the expected background under the signal at the maximum (the bins where
    the template is at least 1% of its peak) is below 10 [Proposal]."""

    @classmethod
    def setUpClass(cls):
        cls.le = _load("look_elsewhere_exhaustive", SCRIPTS / "look_elsewhere.py")

    def _warned(self, d, cmd, b, n, templates, *extra):
        p = Path(d) / "lee.json"
        p.write_text(json.dumps({"background": b, "observed": n, "scan": {
            "parameter": "mass", "grid": list(range(1, len(templates) + 1)), "templates": templates}}))
        code, out = _run_main(self.le.main, [cmd, "--input", str(p), *extra])
        self.assertEqual(code, 0, out)
        return any("outside its domain" in w for w in out.get("warnings", []))

    def test_every_template_support_and_background(self):
        """Domain: one scan point, three bins, template entries from {0, 1/200, 1/50, 1} (63 non-zero templates) and
        backgrounds from {1, 4, 8}: 1701 inputs, the sum 10 (not below the threshold) included. Oracle: the sum over
        the bins with entry >= peak / 100, in exact fractions."""
        values = {0.0: Fraction(0), 0.005: Fraction(1, 200), 0.02: Fraction(1, 50), 1.0: Fraction(1)}
        wrong, total, n_warn = [], 0, 0
        with tempfile.TemporaryDirectory() as d:
            for t in itertools.product(values, repeat=3):
                if not any(t):
                    continue
                peak = max(values[v] for v in t)
                for b in itertools.product((1, 4, 8), repeat=3):
                    want = sum(bi for bi, v in zip(b, t) if values[v] >= peak / 100) < 10
                    got = self._warned(d, "local", [float(v) for v in b], list(b), [list(t)])
                    total, n_warn = total + 1, n_warn + want
                    if got != want:
                        wrong.append((t, b, got, want))
        self.assertEqual(total, 1701)
        self.assertTrue(0 < n_warn < total)
        self.assertEqual(wrong, [], _show(wrong, total))

    def test_the_background_at_the_maximum_is_the_one_judged(self):
        """Domain: three one-bin templates, backgrounds from {1, 9, 10, 40} per bin and an excess in one bin only
        (n = b elsewhere, so q0 = 0 there): 192 inputs, for local, brute and gross-vitells. Oracle: the background of
        the bin that holds the excess, whatever the other bins hold."""
        unit = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        wrong, total = [], 0
        with tempfile.TemporaryDirectory() as d:
            for b in itertools.product((1, 9, 10, 40), repeat=3):
                for j in range(3):
                    n = [3 * v + 5 if i == j else v for i, v in enumerate(b)]
                    for cmd, extra in (("local", ()), ("brute", ("--toys", "20", "--seed", "1")),
                                       ("gross-vitells", ("--toys", "20", "--seed", "1"))):
                        got = self._warned(d, cmd, [float(v) for v in b], n, unit, *extra)
                        total += 1
                        if got != (b[j] < 10):
                            wrong.append((cmd, b, j, got))
        self.assertEqual(total, 576)
        self.assertEqual(wrong, [], _show(wrong, total))


class ToyFailureVerdict(unittest.TestCase):
    """toy_ensemble.coverage and coverage_gate, template_fit.bb_toys and wbb_toys: the failed-toy warnings."""

    @staticmethod
    def _ensemble(n, covered, failed, policy):
        def generate(rng, i):
            if i < failed:
                raise te.ToyFailure("fit_failed")
            return 1 if i < failed + covered else 0
        return te.run(te.EnsembleSpec(kind="plug-in", seed=1, n_toys=n, failure_policy=policy), generate,
                      lambda v, i: v)

    def test_every_count_of_covered_and_failed_toys(self):
        """Domain: every split of 24 toys into covered, not covered and failed (325) x nominal {0.6827, 0.9, 0.95}
        x two failure policies. Oracle: warned exactly when F / N > sqrt(p (1 - p) / N), that is F^2 > N p (1 - p),
        decided in exact fractions."""
        n, wrong, total, n_warn = 24, [], 0, 0
        for policy in ("count-as-noncovering", "count-as-covering"):
            for f in range(n + 1):
                for c in range(n - f + 1):
                    res = self._ensemble(n, c, f, policy)
                    for nominal in ("0.6827", "0.9", "0.95"):
                        p = Fraction(nominal)
                        want = f * f > n * p * (1 - p)
                        cov = te.coverage(res, lambda v: v == 1, float(nominal))
                        total, n_warn = total + 1, n_warn + want
                        if (cov["covered"], cov["failed"], len(cov.get("warnings", []))) != (c, f, int(want)):
                            wrong.append((policy, f, c, nominal, cov.get("warnings"), want))
        self.assertEqual(total, 2 * 325 * 3)
        self.assertTrue(0 < n_warn < total)
        self.assertEqual(wrong, [], _show(wrong, total))

    @unittest.skipUnless(HAVE_SCIPY, "the exact binomial bound of the oracle is scipy.stats.binomtest")
    def test_every_gate_pass_that_rests_on_failed_toys(self):
        """Domain: every split of 40 toys (861), failures counted as covering, nominal 0.9 with max_deficit 0.1.
        Oracle: scipy.stats.binomtest's exact one-sided 95% lower bound of (C + F) / N and of C / N: the gate passes
        when the first reaches 0.8, and the pass is warned exactly when the second does not."""
        from scipy.stats import binomtest
        n = 40
        low = [binomtest(k, n, alternative="greater").proportion_ci(0.95, method="exact").low for k in range(n + 1)]
        self.assertGreater(min(abs(v - 0.8) for v in low), 1e-3)   # no bound near the threshold
        wrong, n_warn, n_quiet = [], 0, 0
        for f in range(n + 1):
            for c in range(n - f + 1):
                gate = te.coverage_gate(te.coverage(self._ensemble(n, c, f, "count-as-covering"), lambda v: v == 1, 0.9),
                                        0.1)
                passes = low[c + f] >= 0.8
                want = passes and low[c] < 0.8
                n_warn, n_quiet = n_warn + want, n_quiet + (passes and not want)
                if (gate["verdict"] == "pass", len(gate.get("warnings", []))) != (passes, int(want)):
                    wrong.append((f, c, gate["verdict"], gate.get("warnings"), want))
        self.assertTrue(n_warn and n_quiet)
        self.assertEqual(wrong, [], _show(wrong, 861))

    def test_every_seed_of_the_template_fit_toys(self):
        """Domain: bb_toys and wbb_toys on three template sizes and seeds 1..3, 20 toys each (18 runs). Oracle: the
        lost toys L = skipped + failed and the used toys U that the run reports (at the parent as well), warned
        exactly when L / 20 > sqrt(0.6827 x 0.3173 / U), that is 10^8 L^2 U > 400 x 6827 x 3173, in integers."""
        toys, wrong, total, n_warn = 20, [], 0, 0
        for scale in (1, 2, 60):
            a, b = [scale, scale, 0], [0, scale, scale]
            docs = ((tf.bb_toys, {"data": [3 * scale, 2 * scale, scale], "templates": {"a": a, "b": b},
                                  "mc_events": {"a": 2 * scale, "b": 2 * scale}}),
                    (tf.wbb_toys, {"data": [3 * scale, 2 * scale, scale], "templates": {
                        "a": {"sumw": a, "sumw2": a}, "b": {"sumw": b, "sumw2": b}}}))
            for fn, doc in docs:
                for seed in range(1, 4):
                    r = fn(doc, toys, seed)
                    lost, used = r["toys_skipped_empty"] + r["toys_failed_fit"], r["toys_used"]
                    self.assertEqual(lost + used, toys)
                    want = 10 ** 8 * lost * lost * used > toys * toys * 6827 * 3173
                    total, n_warn = total + 1, n_warn + want
                    if len(r.get("warnings", [])) != int(want):
                        wrong.append((fn.__name__, scale, seed, lost, used, r.get("warnings")))
        self.assertEqual(total, 18)
        self.assertTrue(0 < n_warn < total)
        self.assertEqual(wrong, [], _show(wrong, total))


class EffectiveEntriesVerdict(unittest.TestCase):
    def test_every_weighted_template_against_its_event_list(self):
        """template_fit.wbb_fit. Domain: a weighted template of three bins, each filled with m events of equal weight
        w from {(1, 1), (2, 3), (4, 1/2), (9, 2)} (64 templates), beside an unweighted one. Oracle: Kish's
        (sum w)^2 / sum w^2 over the explicit event list, in exact fractions; the template is listed as a small
        effective sample, with that value and one warning, exactly when it is below 10 [Proposal], and the ok fit is
        then converged-with-warnings, never converged (a fit on its zero-yield boundary has that status as well, so
        the reverse is not asked); no case equals 10."""
        fills = [(1, Fraction(1)), (2, Fraction(3)), (4, Fraction(1, 2)), (9, Fraction(2))]
        wrong, total, n_small = [], 0, 0
        for bins in itertools.product(fills, repeat=3):
            events = [[w] * m for m, w in bins]
            flat = [w for ev in events for w in ev]
            kish = sum(flat) ** 2 / sum(w * w for w in flat)
            self.assertNotEqual(kish, 10)
            r = tf.wbb_fit({"data": [130, 160, 115], "templates": {
                "s": {"sumw": [float(sum(ev)) for ev in events], "sumw2": [float(sum(w * w for w in ev)) for ev in events]},
                "b": [100, 120, 90]}})
            if r["status"] != "ok":
                wrong.append((bins, r["status"]))
                continue
            small = r.get("small_effective_samples", {})
            want = kish < 10
            total, n_small = total + 1, n_small + want
            told = sum("effective entries" in w for w in r.get("warnings", []))
            ok = set(small) == ({"s"} if want else set()) and told == int(want) and not (
                want and r["artifact_fit_status"] != "converged-with-warnings")
            if not ok or (want and abs(small["s"] / float(kish) - 1) > 1e-12):
                wrong.append((bins, float(kish), r["artifact_fit_status"], small))
        self.assertEqual(wrong, [], _show(wrong, 64))
        self.assertEqual(total, 64)
        self.assertTrue(0 < n_small < total)


class IllConditionedShapeFit(unittest.TestCase):
    def test_every_quadratic_with_a_known_condition_number(self):
        """calorimeter_resolution._minimize (the minimizer of --shape-fit). Domain: f = (A a^2 + 2 r sqrt(A B) a b +
        B b^2) / 2 with curvatures A, B from {1, 100, 10^4} and r = +-(1 - 10^-e), e = 1..7: 126 fits. The Hessian is
        the coefficient matrix, and in its unit-diagonal form (the documented, unit-free rule) it is the correlation
        matrix with eigenvalues 1 +- r, so its condition number (1 + |r|) / (1 - |r|) is known exactly whatever A
        and B: the fit converges, and carries hessian_ill_conditioned exactly when that number is above 1e6
        [Proposal]."""
        cal = _load("calorimeter_resolution_exhaustive",
                    ROOT / "skills" / "hep-detector" / "scripts" / "calorimeter_resolution.py")
        wrong, total, n_warn = [], 0, 0
        for ca, cb in itertools.product((1.0, 100.0, 1e4), repeat=2):
            for e, sign in itertools.product(range(1, 8), (1, -1)):
                r = sign * (1.0 - 10.0 ** -e)

                class Problem:
                    def penalized(self, p, fixed, ca=ca, cb=cb, r=r):
                        a, b = p["a"], p["b"]
                        return (ca * a * a + 2 * r * math.sqrt(ca * cb) * a * b + cb * b * b) / 2
                res = cal._minimize(Problem(), ["a", "b"], {}, {"a": 0.3, "b": -0.2},
                                    {"max_calls": 100000, "max_iter": 60, "edm_tol": 1e-5})
                x = abs(Fraction(r))
                want = (1 + x) / (1 - x) > 10 ** 6
                total, n_warn = total + 1, n_warn + want
                if not res["converged"] or (res.get("warnings") or []) != (["hessian_ill_conditioned"] if want else []):
                    wrong.append((ca, cb, r, res["converged"], res["reasons"], res.get("warnings")))
        self.assertEqual((total, n_warn), (126, 36))
        self.assertEqual(wrong, [], _show(wrong, total))


@unittest.skipUnless(HAVE_NUMPY and HAVE_SCIPY, "covariance_fit.py needs numpy and scipy")
class SingleStartTrap(unittest.TestCase):
    def test_every_start_against_a_brute_force_minimum(self):
        """covariance_fit.fit_datasets, sin(a x) fitted from one start. Domain: the starts 0.2, 0.3, ..., 4.9 (48).
        Oracle: the chi2 of sin(a x) written here with NumPy, its global minimum from scipy.optimize.brute (491
        points on [0.1, 5]) and its p-value from scipy.stats.chi2 at the returned a: every accepted fit with
        p < 1e-3 [Proposal] carries the local-minimum warning and no other fit does; every accepted fit that is not
        at the global minimum has such a p here, so no trapped fit of this domain passes without the warning."""
        import covariance_fit as cf
        import numpy as np
        from scipy import optimize, stats
        rng, sigma = random.Random(2), 0.1
        x = np.array([0.5 * k for k in range(1, 21)])
        y = np.array([math.sin(1.3 * v) + sigma * rng.gauss(0, 1) for v in x])

        def chi2(a):
            return float(np.sum((y - np.sin(float(np.ravel(a)[0]) * x)) ** 2) / sigma ** 2)
        best = float(np.ravel(optimize.brute(chi2, [(0.1, 5.0)], Ns=491, finish=optimize.fmin))[0])
        starts = [round(0.1 * k, 1) for k in range(2, 50)]
        wrong, trapped, at_best = [], 0, 0
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "plug.py").write_text("import numpy as np\n\ndef wave(th, x):\n    return np.sin(th[0] * "
                                             "np.asarray(x))\n", encoding="utf-8")
            for start in starts:
                doc = {"model": "plugin", "x": x.tolist(), "y": y.tolist(), "start": [start],
                       "model_options": {"plugin": {"path": "plug.py", "function": "wave", "n_params": 1}},
                       "cov": [[sigma ** 2 if i == j else 0.0 for j in range(20)] for i in range(20)]}
                try:
                    r = cf.fit_datasets(doc, allow_plugin=True, base_dir=Path(d))
                except cf.CovFitError:
                    continue   # refused, so not a silent result
                a = r["theta"][0]
                poor = bool(stats.chi2.sf(chi2(a), len(x) - 1) < 1e-3)
                glob = abs(a - best) < 1e-3
                trapped, at_best = trapped + (not glob), at_best + glob
                warned = any("local minimum" in w for w in r.get("warnings", []))
                if warned != poor or (not glob and not warned):
                    wrong.append((start, a, chi2(a), warned))
        self.assertGreaterEqual(trapped, 10)
        self.assertGreaterEqual(at_best, 1)
        self.assertEqual(wrong, [], _show(wrong, len(starts)))


class PointEstimateKeyGrammar(unittest.TestCase):
    PREFIXES = ("best_fit_", "bestfit_", "hat_", "sigma_", "err_", "error_", "unc_", "uncertainty_")
    SUFFIXES = ("_hat", "_err", "_error", "_uncertainty", "_unc", "_sigma")

    def test_every_decorated_key_up_to_two_on_each_side(self):
        """contracts.validate, stats.unidentified_point_estimate. Domain: the keys built from the parameter mu and
        from the unlisted name nu with 0 to 2 of 8 prefixes and 0 to 2 of 6 suffixes, in lower, upper and title case
        (2 x 73 x 43 x 3 = 18834), and limit keys of mu (up, upper, upper_95, lower, limit_, cl95_) with the same
        cases. The expected verdict is known from how the key was built: flagged exactly when a point-estimate or
        error decoration of mu, or mu itself, stands there."""
        from contracts.schema import Report
        from contracts.validate import _identifiability_rules

        def flagged(key):
            rep = Report()
            _identifiability_rules({"identified": False, "identifiability": {"method": "profile-scan"},
                                    "parameters_of_interest": ["mu"], "results": {key: 1.0}}, rep)
            return "stats.unidentified_point_estimate" in [f.code for f in rep.findings]
        pre = [""] + ["".join(p) for n in (1, 2) for p in itertools.product(self.PREFIXES, repeat=n)]
        suf = [""] + ["".join(s) for n in (1, 2) for s in itertools.product(self.SUFFIXES, repeat=n)]
        keys = {(p + name + s): name == "mu" for name in ("mu", "nu") for p in pre for s in suf}
        keys.update({k: False for k in ("mu_up", "mu_upper", "mu_upper_95", "mu_lower", "limit_mu", "cl95_mu",
                                        "mu_up_hat", "sigma_limit_mu")})
        self.assertEqual(len(keys), 2 * 73 * 43 + 8)
        wrong = [(k, want) for key, want in keys.items() for k in (key, key.upper(), key.title())
                 if flagged(k) != want]
        self.assertEqual(wrong, [], _show(wrong, 3 * len(keys)))


if __name__ == "__main__":
    unittest.main()
