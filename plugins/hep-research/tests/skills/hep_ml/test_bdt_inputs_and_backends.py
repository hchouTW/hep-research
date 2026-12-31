"""BDT trainer: reading, wrong configurations, files of a failed run, matrices, the kept models and the TreeSHAP subsample (lane F2).

Expected values come from the arrays of the test, from an enumeration, or from XGBoost called directly. All data are SYNTHETIC."""
import base64
import contextlib
import csv
import importlib.util
import io
import itertools
import json
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for folder in (ROOT, ROOT / "skills/hep-ml/assets", ROOT / "skills/hep-ml/scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
import bdt_backends  # noqa: E402
import bdt_inputs  # noqa: E402
import train_bdt  # noqa: E402

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_XGB = HAS_NUMPY and importlib.util.find_spec("xgboost") is not None
HAS_SKLEARN = HAS_NUMPY and importlib.util.find_spec("sklearn") is not None
HAS_PARQUET = HAS_NUMPY and importlib.util.find_spec("pyarrow") is not None
HAS_ROOT = HAS_NUMPY and importlib.util.find_spec("uproot") is not None and importlib.util.find_spec("awkward") is not None
if HAS_NUMPY:
    import numpy as np

CONFIG = {"features": ["f0", "f1", "f2"], "label": "label", "weight": "w", "event_number": "event", "folds": 2, "backend": "xgboost",
          "objective": "auc", "hyperparameters": {"max_depth": [2], "learning_rate": [0.3], "n_estimators": [8]}}


def events(n=400, seed=1):
    rng = np.random.default_rng(seed)
    label = (rng.random(n) < 0.5).astype(int)
    table = {f"f{j}": rng.normal(size=n) + label / (j + 1) for j in range(3)}
    return {**table, "label": label, "w": rng.uniform(0.5, 1.5, n), "event": np.arange(n), "mass": rng.gamma(4.0, 20.0, n)}


def write_table(path, table):
    if path.suffix == ".npz":
        np.savez(path, **table)
    elif path.suffix == ".csv":
        rows = zip(*(np.asarray(v).tolist() for v in table.values()))
        path.write_text(",".join(table) + "\n" + "".join(",".join(map(str, r)) + "\n" for r in rows), encoding="utf-8")
    elif path.suffix == ".root":
        import uproot
        with uproot.recreate(path) as out:
            out["events"] = table
    else:
        import pyarrow as pa
        import pyarrow.parquet as parquet
        parquet.write_table(pa.table(table), path)


def split_branches(path):
    """A file of ROOT 6 with split objects: trees one (vec, jet.), two (vec, mu) and top (vec and a leaf pt); every object has pt and eta."""
    path.write_bytes(base64.b64decode((ROOT / "tests/skills/hep_ml/fixtures/split_branches.root.b64").read_text()))


class InFolder(unittest.TestCase):
    def setUp(self):
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        self.folder = Path(top.name)

    def read(self, table, suffix=".npz", **config):
        """The state after the stage read_events."""
        path = self.folder / f"events{suffix}"
        write_table(path, table)
        cfg = {**bdt_inputs.collect_defaults(train_bdt.MODULES), **CONFIG, "tree": "events", **config}
        state = {"np": np, "cfg": cfg, "modules": train_bdt.MODULES}
        bdt_inputs.read_events(types.SimpleNamespace(data=str(path)), state)
        return state

    def train(self, table, out="out", policy="abs-train-signed-eval", suffix=".npz", **config):
        """(exit code, stdout, output folder)"""
        if table is not None:
            write_table(self.folder / f"events{suffix}", table)
        (self.folder / "bdt.json").write_text(json.dumps({**CONFIG, **config}))
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(io.StringIO()):
            code = train_bdt.main(["--data", str(self.folder / f"events{suffix}"), "--config", str(self.folder / "bdt.json"),
                                   "--negative-weights", policy, "--out-dir", str(self.folder / out)])
        return code, json.loads(text.getvalue()), self.folder / out


def suffixes():
    return [".npz", ".csv", *([".parquet"] if HAS_PARQUET else []), *([".root"] if HAS_ROOT else [])]


# ---------------------------------------------------------------- reading

@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class Reading(InFolder):
    def test_every_value_arrives_whatever_the_format_and_the_chunk(self):
        """NaN, infinity, negative zero, the smallest number, whole numbers above 2^53; and only needed columns are kept."""
        table = events(50)
        table["f0"][:5] = [np.nan, np.inf, -np.inf, -0.0, 5e-324]
        table["f1"] = 2 ** 53 + 1 + 2 * np.arange(50)
        table["event"] = 2 ** 60 + np.arange(50)
        expected = np.column_stack([table["f0"], [float(int(v)) for v in table["f1"]], table["f2"]])
        for suffix, rows in itertools.product(suffixes(), (7, 25, 50, 1000)):
            with self.subTest(suffix=suffix, rows=rows), unittest.mock.patch.object(bdt_inputs, "CHUNK_ROWS", rows):
                state = self.read(table, suffix, id="event", mass_column="mass")
                self.assertEqual(state["x"].tobytes(), expected.tobytes())
                self.assertEqual(state["x"].dtype, np.float64)
                for name, column in (("w", "w"), ("mass", "mass"), ("y", "label")):
                    self.assertEqual(state[name].tolist(), table[column].astype(float).tolist())
                self.assertEqual(state["ids"], [str(2 ** 60 + i) for i in range(50)])
                self.assertEqual([int(v) for v in state["columns"]["event"]], table["event"].tolist())
                self.assertEqual(set(state["columns"]), {"event", "label", "w", "mass"})

    def test_the_table_is_not_held_twice(self):
        chunks = [{"f0": np.arange(3.0)}, {"f0": np.arange(3.0, 5.0)}]
        self.assertEqual(bdt_inputs.feature_matrix(np, chunks, ["f0"], 5).tolist(), [[0.0], [1.0], [2.0], [3.0], [4.0]])
        self.assertEqual(chunks, [{}, {}])

    def test_a_sentinel_may_stand_in_single_precision(self):
        table, single = events(50), float(np.float32(-999.9))
        table["f1"][:5] = [-999.9, single, np.nan, -999.8, np.nextafter(single, 0)]
        for declared, stored in ((-999.9, single), (single, -999.9)):  # the second one was declared as a float32 column shows it
            state = self.read(table, missing_values={"f1": declared})
            self.assertEqual(np.argwhere(np.isnan(state["x"])).tolist(), [[0, 1], [1, 1], [2, 1]])
            self.assertEqual(state["rounded_sentinels"], {"f1": {"declared": declared, "stored": stored, "rows": 1}})
        self.assertEqual(self.read(table, missing_values={"f1": -5})["rounded_sentinels"], {})

    def test_the_forms_of_a_sentinel_are_those_of_the_network_tools(self):
        """One function for both sides. Numbers that single precision cannot hold have one form: there 0 is a value."""
        import training_data
        self.assertIs(training_data.is_sentinel, bdt_inputs.table_reader.is_sentinel)
        for value in (-999, -999.0, 0, 0.1, 1e-3, 99999999, 2 ** 30, -999.9, "-7", 1e300, 1e-50):
            forms = bdt_inputs.table_reader.sentinel_forms(value)
            with self.subTest(value), np.errstate(over="ignore"):
                self.assertEqual(forms[0], float(value))
                self.assertEqual(set(forms), {float(value)} if value in (1e300, 1e-50) else {float(value), float(np.float32(float(value)))})
        self.assertEqual(bdt_inputs.table_reader.sentinel_forms(float(np.float32(-999.1))), [float(np.float32(-999.1)), -999.1])

    def test_numbers_as_text(self):
        table = events(50)
        texts = {name: np.array([repr(v) for v in table[name].tolist()]) for name in ("f0", "f1", "w", "mass")}
        texts["f0"][3] = "nan"
        table["f0"][3] = np.nan
        for suffix in suffixes()[:3]:
            state = self.read({**table, **texts}, suffix, mass_column="mass")
            with self.subTest(suffix):
                self.assertEqual(state["x"].tobytes(), np.column_stack([table[f] for f in CONFIG["features"]]).tobytes())
                self.assertEqual(state["w"].tolist(), table["w"].tolist())

    def test_a_column_with_two_uses(self):
        table = events(50)
        state = self.read(table, features=["f0", "event", "w", "f0"], mass_column="f1", missing_values={"event": 7})
        expected = np.column_stack([table["f0"], table["event"], table["w"], table["f0"]])
        expected[7, 1] = np.nan
        self.assertEqual(state["x"].tobytes(), expected.tobytes())
        self.assertEqual(state["columns"]["event"].tolist(), list(range(50)))  # the key keeps the sentinel
        self.assertEqual((state["w"].tolist(), state["mass"].tolist()), (table["w"].tolist(), table["f1"].tolist()))

    def test_the_value_or_the_text_of_a_label_decides(self):
        labels = [1, 1.0, True, "1", " 1.0 ", "1.00", "01", 0.0, -0.0, "0", 2, 1.5, "sig", 2 ** 53 + 1]
        one = [1.0] * 7 + [0.0] * 7
        for signal in (1, 1.0, True, "1", "1.0", "01"):
            self.assertEqual(bdt_inputs.class_labels(np, labels, signal).tolist(), one, signal)
        self.assertEqual(bdt_inputs.class_labels(np, labels, 0).tolist(), [0.0] * 7 + [1.0] * 3 + [0.0] * 4)
        self.assertEqual(bdt_inputs.class_labels(np, labels, 2 ** 53).tolist(), [0.0] * 14)
        self.assertEqual(bdt_inputs.class_labels(np, ["10", 10, "1_0"], "1_0").tolist(), [0.0, 0.0, 1.0])  # not 10, as Python reads it
        self.assertEqual(bdt_inputs.class_labels(np, np.array([0.0, -0.0, 1.0]), 0).tolist(), [1.0, 1.0, 0.0])

    def test_columns_that_are_no_single_numbers_are_refused(self):
        table = events(50)
        wide = np.column_stack([table["f1"]] * 2)
        for change, words in (({"f1": wide}, "more than one value"), ({"f1": wide[:, :1]}, "more than one value"), ({"f1": table["f1"][:-1]}, "49 rows"),
                              ({"f1": np.append(table["f1"], 1.0)}, "51 rows"), ({"f1": table["f1"] + 1j}, "f1"), ({"f1": np.float64(3)}, "f1")):
            with self.subTest(words), self.assertRaisesRegex(bdt_inputs.InputError, words):
                self.read({**table, **change})

    @unittest.skipUnless(HAS_PARQUET, "pyarrow not installed")
    def test_nulls_and_dictionaries_in_parquet(self):
        import pyarrow as pa
        table, gaps = events(50), np.arange(50) % 7 == 0

        def with_nulls(name):
            return {**table, name: pa.array(table[name], mask=gaps)}
        self.assertEqual(np.isnan(self.read(with_nulls("f1"), ".parquet")["x"]).tolist(), [[False, g, False] for g in gaps.tolist()])
        for name, words in (("w", "non-finite"), ("label", "null"), ("event", "null"), ("mass", "null")):
            with self.subTest(name), self.assertRaisesRegex(bdt_inputs.InputError, words):
                self.read(with_nulls(name), ".parquet", mass_column="mass")
        rounded = np.round(table["f1"], 1)
        coded = {**table, "f1": pa.array(rounded).dictionary_encode(), "event": pa.array([f"0{i}" for i in range(50)]).dictionary_encode()}
        state = self.read(coded, ".parquet")
        self.assertEqual((state["x"][:, 1].tolist(), state["columns"]["event"][9]), (rounded.tolist(), "09"))

    def test_bytes_keep_their_names_and_are_announced(self):
        """The names b'...' decide the folds, as before; the other tools read text."""
        table = events(50)
        texts = [b"%d" % i for i in range(50)]
        for suffix in [".npz", *([".parquet"] if HAS_PARQUET else [])]:  # uproot writes no column of bytes
            state = self.read({**table, "event": np.array(texts) if suffix == ".npz" else texts}, suffix, id="event")
            with self.subTest(suffix):
                self.assertEqual((state["columns"]["event"], state["ids"][3]), (texts, "b'3'"))
                self.assertRegex(state["warnings"][0], r"\['event'\] hold bytes")
        self.assertEqual(self.read(table)["warnings"], [])

    def test_columns_that_no_one_needs_do_not_stop_a_run(self):
        table, n = events(50), 50
        expected = np.column_stack([table[f] for f in CONFIG["features"]]).tolist()

        def line_change(change):
            write_table(self.folder / "plain.csv", {**table, "note": np.array(["x"] * n), "more": np.arange(n)})
            lines = (self.folder / "plain.csv").read_text().split("\n")
            return "\n".join(change(lines))
        for name, change in {"blank lines": lambda r: [*r[:4], "", "", *r[4:]], "repeated name": lambda r: [r[0].replace("note", "more"), *r[1:]],
                             "loose quote": lambda r: [*r[:6], r[6].replace("x", '"x"y'), *r[7:]],
                             "comma at the end of rows": lambda r: [r[0], *(line + "," if line else line for line in r[1:])]}.items():
            (self.folder / "events.csv").write_text(line_change(change))
            with self.subTest(name), unittest.mock.patch(f"{__name__}.write_table"), unittest.mock.patch.object(bdt_inputs, "CHUNK_ROWS", 7):
                state = self.read(table, ".csv")
                self.assertEqual((state["x"].tolist(), [int(v) for v in state["columns"]["event"]]), (expected, list(range(n))))
        for name, change, words in (
                ("open quote", lambda r: [*r[:6], r[6].replace("x", '"x'), *r[7:]], "quote"),
                ("open quote closed later", lambda r: [*r[:6], r[6].replace("x", '"x'), r[7].replace("x", 'x"z'), *r[8:]], "quote|cells"),
                ("one comma at the end", lambda r: [*r[:6], r[6] + ",", *r[7:]], "row 6 has 10 cells"),
                ("one cell more", lambda r: [r[0], *(line + ",1" if line else line for line in r[1:])], "cells"),
                ("cut row", lambda r: [*r[:-2], r[-2].rpartition(",")[0]], "row 50 has 8 cells"),
                ("needed name twice", lambda r: [r[0].replace("note", "f1"), *r[1:]], "'f1'.* repeated"),
                ("no number", lambda r: ["", *r[:9], "x" + r[9], *r[10:]][1:], "column 'f0', row 9: 'x")):
            (self.folder / "events.csv").write_text(line_change(change))
            with self.subTest(name), unittest.mock.patch(f"{__name__}.write_table"), unittest.mock.patch.object(bdt_inputs, "CHUNK_ROWS", 7), \
                    self.assertRaisesRegex(bdt_inputs.InputError, words):
                self.read(table, ".csv")

    def test_dates_as_ids(self):
        table = {**events(50), "day": np.arange(50).astype("datetime64[D]")}
        self.assertEqual(self.read(table)["n"], 50)  # not needed
        self.assertEqual(self.read(table, id="day")["ids"][31], "1970-02-01")
        with self.assertRaisesRegex(bdt_inputs.InputError, "'day', row 1"):
            self.read(table, features=["f0", "day"])

    @unittest.skipUnless(HAS_PARQUET, "pyarrow not installed")
    def test_dates_and_decimals(self):
        import datetime
        import decimal

        import pyarrow as pa
        table = events(50)
        cents = np.round(100 * table["f1"]).astype(int)
        prices = [None if i == 4 else decimal.Decimal(int(c)) / 100 for i, c in enumerate(cents)]
        state = self.read({**table, "f1": pa.array(prices, pa.decimal128(12, 2)), "day": pa.array(np.arange(50).astype("datetime64[D]"))}, ".parquet", id="day")
        self.assertEqual(np.nan_to_num(state["x"][:, 1], nan=1e9).tolist(), [1e9 if i == 4 else c / 100 for i, c in enumerate(cents.tolist())])
        self.assertEqual(state["ids"][3], str(datetime.date(1970, 1, 4)))

    @unittest.skipUnless(HAS_PARQUET, "pyarrow not installed")
    def test_a_folder_of_parquet_parts_is_one_table(self):
        """The order and the hive partitions are those of pyarrow.parquet.read_table; parts may differ in the order of columns and in a type."""
        import pyarrow as pa
        import pyarrow.parquet as parquet
        table = {**events(60), "text": np.array([f"0{i}" for i in range(60)])}
        whole = pa.table(table)
        folder = self.folder / "events.parquet"
        for part, (year, start, stop) in {"part-10": (2021, 0, 13), "part-2": (2020, 13, 40), "part-3": (2021, 40, 60)}.items():
            (folder / f"year={year}").mkdir(parents=True, exist_ok=True)
            rows = whole.slice(start, stop - start)
            rows = rows.drop_columns("mass").append_column("mass", rows["mass"].cast("float32")).select(rows.column_names[::-1]) if part == "part-3" else rows
            parquet.write_table(rows, folder / f"year={year}/{part}.parquet", row_group_size=5)
        (folder / "_SUCCESS").write_text("")
        expected = parquet.read_table(folder).to_pydict()
        self.assertEqual(expected["event"][:28], [*range(13, 40), 0])
        for rows in (4, 1000):
            with unittest.mock.patch(f"{__name__}.write_table"), unittest.mock.patch.object(bdt_inputs, "CHUNK_ROWS", rows):
                state = self.read(None, ".parquet", features=["f0", "year", "f2"], event_number=["year", "event"], id="text", mass_column="mass")
            self.assertEqual(state["x"].tolist(), np.column_stack([expected[c] for c in ("f0", "year", "f2")]).tolist())
            self.assertEqual((state["ids"], state["mass"].tolist()), (expected["text"], expected["mass"]))
            self.assertEqual([list(map(int, state["columns"][c])) for c in ("year", "event")], [expected["year"], expected["event"]])
        (folder / "year=2020/part-2.parquet").write_bytes(b"PAR1 cut")
        with unittest.mock.patch(f"{__name__}.write_table"), self.assertRaisesRegex(bdt_inputs.InputError, "events.parquet"):
            self.read(None, ".parquet")

    @unittest.skipUnless(HAS_PARQUET, "pyarrow not installed")
    def test_a_part_that_lacks_a_needed_column_is_refused(self):
        """pyarrow fills the column with nulls. With one part per sample they tell the class. A null that a part holds itself is a missing value."""
        import pyarrow as pa
        import pyarrow.parquet as parquet
        table, folder = events(60), self.folder / "events.parquet"

        def read(parts, **config):
            for old in sorted(folder.rglob("*"), reverse=True):
                old.unlink() if old.is_file() else old.rmdir()
            for name, columns in parts.items():
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                parquet.write_table(pa.table(columns), folder / name)
            with unittest.mock.patch(f"{__name__}.write_table"):
                return self.read(None, ".parquet", **config)
        first, second = ({k: v[part] for k, v in table.items()} for part in (slice(0, 30), slice(30, 60)))

        def without(columns, name):
            return {k: v for k, v in columns.items() if k != name}
        for name in ("f2", "label", "w", "event", "mass", "run"):
            both = [{**part, "run": part["event"]} for part in (first, second)]
            with self.subTest(name), self.assertRaisesRegex(bdt_inputs.InputError, rf"b.parquet has no column\(s\) \['{name}'\]"):
                read({"a.parquet": both[0], "b.parquet": without(both[1], name)}, mass_column="mass", id="run")
        self.assertEqual(read({"a.parquet": first, "b.parquet": without(second, "mass")})["n"], 60)  # not needed
        self.assertEqual(read({"a.parquet": first, "b.parquet": {"other": np.zeros(0)}, "c.parquet": second})["n"], 60)  # no rows
        year = {"features": ["f0", "year"], "event_number": "event"}
        with self.assertRaisesRegex(bdt_inputs.InputError, r"b.parquet has no column\(s\) \['year'\]"):
            read({"year=1/a.parquet": first, "b.parquet": second}, **year)
        state = read({"year=1/a.parquet": first, "year=__HIVE_DEFAULT_PARTITION__/b.parquet": second}, **year)
        self.assertEqual(int(np.isnan(state["x"][:, 1]).sum()), 30)
        state = read({"a.parquet": first, "b.parquet": {**second, "f2": pa.nulls(30)}})
        self.assertEqual(int(np.isnan(state["x"][:, 2]).sum()), 30)

    @unittest.skipUnless(HAS_ROOT, "uproot not installed")
    def test_a_branch_made_after_the_first_events_is_refused(self):
        """Its values stand at row 0 although they belong to the last events: 1 or 20 of 60, in a file of ROOT 6."""
        source = Path(__file__).parent / "fixtures/late_branch.root.b64"
        (self.folder / "events.root").write_bytes(base64.b64decode(source.read_text()))
        for tree, features, rows in itertools.product(("one", "twenty"), (["f0", "late"], ["late", "f0"], ["f0"]), (7, 1000)):
            with self.subTest(tree=tree, features=features, rows=rows), unittest.mock.patch(f"{__name__}.write_table"), \
                    unittest.mock.patch.object(bdt_inputs, "CHUNK_ROWS", rows):
                if "late" in features:
                    with self.assertRaisesRegex(bdt_inputs.InputError, "differ in their number of rows.*'late'"):
                        self.read(None, ".root", tree=tree, features=features)
                else:
                    self.assertEqual(self.read(None, ".root", tree=tree, features=features)["n"], 60)

    def test_pieces_of_unequal_length_are_refused_by_the_other_way_too(self):
        parts = [{"f0": np.zeros(5), "late": np.zeros(5)}, {"f0": np.zeros(5), "late": np.zeros(1)}]
        with unittest.mock.patch.object(bdt_inputs, "_npz_parts", lambda *a: (["f0", "late"], parts)), \
                self.assertRaisesRegex(bdt_inputs.InputError, "'late': 1"):
            bdt_inputs.convertible_chunks(Path("x.npz"), ".npz", None, [], ["f0", "late"], [])

    @unittest.skipUnless(HAS_ROOT, "uproot not installed")
    def test_fields_that_an_rntuple_got_later(self):
        """uproot cannot write such a file; a stand-in has the records of the format: field 3 inside field 2, both late."""
        import table_reader
        import uproot
        field, column = (lambda name, parent: types.SimpleNamespace(field_name=name, parent_field_id=parent)), types.SimpleNamespace
        source = unittest.mock.MagicMock(classname="ROOT::RNTuple", field_records=[field("a", 0), field("b", 1), field("v", 2), field("_0", 2)],
                                         column_records=[column(field_id=0, first_element_index=0), column(field_id=1, first_element_index=9),
                                                         column(field_id=3, first_element_index=4)])
        with unittest.mock.patch.object(table_reader, "_root_tree", return_value=contextlib.nullcontext((source, []))):
            self.assertEqual(table_reader.late_fields(self.folder / "x.root", "t", ["a", "v", "b"]), ["v", "b"])
        with uproot.recreate(self.folder / "events.root") as out:
            out.mkrntuple("events", events(50))
        with unittest.mock.patch(f"{__name__}.write_table"):
            self.assertEqual(self.read(None, ".root")["warnings"], [])
            with unittest.mock.patch.object(table_reader, "late_fields", return_value=["f1"]):
                self.assertRegex(self.read(None, ".root")["warnings"][0], r"\['f1'\] were added to the RNTuple")

    def test_a_feature_that_chance_leaves_out_of_a_class_is_not_announced(self):
        """Filled in k of 2,000 events, whatever the class: the class without one should hold at least 5, else nothing is said."""
        y = np.arange(2000) % 4 == 0  # a quarter is signal
        for filled, count, warned in ((~y, 19, False), (~y, 20, True), (y, 6, False), (y, 7, True)):
            x = np.full((2000, 1), np.nan)
            x[np.flatnonzero(filled)[:count]] = 1.0
            found = bdt_inputs.missing_in_one_class(np, x, y.astype(float), ["rare"])
            with self.subTest(count=count):
                self.assertEqual(len(found), int(warned))
                self.assertIn(f"one in {count} events" if warned else "", "".join(found))

    def test_a_feature_that_one_class_never_has_is_announced(self):
        table = events(50)
        signal = table["label"] == 1
        for name, gone, words in (("background", ~signal, "in any background event"), ("signal", signal, "in any signal event"),
                                  ("nobody", np.ones(50, bool), None), ("one left", signal & (np.cumsum(signal) > 1), None)):
            state = self.read({**table, "f1": np.where(gone, np.nan, table["f1"])})
            with self.subTest(name):
                self.assertEqual(len(state["warnings"]), int(words is not None))
                self.assertRegex("".join(state["warnings"]), f"'f1'.*{words}" if words else "^$")
        table["f1"] = np.where(signal, -9.0, table["f1"])
        self.assertEqual(len(self.read(table, missing_values={"f1": -9})["warnings"]), 1)

    @unittest.skipUnless(HAS_ROOT, "uproot not installed")
    def test_leaves_of_split_branches(self):
        import uproot
        split_branches(self.folder / "events.root")
        with uproot.open(self.folder / "events.root") as source:
            values = {(tree, name): source[tree][name].array(library="np").tolist() for tree, name in (
                ("one", "vec/pt"), ("one", "vec/eta"), ("one", "jet./jet.pt"), ("two", "mu/pt"), ("top", "pt"), ("top", "vec/pt"), ("top", "vec/eta"))}

        def read(tree, *features):
            with unittest.mock.patch(f"{__name__}.write_table"):
                state = self.read(None, ".root", tree=tree, features=list(features), label="y", event_number="evt")
            return state["x"].T.tolist()
        for tree, features, leaves in (("one", ["pt", "eta", "jet.pt"], ["vec/pt", "vec/eta", "jet./jet.pt"]), ("one", ["vec/pt", "jet./jet.pt"], None),
                                       ("two", ["mu/pt"], None), ("top", ["pt", "eta", "vec/pt"], ["pt", "vec/eta", "vec/pt"])):
            with self.subTest(tree=tree, features=features):
                self.assertEqual(read(tree, *features), [values[tree, leaf] for leaf in leaves or features])
        with self.assertRaisesRegex(bdt_inputs.InputError, r"'pt' is ambiguous; write one of \['vec/pt', 'mu/pt'\]"):
            read("two", "pt")
        with self.assertRaisesRegex(bdt_inputs.InputError, "not in the data"):
            read("one", "t")

    @unittest.skipUnless(HAS_ROOT and HAS_XGB, "uproot or xgboost not installed")
    def test_the_configured_name_of_a_leaf_is_in_the_output(self):
        split_branches(self.folder / "events.root")
        code, out, folder = self.train(None, suffix=".root", tree="one", folds=3, features=["pt", "jet.pt"], label="y", event_number="evt")
        self.assertEqual((code, list(out["importance"]["gain"])), (0, ["pt", "jet.pt"]), out)
        self.assertEqual(json.loads((folder / "model_fold0.json").read_text())["learner"]["feature_names"], ["pt", "jet.pt"])

    @unittest.skipUnless(HAS_ROOT, "uproot not installed")
    def test_a_field_of_an_rntuple_with_a_dot(self):
        import uproot
        table = events(50)
        with uproot.recreate(self.folder / "events.root") as out:
            out.mkrntuple("events", {**table, "jet.pt": table["f1"] + 1, "[a]*": table["f2"]})
        for rows in (7, 1000):
            with unittest.mock.patch(f"{__name__}.write_table"), unittest.mock.patch.object(bdt_inputs, "CHUNK_ROWS", rows):
                state = self.read(None, ".root", features=["jet.pt", "f0", "[a]*"])
            self.assertEqual(state["x"].tolist(), np.column_stack([table["f1"] + 1, table["f0"], table["f2"]]).tolist())
            self.assertEqual(state["columns"]["event"].tolist(), list(range(50)))

    @unittest.skipUnless(HAS_PARQUET, "pyarrow not installed")
    def test_a_module_that_asks_for_a_column_gets_its_nulls(self):
        """A group without a value is a group of its own (bdt_folds): the null must arrive, also beside text and numbers."""
        import pyarrow as pa
        table = {**events(50), "cell": pa.array([None if i % 7 == 0 else i / 4 for i in range(50)])}
        module = types.SimpleNamespace(__name__="other", needed_columns=lambda cfg: ["cell"])
        with unittest.mock.patch.object(train_bdt, "MODULES", (*train_bdt.MODULES, module)), \
                unittest.mock.patch.object(bdt_inputs, "collect_defaults", lambda modules: {"task": "classification", "signal_label": 1, "missing_values": {},
                                                                                             "folds": 2}):
            state = self.read(table, ".parquet")
        self.assertEqual(state["columns"]["cell"], [None if i % 7 == 0 else i / 4 for i in range(50)])

    def test_a_run_does_not_write_over_its_inputs(self):
        table = events(60)
        out = self.folder / "out"
        for name, change, words in (
                ("the data", lambda: ("out/scores.csv", None), "--data .* is .*scores.csv"),
                ("the data by a link", lambda: ("events.csv", (out / "scores.csv").symlink_to(self.folder / "events.csv")), "--data .* is .*scores.csv"),
                ("the data by a second name", lambda: ("events.csv", (out / "model_fold0.json").hardlink_to(self.folder / "events.csv")), "--data .* is"),
                ("another file", lambda: ("events.csv", (out / "fold_manifest.json").symlink_to(self.folder / "other.json")), "is a link to .*other.json"),
                ("a new file", lambda: ("events.csv", (out / "split_report.json").symlink_to(self.folder / "absent.json")), "is a link to .*absent.json"),
                ("the configuration", lambda: ("events.csv", None), "--config .* is .*run_summary.json"),
                ("the manifest", lambda: ("events.csv", None), "fold_manifest .* is .*fold_manifest.json")):
            out.mkdir()
            (self.folder / "other.json").write_text("mine")
            for place in ("events.csv", "out/scores.csv") if name == "the data" else ("events.csv",):
                write_table(self.folder / place, table)
            place_of_events, _ = change()
            config = dict(CONFIG)
            if name == "the manifest":
                splits = {f"fold{k}": [str(i) for i in range(60) if i % 2 == k] for k in range(2)}
                (out / "fold_manifest.json").write_text(json.dumps({**splits, "groups": {str(i): str(i) for i in range(60)}}))
                config.update(id="event", fold_manifest=str(out / "fold_manifest.json"), fold_group_columns=["event"])
            place = out / "run_summary.json" if name == "the configuration" else self.folder / "bdt.json"
            place.write_text(json.dumps(config))
            before = {p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}
            text = io.StringIO()
            with self.subTest(name), contextlib.redirect_stdout(text), unittest.mock.patch.object(bdt_inputs, "read_events", side_effect=AssertionError):
                code = train_bdt.main(["--data", str(self.folder / place_of_events), "--config", str(place), "--negative-weights", "reject", "--out-dir", str(out)])
                self.assertEqual(code, 2)
                self.assertRegex(json.loads(text.getvalue())["error"], words)
                self.assertEqual({p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}, before)
            for path in out.iterdir():
                path.unlink()
            out.rmdir()
        folder = self.folder / "parts.parquet"
        folder.mkdir()
        for place in (folder, folder / "run"):
            with self.assertRaisesRegex(bdt_inputs.InputError, "parts of the table"):
                bdt_inputs.keep_inputs(types.SimpleNamespace(data=str(folder), config="bdt.json", out_dir=str(place)), {})

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_a_folder_with_the_name_of_a_result_is_refused(self):
        (self.folder / "out/scores.csv").mkdir(parents=True)
        code, answer, folder = self.train(events(50))
        self.assertEqual((code, [p.name for p in folder.iterdir()]), (2, ["scores.csv"]))
        self.assertIn("is a folder", answer["error"])
        (folder / "scores.csv").rename(folder / "old scores")
        self.assertNotIn("is a folder", self.train(events(50))[1].get("error", ""))

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_inputs_beside_the_results_and_a_second_run_are_fine(self):
        """Files of an earlier run are replaced as before; the inputs may lie in the output folder under other names."""
        for _ in range(2):
            write_table(self.folder / "events.npz", events())
            self.assertEqual(self.train(None, out=".")[0], 0)

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_a_class_whose_weights_cancel_leaves_no_files(self):
        """The refusal comes from the evaluation, after scores.csv, the manifest and the split report were written."""
        table = events()
        signal = np.flatnonzero(table["label"] == 1)
        table["w"][signal] = np.where(np.arange(len(signal)) % 2, 1.0, -1.0)
        table["w"][signal[-1]] *= len(signal) % 2 == 0
        with unittest.mock.patch.object(train_bdt.bdt_records, "write_scores", side_effect=train_bdt.bdt_records.write_scores) as written:
            code, out, folder = self.train(table)
        self.assertEqual((code, written.call_count, folder.exists()), (2, 1, False), out)
        self.assertIn("weight", out["error"])

    @unittest.skipUnless(HAS_SKLEARN or HAS_XGB, "neither xgboost nor sklearn: not installed")
    def test_damaged_and_absent_files_are_refused(self):
        for suffix in suffixes():
            (self.folder / f"events{suffix}").write_bytes(b"\x93\x00abc" * 50)
            for remove in (False, True):
                with self.subTest(suffix=suffix, remove=remove):
                    (self.folder / f"events{suffix}").unlink() if remove else None
                    code, out, folder = self.train(None, suffix=suffix, tree="events", backend="sklearn" if HAS_SKLEARN else "xgboost")
                    self.assertEqual((code, out["status"], folder.exists()), (2, "rejected", False))


# ---------------------------------------------------------------- configuration

class Configuration(InFolder):
    def load(self, **config):
        path = self.folder / "bdt.json"
        path.write_text(json.dumps({**CONFIG, **config}))
        return bdt_inputs.load_config(path, train_bdt.MODULES)

    def test_wrong_values_are_named(self):
        nan = float("nan")
        for key, value, words in (
                ("seed", nan, "seed holds NaN"), ("units", {"f0": [1, nan]}, r"units\.f0\.1 holds NaN"), ("missing_values", {"f0": nan}, "NaN"),
                ("hyperparameters", {"max_depth": [float("inf")]}, r"hyperparameters\.max_depth\.0"), ("seed", "x", "seed must be an integer"),
                ("seed", None, "seed"), ("n_threads", [1], "n_threads"), ("early_stopping_rounds", "x", "early_stopping_rounds"),
                ("missing_values", {"f0": "x"}, r"missing_values\.f0"), ("missing_values", [1], "missing_values"), ("asimov_scale", "x", "asimov_scale"),
                ("validation_fraction", "x", "config value"), ("label", ["label"], "label"), ("weight", "", "weight"), ("id", 3, "id"),
                ("mass_column", ["m"], "mass_column"), ("event_number", 3, "event_number"), ("event_number", [["event"]], "event_number"),
                ("importance_events", 999, "importance_events"), ("importance_events", "some", "importance_events"),
                ("importance_events", True, "importance_events"), ("importance_events", 500.0, "importance_events"),
                ("device", "gpu", "device"), ("device", "cuda:x", "device"), ("device", 0, "device")):
            with self.subTest(key=key, value=value), self.assertRaisesRegex(bdt_inputs.InputError, words):
                self.load(**{key: value})
        with self.assertRaisesRegex(bdt_inputs.InputError, "device applies to the xgboost"):
            self.load(device="cuda", backend="sklearn")
        self.load(comment=nan)
        (self.folder / "bdt.json").write_text(json.dumps(CONFIG)[:-1] + ', "seed": 1e999}')  # a number that json reads as infinity
        with self.assertRaisesRegex(bdt_inputs.InputError, "seed"):
            bdt_inputs.load_config(self.folder / "bdt.json", train_bdt.MODULES)

    def test_what_worked_before_is_taken(self):
        for config in ({"seed": "7", "n_threads": 2.0}, {"seed": -3}, {"missing_values": {"f0": "-999", "other": "x"}}, {"missing_values": []}, {"id": None}, {"units": None},
                       {"missing_values": ""}, {"importance_events": "all"}, {"importance_events": 1000}, {"device": "cuda:1"}, {"comment": [1]}):
            with self.subTest(config):
                cfg, used = self.load(**config)
                self.assertEqual({k: cfg[k] for k in config}, config)
                self.assertEqual({"importance_events", "device"} - set(config), {"importance_events", "device"} & set(used))


# ---------------------------------------------------------------- files of a run without a result

class FilesOfAFailedRun(InFolder):
    def fails(self, exc, out="new/run", write=("scores.csv", "notes.txt")):
        folder = self.folder / out
        with self.assertRaises(type(exc)), bdt_inputs.removes_new_files(folder, ("scores.csv", "model_*")):
            folder.mkdir(parents=True, exist_ok=True)
            for name in write:
                (folder / name).write_text("new")
            raise exc
        return folder

    def test_only_its_own_files_go(self):
        folder = self.folder / "run"
        folder.mkdir()
        (folder / "model_1").write_text("old")
        self.fails(bdt_inputs.InputError("x"), "run", ("scores.csv", "model_1", "model_2", "notes.txt"))
        self.assertEqual({p.name for p in folder.iterdir()}, {"model_1", "notes.txt"})

    def test_new_folders_go_when_they_are_empty(self):
        for exc in (KeyError("x"), bdt_inputs.Stop("failed", reason="x"), KeyboardInterrupt()):
            self.fails(exc, write=("scores.csv",))
            self.assertEqual(list(self.folder.iterdir()), [])
        self.fails(ValueError("x"))
        self.assertEqual([p.name for p in self.folder.rglob("*") if p.is_file()], ["notes.txt"])

    def test_a_folder_that_cannot_be_read_is_refused(self):
        with unittest.mock.patch.object(Path, "iterdir", side_effect=PermissionError("no")), self.assertRaisesRegex(bdt_inputs.InputError, "output folder"):
            with bdt_inputs.removes_new_files(self.folder, ("scores.csv",)):
                self.fail("the run must not start")

    def test_a_split_report_stays(self):
        folder = self.fails(bdt_inputs.Stop("incomplete", reason="x", split_report="here"))
        self.assertTrue((folder / "scores.csv").exists())

    def test_a_good_run_keeps_everything(self):
        with bdt_inputs.removes_new_files(self.folder / "run", ("scores.csv",)):
            (self.folder / "run").mkdir()
            (self.folder / "run/scores.csv").write_text("new")
        self.assertTrue((self.folder / "run/scores.csv").exists())


@unittest.skipUnless(HAS_XGB, "xgboost is not installed")
class Runs(InFolder):
    def test_a_refused_training_leaves_nothing(self):
        table = events()
        for config, code, words in (({"tree_method": "quick"}, 2, "xgboost backend refuses"), ({"hyperparameters": {"max_depth": ["x"]}}, 2, "refuses"),
                                    ({"features": ["f0", "f[1]"]}, 2, "refuses"), ({"hyperparameters": {"n_estimators": [0]}}, 1, "no split")):
            with self.subTest(config):
                found, out, folder = self.train({**table, "f[1]": table["f1"]}, **config)
                text = out.get("error") or out["reason"]
                self.assertEqual((found, folder.exists()), (code, False), out)
                self.assertIn(words, text)
                self.assertNotIn("/src/", text)

    def test_infinite_features_are_refused_before_training(self):
        """1e39 is infinite in single precision, also in an event of the validation part, which no model is fitted to."""
        for value, row in itertools.product((np.inf, -1e39), (0, 1, 2, 3, 4)):
            table = events()
            table["f1"][row] = value
            code, out, folder = self.train(table)
            self.assertEqual((code, folder.exists()), (2, False))
            self.assertIn("'f1' has 1 value(s)", out["error"])

    def test_no_gpu_ends_the_run_before_anything_is_written(self):
        """XGBoost itself would go on with the CPU."""
        class Booster:
            def save_config(self):
                return json.dumps({"learner": {"generic_param": {"device": found}}})
        import xgboost
        real, asked = xgboost.train, []

        def fake(params, matrix, *args, **more):
            if matrix.num_row() == 2:
                asked.append(params["device"])
                return Booster()
            asked.append(params.get("device"))
            return real({k: v for k, v in params.items() if k != "device"}, matrix, *args, **more)
        for wanted, found, good in (("cuda", "cpu", False), ("cuda:1", "cuda:0", False), ("cuda", "cuda:0", True), ("cuda:1", "cuda:1", True)):
            asked.clear()
            with self.subTest(wanted=wanted, found=found), unittest.mock.patch.object(xgboost, "train", fake):
                code, out, folder = self.train(events(), device=wanted)
                self.assertEqual((code, folder.exists()), (0, True) if good else (3, False))
                self.assertEqual(asked, [wanted] * (3 if good else 1))
                if good:
                    self.assertEqual(json.loads((folder / "run_summary.json").read_text())["environment"]["device"], wanted)
                    for path in folder.iterdir():
                        path.unlink()
                    folder.rmdir()
        code, _, folder = self.train(events())
        self.assertEqual((code, json.loads((folder / "run_summary.json").read_text())["environment"]["device"]), (0, "cpu"))


# ---------------------------------------------------------------- matrices and models

def state_for_training(n=700, **config):
    rng = np.random.default_rng(3)
    x = rng.normal(size=(n, 3))
    x[:, 1] = np.round(x[:, 1])
    x[rng.random((n, 3)) < 0.1] = np.nan
    y = (rng.random(n) < 1 / (1 + np.exp(-2 * np.nan_to_num(x[:, 0])))).astype(float)
    w, fold, drawn = rng.uniform(0.2, 2, n), np.arange(n) % 3, rng.random(n) < 0.3
    cfg = {**bdt_inputs.collect_defaults(train_bdt.MODULES), **CONFIG, **config}
    backend = (bdt_backends.Xgb if cfg["backend"] == "xgboost" else bdt_backends.SklearnBackend)(cfg, cfg["features"])
    return {"np": np, "cfg": cfg, "backend": backend, "x": x, "y": y, "w": w, "n": n, "n_folds": 3, "fold": fold, "regression": False,
            "validation_rows": [(fold != k) & drawn for k in range(3)], "used_in_training": np.ones(n, dtype=bool), "fold_weights": [w * (k + 1) for k in range(3)],
            "validation_usable": [True] * 3, "class_sums": [{"signal": 1e9, "background": 1e9}] * 3, "warnings": [], "out_dir": None, "weights": {}}


GRID = {"max_depth": [2, 6], "learning_rate": [0.05, 0.6], "n_estimators": [3, 25]}


@unittest.skipUnless(HAS_XGB, "xgboost is not installed")
class Matrices(unittest.TestCase):
    def direct(self, state, k, hp):
        """The model of one fold from XGBoost with a new DMatrix of the double-precision rows, and its scores."""
        import xgboost
        cfg, x = state["cfg"], state["x"]
        validation = state["validation_rows"][k]
        train = (state["fold"] != k) & ~validation

        def matrix(rows):
            return xgboost.DMatrix(x[rows], label=state["y"][rows], weight=state["fold_weights"][k][rows], missing=np.nan, feature_names=cfg["features"])
        more = {"evals": [(matrix(validation), "val")], "early_stopping_rounds": cfg["early_stopping_rounds"]} if cfg["early_stopping_rounds"] else {}
        booster = xgboost.train({"objective": "binary:logistic", "eval_metric": "logloss", "tree_method": cfg["tree_method"], "seed": cfg["seed"],
                                 "nthread": 1, "max_depth": hp["max_depth"], "eta": hp["learning_rate"], "subsample": hp.get("subsample", 1.0)},
                                matrix(train), hp["n_estimators"], verbose_eval=False, **more)
        rounds = booster.best_iteration + 1 if more else hp["n_estimators"]
        return booster, booster.predict(matrix(np.ones(len(x), dtype=bool)), iteration_range=(0, rounds))

    def test_models_of_the_whole_grid_equal_those_of_new_matrices(self):
        for config in ({}, {"early_stopping_rounds": 2}, {"tree_method": "approx"}, {"tree_method": "exact"}, {"seed": 5, "hyperparameters": {
                **GRID, "subsample": [0.6]}}):
            state = state_for_training(**{"hyperparameters": GRID, **config})
            fitted, fit = [], state["backend"].fit

            def keep(np_, prepared, hp):
                fitted.append((hp, fit(np_, prepared, hp)))
                return fitted[-1][1]
            state["backend"].fit = keep
            with unittest.mock.patch.object(bdt_backends, "BLOCK_ROWS", 97):
                bdt_backends.train_and_select(None, state)
                self.assertEqual(len(fitted), 24)
                for number, (hp, model) in enumerate(fitted):
                    booster, score = self.direct(state, number % 3, hp)
                    with self.subTest(config=config, number=number):
                        self.assertEqual(model["booster"].save_raw("json"), booster.save_raw("json"))
                        rows = np.arange(state["n"]) % 7 != 0
                        self.assertEqual(state["backend"].predict(np, model, state["x"], rows).tolist(), score[rows].astype(float).tolist())
            best = max(range(8), key=lambda i: (state["objective"][i], -i))
            self.assertEqual((state["selected"], [id(m) for m in state["models"]]), (best, [id(m) for _, m in fitted[3 * best:3 * best + 3]]))

    def test_one_matrix_per_fold_for_the_grid_and_none_kept_without_one(self):
        import weakref

        import xgboost
        alive, most, made = [], [0], xgboost.QuantileDMatrix
        for grid, count, together in ((GRID, 3, 3), (CONFIG["hyperparameters"], 3, 1)):
            state = state_for_training(hyperparameters=grid)
            alive.clear()
            most[0] = 0

            def counted(*args, **more):
                matrix = made(*args, **more)
                alive.append(weakref.ref(matrix))
                most[0] = max(most[0], sum(r() is not None for r in alive))
                return matrix
            with unittest.mock.patch.object(xgboost, "QuantileDMatrix", counted):
                bdt_backends.train_and_select(None, state)
            self.assertEqual((len(alive), most[0]), (count, together))

    def test_the_reason_of_an_error_has_no_path_and_no_time(self):
        text = "[12:48:36] /build/xgboost/src/data/data.cc:1161: Check failed: valid: Input data contains `inf`\nStack trace:\n  (0) /lib"
        self.assertEqual(bdt_backends.reason_of(ValueError(text)), "Check failed: valid: Input data contains `inf`")
        self.assertEqual((bdt_backends.reason_of(ValueError("a [b] c: d")), bdt_backends.reason_of(KeyError())), ("a [b] c: d", "KeyError"))

    def test_single_precision_is_that_of_the_values(self):
        x = np.array([[0.1, 1e-50], [2 ** 24 + 1, np.nan], [3.0, -0.0]])
        with unittest.mock.patch.object(bdt_backends, "BLOCK_ROWS", 1):
            part = bdt_backends.single_precision(np, x, np.array([True, True, False]))
        self.assertEqual((part.dtype, part.tobytes()), (np.float32, x[:2].astype(np.float32).tobytes()))


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class Selection(unittest.TestCase):
    def test_the_first_best_point_and_only_its_models_are_kept(self):
        import weakref
        nan = float("nan")
        for objectives, best in (([0.1, 0.5, 0.5, 0.2], 1), ([nan, 0.3, nan, 0.4], 3), ([0.7, nan, 0.6, 0.7], 0), ([nan, nan, -2.0, -3.0], 2)):
            class Model(dict):
                pass
            models, most = [], [0]

            class Backend:
                name, keeps_matrix = "test", False

                def prepare(self, *args):
                    return True

                def fit(self, np_, prepared, hp):
                    model = Model(point=hp["n_estimators"])
                    models.append(weakref.ref(model))
                    most[0] = max(most[0], sum(r() is not None for r in models))
                    return model

                def predict(self, np_, model, x, rows):
                    return model["point"]

                def has_split(self, model):
                    return True

                def minimum_class_weight(self, hp):
                    return 0.0
            state = {"np": np, "cfg": {"hyperparameters": {"n_estimators": [0, 1, 2, 3]}, "class_balancing": "none"}, "backend": Backend(), "x": None,
                     "y": None, "n_folds": 2, "fold": np.array([0, 1]), "validation_rows": [None, None], "used_in_training": True, "fold_weights": [None, None],
                     "validation_usable": [True, True], "class_sums": [{"signal": 1.0, "background": 1.0}] * 2, "regression": False, "warnings": []}
            parts = dict.fromkeys(("train", "early_stopping", "validation", "test"))
            with self.subTest(objectives), unittest.mock.patch.object(bdt_backends, "fold_parts", lambda state, k: parts), \
                    unittest.mock.patch.object(bdt_backends, "validation_objective", lambda state, k, point: objectives[point]):
                bdt_backends.train_and_select(None, state)
                self.assertEqual((state["selected"], [m["point"] for m in state["models"]]), (best, [best, best]))
                self.assertLessEqual(most[0], 4)


# ---------------------------------------------------------------- TreeSHAP on a subsample

@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class ErrorOfTheSubsample(unittest.TestCase):
    def test_mean_and_error_over_all_subsamples(self):
        """All 70 draws of 4 out of 8: the mean of the estimates is the mean of all, and the mean squared error of the draw is estimated without
        bias, also when the values come in groups."""
        values = np.array([1.0, 1.0, 1.0, 7.0, 7.0, 2.5, 0.0, 4.0])
        found = [[v[0] for v in bdt_backends.mean_of_subsample(np, values[list(c), None], 8)] for c in itertools.combinations(range(8), 4)]
        means, errors, _ = np.array(found).T
        self.assertAlmostEqual(means.mean(), values.mean(), places=12)
        self.assertAlmostEqual((errors ** 2).mean(), ((means - values.mean()) ** 2).mean(), places=12)

    def test_the_number_of_events_that_carry_the_variation(self):
        for size, count in ((1.0, 7), (30.0, 40)):
            flag = np.zeros((20_000, 1))
            flag[:count] = size
            mean, error, carriers = bdt_backends.mean_of_subsample(np, flag, 300_000)
            self.assertAlmostEqual(carriers[0] / count, 1, places=2)
            self.assertAlmostEqual(bdt_backends.mean_of_subsample(np, flag + 5, 300_000)[2][0], carriers[0], places=6)
            self.assertAlmostEqual(error[0] / (size * count ** 0.5 / 20_000 * (14 / 15) ** 0.5), 1, places=2)
        normal = np.random.default_rng(0).normal(size=(30_000, 1))
        self.assertAlmostEqual(bdt_backends.mean_of_subsample(np, normal, 60_000)[2][0] / 10_000, 1, delta=0.1)  # a normal distribution: m / 3
        self.assertEqual([v[0] for v in bdt_backends.mean_of_subsample(np, np.full((9, 1), 2.0), 20)], [2.0, 0.0, 0.0])

    @unittest.skipUnless(HAS_XGB, "xgboost is not installed")
    def test_no_error_is_given_when_few_events_carry_the_value(self):
        backend = bdt_backends.Xgb({"tree_method": "hist", "device": "cpu"}, ["wide", "rare", "never", "unused"])
        wide = np.random.default_rng(0).normal(size=(2000, 4))
        for drawn, stated in ((24, False), (26, True)):
            sizes = np.column_stack([np.linspace(0, 1, 2000), np.arange(2000) < drawn, np.full(2000, 0.1), np.zeros(2000)]).astype(float)
            found = backend.estimate(np, sizes, wide, 9000, {"wide", "rare", "never"})
            errors = found["tree_shap_standard_error"]
            with self.subTest(drawn):
                self.assertEqual({f: e is not None for f, e in errors.items()}, {"wide": True, "rare": stated, "never": False, "unused": True})
                self.assertEqual(errors["unused"], 0.0)
                self.assertAlmostEqual(found["tree_shap_carriers"]["rare"], drawn, delta=1)
                self.assertIn("No error is given for never:" if stated else "No error is given for rare, never:", found["more"])
        self.assertNotIn("No error", backend.estimate(np, sizes[:, [0, 0, 0, 3]], wide, 9000, {"wide", "rare", "never"})["more"])

    @unittest.skipUnless(HAS_XGB, "xgboost is not installed")
    def test_a_flag_that_the_draw_misses_has_no_error(self):
        """The TreeSHAP values of such a draw vary little and evenly, so they look precise."""
        backend = bdt_backends.Xgb({"tree_method": "hist", "device": "cpu"}, ["wide", "flag", "gap"])
        values = np.random.default_rng(0).normal(size=(2000, 3))
        for few, stated in ((0, False), (24, False), (25, True)):
            values[:, 1], values[:, 2] = np.arange(2000) < few, np.where(np.arange(2000) < few, 3.0, np.nan)
            self.assertEqual(bdt_backends.events_off_the_common_value(np, values), [1999, few, few])
            found = backend.estimate(np, np.random.default_rng(1).random((2000, 3)), values, 9000, {"wide", "flag", "gap"})
            self.assertEqual([e is not None for e in found["tree_shap_standard_error"].values()], [True, stated, stated])

    def test_the_draw_has_a_stream_of_its_own(self):
        rows = {seed: bdt_backends.explained_rows(np, 5000, {"importance_events": 1000, "seed": seed}) for seed in (0, 1, -3, "0")}
        self.assertEqual([int(r.sum()) for r in rows.values()], [1000] * 4)
        self.assertEqual(rows[0].tolist(), rows["0"].tolist())
        self.assertNotEqual(rows[0].tolist(), rows[1].tolist())
        plain = np.zeros(5000, dtype=bool)
        plain[np.random.default_rng(0).choice(5000, 1000, replace=False)] = True
        self.assertLess(int((plain & rows[0]).sum()), 300)  # 200 expected for independent draws, standard deviation 11
        self.assertIsNone(bdt_backends.explained_rows(np, 1000, {"importance_events": 1000, "seed": 0}))
        self.assertIsNone(bdt_backends.explained_rows(np, 5000, {"importance_events": "all", "seed": 0}))


@unittest.skipUnless(HAS_XGB, "xgboost is not installed")
class Importance(InFolder):
    def test_only_the_shap_values_depend_on_the_subsample(self):
        """Both signs of the weight. Every file and every other field are the same; the values are those of the explained events."""
        import xgboost
        table = events(3000)
        table["w"][::9] *= -1
        runs = {}
        for name, config in (("all", {"importance_events": "all"}), ("part", {"importance_events": 1200}), ("again", {"importance_events": 1200}), ("default", {})):
            code, out, folder = self.train(table, working_point_efficiencies=[0.5], hyperparameters=GRID, **config)
            self.assertEqual(code, 0, out)
            out.pop("defaults_used")
            runs[name] = (out.pop("importance"), out, {p.name: p.read_bytes() for p in folder.iterdir()})
        for name in ("part", "again", "default"):
            self.assertEqual(runs[name][1:], runs["all"][1:])
        whole, part = runs["all"][0], runs["part"][0]
        self.assertEqual((whole, part), (runs["default"][0], runs["again"][0]))
        self.assertEqual([part[k] for k in ("gain", "cover")], [whole[k] for k in ("gain", "cover")])
        self.assertEqual((whole["tree_shap_events"], whole["tree_shap_standard_error"]), (3000, None))
        self.assertEqual((part["tree_shap_events"], part["tree_shap_events_available"]), (1200, 3000))
        self.assertIn("1200 of 3000", part["note"])
        self.assertIn('"all"', part["note"])
        self.assertNotIn("subsample", whole["note"])
        x, chosen = np.column_stack([table[f] for f in CONFIG["features"]]), bdt_backends.explained_rows(np, 3000, {"importance_events": 1200, "seed": 0})
        sizes = np.empty((3000, 3))
        fold_models = [xgboost.Booster(model_file=str(self.folder / f"out/model_fold{k}.json")) for k in range(2)]
        for kind, name in itertools.product(("gain", "cover"), CONFIG["features"]):
            expected = sum(m.get_score(importance_type=kind).get(name, 0.0) for m in fold_models) / 2
            self.assertAlmostEqual(whole[kind][name] / expected, 1, places=5)
        for k in range(2):
            rows = table["event"] % 2 == k
            sizes[rows] = np.abs(fold_models[k].predict(xgboost.DMatrix(x[rows], feature_names=CONFIG["features"]), pred_contribs=True)[:, :3])
        for j, name in enumerate(CONFIG["features"]):
            used = sizes[chosen, j]
            self.assertAlmostEqual(whole["tree_shap_mean_abs"][name], sizes[:, j].mean(), places=6)
            self.assertAlmostEqual(part["tree_shap_mean_abs"][name], used.mean(), places=6)
            self.assertAlmostEqual(part["tree_shap_standard_error"][name], used.std(ddof=1) / 1200 ** 0.5 * (1 - 1200 / 3000) ** 0.5, places=6)


# ---------------------------------------------------------------- all lanes in one run (join JN-7)

JOIN_SENTINEL = -999.9
JOIN_FEATURES = ["f0", "gap", "f2"]
ONLY_EVALUATION = {"working_point_efficiencies": [0.5, 0.8], "working_point_bins": {"column": "period", "edges": [8388607.5, 8388608.5, 8388611.5]},
                   "training_sample_kind": "simulation", "mass_column": "mass"}


def join_sample(n=2400, seed=2):
    rng = np.random.default_rng(seed)
    label = rng.integers(0, 2, n)
    gap = np.where(rng.random(n) < 0.3, JOIN_SENTINEL, rng.normal(0.4 * label, 1)).astype(np.float32)
    return {"id": np.array([f"run{i // 40}-{i}" for i in range(n)]), "event": np.arange(n), "run": np.arange(n) // 40, "label": label,
            "w": np.where(rng.random(n) < 0.08, -0.4, 1.0) * rng.uniform(0.5, 1.5, n), "f0": rng.normal(0.8 * label, 1), "gap": gap,
            "f2": rng.exponential(1.0, n), "period": 8388608 + np.arange(n) // 40 % 4, "mass": rng.gamma(4.0, 20.0, n)}


def write_parts(table, folder, parts=3):
    import pyarrow as pa
    import pyarrow.parquet as parquet
    folder.mkdir()
    n = len(table["id"])
    for number in range(parts):
        rows = slice(number * n // parts, (number + 1) * n // parts)
        parquet.write_table(pa.table({k: v[rows] for k, v in table.items()}), folder / f"part-{number}.parquet")


@unittest.skipUnless(HAS_XGB, "xgboost not installed")
class AllLanesInOneRun(unittest.TestCase):
    """Bins (lane B1), grouped folds and resampling (B2), domain models (C2), and a folder of parts with sentinels in float32 (F2)."""

    @classmethod
    def setUpClass(cls):
        top = tempfile.TemporaryDirectory()
        cls.addClassCleanup(top.cleanup)
        cls.folder, cls.table = Path(top.name), join_sample()
        if HAS_PARQUET:
            write_parts(cls.table, cls.folder / "events.parquet")
        else:
            np.savez(cls.folder / "events.npz", **cls.table)
        with open(cls.folder / "names.csv", "w", newline="", encoding="utf-8") as out:
            csv.writer(out).writerows([["id", "run"], *zip(cls.table["id"], cls.table["run"])])
        done = subprocess.run([sys.executable, "-B", str(ROOT / "skills/hep-ml/scripts" / "make_grouped_splits.py"), str(cls.folder / "names.csv"), "--id-column", "id",
                               "--group-column", "run", "--mode", "hash", "--salt", "join", "--folds", "3", "--out", str(cls.folder / "folds.json")],
                              capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, done.stdout + done.stderr
        cls.config = {"features": JOIN_FEATURES, "label": "label", "weight": "w", "event_number": "event", "id": "id", "folds": 3,
                      "fold_manifest": str(cls.folder / "folds.json"), "missing_values": {"gap": JOIN_SENTINEL}, "resample_scale": "std",
                      "resample_missing": {"gap": {"fill": 0.0, "indicator_distance": 3}}, "backend": "xgboost", "objective": "auc",
                      "hyperparameters": {"max_depth": [2, 3], "learning_rate": [0.3], "n_estimators": [12]}}
        cls.out, cls.summary = cls.train("all", **ONLY_EVALUATION)

    @classmethod
    def train(cls, name, source=None, **config):
        source = source or ("events.parquet" if HAS_PARQUET else "events.npz")
        (cls.folder / f"{name}.json").write_text(json.dumps({**cls.config, **config}))
        done = subprocess.run([sys.executable, "-B", str(ROOT / "skills/hep-ml/scripts" / "train_bdt.py"), "--data", str(cls.folder / source), "--config",
                               str(cls.folder / f"{name}.json"), "--negative-weights", "resample", "--out-dir", str(cls.folder / name)],
                              capture_output=True, text=True, timeout=600)
        assert done.returncode == 0, done.stdout + done.stderr
        return json.loads(done.stdout), json.loads((cls.folder / name / "run_summary.json").read_text())

    def scores(self, name="all"):
        with open(self.folder / name / "scores.csv", newline="", encoding="utf-8") as rows:
            return list(csv.DictReader(rows))

    def test_the_scores_are_those_of_the_saved_models(self):
        import xgboost
        rows, splits = self.scores(), json.loads((self.folder / "folds.json").read_text())
        self.assertEqual([r["id"] for r in rows], self.table["id"].tolist())
        x = np.column_stack([self.table["f0"], np.where(self.table["gap"] == np.float32(JOIN_SENTINEL), np.nan, self.table["gap"]), self.table["f2"]])
        self.assertGreater(np.isnan(x).sum(), 500)
        for k in range(3):
            own = [i for i, r in enumerate(rows) if r["fold"] == str(k)]
            self.assertEqual({rows[i]["id"] for i in own}, set(splits[f"fold{k}"]))
            model = xgboost.Booster(model_file=str(self.folder / f"all/model_fold{k}.json"))
            expected = model.predict(xgboost.DMatrix(x[own].astype(np.float32), feature_names=JOIN_FEATURES))
            np.testing.assert_allclose([float(rows[i]["score"]) for i in own], expected, atol=1e-6, rtol=0)

    def test_what_only_evaluates_changes_no_score(self):
        self.train("plain", domain_events=0)
        for name in ("scores.csv", "fold_manifest.json", *(f"model_fold{k}.json" for k in range(3))):
            self.assertEqual((self.folder / "plain" / name).read_bytes(), (self.folder / "all" / name).read_bytes(), name)

    def test_the_form_of_the_table_changes_nothing(self):
        """One .npz with the sentinel as declared, against parts with the sentinel in single precision."""
        gap = self.table["gap"].astype(float)
        np.savez(self.folder / "whole.npz", **{**self.table, "gap": np.where(self.table["gap"] == np.float32(JOIN_SENTINEL), JOIN_SENTINEL, gap)})
        out, summary = self.train("whole", "whole.npz", **ONLY_EVALUATION)
        self.assertEqual((self.folder / "whole/scores.csv").read_bytes(), (self.folder / "all/scores.csv").read_bytes())
        self.assertEqual((out["model_hash"], out["working_points_per_bin"]), (self.out["model_hash"], self.out["working_points_per_bin"]))
        self.assertNotIn("rounded_sentinels", summary)
        self.assertEqual(self.summary["rounded_sentinels"]["gap"]["rows"], int((self.table["gap"] == np.float32(JOIN_SENTINEL)).sum()))

    def test_each_part_left_its_record(self):
        bins = self.out["working_points_per_bin"]
        self.assertEqual([b["signal"]["rows"] + b["background"]["rows"] for b in bins["bins"]], [600, 1800])  # 1 and 3 of the 4 periods
        self.assertEqual({tuple(m["missing_features"]) for m in self.summary["domain_models"]}, {(), ("gap",)})
        self.assertEqual(self.summary["missing_rates"]["gap"], float((self.table["gap"] == np.float32(JOIN_SENTINEL)).mean()))
        self.assertEqual(self.summary["fold_manifest"]["path"], str((self.folder / "folds.json").resolve()))
        self.assertEqual(self.summary["weights"]["negative_weight_treatment"], "resampled")
        self.assertTrue(self.summary["preprocessing"][0]["single_precision"])


if __name__ == "__main__":
    unittest.main()
