"""software_compensation.py: the Stage D input-label rule on both subcommands (generate, fit).

Each case of the rule's item 6 is its own test: a synthetic input stays synthetic, with --status unvalidated too;
--status observed on a sticky input is invalid input (exit 2) and writes nothing; an input's own observed label is not
adopted; an unlabelled input with --status observed gives observed (the negative control: the refusal is not
unconditional); a config status ok carries nothing, fail carries failed (and then --status observed is refused),
rejected, an unknown token and status_label ok are invalid input; a two-label input carries both into every written
file; --status projection is accepted with and without a sticky input. Every file a run writes is read back. The
synthetic events are relabelled as data only in copies made here (the rule, not a physics claim).

Every subprocess has a timeout; outputs go to a temporary folder.
Run from the plugin root: python3 -m unittest tests.skills.hep_detector.test_t_lbl_swcomp_labels -v
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-detector" / "scripts" / "software_compensation.py"
TIMEOUT = 180


def run(*args):
    proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          timeout=TIMEOUT)
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        payload = None
    return proc.returncode, payload, proc.stderr


def config(**changes):
    cfg = {
        "e_over_pi": 1.0, "volume_definition": "cell",
        "density_edges_gev_per_cm3": [0.0, 0.01, 0.02, 0.04, 0.08, 0.16],
        "energy_ranges_gev": [[5.0, 15.0], [15.0, 30.0], [30.0, 60.0], [60.0, 120.0]],
        "split_train": ["train"], "split_test": ["test"],
        "input_kind": "data", "reference_kind": "beam", "reference_description": "generated beam energy",
        "claimed_e_over_h": 1.15, "claimed_e_over_h_basis": "test value", "min_cells_per_bin": 10,
        "min_pivot_ratio": 1e-8,
        "control": {"flat_alpha": 0.01, "detection_p": 0.00135, "no_gain_z": 3.0, "seed": 1},
        "generator": {"energies_gev": [10.0, 20.0, 40.0, 80.0], "events_per_energy": 150, "test_fraction": 0.5,
                      "ecal_track_gev": 0.3, "event_stochastic": 0.15, "cell_volume_cm3": 10.0,
                      "cell_fluctuation": 0.1, "seed": 7},
    }
    cfg.update(changes)
    return cfg


def file_labels(path):
    """The '# key: value' comment lines of a written CSV (the file read back)."""
    out = {}
    first = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        first = first or line
        match = re.match(r"#\s*(status_labels?|not_observed)\s*:\s*(.*)$", line)
        if match:
            out[match.group(1)] = match.group(2).strip()
    out["first"] = first
    if "status_labels" in out:
        out["status_labels"] = [t for t in re.split(r"[,;\s]+", out["status_labels"]) if t]
    return out


class InputLabelRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.n = 0
        cls.data_cfg = cls.write_cfg(config())
        # a synthetic sample, written by generate (labelled), and copies with the label lines removed (unlabelled)
        cls.syn = (cls.tmp / "syn_cells.csv", cls.tmp / "syn_events.csv")
        code, out, err = run("generate", "--config", cls.write_cfg(config(input_kind="synthetic")), "--kind",
                             "positive", "--cells-out", cls.syn[0], "--events-out", cls.syn[1])
        assert code == 0, err
        cls.plain = tuple(cls.tmp / f"plain_{p.name}" for p in cls.syn)
        for src, dst in zip(cls.syn, cls.plain):
            dst.write_text("".join(line for line in src.read_text().splitlines(True) if not line.startswith("#")))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @classmethod
    def write_cfg(cls, cfg):
        cls.n += 1
        path = cls.tmp / f"cfg{cls.n}.json"
        path.write_text(json.dumps(cfg), encoding="utf-8")
        return path

    def outputs(self, tag):
        return self.tmp / f"{tag}_cells.csv", self.tmp / f"{tag}_events.csv"

    def generate(self, cfg, tag, *extra):
        cells, events = self.outputs(tag)
        return run("generate", "--config", cfg, "--kind", "positive", "--events-per-energy", "20",
                   "--cells-out", cells, "--events-out", events, *extra)

    def fit(self, files, cfg=None, *extra):
        return run("fit", "--cells", files[0], "--events", files[1], "--config", cfg or self.data_cfg, *extra)

    def with_comment(self, files, comment, tag, append=False):
        out = []
        for path in files:
            copy = self.tmp / f"{tag}_{path.name}"
            text = path.read_text()
            copy.write_text(text + comment + "\n" if append else comment + "\n" + text)
            out.append(copy)
        return tuple(out)

    def assert_rejected(self, code, out, err):
        self.assertEqual(code, 2, err)
        self.assertEqual(out["status"], "rejected")
        self.assertIn("status_labels", out)
        self.assertIn("status_label", out)
        self.assertNotIn("Traceback", err)

    # ------------------------------------------------------------------ synthetic input
    def test_synthetic_input_stays_synthetic(self):
        for path in self.syn:  # the generated files read back
            labels = file_labels(path)
            self.assertTrue(labels["first"].startswith("# SYNTHETIC"), labels)
            self.assertEqual((labels["status_label"], labels["status_labels"], labels["not_observed"]),
                             ("synthetic", ["synthetic"], "true"))
        code, out, err = self.fit(self.syn)  # the config says data with a beam reference
        self.assertEqual(code, 0, err)
        self.assertEqual((out["status_label"], out["status_labels"], out["not_observed"]),
                         ("synthetic", ["synthetic"], True))

    def test_synthetic_input_with_status_unvalidated_keeps_synthetic(self):
        code, out, err = self.fit(self.syn, None, "--status", "unvalidated")
        self.assertEqual(code, 0, err)
        self.assertEqual(out["status_label"], "synthetic")
        self.assertEqual(set(out["status_labels"]), {"synthetic", "unvalidated"})

    def test_synthetic_input_with_status_observed_is_refused(self):
        code, out, err = self.fit(self.syn, None, "--status", "observed")
        self.assert_rejected(code, out, err)
        self.assertEqual(out["status_labels"], ["synthetic"])
        cells, events = self.outputs("gen_observed")
        code, out, err = self.generate(self.data_cfg, "gen_observed", "--status", "obs")  # an abbreviation is given
        self.assert_rejected(code, out, err)
        self.assertFalse(cells.exists() or events.exists())

    def test_observed_labelled_input_is_not_adopted(self):
        files = self.with_comment(self.plain, "# status_label: observed", "obs")
        cfg = self.write_cfg(config(status_label="observed"))
        code, out, err = self.fit(files, cfg)
        self.assertEqual(code, 0, err)
        self.assertNotIn("observed", out["status_labels"])
        self.assertEqual(out["status_labels"], ["validated-in-scope"])

    def test_unlabelled_input_with_status_observed_gives_observed(self):
        # negative control of the refusal: without a sticky label --status observed is accepted
        code, out, err = self.fit(self.plain, None, "--status", "observed")
        self.assertEqual(code, 0, err)
        self.assertEqual((out["status_label"], out["not_observed"]), ("observed", False))
        self.assertIn("observed", out["status_labels"])

    # ------------------------------------------------------------------ status values in the inputs
    def test_status_ok_carries_nothing(self):
        code, out, err = self.fit(self.plain, self.write_cfg(config(status="ok")))
        self.assertEqual(code, 0, err)
        self.assertEqual(out["status_labels"], ["validated-in-scope"])
        self.assertEqual(out["input_labels"], [])

    def test_status_fail_carries_failed(self):
        cfg = self.write_cfg(config(status="fail"))
        code, out, err = self.fit(self.plain, cfg)
        self.assertEqual(code, 0, err)  # the run itself is ok; the label says the input failed upstream
        self.assertEqual(out["status_label"], "failed")
        self.assertNotIn("validated-in-scope", out["status_labels"])
        code, out, err = self.fit(self.plain, cfg, "--status", "observed")
        self.assert_rejected(code, out, err)
        self.assertEqual(out["status_labels"], ["failed"])
        # the same config in generate: both written files carry failed and synthetic
        code, out, err = self.generate(cfg, "gen_fail")
        self.assertEqual(code, 0, err)
        for path in self.outputs("gen_fail"):
            labels = file_labels(path)
            self.assertEqual(labels["status_label"], "failed")
            self.assertEqual(set(labels["status_labels"]), {"failed", "synthetic"})
        # a CSV comment 'Status = FAIL' (key case-insensitive, '=') does the same
        files = self.with_comment(self.plain, "# Status = FAIL", "eqfail")
        code, out, err = self.fit(files)
        self.assertEqual((code, out["status_label"]), (0, "failed"), err)

    def test_status_rejected_is_invalid_input(self):
        cfg = self.write_cfg(config(status="rejected"))
        self.assert_rejected(*self.fit(self.plain, cfg))
        cells, events = self.outputs("gen_rejected")
        self.assert_rejected(*self.generate(cfg, "gen_rejected"))
        self.assertFalse(cells.exists() or events.exists())

    def test_status_bogus_is_invalid_input(self):
        self.assert_rejected(*self.fit(self.plain, self.write_cfg(config(status="bogus"))))
        files = self.with_comment(self.plain, "# status: bogus", "bogus")
        self.assert_rejected(*self.fit(files))

    def test_status_label_ok_is_invalid_input(self):
        self.assert_rejected(*self.fit(self.plain, self.write_cfg(config(status_label="ok"))))
        self.assert_rejected(*self.fit(self.plain, self.write_cfg(config(status_label=3))))  # not a string

    def test_rejection_reports_the_labels_carried_so_far(self):
        files = self.with_comment(self.syn, "# status_label: nonsense", "nonsense", append=True)  # after the labels
        code, out, err = self.fit(files)
        self.assert_rejected(code, out, err)
        self.assertEqual((out["status_label"], out["status_labels"]), ("synthetic", ["synthetic"]))

    # ------------------------------------------------------------------ several labels, --status projection
    def test_two_label_input_carries_both_into_every_written_file(self):
        cfg = self.write_cfg(config(status_labels="preliminary; user-supplied"))
        code, out, err = self.generate(cfg, "two")
        self.assertEqual(code, 0, err)
        self.assertEqual(set(out["status_labels"]), {"synthetic", "preliminary", "user-supplied"})
        for path in self.outputs("two"):
            self.assertEqual(set(file_labels(path)["status_labels"]), {"synthetic", "preliminary", "user-supplied"})
        # a label column carries too (here on unlabelled copies of the data events)
        events = self.tmp / "column_events.csv"
        lines = self.plain[1].read_text().splitlines()
        events.write_text("\n".join([lines[0] + ",Status_Labels"] + [x + ",preliminary user-supplied"
                                                                      for x in lines[1:]]) + "\n")
        code, out, err = self.fit((self.plain[0], events))
        self.assertEqual(code, 0, err)
        self.assertEqual(set(out["status_labels"]), {"preliminary", "user-supplied", "unvalidated"})
        self.assertNotIn("validated-in-scope", out["status_labels"])

    def test_status_projection_with_and_without_a_sticky_input(self):
        code, out, err = self.fit(self.syn, None, "--status", "projection")
        self.assertEqual(code, 0, err)
        self.assertEqual(set(out["status_labels"]), {"synthetic", "projection"})
        code, out, err = self.fit(self.plain, None, "--status", "projection")
        self.assertEqual(code, 0, err)
        self.assertIn("projection", out["status_labels"])
        code, out, err = self.generate(self.data_cfg, "proj", "--status", "projection")
        self.assertEqual(code, 0, err)
        for path in self.outputs("proj"):
            self.assertEqual(set(file_labels(path)["status_labels"]), {"synthetic", "projection"})

    def test_asimov_header_and_validated_in_scope_status(self):
        files = self.with_comment(self.plain, "# ASIMOV expected events", "asimov")
        code, out, err = self.fit(files)
        self.assertEqual((code, out["status_label"], out["not_observed"]), (0, "asimov", True), err)
        # --status validated-in-scope where the fit's own verdict is unvalidated (a truth reference) is refused
        cfg = self.write_cfg(config(reference_kind="truth"))
        self.assert_rejected(*self.fit(self.plain, cfg, "--status", "validated-in-scope"))


if __name__ == "__main__":
    unittest.main()
