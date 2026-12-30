"""Join JN-6: the split test of domain_shift_report.py inside check_training_inputs.py and correct_inputs.py, and one table in every form
for trainer and scoring tool. Expected values come from a direct call with tables cut here, or from the plain form of the table. SYNTHETIC."""
import base64
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "skills/hep-ml/scripts"), str(ROOT / "skills/hep-ml/assets")]
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

HAS_NUMPY, HAS_XGBOOST, HAS_PARQUET, HAS_ROOT = (all(importlib.util.find_spec(p) for p in names) for names in (
    ("numpy", "scipy"), ("numpy", "scipy", "xgboost"), ("pyarrow",), ("uproot", "awkward")))
if HAS_NUMPY:
    import numpy as np
import check_training_inputs  # noqa: E402
import correct_inputs  # noqa: E402
from domain_shift_report import split_test  # noqa: E402

RECOGNITION = ("--label-column", "label", "--skip", "sentinels,constant,features,keys,duplicates,permuted")


class InFolder(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)

    def run_tool(self, tool, *arguments, code=0):
        text, notes = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(notes):
            try:
                found = tool.main([str(a) for a in arguments])
            except SystemExit as stop:
                found = stop.code
        self.assertEqual(found, code, text.getvalue()[-6000:] + notes.getvalue()[-2000:])
        return json.loads(text.getvalue())


@unittest.skipUnless(HAS_NUMPY, "numpy or scipy not installed")
class InputCheckTests(InFolder):
    """WP-O, row "Leakage", with the real split test: checks split and source."""

    def check(self, columns, *more, code=0, not_run=()):
        rows = zip(*(np.asarray(v).tolist() for v in columns.values()))
        path = self.folder / "events.csv"
        path.write_text(",".join(columns) + "\n" + "".join(",".join(map(str, row)) + "\n" for row in rows))
        report = self.run_tool(check_training_inputs, "--events", path, *RECOGNITION, *more, code=code)
        self.assertEqual([gap["reason"] for gap in report["not_run"]], list(not_run))
        return report

    def runs(self, seed=2):
        """60 runs of 50 rows with offsets and weights of their own; the runs from 30 on are the test part."""
        rng = np.random.default_rng(seed)
        run = np.repeat(np.arange(60), 50)
        X = rng.normal(size=(3000, 2)) + 0.3 * rng.normal(size=(60, 2))[run]
        return {"label": rng.integers(0, 2, 3000), "run": run, "x": X[:, 0], "y": X[:, 1], "w": rng.uniform(0.5, 2, 3000),
                "part": np.where(run < 30, "train", "test"), "file": np.where(run % 2, "odd", "even"), "process": np.repeat("top", 3000)}

    def test_the_result_is_that_of_a_direct_call(self):
        columns = self.runs()
        options = ("--group-column", "run", "--weight-column", "w", "--seed", 5)
        for code, moved in ((0, 0.0), (1, 1.0)):
            columns["x"] = columns["x"] + moved * (columns["part"] == "train")
            report = self.check(columns, *options, "--split-column", "part", "--ignore-columns", "file,process", code=code)
            found = report["checks"]["split"]["tests"][0]
            inside, X = columns["part"] == found["split"], np.column_stack([columns["x"], columns["y"]])
            expected = split_test(X[~inside], columns["w"][~inside], columns["run"][~inside], X[inside], columns["w"][inside],
                                  columns["run"][inside], alpha=report["checks"]["split"]["alpha_per_test"], seed=5, one_population=True)
            self.assertEqual(checks.split_test_problems(expected), [])
            self.assertEqual(found["result"], json.loads(json.dumps({**expected, "columns": ["x", "y"]})))
            self.assertEqual((expected["rejects"], bool(report["findings"])), (bool(moved), bool(moved)))

    def test_a_copy_of_the_split_or_of_the_file_is_found(self):
        for column, option, rule in (("part", ("--split-column", "part", "--ignore-columns", "file,process"), "split-recognized-from-features"),
                                     ("file", ("--source-column", "file", "--process-column", "process", "--ignore-columns", "part"),
                                      "source-recognized-from-features")):
            columns = self.runs()
            columns["copy"] = (columns[column] == columns[column][0]) + 0.01 * columns["y"]
            report = self.check(columns, "--group-column", "run", *option, code=1)
            self.assertEqual({f["rule"] for f in report["findings"]}, {rule})
            self.assertFalse(any("note" in f for f in report["findings"]))

    def test_finding_between_groups_of_different_size_has_a_note(self):
        columns = self.runs()
        used = (columns["run"] < 40) | (columns["run"] >= 50) | (np.arange(3000) % 50 < 20)  # 10 runs of 20 rows beside 50 of 50
        columns = {name: v[used] for name, v in columns.items()}
        inside = (columns["run"] >= 40) & (columns["run"] < 50)
        columns.update(part=np.where(inside, "test", "train"), x=columns["x"] + 2.0 * inside)
        report = self.check(columns, "--group-column", "run", "--split-column", "part", "--ignore-columns", "file,process", code=1)
        self.assertIn("2.5 times as many rows", report["findings"][0]["note"])

    def test_clean_samples_pass(self):
        rng = np.random.default_rng(4)
        columns = self.runs()
        pairs, mixed = np.arange(3000) // 2, np.where(columns["run"] < 40, columns["run"] % 2, columns["label"])
        twins = {**columns, "run": pairs, "x": rng.normal(size=1500)[pairs], "y": rng.normal(size=3000), "part": np.where(pairs % 3, "train", "test")}
        split = ("--group-column", "run", "--split-column", "part")
        for name, table, more, answer in (("groups of two rows", twins, (*split, "--ignore-columns", "file,process"), {}),
                                  ("groups of one class and mixed", {**columns, "label": mixed}, (*split, "--ignore-columns", "file,process"), {}),
                                  ("one file per process", {**columns, "x": columns["x"] + 5 * mixed, "file": columns["file"], "process": columns["file"]},
                                   (*split, "--source-column", "file", "--process-column", "process"),
                                   {"code": 3, "not_run": ["one-source-per-process"]})):  # nothing to compare is no finding, but no pass either
            with self.subTest(name):
                self.assertEqual(self.check(table, *more, **answer)["findings"], [])


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class CorrectionTests(InFolder):
    def test_the_result_is_that_of_a_direct_call(self):
        """WP-Q: conditions and corrected features of the judged half, weights and groups, cut here from the files that the tool wrote."""
        from tests.skills.hep_ml.test_correct_inputs import Workspace
        rows, columns = 6000, ("energy", "angle", "width", "depth")
        for classifier, groups in (("logistic", 60), ("bdt", None)):
            with self.subTest(classifier), tempfile.TemporaryDirectory() as folder:
                work = Workspace(folder, rows=rows, classifier=classifier, match_conditions=False, weight_column="w",
                                 **({"group_column": "run"} if groups else {}))
                rng = np.random.default_rng(3)
                for table in work.tables.values():
                    table.update(w=rng.uniform(0.5, 1.5, rows), **({"run": rng.permutation(np.arange(rows) % groups)} if groups else {}))
                work.save().fit("--apply", work.folder / "control_events.npz")
                config = correct_inputs.check_config(work.config)[0]
                tables = [work.tables["control_events"], work.tables["control_target"]]
                with np.load(work.folder / "out/control_events.corrected.npz") as written:
                    corrected = {c: written[c] for c in columns}
                record = work.report()["control"]
                for values, found in ((corrected, record["split_test"]), (tables[0], record["before_correction"]["split_test"])):
                    samples = []
                    for number, (table, features) in enumerate(((tables[0], values), (tables[1], tables[1]))):
                        names = table["run"] if groups else np.arange(rows)
                        judged = ~correct_inputs.halves({"g": names}, correct_inputs.random_numbers(config["seed"], "halves", number))
                        samples += [np.column_stack([features[c] for c in columns])[judged], table["w"][judged], names[judged] if groups else None]
                    expected = split_test(*samples, alpha=1 - config["confidence_level"], seed=config["seed"], classifier=classifier, same_group_kind=True)
                    self.assertEqual(expected["status"], "ok", expected)
                    self.assertEqual(found, {**json.loads(json.dumps(expected)), "same_group_kind": True if groups else None})


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class FormsOfOneTable(InFolder):
    """train_bdt.py and apply_bdt.py on a folder, on short names of leaves and on fields with a dot, against the plain table."""

    CONFIG = {"label": "label", "weight": "w", "event_number": "event", "id": "event", "folds": 2, "backend": "xgboost", "objective": "auc",
              "hyperparameters": {"max_depth": [2], "learning_rate": [0.3], "n_estimators": [8]}}

    def table(self, seed, rows=600, first=0):
        rng = np.random.default_rng(seed)
        label = rng.integers(0, 2, rows)
        return {"pt": rng.normal(size=rows) + label, "jet.pt": rng.exponential(size=rows) + 0.5 * label, "label": label,
                "w": rng.uniform(0.5, 1.5, rows), "event": np.arange(first, first + rows)}

    def chain(self, name, write, features=("pt", "jet.pt"), **config):
        """(scores.csv of the training, scored new sample) of one form of the tables."""
        import apply_bdt
        import train_bdt
        paths = [write(f"{name}_{part}", table) for part, table in (("train", self.table(1)), ("sample", self.table(2, 400, 5000)))]
        (self.folder / "bdt.json").write_text(json.dumps({**self.CONFIG, "features": list(features), **config}))
        out, scored = self.folder / f"{name}_run", self.folder / f"{name}.csv"
        self.run_tool(train_bdt, "--data", paths[0], "--config", self.folder / "bdt.json", "--negative-weights", "reject", "--out-dir", out)
        report = self.run_tool(apply_bdt, "--run-summary", out / "run_summary.json", "--events", paths[1], "--sample-kind", "simulation",
                               "--keep-columns", ",".join(features), "--out", scored, *(["--tree", config["tree"]] if "tree" in config else []))
        self.report, self.paths = report, paths
        return (out / "scores.csv").read_text(), scored.read_text(), report["missing_rates"], report["domain"]

    def test_a_sentinel_in_another_precision(self):
        """The training declares -999.1 or its float32 value; the sample stores the other one. Scores: those of a sample with NaN."""
        single = float(np.float32(-999.1))

        def gaps(value):
            def write(name, table):
                here = declared if name.endswith("train") else value
                return self.plain(name, {**table, "pt": np.where(np.arange(len(table["pt"])) % 7 == 0, here, table["pt"])})
            return write
        for number, (declared, stored) in enumerate(((-999.1, single), (single, -999.1))):
            with self.subTest(declared=declared):
                expected = self.chain(f"nan{number}", gaps(np.nan), missing_values={"pt": declared})
                self.assertEqual([w for w in self.report["warnings"] if "single precision" in w], [])
                found = self.chain(f"other{number}", gaps(stored), missing_values={"pt": declared})
                self.assertEqual([line.split(",")[:5] for line in found[1].splitlines()],
                                 [line.split(",")[:5] for line in expected[1].splitlines()])
                self.assertEqual((found[0], found[2:]), (expected[0], expected[2:]))
                self.assertEqual(sum("in single precision" in w for w in self.report["warnings"]), 1, self.report["warnings"])

    def plain(self, name, table):
        np.savez(self.folder / f"{name}.npz", **table)
        return self.folder / f"{name}.npz"

    @unittest.skipUnless(HAS_PARQUET, "pyarrow not installed")
    def test_a_folder(self):
        import apply_bdt
        import pyarrow as pa
        import pyarrow.parquet as parquet

        def parts(name, table):
            for number, rows in enumerate(np.array_split(np.arange(len(table["event"])), 3)):
                (self.folder / f"{name}.parquet/part={number}").mkdir(parents=True)
                parquet.write_table(pa.table({k: v[rows] for k, v in table.items()}), self.folder / f"{name}.parquet/part={number}/events.parquet")
            return self.folder / f"{name}.parquet"
        expected = self.chain("plain", self.plain)
        self.assertEqual(self.chain("folder", parts), expected)
        folder, digest = self.paths[1], self.report["inputs"]["events"]["sha256"]
        self.assertEqual(digest, apply_bdt.table_digest(folder))
        (folder / "part=1/events.parquet").rename(folder / "part=1/renamed.parquet")
        self.assertNotEqual(digest, apply_bdt.table_digest(folder))
        (folder / "part=1/_SUCCESS").write_text("")
        self.assertEqual(len(apply_bdt.table_files(folder)), 3)
        (self.folder / "elsewhere").mkdir()  # pyarrow follows links, so what lies behind them belongs to the table
        (folder / "part=1/renamed.parquet").rename(self.folder / "elsewhere/events.parquet")
        (folder / "part=1/_SUCCESS").unlink()
        (folder / "part=1").rmdir()
        (folder / "part=1").symlink_to(self.folder / "elsewhere")
        self.assertEqual(digest, apply_bdt.table_digest(folder))
        state = apply_bdt.table_state(folder)
        parquet.write_table(pa.table({k: v[:5] for k, v in self.table(3).items()}), self.folder / "elsewhere/events.parquet")
        self.assertNotEqual(digest, apply_bdt.table_digest(folder))
        self.assertNotEqual(state, apply_bdt.table_state(folder))
        options = ("--run-summary", self.folder / "folder_run/run_summary.json", "--sample-kind", "simulation")
        for place in (folder / "s.csv", folder / "part=1/s.csv", folder / "part=2/s.csv", self.folder / "elsewhere/s.csv"):
            self.assertIn("lies in the folder", self.run_tool(apply_bdt, *options, "--events", folder, "--out", place, code=2)["error"])
        (self.folder / "other").mkdir()
        self.assertIn("no such file", self.run_tool(apply_bdt, *options, "--events", self.folder / "other", "--out", self.folder / "s.csv", code=2)["error"])

    @unittest.skipUnless(HAS_PARQUET, "pyarrow not installed")
    def test_a_folder_that_changes_during_the_run(self):
        """A part that is replaced between the two passes is noticed, like a changed file."""
        import apply_bdt
        import pyarrow as pa
        import pyarrow.parquet as parquet

        def one_part(name, table):
            (self.folder / f"{name}.parquet").mkdir(exist_ok=True)
            parquet.write_table(pa.table(table), self.folder / f"{name}.parquet/a.parquet")
            return self.folder / f"{name}.parquet"
        self.chain("folder", one_part)
        made, scorer = self.table(9, 400, 5000), apply_bdt.Scorer

        def change(*arguments):
            one_part("folder_sample", made)
            return scorer(*arguments)
        with unittest.mock.patch.object(apply_bdt, "Scorer", change):
            answer = self.run_tool(apply_bdt, "--run-summary", self.folder / "folder_run/run_summary.json", "--events", self.paths[1], "--sample-kind",
                                   "simulation", "--out", self.folder / "again.csv", code=2)
        self.assertIn("changed while it was read", answer["error"])
        self.assertFalse((self.folder / "again.csv").exists())

    @unittest.skipUnless(HAS_ROOT, "uproot not installed")
    def test_fields_with_a_dot(self):
        import uproot

        def fields(name, table):
            with uproot.recreate(self.folder / f"{name}.root") as out:
                out.mkrntuple("events", table)
            return self.folder / f"{name}.root"
        expected = self.chain("plain", self.plain)
        self.assertEqual(self.chain("fields", fields, tree="events"), expected)
        self.assertEqual([w for w in self.report["warnings"] if "added to the RNTuple" in w], [])
        import apply_bdt
        with unittest.mock.patch.object(apply_bdt.table_reader, "late_fields", side_effect=lambda path, tree, names: [n for n in names if n == "jet.pt"][:1]):
            report = self.run_tool(apply_bdt, "--run-summary", self.folder / "fields_run/run_summary.json", "--events", self.paths[1], "--tree", "events",
                                   "--sample-kind", "simulation", "--out", self.folder / "late.csv")
        self.assertEqual(sum("field(s) ['jet.pt'] were added to the RNTuple" in w for w in report["warnings"]), 1, report["warnings"])

    @unittest.skipUnless(HAS_ROOT, "uproot not installed")
    def test_a_branch_made_after_the_first_events_is_refused(self):
        """By both tools. The file of ROOT 6 has 60 events; the branch late has 20 entries, those of the last events."""
        import apply_bdt
        import train_bdt
        from tests.skills.hep_ml.test_apply_bdt import make_run
        source, x = self.folder / "late.root", np.random.default_rng(1).normal(size=(300, 2))
        source.write_bytes(base64.b64decode((checks.FIXTURES.parent / "late_branch.root.b64").read_text()))
        run, _ = make_run(self.folder / "run", x, np.arange(300) % 3 // 2, [str(1000 + i) for i in range(300)], [i % 2 for i in range(300)],
                          method="event number mod 2", key_columns=["event"], key_forms=["integer"], features=("f0", "late"))
        (self.folder / "bdt.json").write_text(json.dumps({**self.CONFIG, "features": ["f0", "late"], "tree": "twenty"}))
        for tool, arguments in ((apply_bdt, ("--run-summary", run, "--events", source, "--tree", "twenty", "--sample-kind", "simulation", "--out", self.folder / "s.csv")),
                                (train_bdt, ("--data", source, "--config", self.folder / "bdt.json", "--negative-weights", "reject", "--out-dir", self.folder / "out"))):
            self.assertRegex(self.run_tool(tool, *arguments, code=2)["error"], "(?s)number of rows.*'late'")

    def test_short_names_of_keys(self):
        """A name that only a check could use is left out when it is ambiguous; one that the call needs is refused."""
        import apply_bdt
        header, call = ["vec/evt", "a/id", "b/id", "pt"], SimpleNamespace(keep_columns="", id_column=None)
        run = SimpleNamespace(features=["pt"], group_columns=[], key_columns=["evt", "none"], id_name="id")
        self.assertEqual(apply_bdt.with_short_names(Path("x.root"), header, run, call), [*header, "evt"])
        self.assertEqual(apply_bdt.with_short_names(Path("x.csv"), header, run, call), header)
        call.id_column = "id"
        with self.assertRaisesRegex(apply_bdt.table_reader.TableError, "ambiguous"):
            apply_bdt.with_short_names(Path("x.root"), header, run, call)

    @unittest.skipUnless(HAS_ROOT, "uproot not installed")
    def test_short_names_of_leaves(self):
        """The file has the branches vec/pt, vec/eta, jet./jet.pt, y and evt; expected: the same values as a plain table with the short names."""
        import uproot
        source = self.folder / "split.root"
        source.write_bytes(base64.b64decode((checks.FIXTURES.parent / "split_branches.root.b64").read_text()))
        with uproot.open(source) as file:
            values = {short: file["one"][leaf].array(library="np") for short, leaf in (("pt", "vec/pt"), ("jet.pt", "jet./jet.pt"), ("y", "y"), ("evt", "evt"))}
            leaves = {**values, "w": file["one/w"].array(library="np")}
        config = {"label": "y", "weight": "w", "event_number": "evt", "id": "evt", "folds": 3}
        self.assertEqual(self.chain("leaves", lambda name, table: source, tree="one", **config),
                         self.chain("plain", lambda name, table: self.plain(name, leaves), **config))


if __name__ == "__main__":
    unittest.main()
