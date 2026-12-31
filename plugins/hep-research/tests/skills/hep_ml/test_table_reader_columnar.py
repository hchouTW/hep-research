"""Shared table reader (interface I1), Parquet and ROOT: ids and nulls as stored, lists, chunks, and what is refused."""
import base64
import datetime
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ASSETS = Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"
sys.path.insert(0, str(ASSETS))
import bdt_inputs  # noqa: E402
import table_reader as reader  # noqa: E402

BIG = 2 ** 53 + 1
IDS = [BIG, -2 ** 63, 2 ** 63 - 1, 12, 7]
UNSIGNED = [2 ** 64 - 1, 0, BIG, 1, 2]
RUNS = ["007", "8", "é", "", "a,b"]
PT = [1.5, float("inf"), -2.0, 0.1, 3.0]
FLAG = [True, False, True, True, False]
FIXTURES = Path(__file__).parent / "fixtures"
JETS = [[30.5, 20.25], [], [40.0], [1.0, 2.0, 3.0], []]
HAS_PYARROW, HAS_UPROOT = (bool(importlib.util.find_spec(p)) for p in ("pyarrow", "uproot"))


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def refused(self, message, path, read=reader.read_table, **arguments):
        with self.subTest(message=message, path=path.name), self.assertRaisesRegex(reader.TableError, message):
            read(path, **arguments)

    def check_values(self, path, **where):
        """Every value of the common table comes back as it was written."""
        stored = ("id", "u", "run", "flag")
        table = reader.read_table(path, as_stored=stored, **where)
        self.assertEqual([table[c].tolist() for c in stored], [IDS, UNSIGNED, RUNS, FLAG])
        self.assertEqual([table[c].dtype.kind for c in stored], ["i", "u", "U", "b"])
        self.assertEqual((table["pt"].tolist(), table["pt"].dtype), (PT, np.dtype("float64")))
        self.assertEqual((table["jets"].dtype, table["jets"].shape), (np.dtype(object), (5,)))
        self.assertEqual([row.tolist() for row in table["jets"]], JETS)
        self.assertEqual({row.dtype for row in table["jets"]}, {np.dtype("float64")})
        cells = reader.read_cells(path, ["jets", "id", "run", "u", "pt"], **where)
        self.assertEqual(cells, {"jets": JETS, "id": IDS, "run": RUNS, "u": UNSIGNED, "pt": PT})
        self.assertEqual(list(cells), ["jets", "id", "run", "u", "pt"])
        whole = reader.read_table(path, ["id", "jets"], dtype="int64", as_stored="jets", **where)
        self.assertEqual((whole["id"].tolist(), whole["jets"][0].tolist()), (IDS, JETS[0]))
        self.assertEqual(reader.read_table(path, ["jets"], dtype="float32", **where)["jets"][0].dtype, np.dtype("float32"))
        for dtype in ("uint64", "int8", "float32"):
            self.assertEqual(reader.read_table(path, "flag", dtype=dtype, **where)["flag"].tolist(), FLAG)
        self.refused("column 'pt', row 1: 1.5 is not", path, columns="pt", dtype="int64", **where)
        self.refused("column 'jets', row 1: 30.5 is not", path, columns="jets", dtype="int64", **where)
        self.refused("'u', row 1", path, columns="u", dtype="int64", **where)
        self.refused("not numbers", path, columns="run", **where)
        self.refused("not found", path, columns=["id", "z"], **where)
        self.refused("not found", path, as_stored="z", **where)

    def check_chunks(self, path, rows, stored, **where):
        table = reader.read_table(path, as_stored=stored, **where)
        self.assertEqual(table["jets"].shape, (rows,))
        for size in (1, 7, rows, 10 * rows, None):
            with self.subTest(size=size):
                chunks = list(reader.iter_table(path, as_stored=stored, chunk_rows=size, **where))
                self.assertLessEqual(max(len(c["x"]) for c in chunks), size or rows)
                for name, column in table.items():
                    joined = np.concatenate([c[name] for c in chunks])
                    self.assertEqual([np.asarray(v).tolist() for v in joined], [np.asarray(v).tolist() for v in column])
        return table


def columns_of(rows):
    rng = np.random.default_rng(3)
    return {"id": np.arange(rows) + BIG, "x": rng.normal(size=rows), "run": [f"{i % 7:03d}" for i in range(rows)],
            "jets": [rng.normal(size=i % 4).tolist() for i in range(rows)]}


@unittest.skipUnless(HAS_PYARROW, "pyarrow not installed")
class ParquetTests(Folder):
    def parquet(self, columns, name="t.parquet", **options):
        import pyarrow as pa
        import pyarrow.parquet as pq
        table = columns if isinstance(columns, pa.Table) else pa.table(columns)
        pq.write_table(table, self.dir / name, **options)
        return self.dir / name

    def test_values_as_stored(self):
        import pyarrow as pa
        columns = {"id": IDS, "u": pa.array(UNSIGNED, pa.uint64()), "run": RUNS, "pt": PT, "flag": FLAG, "jets": JETS}
        path = self.parquet(columns)
        self.assertEqual(reader.table_columns(path), list(columns))
        self.check_values(path)
        for kind in (pa.large_string(), pa.binary(), pa.dictionary(pa.int32(), pa.string())):
            with self.subTest(kind=str(kind)):
                path = self.parquet({"run": pa.array(RUNS).cast(kind)}, "text.parquet")
                self.assertEqual(reader.read_table(path, as_stored="run")["run"].tolist(), RUNS)

    def test_types_of_the_columns_in_the_file(self):
        import pyarrow as pa
        path = self.parquet({"pt": pa.array([0.5, None], pa.float32()), "x": [0.5, 1.5], "n": pa.array([1, 2], pa.int16()), "jets": pa.array([[0.5], []], pa.list_(pa.float32()))})
        types = {}
        next(reader.iter_table(path, types=types))
        self.assertEqual({name: kind.name for name, kind in types.items()}, {"pt": "float32", "x": "float64", "n": "int16", "jets": "float32"})

    def test_nulls_that_are_allowed(self):
        """A null in a column of nulls_allowed is an empty cell: "" beside text and integers, NaN beside floats. Other columns refuse it."""
        import pyarrow as pa
        path = self.parquet({"id": pa.array([1, 2, 3]), "run": pa.array([7, None, 2 ** 60 + 1]), "name": pa.array(["a", None, "b"]),
                             "cell": pa.array([0.5, None, 1.5], type=pa.float32()), "flag": pa.array([True, None, False]), "none": pa.nulls(3)},
                            "allowed.parquet")
        names = ["run", "name", "cell", "none"]
        chunk = next(reader.iter_table(path, names, as_stored=names, nulls_allowed=names))
        self.assertEqual((chunk["run"].tolist(), chunk["name"].tolist()), (["7", "", str(2 ** 60 + 1)], ["a", "", "b"]))
        self.assertEqual((chunk["cell"].dtype.name, np.isnan(chunk["cell"]).tolist(), chunk["cell"][2]), ("float32", [False, True, False], 1.5))
        self.assertTrue(np.isnan(chunk["none"]).all())
        self.assertEqual(next(reader.iter_table(path, ["id"], as_stored="id", nulls_allowed="id"))["id"].dtype.kind, "i")
        for column, allowed in (("run", ()), ("run", "running"), ("flag", "flag")):
            with self.assertRaisesRegex(reader.TableError, "row 2: null"):
                next(reader.iter_table(path, [column], as_stored=column, nulls_allowed=allowed))

    def test_nulls(self):
        """None in read_cells; NaN in a float type; refused as stored and in an integer type. An integer next to a null
        keeps its last digit."""
        columns = {"id": [BIG, None, 3], "run": ["007", "8", None], "x": [None, 2.5, float("nan")], "n": [1, 2, 3],
                   "jets": [[1.0, None], [], [2.0]]}
        path = self.parquet(columns)
        cells = reader.read_cells(path)
        self.assertEqual([cells[c] for c in ("id", "run", "n", "jets")], [columns[c] for c in ("id", "run", "n", "jets")])
        self.assertIsNone(cells["x"][0])
        self.assertNotEqual(cells["x"][2], cells["x"][2])  # a stored NaN is no null
        np.testing.assert_array_equal(reader.read_table(path, ["x"])["x"], [np.nan, 2.5, np.nan])
        np.testing.assert_array_equal(reader.read_table(path, ["id"])["id"], [float(BIG), np.nan, 3.0])
        np.testing.assert_array_equal(reader.read_table(path, ["jets"])["jets"][0], [1.0, np.nan])
        self.refused("'id', row 2: null", path, columns="id", as_stored="id")
        self.refused("'id', row 2: null", path, columns="id", dtype="int64")
        self.refused("'run', row 3: null", path, columns="run", as_stored="run")
        self.refused("'jets', row 1: null", path, columns="jets", as_stored="jets")
        chunks = reader.iter_table(path, ["run"], as_stored="run", chunk_rows=1)
        self.assertEqual([next(chunks)["run"].tolist(), next(chunks)["run"].tolist()], [["007"], ["8"]])
        with self.assertRaisesRegex(reader.TableError, "'run', row 3: null"):
            next(chunks)
        import pyarrow as pa
        path = self.parquet({"none": pa.nulls(2)}, "none.parquet")
        self.assertTrue(np.isnan(reader.read_table(path)["none"]).all())
        self.assertEqual(reader.read_cells(path), {"none": [None, None]})

    def test_a_row_without_a_list(self):
        import pyarrow as pa
        for kind in (pa.list_(pa.int64()), pa.large_list(pa.int64()), pa.list_(pa.int64(), 2)):
            with self.subTest(kind=str(kind)):
                rows = [[1, 2], None, [BIG, 4]]
                path = self.parquet({"hits": pa.array(rows, kind)})
                self.assertEqual(reader.read_cells(path), {"hits": rows})
                self.refused("'hits', row 2: null instead of a list", path)
                self.refused("'hits', row 2: null instead of a list", path, as_stored="hits")
                path = self.parquet({"hits": pa.array([[1, 2], [BIG, 4]], kind)})
                self.assertEqual([r.tolist() for r in reader.read_table(path, as_stored="hits")["hits"]], [[1, 2], [BIG, 4]])

    def test_chunks_across_row_groups(self):
        columns = columns_of(50)
        table = self.check_chunks(self.parquet(columns, row_group_size=11), 50, ("id", "run"))
        self.assertEqual(table["id"].tolist(), columns["id"].tolist())
        self.assertEqual(table["x"].tobytes(), columns["x"].tobytes())
        self.assertEqual([r.tolist() for r in table["jets"]], columns["jets"])

    def test_no_rows(self):
        import pyarrow as pa
        path = self.parquet({"id": pa.array([], pa.int64()), "x": pa.array([], pa.float32()), "s": pa.array([], pa.string()),
                             "jets": pa.array([], pa.list_(pa.float32()))})
        for size in (5, None):
            chunks = list(reader.iter_table(path, as_stored=("id", "s"), chunk_rows=size))
            self.assertEqual([[(k, len(v), v.dtype.kind) for k, v in c.items()] for c in chunks],
                             [[("id", 0, "i"), ("x", 0, "f"), ("s", 0, "U"), ("jets", 0, "O")]])
        self.assertEqual(reader.read_cells(path), {"id": [], "x": [], "s": [], "jets": []})

    def test_refused(self):
        import pyarrow as pa
        types = {"date": [datetime.date(2020, 1, 1)], "record": [{"a": 1}], "nested": [[[1.0]]]}
        path = self.parquet({**types, "x": [1.0], "s": ["b"]})
        for name in types:
            self.refused(f"'{name}' has the type", path, columns=name)
            self.refused(f"'{name}' has the type", path, columns=name, read=reader.read_cells)
        self.assertEqual(reader.read_table(path, "x")["x"].tolist(), [1.0])
        self.refused("ROOT files only", path, tree="t")
        self.refused("repeated", self.parquet(pa.table([[1], [2]], names=["a", "a"]), "twice.parquet"))
        self.refused("cannot read", self.dir / "none.parquet")
        whole = path.read_bytes()
        for name, content in (("cut", whole[:-20]), ("garbage", b"PAR1 nothing PAR1"), ("empty", b"")):
            (self.dir / f"{name}.parquet").write_bytes(content)
            for read in (reader.read_table, reader.read_cells, reader.table_columns):
                self.refused("cannot read", self.dir / f"{name}.parquet", read=read)

    def test_text_with_a_nul_character(self):
        path = self.parquet({"id": ["a\0", "a"], "x": [1.0, 2.0]})
        self.refused("'id' has a text with a NUL", path, as_stored="id")
        self.refused("'id' has a text with a NUL", path, read=reader.read_cells)
        self.assertEqual(reader.read_table(path, "x")["x"].tolist(), [1.0, 2.0])

    def test_a_folder_is_one_table(self):
        """The rows, hive partitions and types of pyarrow.parquet.read_table; every way to read it gives the same."""
        import pyarrow as pa
        import pyarrow.parquet as pq
        columns, folder = {**columns_of(50), "gap": [None if i % 9 == 4 else i for i in range(50)], "half": [0.5 * (i == 45) for i in range(50)]}, self.dir / "t.parquet"
        for name, (start, stop) in {"year=2021/b.parquet": (0, 13), "year=2020/part-10.parquet": (13, 40), "year=2020/part-2.parquet": (40, 50)}.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            self.parquet({k: v[start:stop] for k, v in columns.items()}, f"t.parquet/{name}", row_group_size=4, write_page_checksum=True)
        (folder / "_SUCCESS").write_text("")
        expected = pq.read_table(folder).to_pydict()
        self.assertEqual((reader.table_columns(folder), expected["year"][0]), ([*columns, "year"], 2020))
        table = self.check_chunks(folder, 50, ("id", "run", "year"), columns=["id", "x", "run", "jets", "year"])
        self.assertEqual({k: [np.asarray(v).tolist() for v in table[k]] for k in ("id", "x", "run", "jets", "year")}, {k: expected[k] for k in table})
        self.assertEqual(reader.read_cells(folder), expected)
        self.refused("'gap', row 1", folder, columns=["gap"], as_stored="gap")
        for size in (4, 50, None):  # the row in the whole folder: after the 27 rows of part-10
            self.refused("'half', row 33: 0.5 is not", folder, read=lambda p, **a: list(reader.iter_table(p, **a)), columns=["half"], dtype="int64", chunk_rows=size)
        self.refused("not found", folder, columns=["none"])
        self.parquet({k: v[:3] for k, v in columns.items() if k != "x"}, "t.parquet/year=2021/c.parquet")
        self.refused(r"c.parquet has no column\(s\) \['x'\]", folder, columns=["id", "x"])
        self.assertEqual(len(reader.read_table(folder, ["id"])["id"]), 53)
        (folder / "year=2021/c.parquet").unlink()
        damaged = bytearray((folder / "year=2021/b.parquet").read_bytes())
        damaged[damaged.index(np.float64(columns["x"][0]).tobytes())] ^= 1
        (folder / "year=2021/b.parquet").write_bytes(damaged)
        self.refused("cannot read", folder, columns=["x", "id"])
        pq.write_table(pa.table({"id": pa.array([], pa.int64()), "x": pa.array([], pa.float32())}), self.dir / "row.parquet")
        (self.dir / "none.parquet").mkdir()
        (self.dir / "row.parquet").rename(self.dir / "none.parquet/a.parquet")
        chunks = list(reader.iter_table(self.dir / "none.parquet", as_stored="id"))
        self.assertEqual([(c["id"].dtype.kind, len(c["id"]), len(c["x"])) for c in chunks], [("i", 0, 0)])

    def test_parts_with_other_types(self):
        """A cast to the type of the first part: refused where it can change a value, kept where it cannot."""
        import pyarrow as pa
        kept = ((pa.int64(), pa.int16(), [3, 4]), (pa.float64(), pa.float32(), [0.5, 3]), (pa.float64(), pa.int64(), [3, 4]), (pa.int64(), pa.bool_(), [True, False]),
                (pa.string(), pa.large_string(), ["04", "b"]), (pa.string(), pa.dictionary(pa.int32(), pa.string()), ["04", "b"]),
                (pa.list_(pa.float64()), pa.list_(pa.float32()), [[0.5], []]), (pa.int64(), pa.float64(), [3.0, 4.0]), (pa.float16(), pa.int8(), [-127, 4]), (pa.float16(), pa.uint8(), [255, 4]))
        refused = ((pa.int64(), pa.string(), ["3", "04"]), (pa.string(), pa.int64(), [3, 4]), (pa.float32(), pa.float64(), [0.1, 3.0]), (pa.float64(), pa.string(), ["1", "2"]),
                   (pa.bool_(), pa.int64(), [2, 0]), (pa.list_(pa.float32()), pa.list_(pa.float64()), [[0.1], []]), (pa.float64(), pa.list_(pa.float64()), [[0.1], []]),
                   (pa.float16(), pa.int16(), [2049, 1]), (pa.float16(), pa.uint64(), [3, 4]), (pa.list_(pa.float16()), pa.list_(pa.int32()), [[2049], []]))
        first = {pa.string(): ["a", "b"], pa.bool_(): [True, False], pa.list_(pa.float64()): [[1.0], []], pa.list_(pa.float32()): [[1.0], []], pa.list_(pa.float16()): [[1.0], []]}
        for number, (common, stored, values) in enumerate([*kept, *refused]):
            folder = self.dir / f"t{number}.parquet"
            folder.mkdir()
            self.parquet({"id": [1, 2], "e": pa.array(first.get(common, [1, 0]), common)}, f"t{number}.parquet/a.parquet")
            self.parquet({"id": [3, 4], "e": pa.array(values, stored)}, f"t{number}.parquet/b.parquet")
            with self.subTest(common=common, stored=stored):
                if number < len(kept):
                    self.assertEqual([np.asarray(v).tolist() for v in reader.read_table(folder, ["e"], as_stored="e")["e"][2:]], values)
                else:
                    self.refused(f"b.parquet stores column 'e' as {stored}, the first part as {common}".replace("item", "element"), folder, columns=["e"], as_stored="e")
                self.assertEqual(reader.read_table(folder, ["id"])["id"].tolist(), [1, 2, 3, 4])
        for number, column in ((2, [2 ** 53 + 1, 1]), (7, [0.5, 1.0])):  # pyarrow itself refuses these
            self.parquet({"id": [3, 4], "e": column}, f"t{number}.parquet/b.parquet")
            self.refused("cannot read", self.dir / f"t{number}.parquet", columns=["e"])
        self.parquet({"id": pa.array([], pa.int64()), "e": pa.array([], pa.string())}, "t0.parquet/c.parquet")  # no rows, no values
        self.assertEqual(len(reader.read_table(self.dir / "t0.parquet", ["e"])["e"]), 4)

    def test_a_link_to_a_missing_file(self):
        """pyarrow leaves it out without a message; names that it ignores and links to files stay as they are."""
        self.parquet({"id": [1, 2]}, "elsewhere.parquet")
        (self.dir / "linked").mkdir()
        self.parquet({"id": [3]}, "linked/c.parquet")
        folder = self.dir / "t.parquet"
        (folder / "year=2020").mkdir(parents=True)
        (folder / "_kept").mkdir()
        self.parquet({"id": [4, 5]}, "t.parquet/year=2020/a.parquet")
        (folder / "year=2020/b.parquet").symlink_to(self.dir / "elsewhere.parquet")
        (folder / "year=2021").symlink_to(self.dir / "linked", target_is_directory=True)
        for name in ("_a.parquet", ".b.parquet", "_kept/c.parquet"):
            (folder / name).symlink_to(self.dir / "none.parquet")
        self.assertEqual(sorted(reader.read_table(folder, ["id"])["id"].tolist()), [1, 2, 3, 4, 5])
        for place in ("t.parquet/z.parquet", "t.parquet/year=2020/z.parquet", "linked/z.parquet"):
            link = self.dir / place
            link.symlink_to(self.dir / "none.parquet")
            with self.subTest(place=place):
                for read in (reader.read_table, reader.table_columns, reader.parquet_files):
                    self.refused("z.parquet is a link to a file that does not exist", folder, read=read)
            link.unlink()

    def test_changed_byte_is_found_by_the_checksum(self):
        path = self.parquet({"x": np.arange(1000.0)}, compression="none", use_dictionary=False, write_page_checksum=True)
        content = bytearray(path.read_bytes())
        content[4000] ^= 0xFF
        path.write_bytes(bytes(content))
        self.refused("cannot read", path)


@unittest.skipUnless(HAS_UPROOT, "uproot not installed")
class RootTests(Folder):
    def root(self, columns, name="t.root", kind="mktree", tree="events", basket_rows=None, mode="recreate"):
        """kind: mktree (TTree) or mkrntuple (RNTuple). basket_rows: rows written per call, one basket or cluster each."""
        import awkward as ak
        import uproot
        arrays = {k: ak.Array(v) for k, v in columns.items()}
        rows = len(next(iter(arrays.values())))
        step = basket_rows or max(rows, 1)
        with getattr(uproot, mode)(self.dir / name) as file:
            types = {k: a.type.content if kind == "mkrntuple" else self.branch_type(a) for k, a in arrays.items()}
            out = getattr(file, kind)(tree, types if kind == "mktree" else ak.zip(arrays, depth_limit=1)[:0])
            for start in range(0, rows, step):
                out.extend({k: a[start:start + step] for k, a in arrays.items()} if kind == "mktree"
                           else ak.zip({k: a[start:start + step] for k, a in arrays.items()}, depth_limit=1))
        return self.dir / name

    @staticmethod
    def branch_type(array):
        kind = str(array.type.content)
        return kind if kind.startswith("var") or kind == "string" else np.dtype(kind)

    def test_values_as_stored(self):
        columns = {"id": np.array(IDS), "u": np.array(UNSIGNED, dtype="uint64"), "run": RUNS, "pt": PT, "flag": FLAG, "jets": JETS}
        for kind in ("mktree", "mkrntuple"):
            with self.subTest(kind=kind):
                path = self.root(columns, f"{kind}.root", kind)
                self.assertEqual(set(reader.table_columns(path)) - {"njets"}, set(columns))  # njets: the counter of a TTree
                self.check_values(path)
                self.check_values(path, tree="events")

    def test_types_of_the_columns_in_the_file(self):
        columns = {"pt": np.array([0.5, 1.5], dtype="float32"), "x": np.array([0.5, 1.5]), "n": np.array([1, 2], dtype="int32")}
        for kind in ("mktree", "mkrntuple"):
            with self.subTest(kind=kind):
                types = {}
                next(reader.iter_table(self.root(columns, f"types-{kind}.root", kind), types=types))
                self.assertEqual({name: (t.kind, t.itemsize) for name, t in types.items()}, {"pt": ("f", 4), "x": ("f", 8), "n": ("i", 4)})

    def test_agrees_with_the_arrays_of_uproot(self):
        import uproot
        path = self.root(columns_of(40), basket_rows=9)
        table = reader.read_table(path, as_stored=("id", "run"))
        with uproot.open(path) as file:
            for name in ("id", "x", "run", "jets"):
                expected = file["events"][name].array(library="np")
                self.assertEqual([np.asarray(v).tolist() for v in table[name]], [np.asarray(v).tolist() for v in expected])

    def test_nulls_of_an_rntuple(self):
        path = self.root({"id": [BIG, None, 3], "x": [None, 2.5, 1.0]}, kind="mkrntuple")
        self.assertEqual(reader.read_cells(path, ["id", "x"]), {"id": [BIG, None, 3], "x": [None, 2.5, 1.0]})
        np.testing.assert_array_equal(reader.read_table(path, ["x"])["x"], [np.nan, 2.5, 1.0])
        self.refused("'id', row 2: null", path, columns="id", as_stored="id")
        self.refused("'id', row 2: null", path, columns="id", dtype="int64")

    def test_chunks_across_baskets(self):
        columns = columns_of(50)
        for kind in ("mktree", "mkrntuple"):
            with self.subTest(kind=kind):
                table = self.check_chunks(self.root(columns, f"{kind}.root", kind, basket_rows=11), 50, ("id", "run"))
                self.assertEqual(table["id"].tolist(), columns["id"].tolist())
                self.assertEqual(table["x"].tobytes(), columns["x"].tobytes())

    def test_small_chunks_unpack_a_basket_once(self):
        """Baskets of 40 rows in chunks of 3: each branch is read once per basket, no chunk is longer than asked, and the
        rows join to the table."""
        import uproot
        columns = {k: v for k, v in columns_of(100).items() if k != "jets"}
        for kind, owner in (("mktree", uproot.TBranch), ("mkrntuple", uproot.models.RNTuple.RField)):
            path, method = self.root(columns, f"{kind}.root", kind, basket_rows=40), owner.array
            with self.subTest(kind=kind), mock.patch.object(owner, "array", autospec=True, side_effect=method) as read:
                chunks = list(reader.iter_table(path, ["id", "x"], as_stored="id", chunk_rows=3))
                self.assertEqual(read.call_count, 2 * 3)
                self.assertEqual(max(len(c["id"]) for c in chunks), 3)
                self.assertEqual(np.concatenate([c["id"] for c in chunks]).tolist(), columns["id"].tolist())
                self.assertEqual(np.concatenate([c["x"] for c in chunks]).tobytes(), columns["x"].tobytes())

    def test_a_branch_made_after_the_first_events_is_refused(self):
        """Its 1 or 20 values, those of the last of 60 events, stand at row 0. File of ROOT 6."""
        path = self.dir / "late.root"
        path.write_bytes(base64.b64decode((FIXTURES / "late_branch.root.b64").read_text()))
        for tree in ("one", "twenty"):
            for size in (1, 7, 20, 60, None):
                for columns in (["f0", "late"], ["late"], None):
                    with self.subTest(tree=tree, size=size, columns=columns), self.assertRaisesRegex(reader.TableError, "number of rows.*'late'"):
                        list(reader.iter_table(path, columns, chunk_rows=size, tree=tree))
                self.assertEqual(sum(len(c["f0"]) for c in reader.iter_table(path, ["f0"], chunk_rows=size, tree=tree)), 60)
            self.refused("'late'", path, read=reader.read_cells, tree=tree)

    def test_short_names_of_leaves(self):
        """Both names of a leaf give its values under the name that was asked for; several leaves with one short name are refused."""
        import uproot
        path = self.dir / "split.root"
        path.write_bytes(base64.b64decode((FIXTURES / "split_branches.root.b64").read_text()))
        with uproot.open(path) as source:
            values = {(tree, name): source[tree][name].array(library="np").tolist() for tree, name in (
                ("one", "vec/pt"), ("one", "jet./jet.pt"), ("top", "pt"), ("top", "vec/pt"), ("top", "vec/eta"))}
        table = reader.read_table(path, ["pt", "jet.pt", "vec/pt", "evt"], as_stored=("jet.pt", "evt"), tree="one")
        self.assertEqual(list(table), ["pt", "jet.pt", "vec/pt", "evt"])
        self.assertEqual([table[c].tolist() for c in ("pt", "jet.pt", "vec/pt")], [values["one", leaf] for leaf in ("vec/pt", "jet./jet.pt", "vec/pt")])
        self.assertEqual(reader.read_cells(path, "eta", tree="top"), {"eta": values["top", "vec/eta"]})
        self.assertEqual(reader.read_table(path, "pt", tree="top")["pt"].tolist(), values["top", "pt"])  # the exact name first
        self.assertNotIn("pt", reader.read_table(path, tree="one"))
        self.refused(r"'pt' is ambiguous; write one of \['vec/pt', 'mu/pt'\]", path, columns=["pt"], tree="two")
        self.refused("'pt' is ambiguous", path, columns=["vec/pt"], as_stored=["pt"], tree="two")
        self.refused("not found", path, columns=["t"], tree="one")

    def test_fields_with_a_dot(self):
        columns = {"jet.pt": PT, "jet": IDS, "[a]*": RUNS, "a.b.c": JETS}
        path = self.root(columns, kind="mkrntuple", basket_rows=2)
        for size in (1, 3, None):
            chunks = list(reader.iter_table(path, as_stored=("jet", "[a]*"), chunk_rows=size))
            for name, expected in columns.items():
                self.assertEqual([np.asarray(v).tolist() for c in chunks for v in c[name]], expected, (name, size))

    def test_text_with_a_nul_character(self):
        path = self.root({"id": ["a\0", "a"]}, kind="mkrntuple")
        self.refused("'id' has a text with a NUL", path, as_stored="id")

    def test_arrays_of_fixed_length_are_lists(self):
        values = np.arange(6.0).reshape(2, 3)
        import uproot
        with uproot.recreate(self.dir / "fixed.root") as file:
            file.mktree("events", {"cells": ("f8", (3,))}).extend({"cells": values})
        table = reader.read_table(self.dir / "fixed.root")
        self.assertEqual((table["cells"].shape, [r.tolist() for r in table["cells"]]), ((2,), values.tolist()))

    def test_no_rows(self):
        for kind in ("mktree", "mkrntuple"):
            path = self.root({"id": np.array([], dtype="int64"), "x": np.array([], dtype="float32")}, f"{kind}.root", kind)
            chunks = list(reader.iter_table(path, as_stored="id"))
            self.assertEqual([[(k, len(c[k]), c[k].dtype.kind) for k in ("id", "x")] for c in chunks], [[("id", 0, "i"), ("x", 0, "f")]])

    def test_which_tree(self):
        path = self.root({"x": [1.0]})
        self.root({"x": [2.0, 3.0]}, tree="more/other", mode="update")
        self.refused("name one of the trees", path)
        self.refused("no tree 'third'", path, tree="third")
        self.assertEqual(reader.read_table(path, tree="more/other")["x"].tolist(), [2.0, 3.0])
        self.assertEqual(reader.table_columns(path, tree="events"), ["x"])
        import uproot
        with uproot.recreate(self.dir / "h.root") as file:
            file["h"] = np.histogram([1.0, 2.0])
        self.refused("no tree in this file", self.dir / "h.root")
        self.refused("no tree 'h'", self.dir / "h.root", tree="h")

    def test_a_colon_in_the_path(self):
        self.assertEqual(reader.read_table(self.root({"x": [1.0]}, "run.root:7.root"))["x"].tolist(), [1.0])
        self.root({"x": [2.0]}, "good.root", tree="events")
        self.assertEqual(reader.read_table(self.root({"x": [3.0]}, "good.root:events.root"))["x"].tolist(), [3.0])
        _, parts = bdt_inputs._root_parts(self.dir / "good.root:events.root", ["x"], "events")      # the reader of train_bdt.py opens files itself
        self.assertEqual([np.asarray(part["x"]).tolist() for part in parts], [[3.0]])
        for name in ("good.root:events", "good.root::events", "good.root::x.root"):     # never good.root and an object in it
            for read in (reader.read_table, reader.table_columns):
                with self.subTest(name=name, read=read.__name__), self.assertRaises(reader.TableError):
                    read(self.dir / name)

    def test_formulas_stored_in_a_tree_are_not_evaluated(self):
        """uproot evaluates the aliases of a TTree as Python in arrays() and iterate(). uproot cannot write aliases, so a stand-in gives them;
        the formula is harmless, and its value 12345 is the marker."""
        import uproot
        from uproot.language.python import PythonLanguage
        path = self.root({"x.y": np.array([1.0, 2.0]), "z": np.array([5.0, 6.0])})
        aliases = {"get('x.y')": "z * 0 + 12345", "x.y": "z * 0 + 12345"}
        evaluate = PythonLanguage.compute_expressions
        with mock.patch.object(uproot.TTree, "aliases", new_callable=mock.PropertyMock, return_value=aliases) as stored, \
                mock.patch.object(PythonLanguage, "compute_expressions", autospec=True, side_effect=evaluate) as language:
            with uproot.open(path) as file:     # the control: here the formula takes the place of the branch
                self.assertEqual(file["events"].arrays(library="np")["x.y"].tolist(), [12345.0, 12345.0])
            self.assertEqual((stored.call_count, language.call_count), (1, 1))
            stored.reset_mock()
            language.reset_mock()
            self.assertEqual(reader.read_table(path)["x.y"].tolist(), [1.0, 2.0])
            self.assertEqual(reader.read_cells(path), {"x.y": [1.0, 2.0], "z": [5.0, 6.0]})
            self.assertEqual([c["x.y"].tolist() for c in reader.iter_table(path, ["x.y"], chunk_rows=1)], [[1.0], [2.0]])
            _, parts = bdt_inputs._root_parts(path, ["x.y", "z"], "events")
            self.assertEqual([np.asarray(part["x.y"]).tolist() for part in parts], [[1.0, 2.0]])
            self.assertEqual((stored.call_count, language.call_count), (0, 0))

    def test_damaged_files(self):
        whole = self.root({"x": np.random.default_rng(0).normal(size=2000)}).read_bytes()
        for name, content in (("cut", whole[:len(whole) // 2]), ("garbage", b"root nothing"), ("empty", b"")):
            (self.dir / f"{name}.root").write_bytes(content)
            for read in (reader.read_table, reader.read_cells):
                self.refused("cannot read", self.dir / f"{name}.root", read=read)
        self.refused("cannot read", self.dir / "none.root")


class FormatsTogether(Folder):
    @unittest.skipUnless(HAS_PYARROW and HAS_UPROOT, "pyarrow and uproot not installed")
    def test_four_formats_one_table(self):
        columns = {k: v for k, v in columns_of(30).items() if k != "jets"}
        paths = [ParquetTests.parquet(self, columns), RootTests.root(self, columns), self.dir / "t.npz", self.dir / "t.csv"]
        np.savez(paths[2], **{k: np.asarray(v) for k, v in columns.items()})
        paths[3].write_text("id,x,run\n" + "".join(f"{i},{float(x)!r},{r}\n" for i, x, r in zip(*columns.values())))
        tables = [reader.read_table(p, ["x", "id", "run"], as_stored=("id", "run")) for p in paths]
        for table in tables:
            self.assertEqual(table["x"].tobytes(), columns["x"].tobytes())
            self.assertEqual([str(i) for i in table["id"].tolist()], [str(i) for i in columns["id"].tolist()])
            self.assertEqual(table["run"].tolist(), columns["run"])

    branch_type = staticmethod(RootTests.branch_type)

    def test_missing_packages(self):
        for suffix, package in ((".parquet", "pyarrow"), (".root", "uproot"), (".root", "awkward")):
            path = self.dir / f"t{suffix}"
            path.write_bytes(b"x")
            code = ("import sys; sys.modules[sys.argv[3]] = None; sys.path.insert(0, sys.argv[1]); import table_reader as r\n"
                    "for read in (r.read_table, r.read_cells, r.table_columns):\n"
                    "    try: read(sys.argv[2])\n    except r.MissingDependency as exc: print(exc.package, exc.install)")
            res = subprocess.run([sys.executable, "-B", "-c", code, str(ASSETS), str(path), package], capture_output=True,
                                 text=True, timeout=120)
            named = "uproot" if package == "awkward" else package
            with self.subTest(package=package):
                self.assertEqual(res.stdout.splitlines(), [f"{named} {reader.INSTALL[named]}"] * 3, res.stderr)


if __name__ == "__main__":
    unittest.main()
