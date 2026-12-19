"""skills/hep-statistics/scripts/multi_era_fit.py (hep-statistics DOM-2): oracles, negative benchmarks, the
applicability conditions, the propagation of the ledger and a metamorphic relation (spec Part B section 6.8 DOM-2,
section 7.1).

Four-part set (spec Part B section 7.1):
- oracle: the shrinkage bias of an injected era shift (era 1 the reference, an era-2 nuisance of width sigma_era; and
  every era with its own nuisance) against w2 delta in the linear-Gaussian limit, with the declared R1 tolerance
  |bias / (w2 delta) - 1| <= delta and the deviation halving with delta; the joint fit of diagonal responses against
  the closed-form Poisson MLE and its profile interval against an independent bisection; a shared (correlated) era
  nuisance against the Gaussian error sqrt(1 / N + sigma^2); a partial correlation against the GLS variance; a free
  era nuisance against the era-1-alone estimate; the stack consumed with weights equal to the stack without weights
  plus the input's exposure (mix_period_responses.py on the multi-era example's responses);
- coverage and bias in the unconditional-prior ensemble: the study docs/dev/hep-statistics-plan/studies/DOM-2/
  (development record; source repository only) runs as batch jobs; not claimed here (test_multi_era_fit_study runs
  its script at small N);
- negative benchmarks: exposure applied twice or never, an undeclared or non-positive-definite era correlation, a
  POI without expected yield, malformed stacks and inputs are rejected; a free nuisance on every era is refused; a
  fit on a bound is refused; low counts warn; inconsistent eras warn (Gaussian and unbinned) and the era nuisance
  partly absorbs the shift; the fit does not depend on the consistency outcome (no pretest);
- label and ledger: the ledger reaches result_artifact.py and the publication gate; the contract equals the
  generated table and passes tool_contract.check; the written model validates as model-spec/1 and intervals.py
  reproduces the tool's interval on it.
All inputs SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover
    HAVE_SCIPY = False

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/multi_era_fit.py"
Z68 = 1.0


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"dom2_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TOOL = load_script("multi_era_fit")


def stack(blocks: dict, weights_applied=True) -> dict:
    eras = list(blocks)
    nr = len(blocks[eras[0]])
    rows = [r for e in eras for r in blocks[e]]
    return {"kind": "stacked-response", "eras": eras, "n_reco": nr, "n_truth": len(rows[0]),
            "row_blocks": [{"era": e, "rows": [k * nr, (k + 1) * nr]} for k, e in enumerate(eras)],
            "matrix": rows, "weights_applied": weights_applied}


def one_bin(n1, n2, c1, c2, nuisances, **extra):
    """Two eras with one reco and one truth bin each: expected n_e = norm S_e (S = 1e6 and 4e5 by default)."""
    cfg = {"stack": stack({"e1": [[n1]], "e2": [[n2]]}), "counts": {"e1": [c1], "e2": [c2]},
           "poi": {"kind": "normalization", "shape": [1.0], "name": "norm"}, "ensemble": "unconditional-prior",
           "era_nuisances": nuisances}
    cfg.update(extra)
    return cfg


def run(cfg, *argv, appl=None, model_out=False):
    """(exit code, stdout JSON[, model]) of one in-process run of `fit` on cfg."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "in.json"
        p.write_text(json.dumps(cfg))
        args = ["fit", "--input", str(p), *argv]
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            args += ["--applicability", str(Path(td) / "appl.json")]
        if model_out:
            args += ["--model-out", str(Path(td) / "model.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = TOOL.main(args)
            except SystemExit as exc:  # argparse errors
                code = exc.code
        out = json.loads(buf.getvalue())
        if model_out:
            mp = Path(td) / "model.json"
            return code, out, (json.loads(mp.read_text()) if mp.exists() else None)
    return code, out


def items(out):
    return {i["name"]: i for i in out.get("assumption_ledger", [])}


def shrinkage_weight(n1, n2, se, own):
    v1 = 1.0 / n1 + (se * se if own else 0.0)
    v2 = 1.0 / n2 + se * se
    return (1.0 / v2) / (1.0 / v1 + 1.0 / v2)


@unittest.skipUnless(HAVE_SCIPY, "split_consistency.py needs NumPy and SciPy")
class ShrinkageOracle(unittest.TestCase):
    """Part B DOM-2 acceptance: an injected era shift of k sigma_era gives the POI bias w2 delta (linear-Gaussian
    limit). Declared R1 tolerance: |bias / (w2 delta) - 1| <= delta (the next order), and halving delta halves the
    deviation (ratio of deviations in [0.4, 0.6])."""

    N1, N2 = 1.0e6, 4.0e5

    def bias(self, se, k, own):
        d = k * se
        eras = ["e1", "e2"] if own else ["e2"]
        cfg = one_bin(self.N1, self.N2, self.N1, self.N2 * (1 + d),
                      [{"name": "era", "era_correlation": "uncorrelated", "width": se, "eras": eras}])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        return out["results"]["norm"]["estimate"] - 1.0, shrinkage_weight(self.N1, self.N2, se, own) * d, d

    def check(self, own):
        devs = []
        for se in (0.01, 0.005):
            b, pred, d = self.bias(se, 1.0, own)
            dev = abs(b / pred - 1.0)
            self.assertLessEqual(dev, d, (se, b, pred))
            devs.append(dev)
        self.assertTrue(0.4 <= devs[1] / devs[0] <= 0.6, devs)

    def test_reference_era_parametrization(self):
        self.check(own=False)

    def test_every_era_with_its_own_nuisance(self):
        self.check(own=True)

    def test_inconsistent_eras_warn_and_the_nuisance_absorbs_part_of_the_shift(self):
        se, k = 0.01, 5.0
        cfg = one_bin(self.N1, self.N2, self.N1, self.N2 * (1 + k * se),
                      [{"name": "era", "era_correlation": "uncorrelated", "width": se, "eras": ["e2"]}])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        it = items(out)["split-consistency"]
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertTrue(any(w.startswith("split-consistency") for w in out["warnings"]))
        pull = out["era_nuisances_fitted"]["era@e2"]["pull"]
        self.assertTrue(0.0 < pull < k, pull)            # the nuisance absorbs part of the shift
        b = out["results"]["norm"]["estimate"] - 1.0
        self.assertTrue(0.0 < b < k * se, b)             # the rest biases the POI
        # no pretest: the same fit whatever the consistency level (the test never chooses the fit)
        appl = {"overrides": [{"condition": "split-consistency", "value": 1e-300, "justification": "DOM-2 test"}]}
        code2, out2 = run(cfg, appl=appl)
        self.assertEqual(items(out2)["split-consistency"]["result"], "pass")
        self.assertEqual(out2["results"], out["results"])


@unittest.skipUnless(HAVE_SCIPY, "split_consistency.py needs NumPy and SciPy")
class JointFitOracles(unittest.TestCase):
    def test_diagonal_responses_give_the_closed_form_mle_and_profile_interval(self):
        # identity responses with exposure 1000 (e1) and 3000 (e2): Phi_j = (n1j + n2j) / 4000
        blocks = {"e1": [[1000.0, 0.0], [0.0, 1000.0]], "e2": [[3000.0, 0.0], [0.0, 3000.0]]}
        counts = {"e1": [480.0, 210.0], "e2": [1530.0, 590.0]}
        cfg = {"stack": stack(blocks), "counts": counts, "poi": {"kind": "bins"}, "ensemble": "plug-in",
               "era_nuisances": []}
        code, out = run(cfg, "--cl", "0.95")
        self.assertEqual(code, 0, out)
        for j in range(2):
            n = counts["e1"][j] + counts["e2"][j]
            r = out["results"][f"phi_{j}"]
            self.assertAlmostEqual(r["estimate"], n / 4000.0, delta=1e-6 * n / 4000.0)
            # -ln L(phi) = 4000 phi - n ln(4000 phi); ends where it rises by z^2/2 (independent bisection)
            z = 1.959963984540054
            f = lambda phi: 4000.0 * phi - n * math.log(4000.0 * phi) - (n - n * math.log(n)) - z * z / 2  # noqa: E731
            for key, lo, hi in (("lower", 1e-9, n / 4000.0), ("upper", n / 4000.0, 10 * n / 4000.0)):
                a, b = lo, hi
                for _ in range(200):
                    m = 0.5 * (a + b)
                    if (f(m) > 0) == (key == "lower"):
                        a = m
                    else:
                        b = m
                self.assertAlmostEqual(r["intervals"]["0.95"][key], 0.5 * (a + b), delta=1e-5 * n / 4000.0)
            self.assertAlmostEqual(r["sigma"], math.sqrt(n) / 4000.0, delta=1e-4 * math.sqrt(n) / 4000.0)

    def test_correlated_nuisance_adds_in_quadrature(self):
        se = 0.02
        n1, n2 = 1.0e6, 4.0e5
        cfg = one_bin(n1, n2, n1, n2, [{"name": "acc", "era_correlation": "correlated", "width": se}])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        r = out["results"]["norm"]
        self.assertAlmostEqual(r["estimate"], 1.0, delta=1e-7)
        self.assertAlmostEqual(r["sigma"], math.sqrt(1.0 / (n1 + n2) + se * se), delta=0.002 * se)
        self.assertEqual(out["nuisances"], ["acc"])

    def test_partial_correlation_matches_gls(self):
        se, rho = 0.01, 0.5
        n1, n2 = 1.0e6, 4.0e5
        cfg = one_bin(n1, n2, n1, n2, [{"name": "cal", "era_correlation": "partial", "width": se,
                                          "correlation": rho}])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        v = [[1 / n1 + se * se, rho * se * se], [rho * se * se, 1 / n2 + se * se]]
        det = v[0][0] * v[1][1] - v[0][1] ** 2
        info = (v[0][0] + v[1][1] - 2 * v[0][1]) / det      # 1^T V^-1 1
        self.assertAlmostEqual(out["results"]["norm"]["sigma"], math.sqrt(1 / info), delta=0.01 * math.sqrt(1 / info))
        self.assertEqual(out["nuisances"], ["cal#0", "cal#1"])
        # rho = 0 is the uncorrelated scheme
        cfg0 = one_bin(n1, n2, n1, n2 * 1.01, [{"name": "c", "era_correlation": "partial", "width": se,
                                                "correlation": 0.0}])
        cfgu = one_bin(n1, n2, n1, n2 * 1.01, [{"name": "c", "era_correlation": "uncorrelated", "width": se}])
        r0, ru = run(cfg0)[1]["results"]["norm"], run(cfgu)[1]["results"]["norm"]
        self.assertAlmostEqual(r0["estimate"], ru["estimate"], delta=1e-9)
        self.assertAlmostEqual(r0["sigma"], ru["sigma"], delta=1e-6 * ru["sigma"])

    def test_partial_correlation_with_unequal_widths_matches_gls(self):
        s1, s2, rho = 0.01, 0.02, 0.5
        n1, n2 = 1.0e6, 4.0e5
        cfg = one_bin(n1, n2, n1, n2, [{"name": "cal", "era_correlation": "partial",
                                          "width": {"e1": s1, "e2": s2}, "correlation": rho}])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        v = [[1 / n1 + s1 * s1, rho * s1 * s2], [rho * s1 * s2, 1 / n2 + s2 * s2]]   # diag(1/N) + D rho D
        det = v[0][0] * v[1][1] - v[0][1] ** 2
        gls = math.sqrt(det / (v[0][0] + v[1][1] - 2 * v[0][1]))
        self.assertAlmostEqual(out["results"]["norm"]["sigma"], gls, delta=0.01 * gls)

    def test_one_free_era_nuisance_removes_that_eras_information(self):
        n1, n2 = 1.0e5, 4.0e5
        cfg = one_bin(n1, n2, 1.02 * n1, 0.9 * n2,
                      [{"name": "scale", "era_correlation": "uncorrelated", "constraint": "free", "eras": ["e2"]}])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["results"]["norm"]["estimate"], 1.02, delta=1e-6)   # era 1 alone
        self.assertAlmostEqual(out["results"]["norm"]["sigma"], math.sqrt(1.02 * n1) / n1, delta=1e-4)
        it = items(out)
        self.assertEqual((it["free-era-nuisance"]["result"], it["free-era-nuisance"]["action"]), ("fail", "warned"))
        # the free era has no normalization information: left out of the Gaussian consistency test
        self.assertEqual(out["consistency"]["excluded_eras"], {"e2": "a free era nuisance removes the era's "
                                                                     "normalization information"})
        self.assertEqual(it["split-consistency"]["result"], "not-checked")

    def test_era_order_does_not_change_the_result(self):
        blocks = {"e1": [[800.0, 100.0], [200.0, 900.0]], "e2": [[1800.0, 100.0], [200.0, 1900.0]],
                  "e3": [[500.0, 50.0], [60.0, 600.0]]}
        counts = {"e1": [4300.0, 2900.0], "e2": [9400.0, 4700.0], "e3": [2700.0, 1500.0]}
        nus = [{"name": "acc", "era_correlation": "uncorrelated", "width": {"e2": 0.02, "e3": 0.03},
                "eras": ["e2", "e3"]}, {"name": "lumi", "era_correlation": "correlated", "width": 0.01}]
        cfg = {"stack": stack(blocks), "counts": counts, "poi": {"kind": "bins"}, "ensemble": "plug-in",
               "era_nuisances": nus}
        rev = dict(cfg, stack=stack({e: blocks[e] for e in ("e3", "e1", "e2")}))
        a, b = run(cfg)[1], run(rev)[1]
        self.assertEqual(a["status"], "ok", a)
        for j in range(2):
            ra, rb = a["results"][f"phi_{j}"], b["results"][f"phi_{j}"]
            self.assertAlmostEqual(ra["estimate"], rb["estimate"], delta=1e-6 * ra["estimate"])
            self.assertAlmostEqual(ra["sigma"], rb["sigma"], delta=1e-4 * ra["sigma"])
        self.assertAlmostEqual(a["consistency"]["p_value"], b["consistency"]["p_value"], delta=1e-6)


@unittest.skipUnless(HAVE_SCIPY, "mix_period_responses.py stack and split_consistency.py need NumPy and SciPy")
class StackFromMixPeriodResponses(unittest.TestCase):
    """The stacked response of hep-detector's mix_period_responses.py (on the multi-era example's per-era responses)
    is consumed as it is; A_e T_e from the stack's --weights equals the same exposure given to this tool."""

    @unittest.skipUnless((ROOT / "examples" / "multi-era-fit" / "output" / "artifacts").is_dir(),
                         "no examples/multi-era-fit/output in this copy (the AMS-optional check builds its copy without output/)")
    def test_weights_in_the_stack_equal_the_exposure_here(self):
        art = ROOT / "examples" / "multi-era-fit" / "output" / "artifacts"
        mix = ROOT / "skills" / "hep-detector" / "scripts" / "mix_period_responses.py"
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            w = {"source": "SYNTHETIC exposure (test)", "periods": {
                "e1": {"acceptance": 1.0, "collection_time": [9000.0, 9000.0, 9000.0, 8000.0, 8000.0, 8000.0]},
                "e2": {"acceptance": 0.9, "collection_time": 9000.0}}}
            (td / "w.json").write_text(json.dumps(w))
            per = ["--period", f"e1={art / 'response_e1.json'}", "--period", f"e2={art / 'response_e2.json'}"]
            for name, extra in (("sw.json", ["--weights", str(td / "w.json")]), ("s.json", [])):
                p = subprocess.run([sys.executable, "-B", str(mix), "stack", *per, *extra, "--out", str(td / name),
                                    "--status", "synthetic"], capture_output=True, text=True, timeout=120)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            sw = json.loads((td / "sw.json").read_text())
            S = sw["matrix"]
            phi = [40.0, 15.0, 5.0, 1.5, 0.4, 0.1]
            mu = [sum(r[j] * phi[j] for j in range(6)) for r in S]
            counts = {"e1": [round(v) for v in mu[:6]], "e2": [round(v) for v in mu[6:]]}
            base = {"counts": counts, "poi": {"kind": "bins"}, "ensemble": "plug-in",
                    "era_nuisances": [{"name": "acc", "era_correlation": "uncorrelated", "width": 0.02,
                                       "eras": ["e2"]}]}
            a = run(dict(base, stack=str(td / "sw.json")))[1]
            b = run(dict(base, stack=str(td / "s.json"), exposure=w))[1]
            self.assertEqual(a["status"], "ok", a)
            self.assertEqual(b["status"], "ok", b)
            for j in range(6):
                ra, rb = a["results"][f"phi_{j}"], b["results"][f"phi_{j}"]
                self.assertAlmostEqual(ra["estimate"], rb["estimate"], delta=1e-9 * max(1.0, ra["estimate"]))
            # exposure applied twice (stack with weights plus exposure) is rejected
            code, out = run(dict(base, stack=str(td / "sw.json"), exposure=w))
            self.assertEqual(code, 2, out)
            self.assertIn("exposure-applied-once", out["error"])


@unittest.skipUnless(HAVE_SCIPY, "split_consistency.py needs NumPy and SciPy")
class Consistency(unittest.TestCase):
    def test_unbinned_mode(self):
        rng = random.Random(7)
        same = {"e1": [rng.gauss(0, 1) for _ in range(150)], "e2": [rng.gauss(0, 1) for _ in range(150)]}
        shifted = {"e1": same["e1"], "e2": [x + 1.0 for x in same["e2"]]}
        nus = [{"name": "era", "era_correlation": "uncorrelated", "width": 0.01, "eras": ["e2"]}]
        for ev, result in ((same, "pass"), (shifted, "fail")):
            cfg = one_bin(1e6, 4e5, 1e6, 4e5, nus,
                          consistency={"mode": "unbinned", "events": ev, "seed": 11, "resamples": 199})
            code, out = run(cfg)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["consistency"]["mode"], "unbinned")
            self.assertEqual(items(out)["split-consistency"]["result"], result, out["consistency"])

    def test_missing_numpy_in_the_consistency_step_is_incomplete(self):
        cfg = one_bin(1e6, 4e5, 1e6, 4e5, [{"name": "era", "era_correlation": "uncorrelated", "width": 0.01}])
        with mock.patch.object(TOOL, "run_split", return_value=(3, {"status": "missing-dependency",
                                                                    "error": "NumPy and SciPy are required"})):
            code, out = run(cfg)
        self.assertEqual(code, 3, out)
        self.assertEqual(out["incomplete_reasons"], ["split-consistency-not-run"])
        self.assertEqual(items(out)["split-consistency"]["result"], "not-checked")


    def test_a_failed_consistency_run_is_incomplete(self):
        cfg = one_bin(1e6, 4e5, 1e6, 4e5, [{"name": "era", "era_correlation": "uncorrelated", "width": 0.01}])
        with mock.patch.object(TOOL, "run_split", return_value=(2, {"status": "rejected", "error": "singular"})):
            code, out = run(cfg)
        self.assertEqual(code, 3, out)
        self.assertEqual(out["incomplete_reasons"], ["split-consistency-failed"])
        self.assertEqual(items(out)["split-consistency"]["result"], "not-checked")
        self.assertIn("results", out)      # the joint fit is still reported

    def test_a_consistency_timeout_is_caught(self):
        timeout = subprocess.TimeoutExpired(cmd="split_consistency.py", timeout=TOOL.SPLIT_TIMEOUT_S)
        with mock.patch.object(TOOL.subprocess, "run", side_effect=timeout):
            code, rep = TOOL.run_split({"splits": []}, [])
        self.assertEqual(code, 3)
        self.assertEqual(rep["status"], "failed")
        cfg = one_bin(1e6, 4e5, 1e6, 4e5, [{"name": "era", "era_correlation": "uncorrelated", "width": 0.01}])
        with mock.patch.object(TOOL, "run_split", return_value=(code, rep)):
            code2, out = run(cfg)
        self.assertEqual(code2, 3, out)
        self.assertEqual(out["incomplete_reasons"], ["split-consistency-failed"])

    def test_empty_era_nuisances_warn_and_the_message_says_nothing_absorbs(self):
        cfg = one_bin(1e6, 4e5, 1e6, 4e5 * 1.05, [])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        it = items(out)
        self.assertEqual(it["no-era-nuisance"]["result"], "fail")
        self.assertEqual(it["split-consistency"]["result"], "fail")
        text = " ".join(out.get("warnings", []))
        self.assertIn("merged fit", text)
        self.assertNotIn("partly absorb", text)
        self.assertEqual(out["nuisances"], [])


class Negative(unittest.TestCase):
    """Rejected, refused and warned inputs (no NumPy needed before the consistency step)."""

    NUS = [{"name": "era", "era_correlation": "uncorrelated", "width": 0.01, "eras": ["e2"]}]

    def rejected(self, cfg, text):
        code, out = run(cfg)
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "rejected")
        self.assertIn(text, out["error"])

    def test_era_nuisances_are_required(self):
        cfg = one_bin(1e6, 4e5, 1e6, 4e5, self.NUS)
        del cfg["era_nuisances"]
        self.rejected(cfg, "needs era_nuisances")

    def test_exposure_never_applied(self):
        cfg = one_bin(1e6, 4e5, 1e6, 4e5, self.NUS)
        cfg["stack"]["weights_applied"] = False
        self.rejected(cfg, "exposure-applied-once")

    def test_undeclared_correlation(self):
        self.rejected(one_bin(1e6, 4e5, 1e6, 4e5, [{"name": "era", "width": 0.01}]), "era-correlation-declared")
        self.rejected(one_bin(1e6, 4e5, 1e6, 4e5, [{"name": "era", "era_correlation": "partial", "width": 0.01}]),
                      "era-correlation-declared")

    def test_partial_correlation_not_positive_definite(self):
        for rho in (1.0, -1.0, [[1.0, 1.2], [1.2, 1.0]], [[1.0, 0.3], [0.2, 1.0]]):
            self.rejected(one_bin(1e6, 4e5, 1e6, 4e5, [{"name": "c", "era_correlation": "partial", "width": 0.01,
                                                        "correlation": rho}]), "era-correlation-positive-definite")

    def test_poi_without_expected_yield(self):
        cfg = {"stack": stack({"e1": [[100.0, 0.0]], "e2": [[200.0, 0.0]]}), "counts": {"e1": [90], "e2": [210]},
               "poi": {"kind": "bins"}, "ensemble": "plug-in", "era_nuisances": []}
        self.rejected(cfg, "truth-bins-identified")

    def test_every_era_free_is_refused(self):
        for nus in ([{"name": "s", "era_correlation": "uncorrelated", "constraint": "free"}],
                    [{"name": "s", "era_correlation": "correlated", "constraint": "free"}]):
            code, out = run(one_bin(1e6, 4e5, 1e6, 4e5, nus))
            self.assertEqual(code, 1, out)
            self.assertEqual(out["status"], "refused")
            it = items(out)["era-normalization-identifiable"]
            self.assertEqual((it["result"], it["action"]), ("fail", "none"))
            self.assertNotIn("results", out)

    def test_malformed_inputs(self):
        good = one_bin(1e6, 4e5, 1e6, 4e5, self.NUS)
        bad = [
            (dict(good, extra=1), "keys"),
            ({k: v for k, v in good.items() if k != "ensemble"}, "ensemble"),
            (dict(good, ensemble="hybrid"), "ensemble"),
            (dict(good, counts={"e1": [1.0, 2.0], "e2": [3.0]}), "counts.e1"),
            (dict(good, counts={"e1": [1.0]}), "counts"),
            (dict(good, counts={"e1": [-1.0], "e2": [3.0]}), "counts.e1"),
            (dict(good, stack=dict(good["stack"], kind="response")), "stacked"),
            (dict(good, stack=dict(good["stack"], row_blocks=list(reversed(good["stack"]["row_blocks"])))), "row block"),
            (dict(good, poi={"kind": "normalization"}), "shape"),
            (dict(good, poi={"kind": "spectrum"}), "poi"),
            (dict(good, era_nuisances=[{"name": "e", "era_correlation": "correlated", "width": 1.5}]), "[0, 1)"),
            (dict(good, era_nuisances=[{"name": "e", "era_correlation": "sometimes", "width": 0.1}]), "era_correlation"),
            (dict(good, era_nuisances=[{"name": "e", "era_correlation": "correlated", "width": 0.1, "eras": ["e9"]}]),
             "eras"),
            (dict(good, era_nuisances=[{"name": "e", "era_correlation": "uncorrelated", "width": 0.1,
                                        "correlation": 0.5}]), "partial"),
            (dict(good, era_nuisances=[{"name": "e", "era_correlation": "uncorrelated", "constraint": "free",
                                        "width": 0.1}]), "free"),
            (dict(good, era_nuisances=self.NUS * 2), "unique"),
            (dict(good, consistency={"mode": "binned"}), "consistency.mode"),
            (dict(good, consistency={"alpha": 0.5}), "keys"),
            (dict(good, consistency={"mode": "unbinned", "events": {"e1": [1.0]}, "seed": 1}), "events"),
        ]
        for cfg, text in bad:
            with self.subTest(text):
                self.rejected(cfg, text)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "dup.json"
            p.write_text('{"stack": {}, "stack": {}}')
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = TOOL.main(["fit", "--input", str(p)])
            self.assertEqual(code, 2)
            self.assertIn("duplicate", json.loads(buf.getvalue())["error"])
        code, out = run(good, "--cl", "1.5")
        self.assertEqual(code, 2, out)

    def test_measurement_spec_supplies_and_checks_era_correlation(self):
        spec = {"extension": {"systematics": [
            {"name": "tracker-acceptance", "source": "SYNTHETIC", "effect": "normalization", "applied_via": "x",
             "era_correlation": "uncorrelated"},
            {"name": "resolution", "source": "SYNTHETIC", "effect": "migration", "applied_via": "x",
             "era_correlation": "correlated"}],
            "eras": [{"id": "e1"}, {"id": "e2"}]}}
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "spec.json"
            sp.write_text(json.dumps(spec))
            ok = one_bin(1e6, 4e5, 1e6, 4e5, [{"name": "acc", "systematic": "tracker-acceptance", "width": 0.01,
                                               "eras": ["e2"]}], measurement_spec=str(sp))
            nus = TOOL.nuisance_scheme(ok["era_nuisances"], ["e1", "e2"], TOOL.read_measurement_spec(str(sp),
                                                                                                    Path(td)))[0]
            self.assertEqual(nus[0]["era_correlation"], "uncorrelated")
            self.assertEqual(nus[0]["parameters"], [{"name": "acc@e2", "coefficients": {"e2": 0.01}}])
            with self.assertRaisesRegex(TOOL.EraFitError, "differs from the spec"):
                TOOL.nuisance_scheme([{"name": "a", "systematic": "tracker-acceptance", "era_correlation":
                                       "correlated", "width": 0.01}], ["e1", "e2"],
                                     TOOL.read_measurement_spec(str(sp), Path(td)))
            with self.assertRaisesRegex(TOOL.EraFitError, "normalization nuisances only"):
                TOOL.nuisance_scheme([{"name": "a", "systematic": "resolution", "width": 0.01}], ["e1", "e2"],
                                     TOOL.read_measurement_spec(str(sp), Path(td)))
            spec["extension"]["eras"] = [{"id": "e1"}, {"id": "e3"}]
            sp.write_text(json.dumps(spec))
            self.rejected(ok, "eras")


@unittest.skipUnless(HAVE_SCIPY, "split_consistency.py needs NumPy and SciPy")
class BoundaryAndLowCounts(unittest.TestCase):
    def test_fit_on_a_bound_is_refused(self):
        blocks = {"e1": [[100.0, 0.0], [0.0, 100.0]], "e2": [[200.0, 0.0], [0.0, 200.0]]}
        cfg = {"stack": stack(blocks), "counts": {"e1": [90.0, 0.0], "e2": [210.0, 0.0]}, "poi": {"kind": "bins"},
               "ensemble": "plug-in", "era_nuisances": [], "background": {"e1": [0.0, 5.0], "e2": [0.0, 10.0]}}
        code, out = run(cfg)
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "refused")
        it = items(out)
        self.assertEqual(it["boundary-minimum"]["result"], "pass")
        self.assertTrue(it["boundary-minimum"].get("summary"))
        self.assertEqual((it["regular-mle"]["result"], it["regular-mle"]["action"]), ("fail", "none"))
        self.assertNotIn("results", out)

    def test_low_counts_warn(self):
        cfg = one_bin(10.0, 20.0, 7.0, 22.0, [{"name": "era", "era_correlation": "uncorrelated", "width": 0.05,
                                               "eras": ["e2"]}])
        code, out = run(cfg)
        self.assertEqual(code, 0, out)
        it = items(out)["asymptotic-counts"]
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertIn("results", out)


@unittest.skipUnless(HAVE_SCIPY, "split_consistency.py needs NumPy and SciPy")
class LabelsAndLedger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        se, k = 0.01, 5.0
        cfg = one_bin(1e6, 4e5, 1e6, 4e5 * (1 + k * se),
                      [{"name": "era", "era_correlation": "uncorrelated", "width": se, "eras": ["e2"]}])
        code, out = run(cfg, "--status", "synthetic")
        self.assertEqual(code, 0, out)
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="profile-likelihood-wilks", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (DOM-2 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None, poi=["norm"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="dom2-ledger",
                            objective="DOM-2", created="2026-12-16")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["split-consistency"]["action"], "warned")

    def test_threshold_override_is_recorded(self):
        cfg = one_bin(10.0, 20.0, 7.0, 22.0, [{"name": "era", "era_correlation": "uncorrelated", "width": 0.05,
                                               "eras": ["e2"]}])
        appl = {"overrides": [{"condition": "asymptotic-counts", "value": 5.0, "justification": "test"}]}
        code, out = run(cfg, appl=appl)
        it = items(out)["asymptotic-counts"]
        self.assertEqual(it["result"], "pass")
        self.assertEqual(it["override"]["value"], 5.0)

    def test_written_model_validates_and_intervals_py_reproduces_the_interval(self):
        cfg = one_bin(1e5, 4e4, 1.01e5, 4.1e4, [{"name": "era", "era_correlation": "uncorrelated", "width": 0.02,
                                                 "eras": ["e2"]}])
        code, out, model = run(cfg, model_out=True)
        self.assertEqual(code, 0, out)
        from contracts.validate import Report, check_model_form, check_model_spec, validate
        rep = Report()
        validate(model, "statistical_model.json", report=rep)
        check_model_form(model, rep, "$")
        check_model_spec(model, "frequentist", rep, "$")
        self.assertEqual([f for f in rep.findings if f.severity == "error"], [])
        with tempfile.TemporaryDirectory() as td:
            mp = Path(td) / "m.json"
            mp.write_text(json.dumps(model))
            p = subprocess.run([sys.executable, "-B", str(ROOT / "core" / "stats" / "intervals.py"), "profile",
                                "--model", str(mp), "--poi", "norm", "--cl", "0.682689492137086"],
                               capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        iv = json.loads(p.stdout)["interval"]
        mine = out["results"]["norm"]["intervals"]["0.682689"]
        for key in ("lower", "upper"):
            self.assertAlmostEqual(iv[key], mine[key], delta=1e-6)

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "multi_era_fit.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), ["fit"])
        self.assertEqual(contract["operations"][0]["applicability"], table["fit"])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])

    def test_help_without_numpy(self):
        p = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.modules['numpy'] = None; "
                            "sys.modules['scipy'] = None; import runpy; sys.argv = ['m', 'fit', '--help']; "
                            f"runpy.run_path({str(SCRIPTS / 'multi_era_fit.py')!r}, run_name='__main__')"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("--model-out", p.stdout)


if __name__ == "__main__":
    unittest.main()
