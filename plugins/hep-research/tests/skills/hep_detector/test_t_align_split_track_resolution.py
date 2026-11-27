"""T-ALIGN: split_track_resolution.py against the Tool hooks of track-fit-extensions-and-material-mapping.md.

Every input is a SYNTHETIC seeded Gaussian toy built here (random.Random; the tool is run as a subprocess with a
timeout and --status synthetic). Bounds fixed in the input before the first run: core window 2 widths, truncation
98%, declared fraction 0.1, split-width tolerances 0.1 and 0.2 (the maxima), correlation bound 0.1, pull band 0.1,
tails ratio 1.5, minimum 200 data and 200 simulation pairs. Width checks use 3 standard errors.

Oracles (page relations 6 and 7: for independent Gaussian halves sigma_diff^2 = sigma_1^2 + sigma_2^2; the full
track of two halves weighted by their errors has 1/sigma^2 = 1/sigma_1^2 + 1/sigma_2^2):
(a) equal halves sigma, simulation of the same halves with truth width sigma -> ok, resolution sigma;
(b) sigma_2 = 1.5 sigma_1, equal hit counts, simulation of the same inequality -> ok-corrected, resolution equal to the
    simulated truth width;
(c) (a) and (b) without simulation -> unequal-halves-untested;
(d) shared hits, a shared seed only, a common constraint only -> correlated-halves;
(e) (b) and (b) with sigma_2 = 1.3 sigma_1, simulated with two sigma_1 halves -> sim-data-mismatch;
(f) equal halves whose simulated half errors correlate at 0.3 -> correlated-halves;
(e') only the ratio of the halves' mean fit errors differs between data and simulation -> sim-data-mismatch;
plus unequal-halves (simulated half attributes differ from the data), pull-width-off (fit errors 20% small),
tails-dominate (10% of pairs twenty times wider), insufficient-pairs (150 pairs), the 10-pair floor (9 pairs: counts
only; 10: diagnostics; in data and in simulation), the first-match order, the rule that
only ok and ok-corrected deliver a resolution, rejected bounds and non-finite input (exit 2, with "error"), the run
status of core.status ("ok", "failed", "incomplete") beside the verdict, and the --example-out input.
InputLabelRule: each case of the Stage D input-label rule (run statuses mapped by core.status.artifact_labels,
rejections as JSON, --status projection kept, label keys case-insensitive, failed and incomplete runs labelled
failed and unvalidated even after --status observed), every written file read back; the --example-out file carries
status_label, status_labels and not_observed.
"""
import ast
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "split_track_resolution.py"
CONFIG = {"core_range_sigma": 2.0, "truncation_fraction": 0.98, "declared_fraction": 0.1,
          "split_width_tolerance": {"split_width": 0.1, "fit_error_ratio": 0.2}, "correlation_bound": 0.1,
          "pull_band": 0.1, "tails_ratio": 1.5, "min_data_pairs": 200, "min_sim_pairs": 200}
HALVES = {"1": {"hits": 20, "lever_arm": 400.0, "field_region": "uniform", "material": "nominal"},
          "2": {"hits": 20, "lever_arm": 400.0, "field_region": "uniform", "material": "nominal"}}
N = 4000
S1 = 0.01  # c/GeV


def sample(seed, s1, s2, n=N, sim=False, rho=0.0, err_scale=1.0, tail=0.0, truth_width=None, halves=None, **flags):
    rng = random.Random(seed)
    out = {k: [] for k in ("v1", "v2", "e1", "e2", "true", "full")}
    for _ in range(n):
        t = rng.uniform(-1, 1)
        a, b = rng.gauss(0, 1), rng.gauss(0, 1)
        b = rho * a + math.sqrt(1 - rho * rho) * b
        w = 20.0 if rng.random() < tail else 1.0
        v1, v2 = t + w * s1 * a, t + w * s2 * b
        out["v1"].append(v1)
        out["v2"].append(v2)
        out["e1"].append(err_scale * s1)
        out["e2"].append(err_scale * s2)
        out["true"].append(t)
        if truth_width is None:  # the full track: the error-weighted mean of the halves
            w1, w2 = 1 / s1 ** 2, 1 / s2 ** 2
            out["full"].append((w1 * v1 + w2 * v2) / (w1 + w2))
        else:
            out["full"].append(t + rng.gauss(0, truth_width))
    if not sim:
        del out["true"], out["full"]
    out["shared_hits"] = [flags.get("shared_hits", 0)] * n
    out["shared_seed"] = [flags.get("shared_seed", False)] * n
    out["common_constraint"] = [flags.get("common_constraint", False)] * n
    out["halves"] = halves or HALVES
    return out


def run(bins, config=None):
    doc = {"variable": "q/p", "unit": "c/GeV", "binning_variable": "p", "config": config or CONFIG, "bins": bins}
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp_dir:
        path = Path(tmp_dir) / "split.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--input", str(path), "--status", "synthetic"],
                           capture_output=True, text=True, timeout=300)
    return p.returncode, json.loads(p.stdout)


def one(data_sample, sim=None, **kw):
    b = {"label": "p 1-2", "data": data_sample}
    if sim is not None:
        b["sim"] = sim
    b.update(kw)
    code, out = run([b])
    return code, out, out["bins"][0]


class SplitTrackControls(unittest.TestCase):
    def assert_within(self, value, target, err, k=3.0):
        self.assertLess(abs(value - target), k * err, (value, target, err))

    def test_a_equal_halves_ok(self):
        code, out, b = one(sample(1, S1, S1), sample(2, S1, S1, sim=True, truth_width=S1))
        self.assertEqual((code, out["status"], out["verdict"], b["verdict"]), (0, "ok", "ok", "ok"),
                         b.get("correction_reasons"))
        self.assert_within(b["resolution"], S1, b["resolution_error"])
        self.assert_within(b["data"]["sigma_split"], S1, b["data"]["sigma_split_error"])
        self.assertEqual(out["status_label"], "synthetic")

    def test_b_unequal_halves_corrected(self):
        s2 = 1.5 * S1
        truth = 1 / math.sqrt(1 / S1 ** 2 + 1 / s2 ** 2)
        code, out, b = one(sample(3, S1, s2), sample(4, S1, s2, sim=True))  # CONFIG: both bounds at their maximum
        self.assertEqual((code, b["verdict"]), (0, "ok-corrected"))
        self.assertIn("simulated half widths differ", b["correction_reasons"])
        self.assert_within(b["resolution"], truth, b["resolution_error"])
        self.assert_within(b["sim"]["sigma_truth"], truth, b["sim"]["sigma_truth_error"])
        # sigma_diff/sqrt(2) is neither half (relation 7)
        self.assert_within(b["data"]["sigma_split"], math.sqrt((S1 ** 2 + s2 ** 2) / 2), b["data"]["sigma_split_error"])

    def test_c_without_simulation_untested(self):
        for s2 in (S1, 1.5 * S1):
            code, out, b = one(sample(5, S1, s2))
            self.assertEqual((code, b["verdict"]), (1, "unequal-halves-untested"))
            self.assertIsNone(b["resolution"])
            self.assertIn("not a resolution", b["note"])

    def test_d_shared_hits_seed_constraint(self):
        sim = sample(6, S1, S1, sim=True, truth_width=S1)
        for flag in ({"shared_hits": 2}, {"shared_seed": True}, {"common_constraint": True}):
            code, out, b = one(sample(7, S1, S1, **flag), sim)
            self.assertEqual((code, b["verdict"]), (1, "correlated-halves"), flag)
            self.assertIsNone(b["resolution"])

    def test_e_sim_data_mismatch(self):
        sim = sample(8, S1, S1, sim=True, truth_width=S1)
        for s2 in (1.5 * S1, 1.3 * S1):
            code, out, b = one(sample(9, S1, s2), sim)
            self.assertEqual((code, b["verdict"]), (1, "sim-data-mismatch"), s2)

    def test_e_fit_error_ratio_alone_mismatch(self):
        # data and simulation have the same split widths; only the simulated half-2 fit errors are 50% larger
        sim = sample(30, S1, S1, sim=True, truth_width=S1)
        sim["e2"] = [1.5 * e for e in sim["e2"]]
        code, out, b = one(sample(31, S1, S1), sim)
        self.assertLess(abs(b["data"]["sigma_split"] / b["sim"]["sigma_split"] - 1), CONFIG["split_width_tolerance"]
                        ["split_width"])
        self.assertEqual((code, out["status"], b["verdict"]), (1, "failed", "sim-data-mismatch"))
        self.assertIsNone(b["resolution"])

    def test_f_correlated_simulated_half_errors(self):
        code, out, b = one(sample(10, S1, S1), sample(11, S1, S1, sim=True, rho=0.3, truth_width=S1))
        self.assertEqual((code, b["verdict"]), (1, "correlated-halves"))
        self.assert_within(b["sim"]["half_error_correlation"], 0.3, 0.05)

    def test_unequal_halves_attributes(self):
        other = json.loads(json.dumps(HALVES))
        other["2"]["hits"] = 14
        code, out, b = one(sample(12, S1, S1), sample(13, S1, S1, sim=True, truth_width=S1, halves=other))
        self.assertEqual((code, b["verdict"]), (1, "unequal-halves"))

    def test_pull_width_off(self):
        code, out, b = one(sample(14, S1, S1, err_scale=0.8), sample(15, S1, S1, sim=True, truth_width=S1,
                                                                    err_scale=0.8))
        self.assertEqual((code, b["verdict"]), (1, "pull-width-off"))
        self.assert_within(b["data"]["pull_width"], 1.25, b["data"]["pull_width_error"])

    def test_tails_dominate(self):
        code, out, b = one(sample(16, S1, S1, tail=0.1), sample(17, S1, S1, sim=True, truth_width=S1, tail=0.1))
        self.assertEqual((code, b["verdict"]), (1, "tails-dominate"))
        self.assertGreater(b["data"]["tails_ratio"], 1.5)

    def test_insufficient_pairs_first(self):
        code, out, b = one(sample(18, S1, S1, n=150, shared_hits=1), sample(19, S1, S1, sim=True, truth_width=S1))
        self.assertEqual((code, out["status"], b["verdict"]), (3, "incomplete", "insufficient-pairs"))
        code, out, b = one(sample(20, S1, S1), sample(21, S1, S1, n=150, sim=True, truth_width=S1))
        self.assertEqual(b["verdict"], "insufficient-pairs")
        self.assertIsNone(b["resolution"])

    def test_order_and_overall_status(self):
        code, out, b = one(sample(22, S1, S1, shared_seed=True))  # correlated wins over untested
        self.assertEqual(b["verdict"], "correlated-halves")
        good = {"label": "good", "data": sample(23, S1, S1), "sim": sample(24, S1, S1, sim=True, truth_width=S1)}
        bad = {"label": "bad", "data": sample(25, S1, 1.5 * S1)}
        code, out = run([good, bad])
        self.assertEqual((code, out["status"], out["verdict"]), (1, "failed", "unequal-halves-untested"))
        self.assertEqual([x["verdict"] for x in out["bins"]], ["ok", "unequal-halves-untested"])
        self.assertIsNotNone(out["bins"][0]["resolution"])
        self.assertIsNone(out["bins"][1]["resolution"])

    def test_physics_sample_ratio(self):
        rng = random.Random(26)
        true = [rng.uniform(-1, 1) for _ in range(3000)]
        phys = {"true": true, "reco": [t + rng.gauss(0, 1.2 * S1) for t in true]}
        code, out, b = one(sample(27, S1, S1), sample(28, S1, S1, sim=True, truth_width=S1), physics_sim=phys)
        self.assertEqual(code, 0)
        self.assert_within(b["physics_sample_ratio"], 1.2, 0.04)

    def test_rejected_bounds(self):
        for key, val in (("split_width_tolerance", {"split_width": 0.15, "fit_error_ratio": 0.2}),
                         ("correlation_bound", 0.2), ("pull_band", 0.2), ("tails_ratio", 2.0),
                         ("min_data_pairs", 100), ("min_sim_pairs", 100)):
            config = dict(CONFIG)
            config[key] = val
            code, out = run([{"label": "x", "data": sample(29, S1, S1, n=300)}], config)
            self.assertEqual((code, out["status"]), (2, "rejected"), key)
            self.assertIn("error", out)
        config = dict(CONFIG)
        del config["pull_band"]
        code, out = run([{"label": "x", "data": sample(29, S1, S1, n=300)}], config)
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_run_status_vocabulary_and_example(self):
        sys.path.insert(0, str(ROOT))
        from core.status import ARTIFACT_LABELS, RUN_STATUSES
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp_dir:
            path = Path(tmp_dir) / "example.json"
            p = subprocess.run([sys.executable, "-B", str(TOOL), "--example-out", str(path)], capture_output=True,
                               text=True, timeout=300)
            self.assertEqual(p.returncode, 0, p.stderr)
            w = json.loads(p.stdout)
            self.assertEqual((w["status"], w["status_label"]), ("written", "synthetic"))
            p = subprocess.run([sys.executable, "-B", str(TOOL), "--input", str(path)], capture_output=True,
                               text=True, timeout=300)  # no --status: the input's own synthetic label is reported
            doc = json.loads(path.read_text(encoding="utf-8"))
            out_path = Path(tmp_dir) / "report.json"

            def solve(d, *status):
                path.write_text(json.dumps(d), encoding="utf-8")
                q = subprocess.run([sys.executable, "-B", str(TOOL), "--input", str(path), "--out", str(out_path),
                                    *status], capture_output=True, text=True, timeout=300)
                return q.returncode, json.loads(q.stdout)

            # contracts/validate.py STICKY_STATUSES: the synthetic label survives any non-upgrading --status, in the
            # report and in the --out file
            code, kept = solve(doc, "--status", "unvalidated")
            self.assertEqual((code, kept["status_label"], kept["status_labels"]),
                             (0, "synthetic", ["synthetic", "unvalidated"]))
            written = json.loads(out_path.read_text(encoding="utf-8"))  # the file carries every label, not one
            self.assertEqual((written["status_label"], written["status_labels"], written["not_observed"]),
                             ("synthetic", ["synthetic", "unvalidated"], True))
            self.assertEqual(solve(doc, "--status", "preliminary")[1]["status_label"], "synthetic")
            bare = {k: v for k, v in doc.items() if k not in ("status_label", "status_labels", "not_observed")}
            # several tokens, capitalised or as a list, are split; asimov is carried like synthetic
            for declared, want in (("Synthetic, unvalidated", ["synthetic", "unvalidated"]),
                                   (["SYNTHETIC unvalidated"], ["synthetic", "unvalidated"]), ("Asimov", ["asimov"])):
                code, got = solve(dict(bare, status_label=declared))
                self.assertEqual((code, got["status_labels"], got["not_observed"]), (0, want, True), declared)
            code, up = solve(dict(bare, status_label="asimov"), "--status", "observed")
            self.assertEqual((code, up["status"], up["status_label"]), (2, "rejected", "asimov"))
            out_path.unlink()
            for declared in ("Synthetic toy", ["synthetic", 3], {"label": "synthetic"}):  # unknown or not a string
                code, bad = solve(dict(bare, status_label=declared))
                self.assertEqual((code, bad["status"]), (2, "rejected"), declared)
                self.assertIn("error", bad)
                self.assertFalse(out_path.exists())
            # "status" may hold a core run status: ignored, except failed (also a label); unknown tokens rejected
            for declared in ("ok", "written", ["incomplete"]):
                code, got = solve(dict(bare, status=declared))
                self.assertEqual((code, got["status_labels"], got["not_observed"]), (0, ["unvalidated"], False),
                                 declared)
            code, got = solve(dict(bare, status="Failed"))
            self.assertEqual((code, got["status_label"], got["status_labels"]), (0, "failed", ["failed"]))
            out_path.unlink()
            for key, declared in (("status", "bogus"), ("status_label", "ok"), ("status_labels", ["written"])):
                code, bad = solve(dict(bare, **{key: declared}))
                self.assertEqual((code, bad["status"]), (2, "rejected"), (key, declared))
                self.assertFalse(out_path.exists())
            for status in (("--status", "observed"), ("--status", "validated-in-scope"), ("--stat", "observed")):
                code, up = solve(doc, *status)  # an upgrading --status (also abbreviated) is rejected
                self.assertEqual((code, up["status"], up["status_label"]), (2, "rejected", "synthetic"), status)
                self.assertIn("error", up)
                self.assertFalse(out_path.exists())
            listed = dict(bare, status=["synthetic"])
            self.assertEqual(solve(listed)[1]["status_label"], "synthetic")
            labels = {}
            for label in (None, "observed", "validated-in-scope"):  # negative controls: never adopted
                unlabelled = dict(bare)
                if label:
                    unlabelled["status_label"] = label
                labels[label] = solve(unlabelled)[1]["status_label"]
            code, given = solve(unlabelled, "--status", "observed")  # unlabelled input: --status as given
        out = json.loads(p.stdout)
        self.assertEqual((p.returncode, out["status"], out["verdict"]), (0, "ok", "ok-corrected"))
        self.assertEqual(out["status_label"], "synthetic")
        self.assertIn("--example-out", out["input_description"])
        self.assertEqual(labels, {None: "unvalidated", "observed": "unvalidated", "validated-in-scope": "unvalidated"})
        self.assertEqual((code, given["status_label"], given["status_labels"], given["not_observed"]),
                         (0, "observed", ["observed"], False))
        self.assertIn("factor differs from 1", out["bins"][0]["correction_reasons"])
        self.assertIn(out["status"], RUN_STATUSES)
        self.assertIn(out["status_label"], ARTIFACT_LABELS)
        self.assertEqual(RUN_STATUSES["failed"], 1)  # the run status of every non-delivering verdict but one
        self.assertEqual(RUN_STATUSES["incomplete"], 3)  # insufficient-pairs

    def test_non_finite_values_rejected_as_json(self):
        data_sample = sample(32, S1, S1, n=300)
        data_sample["v1"] = [1e308] * 300
        data_sample["v2"] = [-1e308] * 300
        code, out = run([{"label": "x", "data": data_sample}])
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("error", out)

    def test_ten_pair_floor(self):
        """Below 10 pairs a bin reports its pair counts only; at 10 the diagnostics are computed (insufficient-pairs
        either way, since the declared minimum is 200)."""
        code, out, b = one(sample(40, S1, S1, n=9))
        self.assertEqual((code, b["verdict"], b["n_data_pairs"]), (3, "insufficient-pairs", 9))
        self.assertNotIn("data", b)
        self.assertIsNone(b["resolution"])
        code, out, b = one(sample(40, S1, S1, n=10))
        self.assertEqual((code, b["verdict"]), (3, "insufficient-pairs"))
        self.assertEqual(b["data"]["n_pairs"], 10)
        for key in ("sigma_split", "sigma_split_error", "pull_width", "truncated_rms", "tails_ratio"):
            self.assertIn(key, b["data"])
        self.assertIsNone(b["resolution"])
        code, out, b = one(sample(41, S1, S1, n=300), sample(42, S1, S1, n=9, sim=True, truth_width=S1))
        self.assertEqual((b["verdict"], b["n_sim_pairs"]), ("insufficient-pairs", 9))
        self.assertNotIn("sim", b)
        code, out, b = one(sample(41, S1, S1, n=300), sample(42, S1, S1, n=10, sim=True, truth_width=S1))
        self.assertEqual((b["verdict"], b["sim"]["n_pairs"]), ("insufficient-pairs", 10))
        self.assertIn("factor", b)

    def test_python39_grammar(self):
        ast.parse(TOOL.read_text(encoding="utf-8"), feature_version=(3, 9))



EXAMPLE_ARGS = ("--example-out",)
SOLVE_ARGS = ()
LABEL_ENV = None
class InputLabelRule(unittest.TestCase):
    """The Stage D input-label rule (contracts/validate.py STICKY_STATUSES, UPGRADED; core.status ARTIFACT_LABELS,
    RUN_STATUSES, artifact_labels), one case per test, on the tool's own synthetic example with its labels removed.
    Every written --out file is read back; a rejection must be strict JSON with status_label, status_labels and
    error, no traceback, and no --out file."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None)
        cls.tmp = Path(cls._tmp.name)
        path = cls.tmp / "example.json"
        p = subprocess.run([sys.executable, "-B", str(TOOL), *EXAMPLE_ARGS, str(path)], capture_output=True,
                           text=True, timeout=300, env=LABEL_ENV)
        assert p.returncode == 0, p.stderr
        doc = json.loads(path.read_text(encoding="utf-8"))
        cls.bare = {k: v for k, v in doc.items()
                    if k not in ("status", "status_label", "status_labels", "not_observed")}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_tool(self, labels, *status, base=None, cmd=None, extra=()):
        """Run on the bare example (or base) plus the given label keys; returns (exit code, stdout JSON, --out JSON
        or None). cmd replaces SOLVE_ARGS, extra goes after --input."""
        inp, out = self.tmp / f"{self.id()}.in.json", self.tmp / f"{self.id()}.out.json"
        if out.exists():
            out.unlink()
        inp.write_text(json.dumps(dict(self.bare if base is None else base, **labels)), encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", str(TOOL), *(SOLVE_ARGS if cmd is None else cmd), "--input",
                            str(inp), *extra, "--out", str(out), *status], capture_output=True, text=True,
                           timeout=300, env=LABEL_ENV)
        self.assertNotIn("Traceback", p.stderr)
        rep = json.loads(p.stdout)
        written = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        if p.returncode == 2:
            self.assertEqual(rep["status"], "rejected")
            for key in ("status_label", "status_labels", "error"):
                self.assertIn(key, rep)
            self.assertIsNone(written, "a rejected run writes nothing")
        else:
            self.assertIsNotNone(written)
            for key in ("status_label", "status_labels", "not_observed"):
                self.assertEqual(written[key], rep[key], key)
        return p.returncode, rep, written

    def labels_of(self, rep):
        return rep["status_label"], rep["status_labels"], rep["not_observed"]

    def test_synthetic_input_is_synthetic(self):
        code, rep, written = self.run_tool({"status_label": "synthetic"})
        self.assertNotEqual(code, 2)
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic"], True))

    def test_synthetic_input_kept_under_status_unvalidated(self):
        code, rep, written = self.run_tool({"status_label": "synthetic"}, "--status", "unvalidated")
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic", "unvalidated"], True))

    def test_synthetic_input_with_status_observed_rejected(self):
        code, rep, _ = self.run_tool({"status_label": "synthetic"}, "--status", "observed")
        self.assertEqual((code, rep["status_label"], rep["status_labels"]), (2, "synthetic", ["synthetic"]))

    def test_observed_labelled_input_not_adopted(self):
        for label in ("observed", "validated-in-scope", "projection"):
            code, rep, written = self.run_tool({"status_label": label})
            self.assertEqual(self.labels_of(written), ("unvalidated", ["unvalidated"], False), label)

    def test_negative_control_unlabelled_input_status_observed(self):
        code, rep, written = self.run_tool({}, "--status", "observed")
        self.assertEqual(self.labels_of(written), ("observed", ["observed"], False))

    def test_status_ok_carries_nothing(self):
        for status in ("ok", "written", "Converged", "passed"):
            code, rep, written = self.run_tool({"status": status})
            self.assertEqual(self.labels_of(written), ("unvalidated", ["unvalidated"], False), status)
        code, rep, written = self.run_tool({"status": "ok"}, "--status", "observed")
        self.assertEqual(self.labels_of(written), ("observed", ["observed"], False))

    def test_status_fail_carries_failed(self):
        for status in ("fail", "not-converged", "invalid", "rerun-required", "failed"):
            code, rep, written = self.run_tool({"status": status})
            self.assertNotEqual(code, 2, status)
            self.assertEqual(self.labels_of(written), ("failed", ["failed"], False), status)

    def test_status_fail_with_status_observed_rejected(self):
        code, rep, _ = self.run_tool({"status": "fail"}, "--status", "observed")
        self.assertEqual((code, rep["status_label"], rep["status_labels"]), (2, "failed", ["failed"]))

    def test_status_incomplete_carries_unvalidated(self):
        code, rep, written = self.run_tool({"status": "incomplete"}, "--status", "preliminary")
        self.assertEqual(self.labels_of(written), ("preliminary", ["unvalidated", "preliminary"], False))
        code, rep, _ = self.run_tool({"status": "incomplete"}, "--status", "observed")
        self.assertEqual(code, 2)

    def test_status_rejected_rejects_the_input(self):
        for status in ("rejected", "error", "refused", "missing-dependency", "not-run"):
            code, rep, _ = self.run_tool({"status": status})
            self.assertEqual(code, 2, status)
        code, rep, _ = self.run_tool({"status": "synthetic; rejected"})  # what was carried so far is reported
        self.assertEqual((code, rep["status_label"], rep["status_labels"]), (2, "synthetic", ["synthetic"]))

    def test_status_bogus_rejected(self):
        for labels in ({"status": "bogus"}, {"status": ["ok", 3]}, {"status": {"label": "ok"}}):
            code, rep, _ = self.run_tool(labels)
            self.assertEqual(code, 2, labels)

    def test_status_label_holding_a_run_status_rejected(self):
        for labels in ({"status_label": "ok"}, {"status_labels": ["written"]}, {"status_label": "incomplete"}):
            code, rep, _ = self.run_tool(labels)
            self.assertEqual(code, 2, labels)

    def test_two_label_input_written_files_carry_both(self):
        code, rep, written = self.run_tool({"status_labels": "Asimov; preliminary"})
        self.assertEqual(self.labels_of(written), ("asimov", ["asimov", "preliminary"], True))
        code, rep, written = self.run_tool({"status": "fail", "status_label": "SYNTHETIC"})
        self.assertEqual(self.labels_of(written), ("failed", ["failed", "synthetic"], True))

    def test_status_projection_accepted_and_kept(self):
        code, rep, written = self.run_tool({}, "--status", "projection")
        self.assertEqual(self.labels_of(written), ("projection", ["projection"], False))
        code, rep, written = self.run_tool({"status_label": "synthetic"}, "--status", "projection")
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic", "projection"], True))
        code, rep, written = self.run_tool({}, "--status", "outside-validated-range")
        self.assertEqual(self.labels_of(written), ("outside-validated-range", ["outside-validated-range"], False))

    def test_example_file_carries_all_three_labels(self):
        """bin/LABEL-RULE.md item 2: the written example input carries status_label, status_labels, not_observed."""
        path = self.tmp / "example-read-back.json"
        p = subprocess.run([sys.executable, "-B", str(TOOL), *EXAMPLE_ARGS, str(path)], capture_output=True,
                           text=True, timeout=300, env=LABEL_ENV)
        self.assertEqual(p.returncode, 0, p.stderr)
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(self.labels_of(doc), ("synthetic", ["synthetic"], True))
        self.assertEqual(self.labels_of(json.loads(p.stdout)), ("synthetic", ["synthetic"], True))

    def test_json_label_keys_case_insensitive(self):
        code, rep, written = self.run_tool({"Status_Label": "synthetic"})
        self.assertEqual(self.labels_of(written), ("synthetic", ["synthetic"], True))
        code, rep, written = self.run_tool({"STATUS_LABELS": ["Asimov"]})
        self.assertEqual(self.labels_of(written), ("asimov", ["asimov"], True))
        code, rep, written = self.run_tool({"Status": "fail"})
        self.assertEqual(self.labels_of(written), ("failed", ["failed"], False))
        code, rep, _ = self.run_tool({"Status_Label": "synthetic"}, "--status", "observed")
        self.assertEqual((code, rep["status_label"]), (2, "synthetic"))
        code, rep, _ = self.run_tool({"Status_Label": "ok"})  # a run status is not a label, whatever the key case
        self.assertEqual(code, 2)

    def test_failed_and_incomplete_runs_carry_their_label_after_status_observed(self):
        """The run's own status goes through core.status.artifact_labels: failed adds failed, incomplete unvalidated."""
        b = self.bare["bins"][0]
        no_sim = dict(self.bare, bins=[{"label": b["label"], "data": b["data"]}])  # unequal-halves-untested
        code, rep, written = self.run_tool({}, "--status", "observed", base=no_sim)
        self.assertEqual((code, rep["status"], rep["verdict"]), (1, "failed", "unequal-halves-untested"))
        self.assertEqual(self.labels_of(written), ("failed", ["observed", "failed"], False))

        def cut(smp, n):
            return {k: v[:n] if isinstance(v, list) else v for k, v in smp.items()}
        few = dict(self.bare, bins=[{"label": b["label"], "data": cut(b["data"], 150), "sim": b["sim"]}])
        code, rep, written = self.run_tool({}, "--status", "observed", base=few)
        self.assertEqual((code, rep["status"], rep["verdict"]), (3, "incomplete", "insufficient-pairs"))
        self.assertEqual(self.labels_of(written), ("unvalidated", ["observed", "unvalidated"], False))


if __name__ == "__main__":
    unittest.main()
