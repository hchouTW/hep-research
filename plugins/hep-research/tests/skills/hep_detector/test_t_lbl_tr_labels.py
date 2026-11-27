"""transition_radiation.py: the input-label rule, one case per item of the rule's test list, on every subcommand.

Labels come from the references' status, status_label and status_labels keys and from the CSV inputs (a status_label
column, '# status_label:' / '# status:' comments, a SYNTHETIC or ASIMOV first word); the sticky ones are carried,
--status is added and never replaces them, an upgrading --status with a sticky input is rejected (exit 2). The tool
writes no file, so every case also checks that the run left nothing but its inputs in its folder. Expected labels
follow from the rule's text, not from the tool's output. All inputs are SYNTHETIC.
"""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "skills" / "hep-detector" / "scripts" / "transition_radiation.py"


def run(*args, timeout=120):
    res = subprocess.run([sys.executable, "-B", "-I", str(TOOL), *map(str, args)], capture_output=True, text=True,
                         timeout=timeout)
    if "Traceback" in res.stderr:
        raise AssertionError(res.stderr[-2000:])
    try:
        return res.returncode, json.loads(res.stdout)
    except json.JSONDecodeError:
        raise AssertionError(res.stdout[-2000:] + res.stderr[-2000:]) from None


def references(**labels):
    """A minimal trd-references/1 file: one momentum bin, species e and pi, one layer."""
    layer = {"0": {"edges": [0.0, 10.0, 20.0], "density": [0.02, 0.08]}}
    other = {"0": {"edges": [0.0, 10.0, 20.0], "density": [0.08, 0.02]}}
    return {"format": "trd-references/1", "version": "label-test-1", **labels, "binning": "momentum",
            "species_mass_GeV": {"e": 0.000511, "pi": 0.13957}, "min_layers": 1,
            "bins": [{"low": 0.5, "high": 10.0, "species": {"e": {"layers": layer}, "pi": {"layers": other}}}]}


HIT_ROWS = [{"track": "t1", "layer": "0", "deposit_keV": 15.0, "momentum_GeV": 2.0, "species": "e", "half": "ref"},
            {"track": "t2", "layer": "0", "deposit_keV": 5.0, "momentum_GeV": 2.0, "species": "pi", "half": "test"}]


def write_csv(path, rows, comments=()):
    with open(path, "w", newline="") as fh:
        for c in comments:
            fh.write(c + "\n")
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


class Case(unittest.TestCase):
    def setUp(self):
        self._workdir = tempfile.TemporaryDirectory()
        self.dir = Path(self._workdir.name)
        self.addCleanup(self._workdir.cleanup)

    def files(self):
        return sorted(p.name for p in self.dir.iterdir())

    def score(self, ref_labels=None, *extra, comments=(), rows=None):
        rp, hp = self.dir / "ref.json", self.dir / "hits.csv"
        rp.write_text(json.dumps(references(**(ref_labels or {}))))
        write_csv(hp, rows or HIT_ROWS, comments)
        before = self.files()
        code, out = run("score", hp, "--references", rp, *extra)
        self.assertEqual(self.files(), before, "the tool writes no file")
        return code, out

    def assert_labels(self, out, first, labels, not_observed):
        self.assertEqual(out["status_label"], first, out)
        self.assertEqual(out["status_labels"], labels, out)
        self.assertIs(out["not_observed"], not_observed, out)

    def assert_rejected(self, code, out):
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn("error", out)
        self.assertIn("status_label", out)
        self.assertIn("status_labels", out)


class Rule(Case):
    def test_synthetic_input_gives_synthetic(self):
        code, out = self.score({"status_label": "synthetic"})
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic", "unvalidated"], True)
        self.assertEqual(out["carried_labels"], ["synthetic"])

    def test_synthetic_input_with_status_unvalidated_keeps_synthetic(self):
        code, out = self.score({"status_label": "synthetic"}, "--status", "unvalidated")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic", "unvalidated"], True)

    def test_synthetic_input_with_status_observed_is_rejected(self):
        code, out = self.score({"status_label": "synthetic"}, "--status", "observed")
        self.assert_rejected(code, out)
        self.assertEqual(out["status_labels"], ["synthetic"])
        self.assertNotIn("observed", out["status_labels"])

    def test_abbreviated_status_counts_as_given(self):
        code, out = self.score({"status_label": "synthetic"}, "--stat", "validated-in-scope")
        self.assert_rejected(code, out)

    def test_observed_labelled_input_is_not_adopted(self):
        code, out = self.score({"status_label": "observed"})
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "unvalidated", ["unvalidated"], False)
        self.assertEqual(out["carried_labels"], [])

    def test_unlabelled_input_with_status_observed_gives_observed(self):  # negative control
        code, out = self.score(None, "--status", "observed")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "observed", ["observed"], False)

    def test_status_ok_carries_nothing(self):
        code, out = self.score({"status": "ok"})
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "unvalidated", ["unvalidated"], False)

    def test_status_fail_carries_failed(self):
        code, out = self.score({"status": "fail"})
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "failed", ["failed", "unvalidated"], False)

    def test_status_fail_with_status_observed_is_rejected(self):
        code, out = self.score({"status": "fail"}, "--status", "observed")
        self.assert_rejected(code, out)
        self.assertEqual(out["status_labels"], ["failed"])

    def test_status_incomplete_carries_unvalidated(self):
        code, out = self.score({"status": "incomplete"}, "--status", "projection")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["carried_labels"], ["unvalidated"])
        self.assertEqual(out["status_labels"], ["unvalidated", "projection"])

    def test_status_rejected_is_rejected(self):
        self.assert_rejected(*self.score({"status": "rejected"}))

    def test_status_bogus_is_rejected(self):
        self.assert_rejected(*self.score({"status": "bogus"}))

    def test_status_label_ok_is_rejected(self):
        self.assert_rejected(*self.score({"status_label": "ok"}))

    def test_non_string_label_is_rejected(self):
        self.assert_rejected(*self.score({"status_label": 5}))

    def test_two_label_input_carries_both(self):
        code, out = self.score({"status_labels": "synthetic; ASIMOV"})
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic", "asimov", "unvalidated"], True)
        self.assertEqual(out["carried_labels"], ["synthetic", "asimov"])

    def test_status_projection_without_sticky_input(self):
        code, out = self.score(None, "--status", "projection")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "projection", ["projection"], False)

    def test_status_projection_with_sticky_input(self):
        code, out = self.score({"status_label": "synthetic"}, "--status", "projection")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "synthetic", ["synthetic", "projection"], True)

    def test_every_artifact_label_as_status_runs(self):
        for label in ("failed", "unvalidated", "preliminary", "synthetic", "asimov", "observed", "user-supplied",
                      "validated-in-scope", "projection", "outside-validated-range"):
            with self.subTest(label=label):
                code, out = self.score(None, "--status", label)
                self.assertEqual(code, 0, out)
                self.assertIn(label, out["status_labels"])

    def test_argument_error_carries_labels(self):
        code, out = run("score")
        self.assert_rejected(code, out)
        self.assertEqual(out["status_labels"], ["unvalidated"])


class CsvInputs(Case):
    def test_hits_comment_status_label(self):
        code, out = self.score(None, comments=("# Status_Label = synthetic",))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["carried_labels"], ["synthetic"])

    def test_hits_comment_status_fail(self):
        code, out = self.score(None, comments=("# status: fail",))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status_label"], "failed")

    def test_hits_comment_first_word_asimov_refuses_upgrade(self):
        code, out = self.score(None, "--status", "observed", comments=("# ASIMOV sample for the tests",))
        self.assert_rejected(code, out)
        self.assertEqual(out["status_labels"], ["asimov"])

    def test_hits_label_column(self):
        rows = [dict(r, status_label="synthetic") for r in HIT_ROWS]
        code, out = self.score(None, rows=rows)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["carried_labels"], ["synthetic"])

    def test_hits_label_column_bad_token(self):
        rows = [dict(r, status_label="passed") for r in HIT_ROWS]
        self.assert_rejected(*self.score(None, rows=rows))

    def test_efficiency_asimov_header_and_column_refuse_validated(self):
        vp = self.dir / "values.csv"
        rows = [{"llr": v, "species": s, "momentum_GeV": 2.0, "status_label": "asimov"}
                for v, s in ((1.0, "e"), (2.0, "e"), (0.0, "p"))]
        write_csv(vp, rows, ("# ASIMOV",))
        args = ("efficiency", vp, "--signal-label", "e", "--background-label", "p", "--bins", "1,10",
                "--signal-efficiency", 0.8)
        code, out = run(*args, "--status", "validated-in-scope")
        self.assert_rejected(code, out)
        self.assertEqual(out["status_labels"], ["asimov"])
        code, out = run(*args)
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "asimov", ["asimov", "unvalidated"], True)
        self.assertEqual(self.files(), ["values.csv"])

    def test_spectrum_attenuation_and_compare_tables(self):
        tab, cmp_ = self.dir / "gas.csv", self.dir / "sim.csv"
        write_csv(tab, [{"energy_keV": 0.5, "absorption_length_cm": 1.0},
                        {"energy_keV": 50.0, "absorption_length_cm": 10.0}], ("# SYNTHETIC: toy table",))
        write_csv(cmp_, [{"xtr_created_MeV": 1e-3, "status_label": "user-supplied"},
                         {"xtr_created_MeV": 2e-3, "status_label": "user-supplied"}])
        base = ("spectrum", "--configuration", "interface", "--gamma", 1000, "--foil-plasma-ev", 20,
                "--gap-plasma-ev", 0, "--energy-min", 1, "--energy-max", 30, "--points", 21)
        code, out = run(*base, "--detector-attenuation", tab, "--detector-thickness-cm", 1)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["carried_labels"], ["synthetic"])
        code, out = run(*base, "--compare-csv", cmp_, "--tolerance", 0.5)
        self.assertIn(code, (0, 1, 3), out)
        self.assertEqual(out["carried_labels"], ["user-supplied"])
        code, out = run(*base)  # no input file: nothing carried
        self.assertEqual((code, out["status_label"], out["carried_labels"]), (0, "unvalidated", []))
        self.assertEqual(self.files(), ["gas.csv", "sim.csv"])


class Checks(Case):
    def test_closure_and_negative_control_carry_the_reference_label(self):
        rp, hp = self.dir / "ref.json", self.dir / "hits.csv"
        rp.write_text(json.dumps(references(status_label="synthetic")))
        write_csv(hp, HIT_ROWS)
        common = ("--references", rp, "--signal", "e", "--background", "pi", "--signal-efficiency", 0.9)
        for cmd, extra in (("closure", ()), ("negative-control", ("--control", "pi", "--gamma-bins", "10,20"))):
            with self.subTest(cmd=cmd):
                code, out = run(cmd, hp, *common, *extra)
                self.assertIn(code, (0, 1, 3), out)
                self.assert_labels(out, "synthetic", ["synthetic", "unvalidated"], True)
                code, out = run(cmd, hp, *common, *extra, "--status", "observed")
                self.assert_rejected(code, out)
        self.assertEqual(self.files(), ["hits.csv", "ref.json"])

    def test_window_has_no_input_file(self):
        code, out = run("window", "--l1-um", 15, "--l2-um", 200, "--omega1-ev", 20, "--formula-set", "analytic",
                        "--status", "observed")
        self.assertEqual(code, 0, out)
        self.assert_labels(out, "observed", ["observed"], False)


if __name__ == "__main__":
    unittest.main()
