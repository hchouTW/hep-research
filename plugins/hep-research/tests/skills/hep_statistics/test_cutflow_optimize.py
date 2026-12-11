"""hep-statistics SEL-4: statistics of cut optimization (skills/hep-statistics/scripts/cutflow_optimize.py) and the
advisory blinding check of its inputs (core/blinding/optimization.py).

Four-part test set (task spec Part B section 7.1): oracles (closed-form figures of merit, the UNC-4 backends, hand-
computed folds), coverage of the bias statement (a small non-claiming toy check here; the acceptance is the
pre-registered study docs/dev/hep-statistics-plan/studies/SEL-4/), negative benchmarks (rejected, refused and
incomplete inputs) and label and ledger propagation (result_artifact.build, then the publication gate). Also the
metamorphic and property tests of a P1 item, and the study script at small N under a seed outside the study stream.
All inputs SYNTHETIC.
"""
import contextlib
import copy
import hashlib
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

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "SEL-4"

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False


def load_script(stem, path=None):
    name = f"sel4_test_{stem}"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path or SCRIPTS / f"{stem}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


CUTS = [0.5 * i for i in range(10)]          # candidates x > c, a nested chain in scan order
STEPS = [f"x_gt_{i}" for i in range(len(CUTS))]


def _events_csv(path: Path, xs, w):
    lines = ["event,w," + ",".join(f"f{i}" for i in range(len(CUTS)))]
    for k, x in enumerate(xs):
        lines.append(f"{k},{w!r}," + ",".join("1" if x > c else "0" for c in CUTS))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _mc_sample(name, role, xs, w, folder: Path, with_events=True):
    yields = {"all": {"n": len(xs), "sumw": w * len(xs), "sumw2": w * w * len(xs)}}
    for st, c in zip(STEPS, CUTS):
        n = sum(1 for x in xs if x > c)
        yields[st] = {"n": n, "sumw": w * n, "sumw2": w * w * n}
    s = {"name": name, "kind": "mc", "status_label": "synthetic", "weights": "non-negative",
         "generator": "synthetic test generator", "initial_count": "fixed", "process_role": role,
         "normalization": {"applied": True, "kind": "integrated-luminosity", "description": "synthetic"},
         "yields": yields}
    if with_events:
        p = folder / f"{name}.csv"
        _events_csv(p, xs, w)
        s["events"] = {"path": p.name, "sha256": sha(p), "format": "csv", "key_columns": ["event"],
                       "weight_column": "w", "flag_semantics": "predicate",
                       "flag_columns": {st: f"f{i}" for i, st in enumerate(STEPS)}}
    return s


def make_cutflow(folder: Path, n_sig=400, n_bkg=4000, w_sig=0.05, w_bkg=0.05, seed=11, data_counts=None, events=True,
                 sig_mean=3.0) -> Path:
    """A synthetic cutflow/1 document: signal x ~ N(sig_mean, 1), background x ~ Exp(1), candidates x > c.
    data_counts: None, or a dict {step: count or "masked"} for a unit-weight data sample."""
    rng = random.Random(seed)
    xs = [rng.gauss(sig_mean, 1.0) for _ in range(n_sig)]
    xb = [rng.expovariate(1.0) for _ in range(n_bkg)]
    steps = [{"name": "all", "kind": "initial", "parent": None, "definition": "all events"}]
    for i, (st, c) in enumerate(zip(STEPS, CUTS)):
        steps.append({"name": st, "kind": "selection", "parent": "all" if i == 0 else STEPS[i - 1],
                      "definition": f"x > {c}"})
    samples = [_mc_sample("sig", "signal", xs, w_sig, folder, events), _mc_sample("bkg", "background", xb, w_bkg,
                                                                                    folder, events)]
    if data_counts is not None:
        y = {"all": {"missing": "not-applicable"}}
        for st in STEPS:
            v = data_counts.get(st, "masked")
            y[st] = {"masked": {"reason": "blinded", "policy_ref": "synthetic"}} if v == "masked" else {"n": v}
        samples.append({"name": "pseudo_data", "kind": "data", "status_label": "synthetic", "weights": "unit",
                        "initial_count": "poisson", "yields": y})
    doc = {"schema": "cutflow/1", "cutflow_id": "sel4_synthetic", "required_extensions": [],
           "producer": {"tool": "test_cutflow_optimize", "version": "1"}, "steps": steps, "samples": samples}
    p = folder / "cutflow.json"
    p.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return p


def cli(*argv):
    C = load_script("cutflow_optimize")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = C.main(list(argv))
        except SystemExit as exc:   # argparse errors
            code = exc.code
    return code, json.loads(buf.getvalue())


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


CANDS = ",".join(STEPS)


@unittest.skipUnless(HAVE_NUMPY, "needs NumPy")
class Oracles(unittest.TestCase):
    def setUp(self):
        self.C = load_script("cutflow_optimize")

    def test_figures_closed_forms(self):
        f = self.C.figures(10.0, 4.0, 100.0, 25.0, s_total=20.0, punzi_a=5.0, with_limit=False)
        self.assertAlmostEqual(f["s_over_sqrt_b"], 1.0, places=12)
        self.assertAlmostEqual(f["s_over_sqrt_s_plus_b"], 10 / math.sqrt(110), places=12)
        self.assertAlmostEqual(f["asimov_z"], math.sqrt(2 * (110 * math.log(1.1) - 10)), places=12)
        self.assertAlmostEqual(f["punzi"], 0.5 / (2.5 + 10.0), places=12)
        # delta method: d(s/sqrt b)/ds = 1/sqrt(b), d/db = -s/(2 b^1.5)
        self.assertAlmostEqual(f["s_over_sqrt_b_mc_error"], math.sqrt(4 / 100 + (10 / 2000) ** 2 * 25), places=7)
        # with a background uncertainty: the Cowan 2012 form of sensitivity_and_gof.py asimov-z
        S = load_script("sensitivity_and_gof")
        g = self.C.figures(10.0, 0.0, 100.0, 0.0, sigma_b_rel=0.1, with_limit=False)
        self.assertAlmostEqual(g["asimov_z"], S.z_asimov(10.0, 100.0, 10.0), places=12)

    def test_efficiency_error_is_binomial(self):
        # unit weights, N = 100 events at the denominator, 70 pass: Var(eps) = eps (1 - eps) / N
        f = self.C.figures(70.0, 70.0, 100.0, 100.0, s_total=100.0, with_limit=False, var_total=100.0)
        self.assertEqual(f["signal_efficiency_error_form"], "binomial")
        self.assertAlmostEqual(f["signal_efficiency_mc_error"], math.sqrt(0.7 * 0.3 / 100), places=12)
        # the Punzi error follows eps: dP/deps = 1/(a/2 + sqrt b), plus the b term
        dp_de, dp_db = 1 / (2.5 + 10.0), -0.7 / (2.5 + 10.0) ** 2 / (2 * 10.0)
        self.assertAlmostEqual(f["punzi_mc_error"], math.sqrt(dp_de ** 2 * 0.0021 + dp_db ** 2 * 100.0), places=7)
        # weights changed between the steps (sumw2 of the passing events above the denominator's): fixed denominator
        g = self.C.figures(70.0, 150.0, 100.0, 100.0, s_total=100.0, with_limit=False, var_total=100.0)
        self.assertEqual(g["signal_efficiency_error_form"], "denominator-fixed")
        self.assertAlmostEqual(g["signal_efficiency_mc_error"], math.sqrt(150.0) / 100.0, places=12)

    def test_efficiency_error_form_follows_the_cutflow(self):
        """Review r2 C6: the binomial form only where the denominator is an ancestor of the candidate and no weight
        change is declared on the path (a scale factor above 1 there makes it anti-conservative)."""
        with tempfile.TemporaryDirectory() as scratch:
            cf = make_cutflow(Path(scratch), events=False)
            doc = json.loads(cf.read_text())
            doc["samples"][0]["yields"][STEPS[3]]["weight_change"] = {"kind": "scale-factor", "description": "sf"}
            cf.write_text(json.dumps(doc))
            code, out = cli("scan", "--cutflow", str(cf), "--candidates", CANDS)
            self.assertEqual(code, 0, out)
            forms = [r["signal_efficiency_error_form"] for r in out["table"]]
            self.assertEqual(forms[:3], ["binomial"] * 3)
            self.assertEqual(set(forms[3:]), {"denominator-fixed (weight-change-on-path)"})
            code, out = cli("scan", "--cutflow", str(cf), "--candidates", CANDS, "--efficiency-denominator", STEPS[5])
            forms = [r["signal_efficiency_error_form"] for r in out["table"]]
            self.assertEqual(set(forms[:5]), {"denominator-fixed (denominator-not-ancestor)"})
            self.assertEqual(set(forms[5:]), {"binomial"})

    def test_s_over_sqrt_b_overstates_at_low_background(self):
        """Part B 6.6 SEL-4 acceptance: the overstatement of s/sqrt(b) at low background, written as a test."""
        f = self.C.figures(100.0, 0.0, 100.0, 0.0, with_limit=False)
        self.assertAlmostEqual(f["s_over_sqrt_b"], 10.0)
        self.assertAlmostEqual(f["asimov_z"], 8.7896, places=3)          # the spec's "about 8.8"
        g = self.C.figures(10.0, 0.0, 1.0, 0.0, with_limit=False)
        self.assertAlmostEqual(g["s_over_sqrt_b"], 10.0)
        self.assertAlmostEqual(g["asimov_z"], 5.7228, places=3)
        h = self.C.figures(1.0, 0.0, 10000.0, 0.0, with_limit=False)      # s << b, b >> 1: they agree
        self.assertLess(abs(h["s_over_sqrt_b"] / h["asimov_z"] - 1.0), 1e-4)
        # the overstatement grows as b falls at fixed s/b
        ratios = [self.C.figures(0.5 * b, 0.0, b, 0.0, with_limit=False) for b in (1000.0, 100.0, 10.0, 1.0)]
        r = [x["s_over_sqrt_b"] / x["asimov_z"] for x in ratios]
        self.assertTrue(all(a <= b + 1e-12 for a, b in zip(r, r[1:])) or all(a == r[0] for a in r))
        self.assertGreater(r[0], 1.0)

    def test_expected_limit_is_the_unc4_backend(self):
        E = load_script("expected_bands")
        f = self.C.figures(4.0, 0.0, 3.0, 0.0, with_limit=True)
        self.assertAlmostEqual(f["expected_signal_limit"], E.exact_band(3.0, 0.95)["bands"]["median"], places=10)
        self.assertAlmostEqual(f["expected_mu_limit"], f["expected_signal_limit"] / 4.0, places=12)
        g = self.C.figures(4.0, 0.0, 500.0, 0.0, with_limit=True)
        self.assertIsNone(g["expected_mu_limit"])
        self.assertIn("outside", g["expected_mu_limit_reason"])

    def test_choose_smooth_plateau(self):
        v = [1.0, 2.0, 2.9, 3.0, 2.95, 1.0, None]
        self.assertEqual(self.C.choose(v), 3)
        self.assertEqual(self.C.choose([5.0, 3.0, 4.0], minimize=True), 1)
        self.assertEqual(self.C.choose([1.0, 1.0]), 0)          # first on a tie
        self.assertIsNone(self.C.choose([None, float("nan")]))
        self.assertEqual(self.C.plateau(v, 3, 0.95), [2, 4])
        self.assertEqual(self.C.plateau([4.0, 3.0, 3.1, 9.0], 1, 0.95, minimize=True), [1, 2])
        s = self.C.smoothed([0.0, 3.0, 0.0, 3.0, None], 3)
        self.assertEqual(s[:4], [1.5, 1.0, 2.0, 1.5])
        self.assertIsNone(s[4])

    def test_holdout_core_by_hand(self):
        """Two candidates, two folds, unit weights: the counts are checked by hand."""
        p_s = np.array([[1, 1], [1, 0], [1, 1], [1, 1]], dtype=bool)
        p_b = np.array([[1, 0], [1, 1], [1, 0], [1, 1], [1, 0], [1, 0]], dtype=bool)
        sig = [{"pass": p_s, "w": np.ones((4, 2)), "fold": np.array([0, 0, 1, 1])}]
        bkg = [{"pass": p_b, "w": np.ones((6, 2)), "fold": np.array([0, 0, 0, 1, 1, 1])}]
        r = self.C.holdout_core(sig, bkg, 2, "s-over-sqrt-b", single_split=True)
        f = r["folds"][0]
        # train = fold 1 (x2): s = (4, 4), b = (6, 2): s/sqrt(b) = (1.63, 2.83) -> candidate 1
        self.assertEqual(f["chosen"], 1)
        # evaluate on fold 0 (x2): s = 2 * 1 = 2, b = 2 * 1 = 2
        self.assertEqual((f["s"], f["b"]), (2.0, 2.0))
        self.assertAlmostEqual(f["fom"], 2.0 / math.sqrt(2.0))
        r2 = self.C.holdout_core(sig, bkg, 2, "s-over-sqrt-b")
        self.assertEqual(r2["folds_evaluated"], 2)
        self.assertAlmostEqual(r2["held_out_s"], (r2["folds"][0]["s"] + r2["folds"][1]["s"]) / 2)

    def test_fold_ids_follow_the_keys(self):
        keys = [str(i) for i in range(200)]
        a = self.C.fold_ids(keys, 5, 7)
        b = self.C.fold_ids(list(reversed(keys)), 5, 7)
        self.assertEqual(list(a), list(reversed(list(b))))
        self.assertEqual(set(a.tolist()), {0, 1, 2, 3, 4})
        self.assertNotEqual(list(a), list(self.C.fold_ids(keys, 5, 8)))

    def test_calibrate_core_counts_and_determinism(self):
        rng = np.random.default_rng(3)
        x_s, x_b = rng.normal(3, 1, 300), rng.exponential(1, 3000)
        cuts = np.array(CUTS)
        sig = [{"pass": x_s[:, None] > cuts, "w": np.full((300, len(CUTS)), 0.05)}]
        bkg = [{"pass": x_b[:, None] > cuts, "w": np.ones((3000, len(CUTS)))}]
        a = self.C.calibrate_core(sig, bkg, "asimov-z", 300, 5)
        b = self.C.calibrate_core(sig, bkg, "asimov-z", 300, 5)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertEqual(sum(a["choice_counts"]) + a["replicates_undefined"], 300)
        self.assertAlmostEqual(a["corrected"]["fom"], a["same_sample"]["fom"] - a["bias"]["fom"])
        one = self.C.calibrate_core([{"pass": sig[0]["pass"][:, 3:4], "w": sig[0]["w"][:, 3:4]}],
                                    [{"pass": bkg[0]["pass"][:, 3:4], "w": bkg[0]["w"][:, 3:4]}], "asimov-z", 200, 5)
        self.assertEqual(one["choice_counts"], [200])        # one candidate: no choice to make
        self.assertAlmostEqual(one["bias"]["s"], 0.0, delta=4 * one["bias"]["s_mc_error"])


@unittest.skipUnless(HAVE_NUMPY, "needs NumPy")
class Operations(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)
        self.cutflow = str(make_cutflow(self.d))

    def tearDown(self):
        self.scratch.cleanup()

    def test_scan_same_sample_is_labelled(self):
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS, "--status", "synthetic")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["optimization_label"], "optimization-biased")
        self.assertEqual(out["evaluation"], "same-sample")
        led = ledger(out)
        self.assertEqual(led["optimization-bias-calibrated"]["action"], "warned")
        self.assertEqual(led["optimization-samples"]["result"], "pass")
        self.assertEqual(led["optimization-samples"]["evidence"]["simulation"], ["sig", "bkg"])
        best = max(range(len(STEPS)), key=lambda i: out["table"][i]["asimov_z"])
        self.assertEqual(out["choice"], best)
        self.assertEqual(out["chosen_candidate"], STEPS[best])
        lo, hi = out["plateau"]
        self.assertTrue(lo <= best <= hi)
        self.assertEqual(out["signal_samples"], ["sig"])

    def test_single_candidate_is_an_evaluation(self):
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", STEPS[4])
        self.assertEqual(code, 0)
        self.assertNotIn("optimization_label", out)
        self.assertNotIn("optimization-bias-calibrated", ledger(out))
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", STEPS[4], "--optimized-elsewhere")
        self.assertEqual(out["optimization_label"], "optimization-biased")

    def test_every_fom_and_the_plateau_choice(self):
        for fom in ("s-over-sqrt-s-plus-b", "punzi", "expected-limit"):
            code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", ",".join(STEPS[4:]), "--fom", fom)
            self.assertEqual(code, 0, (fom, out))
            key = {"s-over-sqrt-s-plus-b": "s_over_sqrt_s_plus_b", "punzi": "punzi",
                   "expected-limit": "expected_mu_limit"}[fom]
            vals = [r[key] for r in out["table"]]
            self.assertTrue(all(v is not None for v in vals), (fom, vals))
            want = min(range(len(vals)), key=lambda i: vals[i]) if fom == "expected-limit" else \
                max(range(len(vals)), key=lambda i: vals[i])
            self.assertEqual(out["best"], want, fom)
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS, "--smooth", "3",
                        "--choose", "plateau", "--plateau", "0.8")
        self.assertEqual(code, 0)
        self.assertEqual(out["choice"], (out["plateau"][0] + out["plateau"][1]) // 2)
        self.assertEqual(len(out["smoothed_fom"]), len(STEPS))

    def test_s_over_sqrt_b_routes_at_low_background(self):
        code, out = cli("scan-s-over-sqrt-b", "--cutflow", self.cutflow, "--candidates", CANDS)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["fom"], "asimov-z")
        self.assertEqual(out["routed_from"]["operation"], "scan-s-over-sqrt-b")
        led = ledger(out)
        self.assertEqual(led["s-over-sqrt-b-background"]["action"], "method-switched")
        self.assertEqual(led["s-over-sqrt-b-background"]["method_switched_to"], "scan")

    def test_s_over_sqrt_b_kept_where_valid(self):
        d = self.d / "big"
        d.mkdir()
        cf = make_cutflow(d, n_sig=400, n_bkg=4000, w_sig=0.01, w_bkg=50.0)
        code, out = cli("scan-s-over-sqrt-b", "--cutflow", str(cf), "--candidates", ",".join(STEPS[:5]))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["fom"], "s-over-sqrt-b")
        self.assertNotIn("routed_from", out)
        led = ledger(out)
        self.assertEqual(led["s-over-sqrt-b-background"]["result"], "pass")
        self.assertEqual(led["s-over-sqrt-b-signal-fraction"]["result"], "pass")

    def test_holdout_and_kfold(self):
        code, out = cli("holdout", "--cutflow", self.cutflow, "--candidates", CANDS, "--folds", "2", "--single-split")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["evaluation"], "held-out")
        self.assertEqual(out["folds_evaluated"], 1)
        self.assertNotIn("optimization_label", out)
        code, out = cli("holdout", "--cutflow", self.cutflow, "--candidates", CANDS, "--folds", "4")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["evaluation"], "k-fold")
        self.assertEqual(out["folds_evaluated"], 4)
        self.assertAlmostEqual(out["held_out_fom"], sum(f["fom"] for f in out["folds"]) / 4)
        self.assertIn("fold-background-mc-events", ledger(out))

    def test_calibrate(self):
        code, out = cli("calibrate", "--cutflow", self.cutflow, "--candidates", CANDS, "--n-boot", "300", "--seed", "4")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["evaluation"], "bootstrap-calibrated (approximate)")
        self.assertIn("under-corrects", out["bias_estimator"])
        self.assertEqual(sum(out["choice_counts"]) + out["replicates_undefined"], 300)
        self.assertEqual(ledger(out)["bootstrap-replicates"]["action"], "warned")      # 300 < 1000
        self.assertEqual(len(out["choice_interval_68_candidates"]), 2)
        self.assertNotIn("optimization_label", out)


@unittest.skipUnless(HAVE_NUMPY, "needs NumPy")
class NegativeBenchmarks(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)

    def tearDown(self):
        self.scratch.cleanup()

    def test_rejected_inputs(self):
        cf = str(make_cutflow(self.d))
        bad = self.d / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        for argv in (["scan", "--cutflow", cf, "--candidates", "nope"],
                     ["scan", "--cutflow", cf, "--candidates", f"{STEPS[0]},{STEPS[0]}"],
                     ["scan", "--cutflow", str(bad), "--candidates", STEPS[0]],
                     ["scan", "--cutflow", str(self.d / "missing.json"), "--candidates", STEPS[0]],
                     ["scan", "--cutflow", cf, "--candidates", CANDS, "--signal", "bkg", "--background", "bkg"],
                     ["scan", "--cutflow", cf, "--candidates", CANDS, "--smooth", "2"],
                     ["scan", "--cutflow", cf, "--candidates", CANDS, "--cl", "1.5"],
                     ["scan", "--cutflow", cf, "--candidates", CANDS, "--fom", "nope"],
                     ["scan", "--cutflow", cf, "--candidates", CANDS, "--data-sample", "sig"],
                     ["holdout", "--cutflow", cf, "--candidates", CANDS, "--folds", "1"],
                     ["holdout", "--cutflow", cf, "--candidates", CANDS, "--fom", "expected-limit"],
                     ["calibrate", "--cutflow", cf, "--candidates", CANDS, "--n-boot", "10"]):
            with self.subTest(argv=argv[1:]):
                code, out = cli(*argv)
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")

    def test_rejected_cutflow_document(self):
        cf = make_cutflow(self.d)
        doc = json.loads(cf.read_text())
        doc["samples"][1]["yields"][STEPS[3]]["n"] = 10 ** 6       # a count that rises along the chain (CF-03)
        cf.write_text(json.dumps(doc))
        code, out = cli("scan", "--cutflow", str(cf), "--candidates", CANDS)
        self.assertEqual(code, 2)
        self.assertIn("rejected by contracts/cutflow.py", out["error"])

    def test_data_in_a_blinded_step_is_refused(self):
        cf = str(make_cutflow(self.d, data_counts={STEPS[0]: 3000, STEPS[1]: 2000}))
        code, out = cli("scan", "--cutflow", cf, "--candidates", CANDS, "--data-sample", "pseudo_data")
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["blinding_check"]["status"], "fail")
        self.assertIn("blinding.optimization_data_blinded", {f["code"] for f in out["blinding_check"]["findings"]})
        self.assertEqual(ledger(out)["optimization-samples"]["result"], "fail")
        for op in ("holdout", "calibrate"):
            code, out = cli(op, "--cutflow", cf, "--candidates", CANDS, "--data-sample", "pseudo_data")
            self.assertEqual((code, out["status"]), (1, "refused"))

    def test_data_in_control_steps(self):
        counts = {st: 4000 - 300 * i for i, st in enumerate(STEPS)}
        cf = str(make_cutflow(self.d, data_counts=counts))
        cands = ",".join(STEPS[:3])
        # no policy and nothing masked: the check cannot judge -> warned, the samples recorded
        code, out = cli("scan", "--cutflow", cf, "--candidates", cands, "--data-sample", "pseudo_data")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["blinding_check"]["status"], "incomplete")
        self.assertEqual(ledger(out)["optimization-samples"]["action"], "warned")
        # a project policy that names only another step, observable IDs and regions does not judge the candidate
        # steps (review C1: it used to make them control-region data, a fail-open): still warned, never a pass
        proj = self.d / "hep-research.project.json"
        for block in ({"blinded": [STEPS[8]], "allowed_outputs": []},
                      {"blinded": ["m_bb"], "regions": [{"variable": "x", "low": 2, "high": 10}]}):
            with self.subTest(policy=block):
                proj.write_text(json.dumps({"blinding": block}))
                code, out = cli("scan", "--cutflow", cf, "--candidates", cands, "--data-sample", "pseudo_data",
                                "--project", str(proj))
                self.assertEqual(code, 0, out)
                self.assertEqual(out["blinding_check"]["status"], "incomplete")
                item = ledger(out)["optimization-samples"]
                self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        # a step-level declaration in the cutflow (data masked as blinded at the later steps only): the candidate
        # steps are judged control-region data
        masked_late = {st: 4000 - 300 * i for i, st in enumerate(STEPS[:8])}
        cf2 = str(make_cutflow(self.d, data_counts=masked_late))
        code, out = cli("scan", "--cutflow", cf2, "--candidates", cands, "--data-sample", "pseudo_data")
        self.assertEqual(code, 0, out)
        item = ledger(out)["optimization-samples"]
        self.assertEqual(item["result"], "pass")
        self.assertEqual(item["evidence"]["data"], [{"sample": "pseudo_data", "steps": STEPS[:3]}])
        # review r2 C7: with a project policy whose IDs and regions judge no step, the pass says so
        proj.write_text(json.dumps({"blinding": {"blinded": ["m_bb"], "regions": [{"variable": "x", "low": 2,
                                                                                      "high": 10}]}}))
        code, out = cli("scan", "--cutflow", cf2, "--candidates", cands, "--data-sample", "pseudo_data",
                        "--project", str(proj))
        self.assertEqual(code, 0, out)
        for where in (out["blinding_check"], ledger(out)["optimization-samples"]["evidence"]):
            self.assertEqual((where["policy_unmatched"], where["regions_not_evaluated"]), (["m_bb"], 1))
            self.assertTrue(where["not_checked"])
        # a policy naming a candidate step: refused
        proj.write_text(json.dumps({"blinding": {"blinded": [STEPS[1]], "allowed_outputs": []}}))
        code, out = cli("scan", "--cutflow", cf, "--candidates", cands, "--data-sample", "pseudo_data",
                        "--project", str(proj))
        self.assertEqual((code, out["status"]), (1, "refused"))

    def test_missing_event_table_is_incomplete(self):
        cf = str(make_cutflow(self.d, events=False))
        for op in ("holdout", "calibrate"):
            code, out = cli(op, "--cutflow", cf, "--candidates", CANDS)
            self.assertEqual(code, 3, out)
            self.assertTrue(out["incomplete_reasons"][0].startswith("event-table-missing"))
        code, out = cli("scan", "--cutflow", cf, "--candidates", CANDS)      # the aggregates suffice for scan
        self.assertEqual(code, 0)

    def test_unreadable_event_table_is_incomplete(self):
        cf = make_cutflow(self.d)
        (self.d / "bkg.csv").unlink()           # the validator reports it unresolved and still returns a view
        for op in ("holdout", "calibrate"):
            with self.subTest(op=op):
                code, out = cli(op, "--cutflow", str(cf), "--candidates", CANDS)
                self.assertEqual(code, 3, out)
                self.assertEqual(out["status"], "incomplete")
                self.assertTrue(any(r.startswith("event-table-") for r in out["incomplete_reasons"]), out)

    def test_punzi_without_signal_is_incomplete(self):
        cf = make_cutflow(self.d)
        doc = json.loads(cf.read_text())
        sig = doc["samples"][0]
        for st in sig["yields"]:
            sig["yields"][st] = {"n": 0, "sumw": 0.0, "sumw2": 0.0}
        p = self.d / "sig.csv"
        p.write_text("event,w," + ",".join(f"f{i}" for i in range(len(CUTS))) + "\n", encoding="utf-8")
        sig["events"]["sha256"] = sha(p)
        cf.write_text(json.dumps(doc))
        for op in ("holdout", "calibrate"):
            with self.subTest(op=op):
                code, out = cli(op, "--cutflow", str(cf), "--candidates", CANDS, "--fom", "punzi")
                self.assertEqual(code, 3, out)
                self.assertTrue(out["incomplete_reasons"][0].startswith("signal-efficiency-undefined"), out)

    def test_internal_error_is_never_exit_1(self):
        C = load_script("cutflow_optimize")
        cf = str(make_cutflow(self.d))
        saved = C.run_scan

        def boom(*a, **k):
            raise RuntimeError("synthetic")
        C.run_scan = boom
        try:
            code, out = cli("scan", "--cutflow", cf, "--candidates", CANDS)
        finally:
            C.run_scan = saved
        self.assertEqual(code, 3)
        self.assertEqual(out["incomplete_reasons"], ["internal-error"])
        self.assertEqual((out["label"], out["operation"]), ("[General method]", "scan"))

    def test_missing_yield_is_incomplete(self):
        cf = make_cutflow(self.d, events=False)
        doc = json.loads(cf.read_text())
        doc["samples"][1]["yields"][STEPS[9]] = {"missing": "not-provided"}
        cf.write_text(json.dumps(doc))
        code, out = cli("scan", "--cutflow", str(cf), "--candidates", CANDS)
        self.assertEqual(code, 3, out)
        self.assertTrue(any("bkg at x_gt_9" in r for r in out["incomplete_reasons"]))
        self.assertIn("undefined", out["table"][9])

    def test_override_rules(self):
        cf = str(make_cutflow(self.d))
        a = self.d / "a.json"
        a.write_text(json.dumps({"overrides": [{"condition": "replicates-defined", "value": 0.5,
                                                "justification": "test"}, {"condition": "nope", "holds": True}]}))
        code, out = cli("scan", "--cutflow", cf, "--candidates", CANDS, "--applicability", str(a))
        self.assertEqual(code, 2)                                   # unknown condition of this operation
        a.write_text(json.dumps({"overrides": [{"condition": "background-mc-events", "value": 1e9,
                                                "justification": "test"}]}))
        code, out = cli("scan", "--cutflow", cf, "--candidates", CANDS, "--applicability", str(a))
        self.assertEqual(code, 0)
        self.assertEqual(ledger(out)["background-mc-events"]["action"], "warned")


@unittest.skipUnless(HAVE_NUMPY, "needs NumPy")
class LabelAndLedgerPropagation(unittest.TestCase):
    """Part 4 of the section 7.1 set: the label and the ledger reach the artifact and the publication gate."""

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)
        self.cutflow = str(make_cutflow(self.d))
        self.result_artifact = load_script("result_artifact")

    def tearDown(self):
        self.scratch.cleanup()

    def build(self, out, artifact_id):
        a = SimpleNamespace(paradigm="likelihood-only", construction=None, test_statistic=None,
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["chosen_fom"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id=artifact_id, objective="SEL-4",
                            created="2026-12-10")
        return self.result_artifact.build(out, a, None)

    def test_same_sample_label_holds_the_gate(self):
        from contracts.validate import publication_gate, validate_artifact
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS)
        art = self.build(out, "sel4-scan")
        self.assertIn("optimization-biased", art["status"])
        self.assertEqual(art["extension"]["assumption_ledger"], out["assumption_ledger"])
        g = publication_gate(art)
        self.assertNotEqual(g["status"], "passed")
        self.assertIn("gate.optimization_biased", {r["code"] for r in g["reasons"]})
        self.assertIn("optimization-bias-calibrated", {i["name"] for i in g["ledger_summary"]})
        # sticky: a consumer of the artifact that drops the label does not validate
        consumer = copy.deepcopy(art)
        consumer["artifact_id"] = "sel4-consumer"
        consumer["inputs"] = [{"artifact_id": "sel4-scan", "sha256": "4" * 64, "status": art["status"]}]
        consumer["status"] = ["synthetic"]
        errs = {f.code for f in validate_artifact(consumer).findings if f.severity == "error"}
        self.assertIn("status.not_propagated", errs)

    def test_attached_held_out_evidence_lifts_the_label(self):
        from contracts.validate import publication_gate, validate_artifact
        code, ho = cli("holdout", "--cutflow", self.cutflow, "--candidates", CANDS, "--folds", "4")
        self.assertEqual(code, 0)
        ev = self.build(ho, "sel4-holdout")
        self.assertNotIn("optimization-biased", ev["status"])
        self.assertTrue(validate_artifact(ev, None, strict=True).ok)
        p = self.d / "holdout.artifact.json"
        p.write_text(json.dumps(ev, indent=1), encoding="utf-8")
        appl = self.d / "evidence.json"
        appl.write_text(json.dumps({"evidence": [{"for": "optimization-bias", "ref": p.name, "sha256": sha(p)}]}))
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS, "--applicability", str(appl))
        self.assertEqual(code, 0, out)
        self.assertNotIn("optimization_label", out)
        led = ledger(out)
        self.assertEqual(led["optimization-bias-calibrated"]["result"], "pass")
        self.assertEqual(led["optimization-bias"]["evidence_ref"], {"ref": p.name, "sha256": sha(p)})
        art = self.build(out, "sel4-scan-calibrated")
        self.assertNotIn("optimization-biased", art["status"])
        g = publication_gate(art, base_dir=self.d)
        codes = {r["code"] for r in g["reasons"]}
        self.assertNotIn("gate.optimization_biased", codes)
        self.assertFalse({c for c in codes if c.startswith("gate.ledger_evidence")}, g["reasons"])
        # a consumer of the labelled scan may drop the label only with this evidence item in its own ledger
        code, biased = cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS)
        labelled = self.build(biased, "sel4-scan")
        art["inputs"] = [{"artifact_id": "sel4-scan", "sha256": "5" * 64, "status": labelled["status"]}]
        errs = {f.code for f in validate_artifact(art).findings if f.severity == "error"}
        self.assertNotIn("status.not_propagated", errs)
        # a wrong declared hash is rejected by the scan itself (exit 2)
        appl.write_text(json.dumps({"evidence": [{"for": "optimization-bias", "ref": p.name, "sha256": "6" * 64}]}))
        code, bad = cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS, "--applicability", str(appl))
        self.assertEqual(code, 2, bad)
        self.assertIn("sha256", bad["error"])
        # evidence changed after the scan: the publication gate fails the scan's artifact
        p.write_text(json.dumps(ev, indent=2), encoding="utf-8")
        g = publication_gate(art, base_dir=self.d)
        self.assertEqual(g["status"], "failed")

    def test_only_a_matching_holdout_lifts_the_label(self):
        """Review C0/N1: a calibrate output (approximate correction), a holdout of other candidates and a file that is
        not an output are rejected as optimization-bias evidence (exit 2); the label is never dropped by them."""
        appl = self.d / "evidence.json"

        def attach(doc, name):
            p = self.d / name
            p.write_text(json.dumps(doc, indent=1), encoding="utf-8")
            appl.write_text(json.dumps({"evidence": [{"for": "optimization-bias", "ref": p.name, "sha256": sha(p)}]}))
            return cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS, "--applicability", str(appl))
        code, cal = cli("calibrate", "--cutflow", self.cutflow, "--candidates", CANDS, "--n-boot", "200")
        self.assertEqual(code, 0, cal)
        self.assertIn("approximate", cal["evaluation"])
        code, ho3 = cli("holdout", "--cutflow", self.cutflow, "--candidates", ",".join(STEPS[:3]))
        code, ho = cli("holdout", "--cutflow", self.cutflow, "--candidates", CANDS)
        for doc, name, why in ((self.build(cal, "sel4-cal"), "cal.artifact.json", "calibrate"),
                               (cal, "cal.json", "calibrate"),
                               (self.build(ho3, "sel4-ho3"), "ho3.artifact.json", "other candidates"),
                               ({"note": "not an output"}, "junk.json", "not a cutflow_optimize.py output")):
            with self.subTest(name=name):
                code, out = attach(doc, name)
                self.assertEqual(code, 2, out)
                self.assertIn(why, out["error"])
        code, out = attach(ho, "ho.json")            # the raw holdout output of these candidates is accepted
        self.assertEqual(code, 0, out)
        self.assertNotIn("optimization_label", out)
        code, out = attach(self.build(ho, "sel4-ho"), "ho.artifact.json")     # and the artifact written from it
        self.assertEqual(code, 0, out)
        self.assertNotIn("optimization_label", out)

    def test_holdout_evidence_must_match_the_run(self):
        """Review r2 C5: an incomplete or refused holdout, a holdout of another choice procedure (figure of merit,
        background uncertainty) or of another document with the same cutflow_id does not lift the label (exit 2)."""
        import shutil
        appl = self.d / "evidence.json"

        def attach(doc, name, *extra):
            p = self.d / name
            p.write_text(json.dumps(doc, indent=1), encoding="utf-8")
            appl.write_text(json.dumps({"evidence": [{"for": "optimization-bias", "ref": p.name, "sha256": sha(p)}]}))
            return cli("scan", "--cutflow", self.cutflow, "--candidates", CANDS, "--applicability", str(appl), *extra)
        # the same document without the background event table: the holdout is incomplete (exit 3)
        broken = self.d / "broken"
        broken.mkdir()
        for f in ("cutflow.json", "sig.csv"):
            shutil.copy(self.d / f, broken / f)
        code, inc = cli("holdout", "--cutflow", str(broken / "cutflow.json"), "--candidates", CANDS)
        self.assertEqual(code, 3, inc)
        # a document with blinded data, holdout reading them: refused (exit 1)
        blind = self.d / "blind"
        blind.mkdir()
        cfb = make_cutflow(blind, data_counts={STEPS[0]: 3000})
        code, ref = cli("holdout", "--cutflow", str(cfb), "--candidates", CANDS, "--data-sample", "pseudo_data")
        self.assertEqual(code, 1, ref)
        other = self.d / "other"
        other.mkdir()
        code, oth = cli("holdout", "--cutflow", str(make_cutflow(other, seed=12)), "--candidates", CANDS)
        self.assertEqual(oth["cutflow_id"], "sel4_synthetic")
        code, punzi = cli("holdout", "--cutflow", self.cutflow, "--candidates", CANDS, "--fom", "punzi")
        code, sigb = cli("holdout", "--cutflow", self.cutflow, "--candidates", CANDS, "--sigma-b-rel", "0.1")
        for doc, name, why in ((inc, "inc.json", "did not complete"),
                               (self.build(inc, "sel4-inc"), "inc.artifact.json", "did not complete"),
                               (ref, "ref.json", ""),
                               (oth, "oth.json", "another cutflow document"),
                               (punzi, "punzi.json", "fom"),
                               (sigb, "sigb.json", "sigma_b_rel")):
            with self.subTest(name=name):
                code, out = attach(doc, name)
                self.assertEqual(code, 2, out)
                self.assertIn(why, out["error"])
        code, ho = cli("holdout", "--cutflow", self.cutflow, "--candidates", CANDS)
        code, out = attach(ho, "ho.json", "--choose", "plateau")     # holdout validates the best choice only
        self.assertEqual(code, 2, out)
        self.assertIn("choice", out["error"])
        # review r3 C8: a single-candidate holdout makes no choice; --optimized-elsewhere accepts no evidence
        code, one = cli("holdout", "--cutflow", self.cutflow, "--candidates", STEPS[4])
        self.assertEqual(code, 0, one)
        p = self.d / "one.json"
        p.write_text(json.dumps(one, indent=1), encoding="utf-8")
        appl.write_text(json.dumps({"evidence": [{"for": "optimization-bias", "ref": p.name, "sha256": sha(p)}]}))
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", STEPS[4], "--optimized-elsewhere",
                        "--applicability", str(appl))
        self.assertEqual(code, 2, out)
        self.assertIn("--optimized-elsewhere", out["error"])
        code, out = cli("scan", "--cutflow", self.cutflow, "--candidates", STEPS[4], "--optimized-elsewhere")
        self.assertEqual(out["optimization_label"], "optimization-biased")
        C = load_script("cutflow_optimize")
        pr = C.Problem(self.cutflow, SimpleNamespace(candidates=STEPS[4], efficiency_denominator=None, signal=None,
                                                background=None, data_sample=None, project=None))
        with self.assertRaises(C.OptimizeError) as cm:
            C._verify_bias_evidence({"ref": str(p), "sha256": sha(p)}, None, pr, {})
        self.assertIn("single candidate", str(cm.exception))
        # N11: holdout and calibrate repeat the best choice without smoothing and reject the scan-only choice options
        for op in ("holdout", "calibrate"):
            for extra in (["--smooth", "3"], ["--choose", "plateau"]):
                with self.subTest(op=op, extra=extra):
                    code, out = cli(op, "--cutflow", self.cutflow, "--candidates", CANDS, *extra)
                    self.assertEqual(code, 2, out)

    def test_route_and_warnings_reach_the_gate_summary(self):
        from contracts.validate import publication_gate
        code, out = cli("scan-s-over-sqrt-b", "--cutflow", self.cutflow, "--candidates", CANDS)
        art = self.build(out, "sel4-route")
        names = {i["name"] for i in publication_gate(art)["ledger_summary"]}
        self.assertIn("s-over-sqrt-b-background", names)


@unittest.skipUnless(HAVE_NUMPY, "needs NumPy")
class MetamorphicAndProperties(unittest.TestCase):
    def setUp(self):
        self.C = load_script("cutflow_optimize")

    def test_candidate_order_does_not_change_the_choice(self):
        with tempfile.TemporaryDirectory() as t:
            cf = str(make_cutflow(Path(t), events=False))
            _, a = cli("scan", "--cutflow", cf, "--candidates", CANDS)
            perm = STEPS[5:] + STEPS[:5]
            _, b = cli("scan", "--cutflow", cf, "--candidates", ",".join(perm))
            self.assertEqual(a["chosen_candidate"], b["chosen_candidate"])
            self.assertEqual(a["chosen_fom"], b["chosen_fom"])
            rows = {r["candidate"]: r["asimov_z"] for r in a["table"]}
            self.assertEqual(rows, {r["candidate"]: r["asimov_z"] for r in b["table"]})

    def test_luminosity_scaling(self):
        """Signal and background yields times c: Z_A, s/sqrt(b), s/sqrt(s+b) times sqrt(c) (homogeneous), so the
        choice is unchanged; the Punzi figure is not homogeneous and is not part of this relation."""
        rng = random.Random(5)
        s = [rng.uniform(0.5, 20) for _ in range(30)]
        b = [rng.uniform(1, 500) for _ in range(30)]
        for fom in ("asimov-z", "s-over-sqrt-b", "s-over-sqrt-s-plus-b"):
            v = self.C._fom_vector(s, b, None, fom, 0.0, 5.0)
            for c in (0.25, 3.0, 40.0):
                w = self.C._fom_vector([c * x for x in s], [c * x for x in b], None, fom, 0.0, 5.0)
                self.assertEqual(int(np.nanargmax(v)), int(np.nanargmax(w)))
                np.testing.assert_allclose(w, math.sqrt(c) * v, rtol=1e-10)

    def test_fom_orderings(self):
        """For s > 0, b > 0: s/sqrt(s+b) <= Z_A <= s/sqrt(b); the vector and scalar forms agree."""
        rng = random.Random(9)
        for _ in range(500):
            s, b = 10 ** rng.uniform(-3, 3), 10 ** rng.uniform(-3, 4)
            f = self.C.figures(s, 0.0, b, 0.0, with_limit=False)
            self.assertLessEqual(f["s_over_sqrt_s_plus_b"], f["asimov_z"] * (1 + 1e-9))
            self.assertLessEqual(f["asimov_z"], f["s_over_sqrt_b"] * (1 + 1e-9))
            self.assertAlmostEqual(float(self.C._fom_vector([s], [b], None, "asimov-z", 0.0, 5.0)[0]), f["asimov_z"],
                                   delta=1e-9 * f["asimov_z"] + 1e-12)

    def test_folds_partition_the_events(self):
        """Every event lies in exactly one fold, so the evaluation yields of the K folds add up to K times the full
        yield divided by K (each fold scaled by K)."""
        rng = np.random.default_rng(1)
        p = rng.random((500, 4)) > 0.3
        w = rng.uniform(0.5, 2.0, (500, 4))
        fold = self.C.fold_ids([str(i) for i in range(500)], 5, 3)
        sig = [{"pass": p, "w": w, "fold": fold}]
        r = self.C.holdout_core(sig, sig, 5, "s-over-sqrt-s-plus-b")
        full = np.where(p, w, 0.0).sum(axis=0)
        tot = np.zeros(4)
        for j in range(5):
            tot += np.where(p & (fold == j)[:, None], w, 0.0).sum(axis=0)
        np.testing.assert_allclose(tot, full)
        self.assertEqual(r["folds_evaluated"], 5)


@unittest.skipUnless(HAVE_NUMPY, "needs NumPy")
class SmallToyCheck(unittest.TestCase):
    """Fast tier: the direction of the same-sample bias at a few toys (seeds outside the study stream). This never
    claims the acceptance criterion; the pre-registered study does."""

    def test_same_sample_overstates_and_held_out_does_not_follow(self):
        S = load_script("sel4_study", STUDY / "optimization_bias.py")
        prereg = json.loads((STUDY / "optimization_bias.prereg.json").read_text())
        prereg = dict(prereg, seed=1001, items=40)
        r = S.run(prereg, 0, 40)
        self.assertEqual(r["toys"], 40)
        same = r["same_sample_b_rel_sum"] / r["toys"]
        held = r["held_out_b_rel_sum"] / r["toys"]
        self.assertLess(same, 0.0)                    # the choice prefers downward fluctuations of b
        self.assertGreater(held, same)

    def test_study_partial_runs_merge(self):
        S = load_script("sel4_study", STUDY / "optimization_bias.py")
        prereg = dict(json.loads((STUDY / "optimization_bias.prereg.json").read_text()), seed=2002, items=12)
        whole = S.run(prereg, 0, 12)
        a, b = S.run(prereg, 0, 5), S.run(prereg, 5, 12)
        self.assertEqual(set(whole), set(a))
        for k, v in whole.items():
            self.assertAlmostEqual(v, a[k] + b[k], delta=1e-9 * max(1.0, abs(v)), msg=k)
        self.assertFalse([k for k in whole if any(x in k for x in ("seed", "mean", "median"))])


class BlindingCheck(unittest.TestCase):
    def setUp(self):
        from core.blinding.optimization import check_optimization_inputs
        self.check = check_optimization_inputs

    def test_statuses(self):
        mc = {"name": "s", "kind": "mc", "steps": ["a", "b"]}
        self.assertEqual(self.check([mc])["status"], "pass")
        data_entry = {"name": "d", "kind": "data", "steps": ["cr"]}
        self.assertEqual(self.check([mc, data_entry])["status"], "incomplete")
        self.assertEqual(self.check([mc, data_entry], ["sr"])["status"], "pass")
        # a policy judges only the steps it names (observable IDs and regions are not steps): "cr" stays unjudged
        r = self.check([mc, data_entry],
                       policy={"blinded": ["sr"], "regions": [{"variable": "x", "low": 0, "high": 1}]})
        self.assertEqual(r["status"], "incomplete")
        self.assertEqual((r["policy_unmatched"], r["regions_not_evaluated"]), (["sr"], 1))
        self.assertEqual(self.check([mc, data_entry], ["sr"], policy={"blinded": ["sr"]})["status"], "pass")
        self.assertEqual(self.check([mc, data_entry], policy={"blinded": ["cr"]})["status"], "fail")
        masked = dict(data_entry, masked_steps=["cr"])
        r = self.check([masked])
        self.assertEqual(r["status"], "fail")
        self.assertTrue(r["advisory"])
        self.assertTrue(r["not_checked"])

    def test_malformed_arguments_are_errors(self):
        for args in (([],), ([{"name": "x", "kind": "other", "steps": []}],), ([{"name": "x", "kind": "mc",
                                                                                 "steps": "a"}],),
                     ([{"name": "x", "kind": "mc", "steps": []}], ["ok"], "not a dict")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.check(*args)


if __name__ == "__main__":
    unittest.main()
