"""hep-statistics T2: the Step 0 operations T2 declared check their applicability conditions (R6a-design section 11
T3/T4/T5 for the 16 operations of T2): every declared operation resolves in the generated table; given an input
outside a condition, the run gives the status and exit of design 3.2 and the ledger item of 5.3 (warn: warned, the
status kept; fail: result fail with action none and the run failed, exit 1; reject: rejected, exit 2; calibrated: method-switched); an override of an
overridable threshold is honoured and recorded; a missing declaration is incomplete (exit 3) and a malformed
--applicability file is rejected (exit 2). Small synthetic inputs and few toys only. Exit codes are unchanged from
FORK: the conditions record what each tool already checked or warned (T2.md, Design).
"""
import contextlib
import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.stats import applicability as ap  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import unfolding_diagnostics as ud  # noqa: E402

HAVE_NUMPY = importlib.util.find_spec("numpy") is not None
HAVE_SCIPY = HAVE_NUMPY and importlib.util.find_spec("scipy") is not None
NEEDS_NUMPY = unittest.skipUnless(HAVE_NUMPY, "NumPy missing")
NEEDS_SCIPY = unittest.skipUnless(HAVE_SCIPY, "NumPy/SciPy missing")
S = "skills/hep-statistics/scripts/"

# the operations T2 declared (T2.md); the first ten of R6b are tested in tests/core/test_applicability_tools.py
T2_DECLARED = [
    (S + "li_ma_significance.py", "significance"), (S + "look_elsewhere.py", "brute"),
    (S + "look_elsewhere.py", "gross-vitells"), (S + "project_uncertainty.py", "projection"),
    (S + "tail_extrapolation.py", "extrapolate"), (S + "pdf_reweighting.py", "reweight"),
    (S + "split_consistency.py", "gaussian"), (S + "result_artifact.py", "write"), (S + "simcal_chain.py", "check"),
    (S + "simcal_chain.py", "p4"), ("core/stats/unfolding_diagnostics.py", "closure"),
    (S + "modulation_series_fit.py", "c90-fit"), (S + "bayes_diagnostics.py", "diagnose"),
    ("core/stats/likelihood_limits.py", "contour"), ("core/stats/likelihood_limits.py", "shape-significance"),
]


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"t2_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(main, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(argv)
    text = buf.getvalue()
    return code, json.loads(text[text.index("{"):])


def run_on_off_cli(argv):
    mod = load_script("li_ma_significance")
    with mock.patch.object(sys, "argv", ["li_ma_significance.py", *argv]):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = mod.main()
            except SystemExit as exc:
                code = exc.code
    return (0 if code is None else code), json.loads(buf.getvalue())


def item(out, name):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name]
    return hits[0] if hits else None


class Base(unittest.TestCase):
    def setUp(self):
        self._workdir = tempfile.TemporaryDirectory()
        self.d = Path(self._workdir.name)

    def tearDown(self):
        self._workdir.cleanup()

    def put(self, name, doc):
        p = self.d / name
        p.write_text(json.dumps(doc))
        return str(p)

    def assert_item(self, out, name, result, action):
        it = item(out, name)
        self.assertIsNotNone(it, f"{name} not in the ledger: {[i['name'] for i in out.get('assumption_ledger', [])]}")
        self.assertEqual((it["result"], it["action"]), (result, action), it)
        return it

    def override(self, condition, value):
        return self.put("ov.json", {"overrides": [{"condition": condition, "value": value,
                                                   "justification": "synthetic test of the override path"}]})

    def missing_and_malformed(self, runner, argv):
        """A missing declaration is incomplete (exit 3); a malformed --applicability file is rejected (exit 2)."""
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no declaration (test)")):
            code, out = runner(argv)
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        bad = self.d / "bad.json"
        bad.write_text("{not json")
        code, out = runner([*argv, "--applicability", str(bad)])
        self.assertEqual((code, out["status"]), (2, "rejected"), out)


class T3Declared(unittest.TestCase):
    def test_every_t2_operation_is_declared_with_its_validation_modules(self):
        table = ap.table()["entries"]
        for entry, op in T2_DECLARED:
            with self.subTest(entry=entry, op=op):
                decl = table[entry][op]
                self.assertTrue(decl["conditions"], "a declaration lists its conditions")
                self.assertEqual(set(decl["shared"]), set(ap.SHARED))
                for path in decl["validated_by"]:
                    self.assertTrue((ROOT / path).is_file(), path)


class OnOffSignificance(Base):
    def test_low_counts_warn_and_toys_switch_the_method(self):
        code, out = run_on_off_cli(["--on", "100", "--off", "200", "--alpha", "0.5"])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assert_item(out, "asymptotic-counts", "pass", "none")
        code, out = run_on_off_cli(["--on", "3", "--off", "4", "--alpha", "0.5"])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assert_item(out, "asymptotic-counts", "fail", "warned")
        self.assertTrue(any(w.startswith("asymptotic-counts:") for w in out["warnings"]))
        code, out = run_on_off_cli(["--on", "3", "--off", "4", "--alpha", "0.5", "--toys", "200", "--seed", "1"])
        self.assert_item(out, "asymptotic-counts", "fail", "method-switched")
        self.assert_item(out, "ensemble-consistency", "pass", "none")
        code, out = run_on_off_cli(["--on", "3", "--off", "4", "--alpha", "0.5", "--applicability",
                               self.override("asymptotic-counts", 2)])
        self.assert_item(out, "asymptotic-counts", "pass", "none")

    def test_missing_declaration_and_bad_file(self):
        self.missing_and_malformed(run_on_off_cli, ["--on", "30", "--off", "40", "--alpha", "0.5"])


@NEEDS_NUMPY
class LookElsewhere(Base):
    def doc(self, background):
        x = [1.0 + 2.0 * i for i in range(20)]
        return {"background": [background] * 20, "observed": [round(background)] * 20,
                "scan": {"parameter": "mass", "grid": [5.0 + 2.0 * k for k in range(14)], "bin_centers": x,
                         "signal_shape": {"kind": "gaussian", "width": 3.0}}}

    def test_low_counts_warn_for_both_operations(self):
        le = load_script("look_elsewhere")
        for cmd, extra in (("brute", []), ("gross-vitells", ["--ref-level", "0.5"])):
            with self.subTest(cmd=cmd):
                code, out = run(le.main, [cmd, "--input", self.put("hi.json", self.doc(50.0)), "--toys", "100",
                                          "--seed", "1", *extra])
                self.assertEqual(code, 0, out)
                self.assert_item(out, "asymptotic-counts", "pass", "none")
                code, out = run(le.main, [cmd, "--input", self.put("lo.json", self.doc(0.3)), "--toys", "100",
                                          "--seed", "1", *extra])
                self.assert_item(out, "asymptotic-counts", "fail", "warned")
        self.assert_item(out, "davies", "pass", "none")
        self.missing_and_malformed(lambda a: run(le.main, a), ["brute", "--input", self.put("m.json", self.doc(50.0)),
                                                               "--toys", "100", "--seed", "1"])


class Projection(Base):
    DOC = {"quantity": "x", "stat": 0.5, "systematics": [
        {"name": "a", "scaling": "statistical-like", "sigma": 0.2, "control_grows_with_exposure": True}],
        "counting": {"s": 2.0, "b": 3.0}}

    def test_classes_rejected_and_counts_warned(self):
        pu = load_script("project_uncertainty")
        code, out = run(pu.main, [self.put("p.json", self.DOC), "--k", "10"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assert_item(out, "scaling-classes-declared", "pass", "none")
        self.assert_item(out, "asymptotic-counts", "pass", "none")       # b x k = 30
        code, out = run(pu.main, [self.put("p.json", self.DOC), "--k", "1"])
        self.assertEqual(code, 0)
        self.assert_item(out, "asymptotic-counts", "fail", "warned")     # b x k = 3
        bad = copy.deepcopy(self.DOC)
        del bad["systematics"][0]["control_grows_with_exposure"]
        code, out = run(pu.main, [self.put("b.json", bad), "--k", "10"])
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.missing_and_malformed(lambda a: run(pu.main, a), [self.put("m.json", self.DOC), "--k", "10"])


@NEEDS_SCIPY
class TailExtrapolation(Base):
    def test_failed_nominal_is_failed(self):
        import random
        tx = load_script("tail_extrapolation")
        from tests.skills.hep_statistics.test_tail_extrapolation import doc, pow_counts
        counts = pow_counts(20000.0, 6.0, random.Random(5))   # a power-law tail fitted by an exponential
        code, out = run(tx.main, ["--input", self.put("t.json", doc(counts, models=("exponential",)))])
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assert_item(out, "nominal-validated", "fail", "none")
        self.missing_and_malformed(lambda a: run(tx.main, a), ["--input", self.put("m.json", doc(counts))])


@NEEDS_NUMPY
class PdfReweighting(Base):
    def doc(self, spread):
        preds = [[1.0 + spread * ((k * 7) % 11 - 5) / 5.0, 2.0 + spread * ((k * 3) % 7 - 3) / 3.0] for k in range(40)]
        return {"set": "SYNTHETIC", "kind": "replicas", "origin": "native-replicas", "predictions": preds,
                "data": [1.0, 2.0], "covariance": [[0.01, 0.0], [0.0, 0.01]]}

    def test_effective_replicas_warn(self):
        pr = load_script("pdf_reweighting")
        base = ["--weights", "giele-keller", "--min-replicas", "20"]
        code, out = run(pr.main, [self.put("a.json", self.doc(0.01)), *base])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "effective-replicas", "pass", "none")
        code, out = run(pr.main, [self.put("b.json", self.doc(1.0)), *base])   # replicas far from the data
        self.assertEqual(code, 0, out)
        self.assert_item(out, "effective-replicas", "fail", "warned")
        code, out = run(pr.main, [self.put("c.json", self.doc(0.01)), "--weights", "giele-keller",
                                  "--min-replicas", "100"])
        self.assertEqual(code, 1)
        self.missing_and_malformed(lambda a: run(pr.main, a), [self.put("m.json", self.doc(0.01)), *base])


@NEEDS_SCIPY
class SplitConsistency(Base):
    def test_shared_blocks_and_conditioning_warn(self):
        sc = load_script("split_consistency")
        a = {"id": "a", "values": [1.0, 2.0], "covariance": [[1.0, 0.0], [0.0, 1.0]]}
        b = {"id": "b", "values": [1.1, 2.1], "covariance": [[1.0, 0.0], [0.0, 1.0]]}
        cross = [{"a": "a", "b": "b", "block": [[0.2, 0.0], [0.0, 0.2]]}]
        code, out = run(sc.main, ["--input", self.put("s.json", {"splits": [a, b], "cross_covariance": cross})])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "shared-blocks-declared", "pass", "none")
        self.assert_item(out, "difference-covariance-conditioning", "pass", "none")
        code, out = run(sc.main, ["--input", self.put("s.json", {"splits": [a, b]})])
        self.assert_item(out, "shared-blocks-declared", "fail", "warned")
        near = [{"a": "a", "b": "b", "block": [[0.9999999999, 0.0], [0.0, 0.2]]}]
        code, out = run(sc.main, ["--input", self.put("s.json", {"splits": [a, b], "cross_covariance": near})])
        self.assert_item(out, "difference-covariance-conditioning", "fail", "warned")
        copy_ = [{"a": "a", "b": "b", "block": [[1.0, 0.0], [0.0, 1.0]]}]
        code, out = run(sc.main, ["--input", self.put("s.json", {"splits": [a, b], "cross_covariance": copy_})])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.missing_and_malformed(lambda x: run(sc.main, x), ["--input", self.put("m.json", {"splits": [a, b]})])


class ResultArtifact(Base):
    ARGS = ["--poi", "mu", "--construction", "asymptotic", "--test-statistic", "q_mu_tilde", "--label", "synthetic",
            "--artifact-id", "synthetic-t2"]

    def test_cli_without_ledger_is_warned(self):
        ra = load_script("result_artifact")
        src = self.put("cli.json", {"status": "ok", "observed_upper_limit": 3.0})
        code, out = run(ra.main, ["--cli-output", src, *self.ARGS, "--out", str(self.d / "r.json")])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "cli-ledger-present", "fail", "warned")
        self.assert_item(out, "cli-status-reported", "pass", "none")
        src = self.put("cli2.json", {"observed_upper_limit": 3.0})
        code, out = run(ra.main, ["--cli-output", src, *self.ARGS, "--out", str(self.d / "r2.json")])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertFalse((self.d / "r2.json").exists())
        self.missing_and_malformed(lambda a: run(ra.main, a), ["--cli-output", self.put("c3.json", {"status": "ok"}),
                                                               *self.ARGS, "--out", str(self.d / "r3.json")])


class SimcalChain(Base):
    def test_cycle_and_coverage_fail(self):
        sm = load_script("simcal_chain")
        fixture_dir = ROOT / "core" / "simcal" / "data"
        code, out = run(sm.main, ["check", "--contract", str(fixture_dir / "ecal.json")])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assert_item(out, "stage-graph-dag", "pass", "none")
        self.assert_item(out, "references-placed", "pass", "none")
        fx = json.loads((fixture_dir / "ecal.json").read_text())
        edges = fx["contract"]["stage_graph"]["edges"]
        edges.append({"from": edges[-1]["to"], "to": edges[0]["from"]})
        code, out = run(sm.main, ["check", "--contract", self.put("cyc.json", fx)])
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assert_item(out, "stage-graph-dag", "fail", "none")
        fx = json.loads((fixture_dir / "toy_detector_subgraph.json").read_text())
        fx["contract"]["references"] = [dict(r, enabled=r["id"] == "single_photoelectron")
                                        for r in fx["contract"]["references"]]
        code, out = run(sm.main, ["p4", "--contract", self.put("sub.json", fx)])
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assert_item(out, "reference-coverage", "fail", "none")
        self.missing_and_malformed(lambda a: run(sm.main, a), ["p4", "--contract", str(fixture_dir / "ecal.json")])


class UnfoldingClosure(Base):
    def test_closure_conditions_warn(self):
        from tests.core.test_stats_unfolding_diagnostics import make_doc
        argv = ["closure", "--method", "tikhonov", "--param", "0.01", "--toys", "50", "--seed", "1"]
        code, out = run(ud.main, [*argv, "--input", self.put("a.json", make_doc(test_tilt=0.3))])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "test-truth-differs", "pass", "none")
        code, out = run(ud.main, [*argv, "--input", self.put("b.json", make_doc(test_tilt=0.0))])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "test-truth-differs", "fail", "warned")
        self.missing_and_malformed(lambda a: run(ud.main, a), [*argv, "--input", self.put("m.json", make_doc(test_tilt=0.3))])


@NEEDS_SCIPY
class C90Fit(Base):
    def cfg(self, flat, **extra):
        from tests.core.test_properties_step0 import C90_EDGES, c90_table
        d, truth = c90_table()
        y = truth["mean"]
        if flat:
            y = y[:1].repeat(y.shape[0], axis=0)
        rots = list(range(2440, 2520))
        periods = []
        for k, r in enumerate(rots):
            periods.append({"bartels_rotation": r, "period": f"BR{r}", "data": {
                "edges": C90_EDGES, "values": [float(v) for v in y[k]],
                "uncertainties": [{"values": [float(0.02 * v) for v in y[k]]}]}})
        rec = self.put("rec.json", {"extension": {"periods": periods, "dataset_id": "synthetic",
                                                  "observable": {"variables": [{"name": "energy", "unit": "GeV"}]}}})
        return self.put("cfg.json", {"status": "synthetic", "measurement": rec,
                                     "start": {"transition_days": 600.0, "t_half_days": 0.0}, **extra})

    def test_degenerate_series_is_not_converged(self):
        ms = load_script("modulation_series_fit")
        code, out = run(ms.main, ["c90-fit", "--input", self.cfg(False)])
        self.assertEqual((code, out["status"]), (0, "ok"), out.get("error"))
        self.assert_item(out, "fit-converged", "pass", "none")
        self.assert_item(out, "stage1-interior", "pass", "none")
        code, out = run(ms.main, ["c90-fit", "--input", self.cfg(True)])   # C = 0: t_half and Delta t undetermined
        self.assertEqual((code, out["status"]), (1, "not-converged"))
        self.assert_item(out, "fit-converged", "fail", "none")
        self.missing_and_malformed(lambda a: run(ms.main, a), ["c90-fit", "--input", self.cfg(False)])

    def test_per_bin_form_is_warned(self):
        """stage1-joint-form (T2, after review r1 B2): the joint form passes it; the per-bin form, outside the
        validated domain (its synthetic closure failed), keeps its status and carries the warned item."""
        ms = load_script("modulation_series_fit")
        code, out = run(ms.main, ["c90-fit", "--input", self.cfg(False)])
        self.assertEqual(code, 0, out.get("error"))
        self.assert_item(out, "stage1-joint-form", "pass", "none")
        code, out = run(ms.main, ["c90-fit", "--input", self.cfg(False, stage1="per-bin")])
        self.assertIn(out["status"], ("ok", "not-converged"), out.get("error"))
        self.assert_item(out, "stage1-joint-form", "fail", "warned")


@NEEDS_NUMPY
class BayesDiagnose(Base):
    def chains(self, m, shift=0.0):
        import numpy as np
        x = np.random.default_rng(11).normal(size=(m, 1500))
        x[0] += shift
        return self.put("ch.json", {"x": x.tolist()})

    def test_convergence_conditions(self):
        bd = load_script("bayes_diagnostics")
        code, out = run(bd.main, ["diagnose", "--input", self.chains(4)])
        self.assertEqual((code, out["status"]), (0, "converged"))
        for name in ("rhat-below-max", "ess-sufficient", "recommended-chains"):
            self.assert_item(out, name, "pass", "none")
        code, out = run(bd.main, ["diagnose", "--input", self.chains(2)])
        self.assertEqual(code, 0)
        self.assert_item(out, "recommended-chains", "fail", "warned")
        code, out = run(bd.main, ["diagnose", "--input", self.chains(4, shift=3.0)])   # one chain in another mode
        self.assertEqual((code, out["status"]), (1, "not-converged"))
        self.assert_item(out, "rhat-below-max", "fail", "none")
        self.missing_and_malformed(lambda a: run(bd.main, a), ["diagnose", "--input", self.chains(4)])


class LikelihoodLimits(Base):
    def test_contour_and_shape_significance(self):
        hi = {"bins": [{"n": 20, "b": 10, "s1": 5, "s2": 1}, {"n": 15, "b": 10, "s1": 1, "s2": 5},
                       {"n": 12, "b": 10, "s1": 2, "s2": 2}]}
        lo = {"bins": [{"n": 4, "b": 2, "s1": 2, "s2": 1}, {"n": 3, "b": 2.5, "s1": 1, "s2": 2},
                       {"n": 3, "b": 3, "s1": 1, "s2": 1}]}
        code, out = run(ll.main, ["contour", "--input", self.put("hi.json", hi)])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assert_item(out, "asymptotic-counts", "pass", "none")
        self.assert_item(out, "fit-converged", "pass", "none")
        code, out = run(ll.main, ["contour", "--input", self.put("lo.json", lo)])
        self.assert_item(out, "asymptotic-counts", "fail", "warned")
        shape = {"bins": [{"n": 5, "b": 3.2, "s": 1.0}, {"n": 2, "b": 2.0, "s": 2.0}]}
        code, out = run(ll.main, ["shape-significance", "--input", self.put("s.json", shape), "--seed", "1"])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "asymptotic-counts", "fail", "warned")
        code, out = run(ll.main, ["shape-significance", "--input", self.put("s.json", shape), "--seed", "1",
                                  "--toys", "200"])
        self.assert_item(out, "asymptotic-counts", "fail", "method-switched")
        self.assert_item(out, "ensemble-consistency", "pass", "none")
        self.missing_and_malformed(lambda a: run(ll.main, a), ["contour", "--input", self.put("m.json", hi)])


if __name__ == "__main__":
    unittest.main()
