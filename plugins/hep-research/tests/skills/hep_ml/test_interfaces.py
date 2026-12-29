"""Interfaces of the hep-ml tools (docs/dev/hep-ml/interfaces.md): every check accepts its fixture and refuses broken
variants. For I5 and I6 the check also runs on the real producer once that is merged; until then a line on stderr says that
only the fixture was checked."""
import copy
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

FIXTURES, SCRIPTS = checks.FIXTURES, checks.ML / "scripts"


def changed(document, *path, value):
    """A copy with one entry replaced; path: keys and indices."""
    out = copy.deepcopy(document)
    place = out
    for key in path[:-1]:
        place = place[key]
    place[path[-1]] = value
    return out


class InterfaceTests(unittest.TestCase):
    def refused(self, check, document, cases):
        for text, path, value in cases:
            with self.subTest(path=path, value=value):
                self.assertIn(text, " ".join(check(changed(document, *path, value=value))))

    def fixture_only(self, name, producer):
        print(f"{name}: {producer} does not have this interface yet; only the fixture was checked", file=sys.stderr)

    def test_i1_table_reader(self):
        """The scored sample read through the reader: ids and periods as stored, weights as numbers."""
        import table_reader
        path = FIXTURES / "scored_sample.csv"
        table = table_reader.read_table(path, ["id", "period", "weight"], as_stored=("id", "period"))
        self.assertEqual(table["id"][0], "1-9007199254740993")
        self.assertEqual(table["period"][0], "001")
        self.assertEqual(table["weight"].dtype, np.dtype("float64"))
        with self.assertRaises(table_reader.TableError):  # an event without a score is no silent number
            table_reader.read_table(path, ["score"])

    def test_i2_run_summary(self):
        folder = FIXTURES / "bdt_run"
        summary = checks.strict_json(folder / "run_summary.json")
        self.assertEqual(checks.fold_record_problems(summary), [])
        self.assertEqual(checks.applied_run_problems(summary, folder), [])
        self.refused(checks.fold_record_problems, summary, [
            ("key_forms", ("folds", "key_forms"), {"run": "integer"}), ("method", ("folds", "method"), "hash"),
            ("salt", ("folds", "salt"), None), ("validation_salt", ("folds", "validation_salt"), "another"),
            ("validation_salt", ("folds", "validation_salt"), None), ("factor_per_fold", ("weights", "training", "scale", "factor_per_fold"), [1.0]),
            ("class_factors", ("weights", "training", "class_factors_per_fold"), None)])
        self.refused(lambda s: checks.applied_run_problems(s, folder), summary, [
            ("rounds_per_fold", ("rounds_per_fold",), [3]), ("missing_rates", ("missing_rates",), {"pt": 0.0}),
            ("sha256", ("domain_models", 0, "sha256"), "sha256:0"), ("twice", ("domain_models", 1, "missing_features"), []),
            ("training_sample_kind", ("training_sample_kind",), "mc")])
        without = changed(changed(summary, "assignment", value=None), "folds", "validation_salt", value="validation")
        without["folds"].update(method="manifest", salt=None)
        self.assertEqual(checks.fold_record_problems(without), [])
        for name in ("fold_group_columns", "assignment", "rounds_per_fold", "training_sample_kind", "missing_rates",
                     "domain_models"):  # an older run lacks them
            del summary[name]
        self.assertEqual(checks.applied_run_problems(summary, folder), [])

    def test_i3_scored_sample(self):
        source = FIXTURES / "scored_sample.csv"
        self.assertEqual(checks.scored_sample_problems(source), [])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "s.csv"
            side = Path(f"{path}.json")

            def write(edit_rows=None, edit_side=None):
                with open(source, newline="") as handle:
                    rows = list(csv.reader(handle))
                record = checks.strict_json(f"{source}.json")
                if edit_rows:
                    rows = edit_rows(rows)
                with open(path, "w", newline="") as handle:
                    csv.writer(handle, lineterminator="\n").writerows(rows)
                record["scores_sha256"] = checks.sha256_of(path)
                if edit_side:
                    record.update(edit_side)
                side.write_text(json.dumps(record))
                return " ".join(checks.scored_sample_problems(path))

            self.assertEqual(write(), "")
            self.assertIn("order", write(lambda rows: [r[:1] + r[2:] for r in rows]))  # no fold column
            self.assertIn("fold '7'", write(lambda rows: [*rows[:1], [rows[1][0], "7", *rows[1][2:]], *rows[2:]]))
            self.assertIn("not unique", write(lambda rows: [*rows[:-1], [rows[1][0], *rows[-1][1:]]]))
            self.assertIn("no finite number", write(lambda rows: [*rows[:-1], [*rows[-1][:2], "nan", *rows[-1][3:]]]))
            self.assertIn("scores_sha256", write(edit_side={"scores_sha256": "sha256:" + "0" * 64}))
            self.assertIn("region", write(edit_side={"sample_kind": "data"}))
            self.assertIn("region", write(edit_side={"sample_kind": "data", "region": "signal"}))
            rule = {"rule": "average", "k": 2, "method": "event number mod 2", "salt": None, "reason": None}
            self.assertIn("reason", write(edit_side={"fold_rule": rule}))
            self.assertEqual(write(edit_side={"fold_rule": {**rule, "reason": "study"}}), "")
            self.assertIn("domain", write(edit_side={"domain": {"checked": 12, "out_of_domain": 2, "not_checked": 0}}))
            self.assertIn("reserved", write(lambda rows: [[*rows[0][:5], "score_x", *rows[0][6:]], *rows[1:]],
                                            {"kept_columns": ["score_x", "weight", "weight_scale_up", "mass", "period"]}))

    def test_i3_fallback_of_unknown_groups(self):
        record = checks.strict_json(FIXTURES / "scored_sample.csv.json")
        rule = {"rule": "own-fold", "k": 2, "method": "manifest", "salt": None, "reason": None}
        fallback = {"fallback": "sha256(event key) mod 2"}
        self.assertEqual(checks.fold_rule_problems({**record, "fold_rule": {**rule, **fallback}, "fallback_rows": 3}), [])
        for wrong in ({"fold_rule": rule}, {"fold_rule": {**rule, **fallback}},
                      {"fold_rule": {**rule, "fallback": "random"}, "fallback_rows": 3},
                      {"fold_rule": {**record["fold_rule"], **fallback}, "fallback_rows": 0}):
            self.assertIn("fallback", " ".join(checks.fold_rule_problems({**record, **wrong})))

    def test_i3_one_template_set(self):
        """Lane E wants one model for all samples of a set."""
        first = FIXTURES / "scored_sample.csv"
        with tempfile.TemporaryDirectory() as folder:
            second = Path(folder) / "variation.csv"
            shutil.copy(first, second)
            side = checks.strict_json(f"{first}.json")
            Path(f"{second}.json").write_text(json.dumps(side))
            self.assertEqual(checks.template_set_problems([first, second]), [])
            Path(f"{second}.json").write_text(json.dumps({**side, "model_hash": "sha256:" + "d4" * 32}))
            self.assertIn("model_hash", " ".join(checks.template_set_problems([first, second])))

    def test_i3_a_quantized_model(self):
        """Lane L compares two models event by event, also with a file of another tool."""
        first = FIXTURES / "scored_sample.csv"
        other = FIXTURES / "scored_sample_other_tool.csv"  # no sidecar
        self.assertEqual(checks.score_pair_problems(first, other), [])
        with tempfile.TemporaryDirectory() as folder:
            second = Path(folder) / "quantized.csv"
            shutil.copy(first, second)
            side = checks.strict_json(f"{first}.json")

            def write(**changes):
                Path(f"{second}.json").write_text(json.dumps({**side, **changes}))
            write(model_hash="sha256:" + "d4" * 32, calibration={"sha256": "sha256:" + "e5" * 32, "method": "temperature"})
            self.assertEqual(checks.score_pair_problems(first, second), [])
            write(score_kind="value")
            self.assertIn("score_kind", " ".join(checks.score_pair_problems(first, second)))
            write(rows=3)
            self.assertIn("rows", " ".join(checks.score_pair_problems(first, second)))
            Path(f"{second}.json").unlink()
            text = other.read_text()
            for wrong, message in ((text.replace("1-9007199254740993", "9-1"), "different ids"),
                                   (text.replace("id,score", "id,output"), "id and score"),
                                   (text + text.splitlines()[1] + "\n", "not unique")):
                second.write_text(wrong)
                self.assertIn(message, " ".join(checks.score_pair_problems(first, second)))

    def test_i4_split_manifest(self):
        path = FIXTURES / "split_manifest_hash.json"
        manifest = checks.strict_json(path)
        self.assertEqual(checks.manifest_problems(manifest), [])
        res = subprocess.run([sys.executable, "-B", str(SCRIPTS / "check_split_integrity.py"), str(path), "--json", "--strict"],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual((res.returncode, json.loads(res.stdout)["splits"]), (0, {"fold0": 10, "fold1": 8, "fold2": 6}))
        self.refused(checks.manifest_problems, manifest, [
            ("its rule gives", ("assignment", "salt"), "s2"), ("salt", ("assignment", "salt"), None),
            ("folds", ("assignment", "fractions"), [0.6, 0.2, 0.2]), ("case_sensitive", ("assignment", "case_sensitive"), "no")])
        with self.assertRaisesRegex(ValueError, "assignment"):
            checks.manifest_problems({**manifest, "assignment": ["hash"]})
        with self.assertRaisesRegex(ValueError, "did you mean 'assignment'"):  # a misspelled key is no split
            checks.manifest_problems({**manifest, "asignment": {}})

    def test_i4_fractions(self):
        """The rule with fractions: the number of 'run7' with salt s1 is 0.128 (test_fold_rules.py)."""
        for fractions, split in (([0.2, 0.3, 0.5], "train"), ([0.1, 0.3, 0.6], "val"), ([0.1, 0.02, 0.88], "test")):
            self.assertEqual(checks.hash_split("run7", {"salt": "s1", "folds": None, "fractions": fractions}), split)

    def test_i5_split_test(self):
        results = checks.strict_json(FIXTURES / "split_test.json")
        for result in results.values():
            self.assertEqual(checks.split_test_problems(result), [])
        self.refused(checks.split_test_problems, results["ok"], [
            ("rejects", ("p",), 0.4), ("reason", ("reason",), "too-few-groups"), ("auc", ("auc",), float("nan")),
            ("t and dof", ("t",), None)])
        self.refused(checks.split_test_problems, results["not_run"], [("rejects", ("rejects",), False),
                                                                      ("reason", ("reason",), "other")])
        import domain_shift_report
        if not hasattr(domain_shift_report, "split_test"):
            return self.fixture_only("I5", "domain_shift_report.split_test")
        for shift, expected in ((0.0, None), (1.0, True)):  # a 1 sigma shift is found; no claim about one null sample
            got = domain_shift_report.split_test(**checks.split_test_inputs(shift), alpha=0.025, seed=1)
            self.assertEqual(checks.split_test_problems(got), [])
            self.assertEqual(got["status"], "ok")
            if expected:
                self.assertTrue(got["rejects"])
        few = checks.split_test_inputs(groups=2)
        got = domain_shift_report.split_test(**few, alpha=0.025, seed=1)
        self.assertEqual((checks.split_test_problems(got), got["status"]), ([], "not-run"))
        with self.assertRaises(ValueError):
            domain_shift_report.split_test(**{**few, "wr": few["wr"][1:]}, alpha=0.025, seed=1)

    def test_i6_event_scores(self):
        baseline, variant = (FIXTURES / f"event_scores_{n}.csv" for n in ("baseline", "variant"))
        self.assertEqual(checks.event_score_pair_problems(baseline, variant), [])
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder) / "other.csv"
            for text, old, wrong in (("different ids", "e3,", "x3,"), ("label", "e3,1", "e3,0"), ("group", "run1\n", "run9\n"),
                                   ("missing", "label", "class"), ("two columns", "score_1,score_2", "a,b")):
                source = variant.read_text()
                if wrong == "run9\n":
                    old, wrong = ",run1,", ",run9,"
                self.assertIn(old, source)
                other.write_text(source.replace(old, wrong, 1))
                self.assertIn(text, " ".join(checks.event_score_pair_problems(baseline, other)))
            arrays = Path(folder) / "variant.npz"
            header, rows = checks._event_scores(variant)
            np.savez(arrays, **{c: np.array([r[c] if c in ("id", "group") else float(r[c]) for r in rows]) for c in header})
            self.assertEqual(checks.event_score_pair_problems(baseline, arrays), [])
            tool = SCRIPTS / "compare_model_runs.py"
            if "--baseline-events" not in tool.read_text(encoding="utf-8"):
                return self.fixture_only("I6", "compare_model_runs.py --baseline-events")
            for second in (variant, arrays):
                res = subprocess.run([sys.executable, "-B", str(tool), "--baseline-events", str(baseline), "--variant-events",
                                      str(second), "--json"], capture_output=True, text=True, timeout=300)
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                report = json.loads(res.stdout)
                self.assertEqual(report["comparison_kind"], "per-event")
                self.assertLessEqual({"test_sample_variance", "seed_variance", "dof", "n_groups", "n_seeds", "resamples"},
                                     set(report["uncertainty"]))
                self.assertEqual((report["uncertainty"]["n_groups"], report["uncertainty"]["n_seeds"]), (20, 3))
            shutil.copy(variant, other)
            other.write_text(other.read_text().replace("e3,", "x3,", 1))
            res = subprocess.run([sys.executable, "-B", str(tool), "--baseline-events", str(baseline), "--variant-events",
                                  str(other), "--json"], capture_output=True, text=True, timeout=300)
            self.assertEqual(res.returncode, 2)

    def test_i7_checkpoint_metadata(self):
        """The producer, train_classifier.py, runs in test_interfaces_torch.py."""
        meta = checks.strict_json(FIXTURES / "checkpoint_metadata.json")
        self.assertEqual(checks.metadata_problems(meta), [])
        self.refused(checks.metadata_problems, meta, [
            ("before standardize", ("preprocessing",), meta["preprocessing"][::-1]), ("task", ("task",), "ranking"),
            ("fill", ("preprocessing", 0, "fill"), {}), ("inputs", ("inputs",), {"kind": "sets"}),
            ("standardize", ("preprocessing", 1, "mean"), [1.0]), ("model.type", ("model",), {})])

    def test_i7_metadata_of_a_set_model(self):
        meta = checks.strict_json(FIXTURES / "checkpoint_metadata_sets.json")
        self.assertEqual(checks.metadata_problems(meta), [])
        meta["model"]["n_event"] = 1  # the same model with one event-level feature
        meta["features"] = meta["inputs"]["event_features"] = ["met"]
        meta["units"]["met"] = "GeV"
        meta["preprocessing"].insert(0, {"step": "standardize", "features": ["met"], "mean": [40.0], "std": [20.0]})
        self.assertEqual(checks.metadata_problems(meta), [])
        with_event = changed(meta, "domain_features", value=["multiplicity", "sum:pt", "met"])
        self.assertEqual(checks.metadata_problems(with_event), [])
        self.refused(checks.metadata_problems, meta, [
            ("undefined", ("domain_features",), ["multiplicity", "sum:pt", "whatever"]), ("domain_features", ("domain_features",), []),
            ("standardize-particles", ("preprocessing", 1, "features"), ["pt"]),
            ("standardize-particles", ("preprocessing", 1, "std"), [1.0, 0.0]), ("steps", ("preprocessing",), meta["preprocessing"][::-1]),
            ("event_features", ("inputs", "event_features"), []), ("max_particles", ("inputs", "max_particles"), 0),
            ("training_domain", ("training_domain", "min"), [0.0]), ("standardize-particles", ("inputs",), {"kind": "table"})])

    def test_i7_particle_inputs(self):
        """Cut, standardization and summary features by hand: three rows, one of them empty, padding of 99."""
        import training_data as data_module
        particles = np.array([[[1.0, 10.0], [99, 99], [3.0, 20.0]], [[5.0, 60.0], [7.0, 30.0], [2.0, 40.0]], [[99, 99]] * 3])
        mask = np.array([[True, False, True], [True] * 3, [False] * 3])
        names = ["multiplicity", "sum:pt", "max:eta", "met"]
        got = data_module.summary_features(names, particles, mask, ["pt", "eta"], np.array([[4.0], [5.0], [6.0]]), ["met"])
        self.assertEqual(got.tolist(), [[2, 4, 20, 4], [3, 14, 60, 5], [0, 0, 0, 6]])
        for wrong in ("mean:pt", "sum:phi", "whatever"):
            with self.assertRaisesRegex(data_module.InputError, "undefined"):
                data_module.summary_features([wrong], particles, mask, ["pt", "eta"])
        cut, kept = data_module.first_particles(particles, mask, 2)
        self.assertEqual(kept.tolist(), [[True, True], [True, True], [False, False]])
        self.assertEqual(cut.tolist(), [[[1, 10], [3, 20]], [[5, 60], [7, 30]], [[0, 0], [0, 0]]])
        step = data_module.fit_particle_standardization(cut, kept, ["pt", "eta"])
        self.assertEqual((step["step"], step["mean"]), ("standardize-particles", [4.0, 30.0]))
        np.testing.assert_allclose(step["std"], [5 ** 0.5, 350 ** 0.5])
        inputs = data_module.apply_particle_preprocessing(cut, kept, [step], ["pt", "eta"])
        np.testing.assert_allclose(inputs[kept].mean(axis=0), 0, atol=1e-12)
        np.testing.assert_allclose(inputs[kept].std(axis=0), 1)
        self.assertEqual(np.abs(inputs[~kept]).max(), 0.0)
        met = data_module.apply_preprocessing(np.array([[4.0]]), [{"step": "standardize", "features": ["met"], "mean": [2.0],
                                                                  "std": [4.0]}, step], ["met"])
        self.assertEqual(met.tolist(), [[0.5]])

    def test_i8_class_calibration(self):
        document = checks.strict_json(FIXTURES / "class_calibration.json")
        labels = ["light", "charm", "bottom", "tau"]
        self.assertEqual(checks.class_calibration_problems(document, labels), [])
        self.assertIn("labels of the model", " ".join(checks.class_calibration_problems(document, labels[::-1])))
        self.refused(checks.class_calibration_problems, document, [
            ("scale", ("calibration", "params", "scale"), [1.0]), ("method", ("calibration", "method"), "platt"),
            ("unknown class", ("ratio_working_points", 0, "numerator"), "top")])
        # closed form: with T = 2 the odds of two classes become their square root
        out = checks.apply_class_calibration([[0.64, 0.04, 0.32]], {"method": "temperature", "params": {"temperature": 2.0}})
        self.assertAlmostEqual(out[0, 0] / out[0, 1], 4.0, places=12)
        self.assertAlmostEqual(out.sum(), 1.0, places=12)


class ShippedFiles(unittest.TestCase):
    """What is registered or named exists, and no script only pretends to be a tool. Limits: a name without `.py`, a script of another
    skill named with the folder of this one, and a stub that gives another reason than "not-implemented" are not seen."""
    # file names of the reader's own project in the examples of the PyTorch pages
    EXAMPLES = {"train.py", "train_ddp.py", "data.py", "infer.py", "losses.py", "evaluate.py"}

    def test_no_script_is_a_stub(self):
        scripts = sorted([*SCRIPTS.glob("*.py"), *(checks.ML / "assets").glob("*.py")])
        self.assertGreater(len(scripts), 20)
        stub = re.compile(r"""\b(reason|status)["']?\s*[:=]\s*["']not-implemented""")
        self.assertTrue(stub.search('return "incomplete", {"reason": "not-implemented"}'))
        self.assertEqual([s.name for s in scripts if stub.search(s.read_text(encoding="utf-8"))], [])

    def test_every_named_script_exists(self):
        """Python files that a page, a script or an example of hep-ml names, with or without a folder."""
        files = [p.relative_to(ROOT) for top in ("skills", "adapters", "contracts", "core", "examples", "tests", "tools")
                 for p in (ROOT / top).rglob("*.py")]
        known = {p.name for p in files}
        in_folder = {p.as_posix() for p in files} | {"/".join(p.parts[-2:]) for p in files if p.parts[0] == "skills"}
        named, missing = 0, set()
        for path in sorted(p for kind in ("*.md", "*.py", "*.json") for p in checks.ML.rglob(kind)):
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r"skills/[\w-]+/(?:scripts|assets)/\w+\.py|(?<![\w/-])(?:scripts|assets)/\w+\.py", text):
                named += 1
                missing |= set() if name in in_folder else {(path.name, name)}
            for name in re.findall(r"(?<![\w.*<{-])[A-Za-z]\w*\.py\b", text):
                named += 1
                if name not in known | self.EXAMPLES:
                    missing.add((path.name, name))
        self.assertGreater(named, 200)
        self.assertEqual(missing, set())


if __name__ == "__main__":
    unittest.main()
