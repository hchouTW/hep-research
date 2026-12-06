"""T-LBL-PDF: multisample_pid.py follows the Stage D input-label rule in every subcommand (charge, likelihood,
build-pdfs).

Oracles are the rule itself, written by hand and never from the tool's output or by importing it: the sticky labels
of contracts.validate STICKY_STATUSES and the run-status mapping of core.status.artifact_labels, the rule's source
of truth. Each case is one rule item: a synthetic input is carried into stdout and into the written PDF file (read
back); --status unvalidated keeps it; --status observed with a sticky input is rejected (exit 2, no file); an
input's own observed is not adopted; an unlabelled input with --status observed is labelled observed (the negative
control: the rule does not refuse every upgrade); status ok carries nothing, status fail carries failed (and refuses
--status observed); status rejected, bogus and status_label ok are rejected; a two-label input carries both into the
written file; --status projection is added and kept with and without a sticky input.
All inputs are SYNTHETIC.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "multisample_pid.py"
EDGES = [0.0, 2.0, 4.0]
SIGNAL = [(3.0, 3.0), (3.5, 1.0), (1.0, 3.5)]
BACKGROUND = [(1.0, 1.0), (0.5, 3.0), (3.0, 0.5)]


def run(*args):
    res = subprocess.run([sys.executable, "-B", str(TOOL), *map(str, args)], capture_output=True, text=True,
                         timeout=120)
    assert "Traceback" not in res.stderr, res.stderr
    return res.returncode, json.loads(res.stdout)


class Base(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.TemporaryDirectory()
        self.d = Path(self.workdir.name)
        self.edges = self.write_json("edges.json", {"edges": EDGES})
        self.out = self.d / "pdfs.json"

    def tearDown(self):
        self.workdir.cleanup()

    def write_json(self, name, doc):
        path = self.d / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    def control(self, name="ctrl.csv", comments=(), extra_column=None):
        header = ["l1", "l2", "sp"] + ([extra_column[0]] if extra_column else [])
        lines = list(comments) + [",".join(header)]
        for sp, tracks in ((1, SIGNAL), (0, BACKGROUND)):
            for t in tracks:
                lines.append(",".join([str(t[0]), str(t[1]), str(sp)] + ([extra_column[1]] if extra_column else [])))
        path = self.d / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def build(self, control, *extra, edges=None):
        return run("build-pdfs", control, "--layers", "l1,l2", "--label-column", "sp", "--edges",
                   edges or self.edges, "--out", self.out, "--min-entries", "0", *extra)

    def pdfs(self, name="pdfs_in.json", **labels):
        doc = {"edges": EDGES, "signal": [1, 3], "background": [3, 1], **labels}
        return self.write_json(name, doc)

    def likelihood(self, pdfs, *extra):
        return run("likelihood", self.control(), "--layers", "l1,l2", "--pdfs", pdfs, "--label-column", "sp",
                   "--points", "3", *extra)

    def written(self):
        return json.loads(self.out.read_text(encoding="utf-8"))

    def assert_labels(self, doc, first, labels, not_observed):
        self.assertEqual(doc["status_label"], first, doc)
        self.assertEqual(doc["status_labels"], labels, doc)
        self.assertIs(doc["not_observed"], not_observed, doc)

    def assert_rejected(self, code, out, written=False):
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "rejected", out)
        self.assertIn("status_label", out)
        self.assertIn("status_labels", out)
        self.assertIn("error", out)
        if not written:
            self.assertFalse(self.out.exists())


class SyntheticInputs(Base):
    def test_synthetic_header_is_carried_into_stdout_and_the_file(self):
        code, out = self.build(self.control(comments=["# SYNTHETIC control sample"]))
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic"], True)
        self.assert_labels(self.written(), "synthetic", ["synthetic"], True)
        self.assertIn("--status", out["defaults_used"])

    def test_synthetic_comment_column_and_edges_are_carried(self):
        for kind in ("comment", "column", "edges"):
            with self.subTest(kind=kind):
                ctrl = self.control(comments=["# status_label = Synthetic"]) if kind == "comment" else \
                    self.control(extra_column=("Status_Label", "synthetic")) if kind == "column" else self.control()
                edges = self.write_json("e.json", {"edges": EDGES, "status_label": "synthetic"}) \
                    if kind == "edges" else None
                code, out = self.build(ctrl, edges=edges)
                self.assertEqual(code, 0, out)
                self.assert_labels(out, "synthetic", ["synthetic"], True)
                self.assert_labels(self.written(), "synthetic", ["synthetic"], True)

    def test_status_unvalidated_keeps_synthetic(self):
        code, out = self.build(self.control(comments=["# SYNTHETIC"]), "--status", "unvalidated")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic", "unvalidated"], True)
        self.assert_labels(self.written(), "synthetic", ["synthetic", "unvalidated"], True)

    def test_status_observed_with_synthetic_input_is_rejected_and_writes_nothing(self):
        for upgrade in ("observed", "validated-in-scope"):
            with self.subTest(upgrade=upgrade):
                code, out = self.build(self.control(comments=["# SYNTHETIC"]), "--status", upgrade)
                self.assert_rejected(code, out)
                self.assert_labels(out, "synthetic", ["synthetic"], True)

    def test_status_observed_abbreviated_counts_as_given(self):
        code, out = self.build(self.control(comments=["# ASIMOV"]), "--stat", "observed")
        self.assert_rejected(code, out)
        self.assert_labels(out, "asimov", ["asimov"], True)


class AdoptionAndNegativeControl(Base):
    def test_observed_labelled_input_is_not_adopted(self):
        code, out = self.likelihood(self.pdfs(status_label="observed"))
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "unvalidated", ["unvalidated"], False)
        code, out = self.build(self.control(comments=["# status_label: observed"]))
        self.assertEqual(code, 0, out)
        self.assert_labels(self.written(), "unvalidated", ["unvalidated"], False)

    def test_negative_control_unlabelled_input_with_status_observed_is_observed(self):
        code, out = self.build(self.control(), "--status", "observed")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "observed", ["observed"], False)
        self.assert_labels(self.written(), "observed", ["observed"], False)
        code, out = self.likelihood(self.out, "--status", "observed")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "observed", ["observed"], False)


class RunStatuses(Base):
    def test_status_ok_carries_nothing(self):
        code, out = self.likelihood(self.pdfs(status="ok"), "--status", "observed")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "observed", ["observed"], False)

    def test_status_fail_carries_failed(self):
        code, out = self.likelihood(self.pdfs(status="fail"))
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "failed", ["failed"], False)

    def test_status_fail_with_status_observed_is_rejected(self):
        code, out = self.likelihood(self.pdfs(status="fail"), "--status", "observed")
        self.assert_rejected(code, out)
        self.assert_labels(out, "failed", ["failed"], False)

    def test_status_rejected_is_rejected(self):
        code, out = self.likelihood(self.pdfs(status="rejected"))
        self.assert_rejected(code, out)

    def test_status_bogus_is_rejected(self):
        code, out = self.likelihood(self.pdfs(status="bogus"))
        self.assert_rejected(code, out)

    def test_status_label_ok_is_rejected(self):
        code, out = self.likelihood(self.pdfs(status_label="ok"))
        self.assert_rejected(code, out)

    def test_non_string_label_is_rejected(self):
        code, out = self.likelihood(self.pdfs(status_labels=["synthetic", 3]))
        self.assert_rejected(code, out)

    def test_rejections_in_build_pdfs_write_nothing(self):
        for comment in ("# status: rejected", "# status: bogus", "# status_label: ok"):
            with self.subTest(comment=comment):
                code, out = self.build(self.control(comments=[comment]))
                self.assert_rejected(code, out)


class MultipleLabelsAndChaining(Base):
    def test_two_label_input_carries_both_into_the_written_file(self):
        code, out = self.build(self.control(comments=["# status_labels: synthetic; preliminary"]))
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic", "preliminary"], True)
        self.assert_labels(self.written(), "synthetic", ["synthetic", "preliminary"], True)

    def test_built_file_labels_carry_into_likelihood(self):
        code, out = self.build(self.control(comments=["# SYNTHETIC"]))
        self.assertEqual(code, 0, out)
        code, out = self.likelihood(self.out)
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic"], True)
        code, out = self.likelihood(self.out, "--status", "observed")
        self.assert_rejected(code, out, written=True)

    def test_nested_synthetic_and_asimov_pdfs_file(self):
        # the audit's case: a --pdfs file with status_label synthetic and status_labels [synthetic, asimov]
        code, out = self.likelihood(self.pdfs(status_label="synthetic", status_labels=["synthetic", "asimov"]),
                                    "--status", "observed")
        self.assert_rejected(code, out)
        self.assert_labels(out, "synthetic", ["synthetic", "asimov"], True)

    def test_charge_carries_the_response_label(self):
        resp = self.write_json("resp.json", {"z2": [0.0, 100.0], "signal": [0.0, 100.0], "status": "synthetic"})
        events = self.d / "events.csv"
        events.write_text("l1,l2\n1.0,1.1\n4.0,3.9\n", encoding="utf-8")
        args = ("charge", events, "--layers", "l1,l2", "--response", resp, "--method", "truncated-mean",
                "--truncate-high", "0.0", "--no-path-correction")
        code, out = run(*args)
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic"], True)
        code, out = run(*args, "--status", "observed")
        self.assert_rejected(code, out)

    def test_status_projection_is_added_and_kept(self):
        code, out = self.build(self.control(), "--status", "projection")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "projection", ["projection"], False)
        self.assert_labels(self.written(), "projection", ["projection"], False)
        code, out = self.build(self.control(comments=["# SYNTHETIC"]), "--status", "projection")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic", "projection"], True)
        self.assert_labels(self.written(), "synthetic", ["synthetic", "projection"], True)

    def test_every_artifact_label_as_status_runs_without_a_crash(self):
        for label in ("failed", "unvalidated", "preliminary", "synthetic", "asimov", "observed", "user-supplied",
                      "validated-in-scope", "projection", "outside-validated-range"):
            with self.subTest(label=label):
                code, out = self.likelihood(self.pdfs(), "--status", label)
                self.assertEqual(code, 0, out)
                self.assertIn(label, out["status_labels"])

    def test_argparse_rejection_reports_labels(self):
        code, out = self.build(self.control(), "--status", "obs")
        self.assert_rejected(code, out)
        self.assert_labels(out, "unvalidated", ["unvalidated"], False)


if __name__ == "__main__":
    unittest.main()
