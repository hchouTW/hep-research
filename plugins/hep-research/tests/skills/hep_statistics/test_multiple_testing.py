"""hep-statistics TST-2: multiple_testing.py and the shared core/stats/multiplicity.py (spec Part B section 6.3).

Four-part test set (section 7.1): oracle (SciPy's false_discovery_control for BH and BY, closed forms for Bonferroni,
Holm and Sidak), coverage (BH controls the FDR in toys under independence and under positively correlated one-sided
Gaussian tests; the two-sided correlated case is reported, not asserted), negative benchmarks (rejected inputs, the
routes of bh and sidak) and ledger propagation (the route reaches the statistical result and the publication gate).
Property tests (Hypothesis, skipped without it) and the equality of the shared code with the code it replaced (the
former core/simcal/closure.py holm() and check_definitions.py formulas) complete it. All inputs SYNTHETIC.

Toy acceptance, fixed before the first run (TST-2 record, Design): m = 20 one-sided Gaussian tests, m0 = 16 true
nulls (mean 0), 4 alternatives (mean 2.5), q = 0.10, N = 20000 toys per configuration, seed 20261207 + configuration
index. Asserted: estimated FDR <= q + z_{1-alpha/m_a} sigma (sigma = standard error of the mean false-discovery
proportion, alpha = 0.05, m_a = 4 pre-registered comparisons: three configurations and the independence oracle
FDR = q m0 / m = 0.08 within z_{1-alpha/(2 m_a)} sigma). Configurations: independent; equicorrelated rho = 0.5;
Toeplitz rho_ij = 0.8^|i-j|. Section 7.1 toy count with C = q, delta = min(0.03, 0.3 q) = 0.03: N >= z^2 C (1-C) /
delta^2 = 502, and a binomial error <= 0.01 needs N >= 900; 20000 is used. Negative control: rejecting every p <= q
without correction exceeds the same bound. Reported: equicorrelated rho = 0.5 with two-sided p-values.
"""
import contextlib
import importlib.util
import io
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402
from core.stats import multiplicity as mt  # noqa: E402

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None
try:
    from scipy.stats import false_discovery_control
except ImportError:  # pragma: no cover
    false_discovery_control = None
try:
    from hypothesis import given, settings
    from hypothesis import strategies as st
except ImportError:  # pragma: no cover
    given = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/multiple_testing.py"
P5 = [0.001, 0.008, 0.039, 0.041, 0.27]

# pre-registered toy design (module docstring)
M_TESTS, M0, SHIFT, Q, N_TOYS, SEED = 20, 16, 2.5, 0.10, 20000, 20261207
Z_BOUND = 2.241402727604947   # z_{1 - 0.05/4}
Z_ORACLE = 2.4977054744632    # z_{1 - 0.05/8}


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"tst2_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MULTIPLE_TESTING = load_script("multiple_testing")


def cli(method, doc, *extra, appl=None):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "in.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        argv = [method, "--input", str(path), *extra]
        if appl is not None:
            ap_path = Path(td) / "appl.json"
            ap_path.write_text(json.dumps(appl))
            argv += ["--applicability", str(ap_path)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = MULTIPLE_TESTING.main(argv)
    return code, json.loads(buf.getvalue())


def item(out, name):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name]
    return hits[0] if hits else None


def equicorr(m, rho):
    return [[1.0 if i == j else rho for j in range(m)] for i in range(m)]


class Oracle(unittest.TestCase):
    def test_closed_forms(self):
        self.assertEqual(mt.adjust(P5, "bonferroni"), [min(1.0, 5 * p) for p in P5])
        for a, b in zip(mt.adjust(P5, "holm"), [0.005, 0.032, 0.117, 0.117, 0.27]):
            self.assertAlmostEqual(a, b, places=15)
        for a, p in zip(mt.adjust(P5, "sidak"), P5):
            self.assertAlmostEqual(a, 1 - (1 - p) ** 5, places=14)
        self.assertAlmostEqual(mt.by_constant(5), 137 / 60, places=15)
        self.assertEqual(mt.reject(P5, "holm", 0.05), [True, True, False, False, False])
        self.assertEqual(mt.reject(P5, "bh", 0.05), [True, True, False, False, False])
        self.assertEqual(mt.reject(P5, "bh", 0.06), [True, True, True, True, False])  # step-up: p_(3) passes via k = 4

    def test_adjusted_never_below_p(self):
        rng = random.Random(3)
        for _ in range(2000):
            p = [rng.random() for _ in range(rng.randint(1, 40))]
            for method in mt.METHODS:
                self.assertTrue(all(a >= x for a, x in zip(mt.adjust(p, method), p)), (method, p))

    def test_tiny_p_values_keep_precision(self):
        self.assertAlmostEqual(mt.adjust([1e-18, 0.5], "sidak")[0] / 2e-18, 1.0, places=12)
        self.assertAlmostEqual(mt.sidak_level(1e-12, 10) / 1e-13, 1.0, places=9)

    @unittest.skipIf(false_discovery_control is None or np is None, "SciPy >= 1.11 and NumPy needed")
    def test_step_up_procedures_equal_scipy(self):
        rng = random.Random(7)
        for m in (1, 2, 5, 37, 200):
            for _ in range(20):
                p = [rng.random() ** 3 for _ in range(m)]
                if rng.random() < 0.3:
                    p[0] = p[-1]  # a tie
                for method in ("bh", "by"):
                    ref = false_discovery_control(np.array(p), method=method)
                    for a, b in zip(mt.adjust(p, method), ref):
                        self.assertAlmostEqual(a, float(b), delta=1e-12)
                    for q in (0.01, 0.05, 0.2):
                        rej = mt.reject(p, method, q)
                        self.assertEqual(rej, [float(b) <= q for b in ref])  # generic p: no value at a threshold

    def test_familywise_rate_and_levels(self):
        self.assertAlmostEqual(mt.familywise_rate(0.025, 3, True), 1 - 0.975 ** 3, places=15)
        self.assertAlmostEqual(mt.familywise_rate(0.025, 3, False), 0.075, places=15)
        self.assertEqual(mt.familywise_rate(0.5, 3, False), 1.0)
        self.assertAlmostEqual(mt.familywise_rate(mt.sidak_level(0.05, 20), 20, True), 0.05, places=14)
        self.assertEqual(mt.intersection_union_level(0.05), 0.05)
        for bad in ((0, 3), (1, 3), (0.05, 0), (0.05, True), (float("nan"), 2)):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, mt.bonferroni_level, *bad)


@unittest.skipIf(np is None, "NumPy needed for the toys")
class FalseDiscoveryToys(unittest.TestCase):
    """The pre-registered toy acceptance (module docstring)."""

    @staticmethod
    def z_samples(cov, seed):
        rng = np.random.default_rng(seed)
        z = rng.multivariate_normal(np.zeros(M_TESTS), np.asarray(cov), size=N_TOYS, method="cholesky")
        z[:, M0:] += SHIFT
        return z

    @staticmethod
    def false_discovery_proportion(pvals, rule):
        out = np.empty(len(pvals))
        for t, p in enumerate(pvals):
            rej = rule(list(p))
            r = sum(rej)
            out[t] = sum(rej[:M0]) / r if r else 0.0
        return out

    @staticmethod
    def one_sided(z):
        return 0.5 * np.vectorize(math.erfc)(z / math.sqrt(2.0))

    def estimate(self, cov, seed, rule=None, two_sided=False):
        z = self.z_samples(cov, seed)
        p = 2 * self.one_sided(np.abs(z)) if two_sided else self.one_sided(z)
        f = self.false_discovery_proportion(p, rule or (lambda x: mt.reject(x, "bh", Q)))
        return float(f.mean()), float(f.std(ddof=1) / math.sqrt(N_TOYS))

    def test_benjamini_hochberg_controls_the_false_discovery_rate(self):
        configs = {"independent": equicorr(M_TESTS, 0.0), "equicorrelated-0.5": equicorr(M_TESTS, 0.5),
                   "toeplitz-0.8": [[0.8 ** abs(i - j) for j in range(M_TESTS)] for i in range(M_TESTS)]}
        for k, (name, cov) in enumerate(configs.items()):
            with self.subTest(name):
                fdr, sigma = self.estimate(cov, SEED + k)
                print(f"\nTST-2 BH {name}: FDR = {fdr:.4f} +- {sigma:.4f}, bound {Q + Z_BOUND * sigma:.4f}",
                      file=sys.stderr)
                self.assertLessEqual(fdr, Q + Z_BOUND * sigma, (name, fdr, sigma))
                if name == "independent":  # BH 1995: FDR = q m0 / m exactly for independent continuous p-values
                    self.assertLessEqual(abs(fdr - Q * M0 / M_TESTS), Z_ORACLE * sigma, (fdr, sigma))

    def test_negative_control_uncorrected_exceeds_the_bound(self):
        fdr, sigma = self.estimate(equicorr(M_TESTS, 0.0), SEED, rule=lambda x: [p <= Q for p in x])
        self.assertGreater(fdr, Q + Z_BOUND * sigma)

    def test_two_sided_correlated_is_reported(self):
        fdr, sigma = self.estimate(equicorr(M_TESTS, 0.5), SEED + 3, two_sided=True)
        print(f"\nTST-2 reported (not asserted): BH, two-sided, equicorrelated rho = 0.5: FDR = {fdr:.4f} +- "
              f"{sigma:.4f} (q = {Q})", file=sys.stderr)
        self.assertTrue(math.isfinite(fdr))


class Negative(unittest.TestCase):
    def test_rejected_inputs(self):
        cases = {
            "p above one": {"pvalues": [0.2, 1.5]},
            "negative p": {"pvalues": [-0.1]},
            "nan": {"pvalues": [float("nan")]},
            "empty": {"pvalues": []},
            "not a list": {"pvalues": "0.1"},
            "bool": {"pvalues": [True]},
            "unknown field": {"pvalues": [0.1], "family": "x"},
            "bad dependence": {"pvalues": [0.1], "dependence": "positive"},
            "prds without sidedness": {"pvalues": [0.1, 0.2], "dependence": "prds"},
            "gaussian without correlation": {"pvalues": [0.1, 0.2], "dependence": "gaussian", "sidedness": "one-sided"},
            "correlation without gaussian": {"pvalues": [0.1, 0.2], "correlation": equicorr(2, 0.1)},
            "wrong shape": {"pvalues": [0.1, 0.2], "dependence": "gaussian", "sidedness": "one-sided",
                            "correlation": equicorr(3, 0.1)},
            "not unit diagonal": {"pvalues": [0.1, 0.2], "dependence": "gaussian", "sidedness": "one-sided",
                                  "correlation": [[2, 0], [0, 1]]},
            "asymmetric": {"pvalues": [0.1, 0.2], "dependence": "gaussian", "sidedness": "one-sided",
                           "correlation": [[1, 0.2], [0.3, 1]]},
            "not semidefinite": {"pvalues": [0.1, 0.2, 0.3], "dependence": "gaussian", "sidedness": "one-sided",
                                 "correlation": equicorr(3, -0.9)},
        }
        cases["duplicate names"] = '{"pvalues": {"a": 0.01, "a": 0.02, "b": 0.03}}'  # raw text: json.dumps cannot
        for name, doc in cases.items():
            for method in ("holm", "bh"):
                with self.subTest(name=name, method=method):
                    code, out = cli(method, doc, "--level", "0.05")
                    self.assertEqual((code, out["status"]), (2, "rejected"), out)
        code, out = cli("bonferroni", '{"pvalues": {"a": 0.01, "a": 0.02, "b": 0.03}}')
        self.assertEqual(code, 2)
        self.assertIn("repeated key", out["error"])
        for level in ("0", "1", "nan"):
            code, out = cli("holm", {"pvalues": [0.1]}, "--level", level)
            self.assertEqual(code, 2)

    def test_p_range_is_the_declared_reject(self):
        code, out = cli("by", {"pvalues": [0.2, 1.5]})
        self.assertEqual(code, 2)
        self.assertIn("p-values-in-unit-interval", out["error"])

    def test_semidefinite_full_correlation_is_accepted(self):
        code, out = cli("sidak", {"pvalues": [0.01, 0.02], "dependence": "gaussian", "sidedness": "one-sided",
                                  "correlation": equicorr(2, 1.0)}, "--level", "0.05")
        self.assertEqual((code, out["method"]), (0, "sidak"))

    def test_benjamini_hochberg_routes_to_benjamini_yekutieli(self):
        routed = {
            "undeclared": {"pvalues": P5},
            "arbitrary": {"pvalues": P5, "dependence": "arbitrary"},
            "prds two-sided": {"pvalues": P5, "dependence": "prds", "sidedness": "two-sided"},
            "gaussian two-sided": {"pvalues": P5, "dependence": "gaussian", "sidedness": "two-sided",
                                   "correlation": equicorr(5, 0.3)},
            "gaussian negative correlation": {"pvalues": P5[:2], "dependence": "gaussian", "sidedness": "one-sided",
                                              "correlation": [[1, -0.2], [-0.2, 1]]},
        }
        for name, doc in routed.items():
            with self.subTest(name):
                code, out = cli("bh", doc, "--level", "0.05")
                self.assertEqual((code, out["status"], out["method_requested"], out["method"], out["error_rate"]),
                                 (0, "ok", "bh", "by", "FDR"))
                it = item(out, "bh-dependence")
                self.assertEqual((it["result"], it["action"], it["method_switched_to"]),
                                 ("fail", "method-switched", "by"))
                self.assertEqual([t["adjusted_p"] for t in out["tests"]], mt.adjust(doc["pvalues"], "by"))
        kept = {
            "independent": {"pvalues": P5, "dependence": "independent"},
            "prds one-sided": {"pvalues": P5, "dependence": "prds", "sidedness": "one-sided"},
            "gaussian one-sided non-negative": {"pvalues": P5, "dependence": "gaussian", "sidedness": "one-sided",
                                                "correlation": equicorr(5, 0.3)},
        }
        for name, doc in kept.items():
            with self.subTest(name):
                code, out = cli("bh", doc, "--level", "0.05")
                self.assertEqual((code, out["method"], out["n_rejected"]), (0, "bh", 2))
                it = item(out, "bh-dependence")
                self.assertEqual((it["result"], it["action"]), ("pass", "none"))
                self.assertEqual(it["evidence"]["dependence"], doc["dependence"])

    def test_sidak_routes_to_bonferroni(self):
        for name, doc, method in (
                ("undeclared", {"pvalues": P5}, "bonferroni"),
                ("prds", {"pvalues": P5, "dependence": "prds", "sidedness": "one-sided"}, "bonferroni"),
                ("one-sided negative", {"pvalues": P5[:2], "dependence": "gaussian", "sidedness": "one-sided",
                                        "correlation": [[1, -0.2], [-0.2, 1]]}, "bonferroni"),
                ("two-sided negative", {"pvalues": P5[:2], "dependence": "gaussian", "sidedness": "two-sided",
                                        "correlation": [[1, -0.2], [-0.2, 1]]}, "sidak"),
                ("independent", {"pvalues": P5, "dependence": "independent"}, "sidak")):
            with self.subTest(name):
                code, out = cli("sidak", doc, "--level", "0.05")
                self.assertEqual((code, out["method"]), (0, method))
                self.assertEqual(item(out, "sidak-dependence")["action"],
                                 "none" if method == "sidak" else "method-switched")

    def test_methods_without_a_dependence_condition_never_route(self):
        for method in ("bonferroni", "holm", "by"):
            code, out = cli(method, {"pvalues": P5})
            self.assertEqual((code, out["method"]), (0, method))
            self.assertEqual([i["name"] for i in out["assumption_ledger"]], ["p-values-in-unit-interval"])
            self.assertNotIn("n_rejected", out)  # no --level: adjusted p-values only

    def test_a_missing_declaration_is_incomplete_not_ok(self):
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no entry")):
            code, out = cli("bh", {"pvalues": P5, "dependence": "independent"})
        self.assertEqual((code, out["status"]), (3, "incomplete"))


class Ledger(unittest.TestCase):
    def artifact(self, out):
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="p-value",
                            coverage_check="not-checked", coverage_method="not studied (TST-2 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="tst2-ledger",
                            objective="TST-2", created="2026-12-07")
        return ra.build(out, a, None)

    def test_route_reaches_the_artifact_and_the_gate_summary(self):
        code, out = cli("bh", {"pvalues": P5}, "--level", "0.05")
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["bh-dependence"]["action"], "method-switched")

    def test_holds_override_keeps_benjamini_hochberg_and_is_recorded(self):
        appl = {"overrides": [{"condition": "bh-dependence", "holds": True,
                               "justification": "the channels share no events (synthetic test)"}]}
        code, out = cli("bh", {"pvalues": P5}, "--level", "0.05", appl=appl)
        self.assertEqual((code, out["method"]), (0, "bh"))
        it = item(out, "bh-dependence")
        self.assertEqual((it["result"], it["action"], it["override"]["kind"]), ("fail", "none", "assumption"))
        from contracts.validate import publication_gate
        g = publication_gate(self.artifact(out))
        self.assertIn("bh-dependence", [i["name"] for i in g["ledger_summary"]])

    def test_p_range_override_is_refused(self):
        appl = {"overrides": [{"condition": "p-values-in-unit-interval", "holds": True, "justification": "x"}]}
        code, out = cli("holm", {"pvalues": P5}, appl=appl)
        self.assertEqual(code, 2)

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "multiple_testing.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(mt.METHODS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


def former_holm(pvals, alpha):
    """core/simcal/closure.py holm() before TST-2, verbatim."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out, stop = {}, False
    for i, (k, p) in enumerate(items):
        if not stop and p <= alpha / (m - i):
            out[k] = True
        else:
            stop = True
            out[k] = False
    return out


class SharedCode(unittest.TestCase):
    def test_holm_equals_the_former_closure_holm(self):
        rng = random.Random(11)
        for _ in range(500):
            m = rng.randint(1, 12)
            p = {f"t{i}": rng.choice([rng.random() * 0.05, rng.random(), 0.01, 0.025]) for i in range(m)}
            a = rng.choice([0.05, 0.01, 0.1])
            shared = mt.holm(p, a)
            self.assertEqual(list(shared.items()), list(former_holm(p, a).items()))
        for bad in (float("nan"), 1.5, -0.1, "0.01"):  # the former loop accepted these silently
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, mt.holm, {"a": 0.01, "b": bad}, 0.05)

    @unittest.skipIf(np is None, "core/simcal needs NumPy and SciPy")
    def test_closure_uses_the_shared_holm(self):
        try:
            from core.simulator_inference import closure
        except ImportError:  # pragma: no cover
            self.skipTest("SciPy needed")
        p = {"a": 0.001, "b": 0.02, "c": 0.04}
        with mock.patch.object(mt, "holm", wraps=mt.holm) as spy:
            self.assertEqual(closure.holm(p), former_holm(p, 0.05))
        spy.assert_called_once()

    def test_check_definitions_uses_the_shared_levels(self):
        sys.path.insert(0, str(ROOT / "skills" / "hep-computing" / "scripts"))
        import check_definitions as cd
        for n in (1, 2, 20, 1000):
            self.assertEqual(cd.per_bin_alpha(0.05, n, "fail-rejects-compatible"), mt.bonferroni_level(0.05, n))
            self.assertEqual(cd.per_bin_alpha(0.05, n, "fail-rejects-compatible", "sidak"), mt.sidak_level(0.05, n))
            self.assertAlmostEqual(mt.sidak_level(0.05, n), 1 - 0.95 ** (1 / n), places=15)
        self.assertEqual(cd.per_bin_alpha(0.05, 7, "pass-rejects-noncompliant"), 0.05)
        r = cd.rounds_check("threshold", 0.1, [{"alpha": 0.025, "fresh": True}] * 3, option="cap")
        self.assertAlmostEqual(r["overall"], 1 - 0.975 ** 3, places=15)
        with mock.patch.object(mt, "familywise_rate", wraps=mt.familywise_rate) as spy:
            cd.rounds_check("threshold", 0.1, [{"alpha": 0.025, "fresh": False}] * 2, option="cap")
        spy.assert_called_once_with(0.025, 2, False)


@unittest.skipIf(given is None, "hypothesis not installed (test-only dependency)")
class Properties(unittest.TestCase):
    if given is not None:
        pv = st.lists(st.floats(min_value=0.0, max_value=1.0, allow_nan=False), min_size=1, max_size=30)

        @settings(max_examples=200, deadline=None)
        @given(pv, st.randoms(use_true_random=False))
        def test_permutation_equivariance(self, p, rnd):
            perm = list(range(len(p)))
            rnd.shuffle(perm)
            q = [p[i] for i in perm]
            for method in mt.METHODS:
                self.assertEqual(mt.adjust(q, method), [mt.adjust(p, method)[i] for i in perm])
                self.assertEqual(mt.reject(q, method, 0.05), [mt.reject(p, method, 0.05)[i] for i in perm])

        @settings(max_examples=200, deadline=None)
        @given(pv, st.floats(min_value=1e-4, max_value=0.5))
        def test_adjusted_bounds_and_nesting(self, p, level):
            adj = {k: mt.adjust(p, k) for k in mt.METHODS}
            rej = {k: mt.reject(p, k, level) for k in mt.METHODS}
            for k in mt.METHODS:
                for a, x in zip(adj[k], p):
                    self.assertGreaterEqual(a, x * (1 - 1e-12))
                    self.assertLessEqual(a, 1.0)
            for small, large in (("bonferroni", "holm"), ("holm", "bh"), ("by", "bh"), ("bonferroni", "sidak")):
                self.assertTrue(all(b for a, b in zip(rej[small], rej[large]) if a), (small, large, p, level))
            # a rejected p-value is never larger than a non-rejected one (every procedure is monotone in p)
            for k in mt.METHODS:
                kept = [x for x, r in zip(p, rej[k]) if not r]
                if kept:
                    self.assertTrue(all(x <= min(kept) for x, r in zip(p, rej[k]) if r))


if __name__ == "__main__":
    unittest.main()
