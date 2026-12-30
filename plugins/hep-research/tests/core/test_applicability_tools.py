"""hep-statistics R6b: the first ten Step 0 default tools check their declared applicability conditions.

R6a-design section 11: T3 (every migrated operation has a declaration, the contracts pass, the table is current), T4
(each declared condition, given an input outside it, gives the run status and exit of design 3.2 and the ledger item
of 5.3), T5 (every on_fail value is exercised), T7 (ledger propagation to the artifact and the gate), T12 (shared
conditions, the ensemble metamorphic test), T13 (declared thresholds equal the former constants; a non-overridable
override is rejected; caps at the limit and one past it). Small synthetic inputs and few toys only.
"""
import contextlib
import copy
import importlib.util
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import poisson_diagnostics as pd  # noqa: E402
from core.stats import statistical_toys as st  # noqa: E402
from core.stats._poisson import MAX_MEAN  # noqa: E402

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
# R4.md: the first ten Step 0 default tools, as (entry, operation id)
FIRST_TEN = [
    ("core/stats/poisson_diagnostics.py", "cls-limit"),
    ("core/stats/poisson_diagnostics.py", "fc-interval"),
    ("core/stats/likelihood_limits.py", "profile-cls"),
    ("core/stats/likelihood_limits.py", "profile-significance"),
    ("core/stats/likelihood_limits.py", "shape-limit"),
    ("core/stats/statistical_toys.py", "unfold-scan"),
    ("core/stats/statistical_toys.py", "ratio-cov"),
    ("skills/hep-statistics/scripts/covariance_fit.py", "fit"),
    ("skills/hep-statistics/scripts/combine_measurements.py", "combine"),
    ("skills/hep-statistics/scripts/sensitivity_and_gof.py", "gof"),
]


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"r6b_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(main, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(argv)
    return code, json.loads(buf.getvalue())


def item(out, name):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name]
    return hits[0] if hits else None


class T3Migration(unittest.TestCase):
    def test_every_first_ten_operation_is_declared_and_the_table_is_current(self):
        table = ap.table()["entries"]
        for entry, op in FIRST_TEN:
            with self.subTest(entry=entry, op=op):
                decl = table[entry][op]
                self.assertEqual(set(decl["shared"]), set(ap.SHARED))
                contract = json.loads((ROOT / "contracts" / "tool_contracts" /
                                       f"{Path(entry).stem}.json").read_text())
                self.assertEqual(contract["contract_version"], "1.2.0")
                ops = {o["operation_id"]: o for o in contract["operations"]}
                self.assertEqual(ops[op]["applicability"], decl)
                self.assertIn({"flag": "--applicability", "input": "applicability"}, ops[op]["invocation"]["options"])
        sys.path.insert(0, str(ROOT / "tools"))
        import build_applicability_table as bt
        self.assertEqual(bt.render(bt.build()), (ROOT / "core" / "stats" / "applicability_table.json").read_text())

    def test_the_contracts_pass_without_the_help_check(self):
        from contracts.tool_contract import check
        for stem in sorted({Path(e).stem for e, _ in FIRST_TEN}):
            with self.subTest(stem):
                doc = json.loads((ROOT / "contracts" / "tool_contracts" / f"{stem}.json").read_text())
                res = check(doc, help_check=False)
                self.assertEqual(res["status"], "pass", res["findings"])

    def test_validated_by_paths_exist_and_are_never_opened_at_run_time(self):
        for entry, ops in ap.table()["entries"].items():
            for op, decl in ops.items():
                for ref in decl["validated_by"]:
                    self.assertTrue((ROOT / ref).is_file(), f"{entry} {op}: {ref}")
        real_open = open
        opened = []

        def spy(path, *a, **k):
            opened.append(str(path))
            return real_open(path, *a, **k)
        with mock.patch("builtins.open", spy):
            run(pd.main, ["cls-limit", "--n", "1", "--b", "1"])
        self.assertFalse([p for p in opened if "/tests/" in p], opened)

    def test_a_missing_declaration_is_incomplete_not_ok(self):
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no entry")):
            code, out = run(pd.main, ["cls-limit", "--n", "1", "--b", "1"])
        self.assertEqual((code, out["status"]), (3, "incomplete"))


class T4Conditions(unittest.TestCase):
    """One input outside each declared condition of the ten operations: status, exit and ledger item."""

    def assert_item(self, out, name, result, action):
        it = item(out, name)
        self.assertIsNotNone(it, (name, out.get("assumption_ledger")))
        self.assertEqual((it["result"], it["action"]), (result, action), it)
        return it

    def assert_rejected(self, main, argv, cond=None):
        code, out = run(main, argv)
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        if cond:
            self.assertIn(cond, out["error"])

    # ---- poisson_diagnostics
    def test_cls_limit(self):
        self.assert_rejected(pd.main, ["cls-limit", "--n", "3", "--b", str(2 * MAX_MEAN)], "poisson-mean-accuracy")
        code, out = run(pd.main, ["cls-limit", "--n", "2", "--b", "3", "--sigma-b", "0.5", "--nodes", "10"])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assert_item(out, "background-known", "fail", "warned")
        self.assertTrue(any(w.startswith("background-known") for w in out["warnings"]))
        self.assert_item(out, "flip-flopping", "not-checked", "none")
        code, out = run(pd.main, ["cls-limit", "--n", "2", "--b", "3"])
        self.assert_item(out, "background-known", "pass", "none")
        self.assertNotIn("warnings", out)

    def test_fc_interval(self):
        self.assert_rejected(pd.main, ["fc-interval", "--n", "3", "--b", "600"], "fc-total-mean")
        code, out = run(pd.main, ["fc-interval", "--n", "2", "--b", "1", "--sigma-b", "0.3", "--step", "0.05",
                                  "--nodes", "10"])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assert_item(out, "background-known", "fail", "warned")
        self.assertIsNone(item(out, "flip-flopping"))  # a unified construction: declared as not applying

    # ---- likelihood_limits
    def test_profile_cls(self):
        self.assert_rejected(ll.main, ["profile-cls", "--n", "200000", "--b", "10", "--seed", "1"],
                             "poisson-mean-accuracy")
        code, out = run(ll.main, ["profile-cls", "--n", "3", "--b", "2", "--sigma-b", "1.5", "--toys", "200",
                                  "--expected-toys", "0", "--seed", "4"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assert_item(out, "gaussian-constraint-width", "fail", "warned")
        self.assert_item(out, "ensemble-consistency", "pass", "none")
        self.assert_item(out, "flip-flopping", "not-checked", "none")

    def test_profile_significance(self):
        code, out = run(ll.main, ["profile-significance", "--n", "8", "--b", "2", "--sigma-b", "1.2", "--toys",
                                  "300", "--seed", "1"])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "gaussian-constraint-width", "fail", "warned")
        # seeded: each case has one known verdict of the calibration gate
        self.assertEqual(out["asymptotic_calibration"]["verdict"], "consistent")
        it = self.assert_item(out, "asymptotic-counts", "fail", "calibrated")
        self.assertEqual(it["calibration"]["n_toys"], 300)
        code, out = run(ll.main, ["profile-significance", "--n", "5", "--b", "2", "--toys", "2000", "--seed", "1"])
        self.assertEqual((code, out["status"], out["asymptotic_calibration"]["verdict"]), (0, "ok", "inapplicable"))
        it = self.assert_item(out, "asymptotic-counts", "fail", "method-switched")
        self.assertEqual(it["method_switched_to"], "p_value_toys")
        # an undecided calibration is incomplete, exit 3 (spec Part B 3.6), not ok
        code, out = run(ll.main, ["profile-significance", "--n", "12", "--b", "2", "--toys", "2000", "--seed", "1"])
        self.assertEqual((code, out["status"], out["asymptotic_calibration"]["verdict"]), (3, "incomplete", "unresolved"))
        self.assertEqual(out["incomplete_reasons"], ["calibration-undecided"])
        self.assert_item(out, "asymptotic-counts", "inconclusive", "none")
        code, out = run(ll.main, ["profile-significance", "--n", "40", "--b", "25", "--toys", "200", "--seed", "1"])
        self.assert_item(out, "asymptotic-counts", "pass", "none")

    def test_shape_limit(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.json"
            p.write_text(json.dumps({"bins": [{"n": 4, "b": 3.0, "s": 1.0}, {"n": 2, "b": 1.5, "s": 0.8}],
                                     "nuisances": [{"name": "bkg", "kind": "background_norm", "sigma": 0.1}]}))
            code, out = run(ll.main, ["shape-limit", "--input", str(p), "--seed", "1"])
            self.assertEqual((code, out["status"], out["incomplete_reasons"]), (3, "incomplete", ["calibration-not-done"]))
            self.assert_item(out, "asymptotic-counts", "fail", "none")
            self.assert_item(out, "fit-converged", "pass", "none")
            self.assertIsNone(item(out, "ensemble-consistency"))  # no toys were generated
            code, out = run(ll.main, ["shape-limit", "--input", str(p), "--seed", "1", "--toys", "200"])
            self.assertEqual((code, out["status"], out["asymptotic_calibration"]["verdict"]), (0, "ok", "consistent"))
            self.assertEqual(self.assert_item(out, "asymptotic-counts", "fail", "calibrated")["calibration"]["n_toys"],
                             200)
            self.assert_item(out, "ensemble-consistency", "pass", "none")
            code, out = run(ll.main, ["shape-limit", "--input", str(p), "--seed", "1", "--cls-toys", "100",
                                      "--cls-points", "8"])
            self.assertEqual((code, out["status"]), (0, "ok"))
            it = self.assert_item(out, "asymptotic-counts", "fail", "method-switched")
            self.assertEqual(it["method_switched_to"], "toy_cls")
            self.assert_item(out, "ensemble-consistency", "pass", "none")
            orig = ll.newton_fit
            with mock.patch.object(ll, "newton_fit",
                                   lambda f, x0, fixed_first=False, max_iter=60: orig(f, x0, fixed_first, 0)), \
                    mock.patch.object(ll._ShapeModel, "_others", lambda *_a, **_k: []):     # nor the second fitter
                code, out = run(ll.main, ["shape-limit", "--input", str(p), "--seed", "1"])
            self.assertEqual((code, out["status"]), (1, "failed"))  # failed outranks the incomplete calibration
            self.assert_item(out, "fit-converged", "fail", "none")

    def test_shape_limit_uses_the_smallest_bin_background(self):
        """asymptotic-counts compares min(b) over the bins, not max(b), with the threshold (bins mixed above/below)."""
        for bs, want in (((25.0, 3.0), "fail"), ((3.0, 25.0), "fail"), ((25.0, 12.0), "pass")):
            with self.subTest(bs), tempfile.TemporaryDirectory() as d:
                p = Path(d) / "m.json"
                p.write_text(json.dumps({"bins": [{"n": int(b), "b": b, "s": 1.0} for b in bs]}))
                code, out = run(ll.main, ["shape-limit", "--input", str(p), "--seed", "1"])
                it = self.assert_item(out, "asymptotic-counts", want, "none")
                self.assertEqual(it["evidence"]["value"], min(bs))
                self.assertEqual(code, 3 if want == "fail" else 0)

    # ---- statistical_toys
    def test_unfold_scan(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "u.json"
            p.write_text(json.dumps({"response": [[0.7, 0.0], [0.6, 0.9]], "truth": [10, 10]}))
            self.assert_rejected(st.main, ["unfold-scan", "--input", str(p), "--toys", "10", "--seed", "1"],
                                 "response-probabilities")
            p.write_text(json.dumps({"response": [[0.7, 0.0], [0.2, 0.0]], "truth": [10, 10]}))
            self.assert_rejected(st.main, ["unfold-scan", "--input", str(p), "--toys", "10", "--seed", "1"],
                                 "truth-efficiency")
            p.write_text(json.dumps({"response": [[0.8, 0.1], [0.1, 0.8]], "truth": [50, 40], "max_iterations": 1}))
            code, out = run(st.main, ["unfold-scan", "--input", str(p), "--toys", "20", "--seed", "1"])
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assert_item(out, "scan-minimum-interior", "fail", "warned")
            self.assert_item(out, "response-probabilities", "pass", "none")

    def test_ratio_cov(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.json"
            p.write_text(json.dumps({"numerator": [2 * MAX_MEAN, 50], "denominator": [100, 200], "systematics": []}))
            self.assert_rejected(st.main, ["ratio-cov", "--input", str(p), "--toys", "50", "--seed", "1"],
                                 "poisson-mean-accuracy")
            p.write_text(json.dumps({"numerator": [5, 5], "denominator": [0.001, 0.001], "systematics": []}))
            self.assert_rejected(st.main, ["ratio-cov", "--input", str(p), "--toys", "50", "--seed", "1"])
            p.write_text(json.dumps({"numerator": [100, 50], "denominator": [3, 200], "systematics": []}))
            code, out = run(st.main, ["ratio-cov", "--input", str(p), "--toys", "300", "--seed", "1"])
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assert_item(out, "zero-denominator-fraction", "fail", "warned")
            self.assert_item(out, "nonzero-denominator-toys", "pass", "none")

    # ---- hep-statistics scripts
    @unittest.skipUnless(HAVE_NUMPY, "covariance_fit.py needs numpy")
    def test_covariance_fit(self):
        cf = load_script("covariance_fit")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps({"y": [1.0, 1.1], "cov": [[0.01, 0.01], [0.01, 0.01]], "model": "constant"}))
            code, out = run(cf.main, ["fit", "--input", str(p)])
            self.assertEqual((code, out["status"]), (1, "refused"))
            self.assert_item(out, "covariance-nonsingular", "fail", "none")
            p.write_text(json.dumps({"y": [1.0, 1.1, 0.9], "x": [2.0, 2.0, 2.0], "cov": [[0.01, 0, 0], [0, 0.01, 0],
                                                                                         [0, 0, 0.01]], "model": "line"}))
            code, out = run(cf.main, ["fit", "--input", str(p)])
            self.assertEqual((code, out["status"]), (1, "refused"))
            self.assert_item(out, "fit-converged", "fail", "none")
            p.write_text(json.dumps({"y": [1.0, 1.1, 0.9], "cov": [[1, 0, 0], [0, 1e-11, 0], [0, 0, 1]],
                                     "model": "constant"}))
            code, out = run(cf.main, ["fit", "--input", str(p)])
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assert_item(out, "covariance-conditioning", "fail", "warned")
            rel = [[0.04] * 3] * 3
            p.write_text(json.dumps({"y": [1.0, 1.1, 0.9], "cov": [[0.01, 0, 0], [0, 0.01, 0], [0, 0, 0.01]],
                                     "model": "constant", "multiplicative": {"relative_cov": rel, "mode": "data"}}))
            code, out = run(cf.main, ["fit", "--input", str(p)])
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assert_item(out, "multiplicative-mode-not-data", "fail", "warned")
        # a stalled grid optimizer (synthetic output: the grid path needs a full measurement chain)
        ctx = ap.Context(ap.load(cf.ENTRY, "fit"))
        cf._ledger_ok(ctx, {"fits": [{"converged": False, "covariance": {"condition_number": 3.0}}]})
        out = ctx.finish({"status": "failed"}, "failed")
        self.assert_item(out, "grid-optimizer-converged", "fail", "none")
        self.assert_item(out, "grid-minimum-inside", "pass", "none")
        self.assertEqual(out["status"], "failed")

    def test_covariance_fit_refusals_are_typed(self):
        """Each refusal of a declared condition carries it on CovFitError.condition (no message matching): the KKT and
        boundary-minimum refusals, a non-finite grid chi2 and the grid edge each give their ledger item."""
        cf = load_script("covariance_fit")
        for message, condition in (("the active set of the bounds did not settle", "fit-converged"),
                                   ("parameters on their bounds (0 at 0) are not a valid boundary minimum",
                                    "fit-converged"),
                                   ("the grid fit did not converge (non-finite chi2)", "fit-converged"),
                                   ("the best fit lies on the lower grid edge of a", "grid-minimum-inside"),
                                   ("reworded: the covariance has no inverse", "covariance-nonsingular")):
            with self.subTest(message), tempfile.TemporaryDirectory() as d:
                p = Path(d) / "c.json"
                p.write_text(json.dumps({"y": [1.0, 1.1], "cov": [[0.01, 0], [0, 0.01]], "model": "constant"}))

                def refuse(*a, **k):
                    raise cf.CovFitError(message, condition=condition)
                with mock.patch.object(cf, "fit", refuse):
                    code, out = run(cf.main, ["fit", "--input", str(p)])
                self.assertEqual((code, out["status"]), (1, "refused"), out)
                self.assert_item(out, condition, "fail", "none")
        src = (SCRIPTS / "covariance_fit.py").read_text()
        self.assertNotIn("startswith(prefix)", src)
        for cond in ("covariance-nonsingular", "fit-converged", "grid-minimum-inside"):
            self.assertIn(f'condition="{cond}"', src)

    @unittest.skipUnless(HAVE_NUMPY, "combine_measurements.py needs numpy")
    def test_combine_measurements(self):
        cm = load_script("combine_measurements")
        base = json.loads((ROOT / "skills/hep-statistics/assets/combine.example.json").read_text())
        code, out = run(cm.main, [str(ROOT / "skills/hep-statistics/assets/combine.example.json")])
        self.assertEqual((code, out["status"]), (0, "combined"))
        for name in ("combination-plan", "cross-blocks-consistent", "joint-covariance-positive-definite"):
            self.assert_item(out, name, "pass", "none")
        cases = {"combination-plan": lambda doc: doc["datasets"][1].update(covariance="absent"),
                 "joint-covariance-positive-definite": lambda doc: [r.__setitem__(i, -abs(r[i]) - 1.0)
                                                                    for i, r in enumerate(doc["joint_covariance"])]}
        n = len(base["datasets"][0]["values"])
        if len(base["datasets"]) == 2:
            def flip_cross(doc):
                c = doc["joint_covariance"]
                nonzero = any(c[i][n + j] for i in range(n) for j in range(n))
                for i in range(n):
                    for j in range(n):
                        c[i][n + j] = c[n + j][i] = 0.0 if nonzero else 0.1 * min(c[i][i], c[n + j][n + j]) ** 0.5
            cases["cross-blocks-consistent"] = flip_cross
        with tempfile.TemporaryDirectory() as d:
            for name, mutate in cases.items():
                with self.subTest(name):
                    doc = copy.deepcopy(base)
                    mutate(doc)
                    p = Path(d) / f"{name}.json"
                    p.write_text(json.dumps(doc))
                    code, out = run(cm.main, [str(p)])
                    self.assertEqual((code, out["status"]), (1, "refused"), out)
                    self.assert_item(out, name, "fail", "none")

    @unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py needs numpy")
    def test_gof(self):
        sg = load_script("sensitivity_and_gof")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g.json"
            p.write_text(json.dumps({"observed": [12, 7, 3, 1, 4], "templates": {"a": [5, 4, 3, 2, 0]}}))
            code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "50"])
            self.assertEqual((code, out["status"]), (2, "infeasible"))  # model-feasible: reject
            p.write_text(json.dumps({"observed": [12, 7, 3, 1, 0], "templates": {"a": [5, 4, 3, 2, 1],
                                                                                  "b": [1, 1, 1, 1, 1]}}))
            code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "100"])
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assert_item(out, "chi2-expected-counts", "fail", "warned")
            self.assert_item(out, "toy-fit-failures", "pass", "none")
            orig = sg.fit_yields

            def toys_fail(n, A, **k):
                y, conv = orig(n, A, **k)
                if len(conv) > 1:
                    conv[: len(conv) // 2] = False
                return y, conv
            with mock.patch.object(sg, "fit_yields", toys_fail):
                code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "100"])
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assert_item(out, "toy-fit-failures", "fail", "warned")

            def all_fail(n, A, **k):
                y, conv = orig(n, A, **k)
                conv[:] = False
                return y, conv
            with mock.patch.object(sg, "fit_yields", all_fail):
                code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "100"])
            self.assertEqual((code, out["status"]), (1, "failed"))
            self.assert_item(out, "fit-converged", "fail", "none")

    @unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py needs numpy")
    def test_gof_zero_observed_count(self):
        """A zero count withholds Pearson/Neyman chi2 even when every fitted expectation is above the threshold."""
        sg = load_script("sensitivity_and_gof")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g.json"
            p.write_text(json.dumps({"observed": [40, 30, 0, 25], "templates": {"a": [40, 30, 20, 25]}}))
            code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "50"])
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assertGreater(out["min_fitted_expectation"], 5.0)
            self.assertEqual(out["min_observed_count"], 0)
            it = self.assert_item(out, "chi2-expected-counts", "fail", "warned")
            self.assertEqual(it["evidence"]["value"]["min_observed_count"], 0)
            p.write_text(json.dumps({"observed": [40, 30, 1, 25], "templates": {"a": [40, 30, 20, 25]}}))
            code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "50"])
            self.assert_item(out, "chi2-expected-counts", "pass", "none")

    def test_sensitivity_and_gof_import_has_no_side_effect(self):
        path, bytecode = list(sys.path), sys.dont_write_bytecode
        load_script("sensitivity_and_gof")
        self.assertEqual((sys.path, sys.dont_write_bytecode), (path, bytecode))


def _test_decl(**cond):
    """A test-only declaration (T5, T12): one condition and every shared condition applying."""
    c = {"id": "probe", "check": {"computed": "x", "op": ">="}, "threshold": {"value": 10, "proposal": True,
                                                                              "overridable": True},
         "reason": "test-only"}
    c.update(cond)
    return {"method": "probe-method", "conditions": [c],
            "shared": {"davies": {"applies": True, "route_to": "toys"}, "ensemble-consistency": {"applies": True},
                       "flip-flopping": {"applies": True}},
            "validated_range": [], "validated_by": []}


class T5EveryOnFail(unittest.TestCase):
    def test_each_on_fail_value_maps_to_its_status(self):
        seen = set()
        for on_fail, extra, want_status, want_action in (
                ("reject", {}, "rejected", None),
                ("refuse", {}, "refused", "none"),
                ("fail", {}, "failed", "none"),
                ("route", {"route_to": "toys"}, "ok", "method-switched"),
                ("calibrate", {"calibration_input": "toys"}, "incomplete", "none"),
                ("warn", {}, "ok", "warned")):
            with self.subTest(on_fail):
                ctx = ap.Context(_test_decl(on_fail=on_fail, **extra))
                if on_fail == "reject":
                    with self.assertRaises(ap.ApplicabilityError):
                        ctx.check("probe", 3)
                else:
                    it = ctx.check("probe", 3)
                    self.assertEqual((it["result"], it["action"]), ("fail", want_action))
                    out = ctx.finish({"status": "ok"})
                    self.assertEqual(out["status"], want_status)
                    if on_fail == "calibrate":
                        self.assertEqual(out["incomplete_reasons"], ["calibration-not-done"])
                seen.add(on_fail)
        self.assertEqual(seen, set(ap.ON_FAIL))

    def test_calibration_outcomes(self):
        """Spec Part B 3.6: a calibration that fails with no calibrated value, or does not decide, is incomplete."""
        for outcome, switched, want, status, reasons in (
                ("holds", None, ("fail", "calibrated"), "ok", None),
                ("fails", "toy_value", ("fail", "method-switched"), "ok", None),
                ("fails", None, ("fail", "none"), "incomplete", ["calibration-not-applied"]),
                ("undecided", None, ("inconclusive", "none"), "incomplete", ["calibration-undecided"])):
            ctx = ap.Context(_test_decl(on_fail="calibrate", calibration_input="toys"))
            cal = {"method": "toys", "n_toys": 100, "outcome": outcome, "verdict": outcome}
            if switched:
                cal["method_switched_to"] = switched
            it = ctx.check("probe", 3, calibration=cal)
            self.assertEqual((it["result"], it["action"]), want, outcome)
            out = ctx.finish({"status": "ok"})
            self.assertEqual((out["status"], out.get("incomplete_reasons")), (status, reasons), outcome)
        ctx = ap.Context(_test_decl(on_fail="calibrate", calibration_input="toys"))
        ctx.check("probe", 3, calibration={"method": "toys", "outcome": "undecided"})
        out = ctx.finish({"status": "incomplete"})  # the tool's own incomplete (failed toy fits) is never hidden
        self.assertEqual(out["incomplete_reasons"], ["run-incomplete", "calibration-undecided"])

    def test_status_precedence_is_order_independent(self):
        """refused > failed > incomplete > ok whatever order the conditions fire in."""
        import itertools
        conds = {"r": "refuse", "f": "fail", "c": "calibrate", "w": "warn"}
        decl = _test_decl(on_fail="warn")
        decl["conditions"] = [dict(decl["conditions"][0], id=k, on_fail=v,
                                   **({"calibration_input": "toys"} if v == "calibrate" else {}))
                              for k, v in conds.items()]
        for n in range(1, 5):
            for order in itertools.permutations(conds, n):
                ctx = ap.Context(decl)
                for k in order:
                    ctx.check(k, 3)
                want = next(s for k, s in (("r", "refused"), ("f", "failed"), ("c", "incomplete"), ("w", "ok"))
                            if k in order)
                with self.subTest(order):
                    self.assertEqual(ctx.finish({"status": "ok"})["status"], want)
                    self.assertEqual(ctx.finish({"status": "failed"})["status"],
                                     "refused" if "r" in order else "failed")

    def test_threshold_boundaries(self):
        """At the threshold value: >= and <= hold, > and < fail; a non-finite value fails every op (NaN, inf)."""
        for op, at, above, below in ((">=", True, True, False), (">", False, True, False),
                                     ("<=", True, False, True), ("<", False, False, True)):
            for value, want in ((10, at), (10.000001, above), (9.999999, below)):
                with self.subTest(op=op, value=value):
                    ctx = ap.Context(_test_decl(on_fail="warn", check={"computed": "x", "op": op}))
                    self.assertEqual(ctx.check("probe", value)["result"], "pass" if want else "fail")
            for bad in (float("nan"), float("inf"), float("-inf")):
                ctx = ap.Context(_test_decl(on_fail="warn", check={"computed": "x", "op": op}))
                self.assertEqual(ctx.check("probe", bad)["result"], "fail", (op, bad))

    def test_nan_fails_a_true_false_check(self):
        for op in ("true", "false"):
            decl = _test_decl(on_fail="fail", check={"computed": "x", "op": op})
            del decl["conditions"][0]["threshold"]
            ctx = ap.Context(decl)
            self.assertEqual(ctx.check("probe", float("nan"))["result"], "fail", op)
            self.assertEqual(ctx.finish({"status": "ok"})["status"], "failed")
            self.assertEqual(ap.Context(decl).check("probe", op == "true")["result"], "pass")

    def test_holds_false_override_fires_on_a_passing_condition(self):
        decl = _test_decl(on_fail="refuse", assumption_overridable=True)
        opts = ap.parse_options({"overrides": [{"condition": "probe", "holds": False, "justification": "known bad"}]})
        ctx = ap.Context(decl, opts)
        it = ctx.check("probe", 30)  # the check itself passes (30 >= 10)
        self.assertEqual((it["result"], it["action"], it["override"]["holds"]), ("fail", "none", False))
        self.assertEqual(ctx.finish({"status": "ok"})["status"], "refused")
        opts = ap.parse_options({"overrides": [{"condition": "probe", "holds": True, "justification": "studied"}]})
        ctx = ap.Context(decl, opts)
        it = ctx.check("probe", 3)
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))
        self.assertEqual(ctx.finish({"status": "ok"})["status"], "ok")

    def test_declared_check_and_overrides(self):
        decl = _test_decl(on_fail="refuse", check={"declared": "nested-hypotheses"})
        del decl["conditions"][0]["threshold"]
        it = ap.Context(decl).check("probe")
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))
        opts = ap.parse_options({"declarations": [{"name": "nested-hypotheses", "justification": "by construction"}]})
        it = ap.Context(decl, opts).check("probe")
        self.assertEqual((it["result"], it["action"], it["justification"]), ("not-checked", "declared",
                                                                              "by construction"))
        opts = ap.parse_options({"overrides": [{"condition": "probe", "value": 2, "justification": "studied"}]})
        it = ap.Context(_test_decl(on_fail="warn"), opts).check("probe", 3)
        self.assertEqual((it["result"], it["override"]["value"], it["override"]["default"]), ("pass", 2, 10))
        locked = _test_decl(on_fail="reject", threshold={"value": 10, "proposal": False, "overridable": False})
        with self.assertRaises(ap.ApplicabilityError):
            ap.Context(locked, opts)
        with self.assertRaises(ap.ApplicabilityError):
            ap.Context(_test_decl(on_fail="warn"),
                       ap.parse_options({"overrides": [{"condition": "probe", "holds": True}]}))


class T12Shared(unittest.TestCase):
    def test_davies_routes_only_for_an_asymptotic_global_value(self):
        ctx = ap.Context(_test_decl(on_fail="warn"))
        self.assertEqual(ctx.davies(["mass"], asymptotic_global=False)["result"], "pass")
        it = ctx.davies(["mass"], asymptotic_global=True)
        self.assertEqual((it["result"], it["action"], it["method_switched_to"]), ("fail", "method-switched", "toys"))

    def test_flip_flopping_binds_a_decision_record(self):
        ctx = ap.Context(_test_decl(on_fail="warn"))
        self.assertEqual(ctx.flip_flopping()["result"], "not-checked")
        opts = ap.parse_options({"decision_records": [{"ref": "d.json", "sha256": "a" * 64}]})
        it = ap.Context(_test_decl(on_fail="warn"), opts).flip_flopping()
        self.assertEqual((it["result"], it["evidence_ref"]["ref"]), ("pass", "d.json"))

    def test_ensemble_metamorphic(self):
        """One shape model, toys generated under each of the four ensemble kinds: the check accepts each with its own
        declaration and tells it from the others (plug-in and conditional-fixed-aux through the conditional point)."""
        doc = {"bins": [{"n": 9, "b": 6.0, "s": 2.0}, {"n": 5, "b": 4.0, "s": 1.0}],
               "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.2}]}
        bins, nuis, corr = ll._load_shape(doc, asymptotic=False)
        model = ll._ShapeModel(bins, nuis, corr)
        aux0, mu = model.aux_obs(), 1.0
        th_c, _ = model.cond(mu, model.n, aux0)
        conditional = [mu, *th_c]
        for kind in ap.ENSEMBLES:
            rec = []
            gen = ll.shape_toy_generator(model, aux0, mu, kind, record=rec)
            rng = random.Random(7)
            aux = [gen(rng, i)[1] for i in range(30)]
            kinds = ap.ensemble_kinds(aux, rec, conditional)
            with self.subTest(kind):
                self.assertEqual(kinds, {kind})
                for declared in ap.ENSEMBLES:
                    ctx = ap.Context(_test_decl(on_fail="warn"))
                    it = ctx.ensemble(declared, aux, rec, conditional)
                    self.assertEqual(it["result"], "pass" if declared == kind else "fail", (kind, declared))
                    self.assertEqual(ctx.finish({"status": "ok"})["status"], "ok" if declared == kind else "failed")
        ctx = ap.Context(_test_decl(on_fail="warn"))
        self.assertEqual(ctx.ensemble("plug-in")["result"], "not-checked")  # the generator reported nothing

    def test_ensemble_kinds_accepts_numpy_rows(self):
        if not HAVE_NUMPY:
            self.skipTest("needs numpy")
        import numpy as np
        aux, gen = np.array([[0.1], [0.4], [0.2]]), np.ones((3, 2))
        self.assertEqual(ap.ensemble_kinds(aux, gen, np.ones(2)), {"conditional-fluctuated-aux"})
        self.assertEqual(ap.ensemble_kinds(np.zeros((3, 1)), gen, np.array([1.0, 2.0])), {"plug-in"})

    def test_the_real_toy_loops_are_checked(self):
        """Metamorphic, through the operations' own toy loops: unchanged they pass as conditional-fluctuated-aux; with
        the auxiliary redraw removed inside the loop (_aux1, _draw_aux fixed) or the generation point moved off the
        conditional fit, the same runs fail the ensemble check (status failed, exit 1)."""
        single = [("profile-significance", ["--n", "8", "--b", "4", "--sigma-b", "1", "--toys", "300", "--seed", "1"]),
                  ("profile-cls", ["--n", "3", "--b", "2", "--sigma-b", "0.8", "--toys", "200", "--expected-toys",
                                   "0", "--seed", "4"])]
        for op, args in single:
            with self.subTest(op):
                code, out = run(ll.main, [op, *args])
                self.assert_ensemble(out, "pass", ["conditional-fluctuated-aux"])
                with mock.patch.object(ll, "_aux1", lambda bh, sig, z: bh):  # aux fixed at the profiled value
                    code, out = run(ll.main, [op, *args])
                self.assertEqual(code, 1, out)
                self.assert_ensemble(out, "fail", ["conditional-fixed-aux"])
                real = ll.ToyRecord.add  # the loop reports b_hat + 0.5: not the conditional fit the check refits
                with mock.patch.object(ll.ToyRecord, "add", lambda self, g, a: real(self, [g[0], g[1] + 0.5], a)):
                    code, out = run(ll.main, [op, *args])
                self.assert_ensemble(out, "fail", ["plug-in"])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.json"
            p.write_text(json.dumps({"bins": [{"n": 14, "b": 12.0, "s": 2.0}, {"n": 13, "b": 11.0, "s": 1.0}],
                                     "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.2}]}))
            args = ["shape-limit", "--input", str(p), "--seed", "1", "--toys", "100"]
            code, out = run(ll.main, args)
            self.assert_ensemble(out, "pass", ["conditional-fluctuated-aux"])
            with mock.patch.object(ll, "_draw_aux", lambda model, th, rng, gam=None: list(model.aux_obs())):
                code, out = run(ll.main, args)
            self.assertEqual(code, 1, out)
            self.assert_ensemble(out, "fail", ["conditional-fixed-aux"])

    def assert_ensemble(self, out, result, signature):
        it = item(out, "ensemble-consistency")
        self.assertIsNotNone(it, out.get("assumption_ledger"))
        self.assertEqual((it["result"], it["evidence"]["signature"]), (result, signature), it)


class T13Thresholds(unittest.TestCase):
    def decl(self, entry, op):
        return {c["id"]: c for c in ap.load(entry, op)["conditions"]}

    def test_declared_thresholds_equal_the_former_constants(self):
        self.assertEqual(self.decl("core/stats/poisson_diagnostics.py", "cls-limit")["poisson-mean-accuracy"]
                         ["threshold"]["value"], MAX_MEAN)
        self.assertEqual(self.decl("core/stats/poisson_diagnostics.py", "fc-interval")["fc-total-mean"]
                         ["threshold"]["value"], pd.FC_MAX_TOTAL_MEAN)
        self.assertEqual(self.decl("core/stats/statistical_toys.py", "ratio-cov")["poisson-mean-accuracy"]
                         ["threshold"]["value"], MAX_MEAN)
        if HAVE_NUMPY:
            cf = load_script("covariance_fit")
            self.assertEqual(self.decl(cf.ENTRY, "fit")["covariance-conditioning"]["threshold"]["value"],
                             cf.COND_WARN)
            sg = load_script("sensitivity_and_gof")
            import inspect
            self.assertEqual(self.decl(sg.ENTRY, "gof")["chi2-expected-counts"]["threshold"]["value"],
                             inspect.signature(sg.gof).parameters["min_expected"].default)
        caps = {c["cap"]: c["limit"] for c in ap.load("core/stats/likelihood_limits.py", "shape-limit")
                ["validated_range"]}
        self.assertEqual(caps["shape-limit nuisances"], 8)
        unfold = {c["cap"]: c["limit"] for c in ap.load("core/stats/statistical_toys.py", "unfold-scan")
                  ["validated_range"]}
        self.assertEqual(unfold, {"unfold-scan bins": 60})

    def test_non_overridable_threshold_override_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            p.write_text(json.dumps({"overrides": [{"condition": "poisson-mean-accuracy", "value": 1e6,
                                                    "justification": "x"}]}))
            code, out = run(pd.main, ["cls-limit", "--n", "1", "--b", "1", "--applicability", str(p)])
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertIn("not overridable", out["error"])
            p.write_text(json.dumps({"overrides": [{"condition": "gaussian-constraint-width", "value": 0.9,
                                                    "justification": "the constraint is studied"}]}))
            code, out = run(ll.main, ["profile-cls", "--n", "3", "--b", "2", "--sigma-b", "1.5", "--toys", "200",
                                      "--expected-toys", "0", "--seed", "4", "--applicability", str(p)])
            it = item(out, "gaussian-constraint-width")
            self.assertEqual((it["result"], it["override"]["value"]), ("pass", 0.9))

    def test_unfold_cap_at_the_limit_and_one_past(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "u.json"
            for n, want in ((60, 0), (61, 2)):
                p.write_text(json.dumps({"response": [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)],
                                         "truth": [10.0] * n, "max_iterations": 2}))
                code, out = run(st.main, ["unfold-scan", "--input", str(p), "--toys", "20", "--seed", "1"])
                self.assertEqual(code, want, out)
            code, out = run(st.main, ["unfold-scan", "--input", str(p), "--toys", "20", "--seed", "1",
                                      "--allow-outside-validated-range"])
            self.assertEqual(code, 0)
            self.assertIn("unfold-scan bins", [e["cap"] for e in out["outside_validated_range"]])

    def test_min_expected_other_than_the_default_is_a_recorded_override(self):
        if not HAVE_NUMPY:
            self.skipTest("numpy")
        sg = load_script("sensitivity_and_gof")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g.json"
            p.write_text(json.dumps({"observed": [30, 20, 12, 9, 8], "templates": {"a": [5, 4, 3, 2, 1],
                                                                                    "b": [1, 1, 1, 1, 1]}}))
            code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "50", "--min-expected", "1"])
            it = item(out, "chi2-expected-counts")
            self.assertEqual(it["override"], {"kind": "threshold", "default": 5.0, "value": 1.0})
            self.assertIn("pearson_chi2", out)
            code, out = run(sg.main, ["gof", "--input", str(p), "--seed", "1", "--toys", "50"])
            self.assertNotIn("override", item(out, "chi2-expected-counts"))


class T7Propagation(unittest.TestCase):
    def artifact(self, cli):
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="asymptotic", test_statistic="q0", coverage_check=
                            "not-checked", coverage_method="not studied (T7 probe)", coverage_value=None, coverage_n_toys=None,
                            label=["observed"], backend=None, poi=["mu"], model=None, prior=None, sampler=None,
                            assume_status=None, artifact_id="r6b-t7", objective="T7", created="2026-12-07")
        return ra.build(cli, a, None)

    def test_ledger_items_reach_the_artifact_unchanged(self):
        code, cli = run(pd.main, ["cls-limit", "--n", "2", "--b", "3", "--sigma-b", "0.5", "--nodes", "10"])
        art = self.artifact(cli)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(cli["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        g = publication_gate(art)
        self.assertIn("background-known", [i["name"] for i in g["ledger_summary"]])

    def test_calibrate_not_done_is_unresolved_at_the_gate(self):
        ctx = ap.Context(_test_decl(on_fail="calibrate", calibration_input="toys"))
        ctx.check("probe", 3)
        cli = ctx.finish({"status": "ok", "label": "[General method]", "upper_limit": 2.0, "cl": 0.95})
        self.assertEqual(cli["status"], "incomplete")
        art = self.artifact(cli)
        self.assertEqual(art["extension"]["fit_status"], "converged")
        from contracts.validate import publication_gate
        g = publication_gate(art)
        self.assertEqual(g["status"], "unresolved", g["reasons"])
        self.assertIn("gate.ledger_fail_open", {r["code"] for r in g["reasons"]})


if __name__ == "__main__":
    unittest.main()
