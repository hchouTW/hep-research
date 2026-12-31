"""Shared table reader (interface I1), CSV and .npz: values as stored, chunks, and what is refused."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ASSETS = Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"
sys.path.insert(0, str(ASSETS))
import table_reader as reader  # noqa: E402

BIG = 2 ** 53 + 1


class ConstantColumns(unittest.TestCase):
    def test_equal_numbers_do_not_vary_whatever_their_last_digit(self):
        misled = 0
        for value in (0.1, 1 / 3, 91.2, 1e5 + 0.1, 1e-12, -0.7, 0.0, 0.5, 1e300):
            for count in (1, 3, 600, 1000, 4097):
                for kind in ("float64", "float32") if value < 1e30 else ("float64",):
                    column = np.full(count, value, dtype=kind)
                    self.assertFalse(reader.varying(column), (value, count, kind))
                    misled += bool(column.std() > 0)
        self.assertGreater(misled, 10)  # negative control: the standard deviation
        self.assertFalse(reader.varying(np.array([0.3, 0.1 + 0.2])))

    def test_columns_that_vary(self):
        x = np.column_stack([np.full(500, 0.1), 1e9 + 1e-3 * np.arange(500), 1e-30 * np.arange(500), np.arange(500) == 7, np.full(500, 7)])
        self.assertEqual(reader.varying(x).tolist(), [False, True, True, True, False])
        self.assertTrue(reader.varying(np.array([-128, 127], dtype=np.int8)))

    def test_limits(self):
        """Those of the docstring: floats lose a range below 1e-14 of the value, integers do not; a range whose square underflows is none."""
        time = 1_800_000_000_000_000_000 + 1000 * np.arange(10)
        self.assertEqual([bool(reader.varying(x)) for x in (time, time.astype(float), (time - time[0]).astype(float))], [True, False, True])
        self.assertEqual([bool(reader.varying(np.array(x))) for x in ([True, False], [True, True], [2, 2])], [True, False, False])
        for unit in (1e-140, 1e-163, 1e-320):
            x = unit * np.arange(5)
            self.assertEqual(bool(reader.varying(x)), unit == 1e-140)
            self.assertTrue(x.std() > 0 or not reader.varying(x))
        self.assertTrue(reader.varying(np.full(100, 0.1) + 1e-9 * (np.arange(100) % 2)))  # about the rounding of single precision


class TableReaderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def csv(self, text, name="t.csv", **kwargs):
        path = self.dir / name
        path.write_text(text, **{"encoding": "utf-8", **kwargs})
        return path

    def archive(self, name="t.npz", **arrays):
        path = self.dir / name
        np.savez(path, **arrays)
        return path

    def test_ids_come_back_as_stored(self):
        path = self.csv(f"id,run,pt\n{BIG},007,1.5\n12,8,2\n")
        table = reader.read_table(path, as_stored=("id", "run"))
        self.assertEqual(table["id"].tolist(), [str(BIG), "12"])
        self.assertEqual(table["run"].tolist(), ["007", "8"])
        self.assertEqual((table["pt"].tolist(), table["pt"].dtype), ([1.5, 2.0], np.dtype("float64")))
        path = self.archive(id=np.array([BIG, 12]), run=np.array(["007", "8"]), pt=np.array([1.5, 2], dtype="float32"))
        table = reader.read_table(path, as_stored=("id", "run"))
        self.assertEqual((table["id"].tolist(), table["id"].dtype.kind), ([BIG, 12], "i"))
        self.assertEqual(table["run"].tolist(), ["007", "8"])
        self.assertEqual(table["pt"].dtype, np.dtype("float64"))
        self.assertEqual(reader.read_cells(path, ["id"]), {"id": [BIG, 12]})

    def test_only_the_wanted_columns_in_the_wanted_order(self):
        for path in (self.csv("a,b,c\n1,x,3\n"), self.archive(a=[1], b=["x"], c=[3])):
            self.assertEqual(reader.table_columns(path), ["a", "b", "c"])
            table = reader.read_table(path, ["c", "a"], dtype="float32")
            self.assertEqual((list(table), table["c"].dtype), (["c", "a"], np.dtype("float32")))
            self.assertEqual(list(reader.read_cells(path, ["c", "a"])), ["c", "a"])

    def test_types_of_the_columns_in_the_file(self):
        """What iter_table converts to double precision was single precision, an integer, or text."""
        path = self.archive(run=np.array(["007", "8"]), pt=np.array([1.5, 2], dtype="float32"), n=np.array([1, 2], dtype="int16"), x=np.array([0.5, 1]))
        types = {}
        chunk = next(reader.iter_table(path, ["pt", "n", "x"], types=types))
        self.assertEqual({a.dtype.name for a in chunk.values()}, {"float64"})
        self.assertEqual({name: kind.name for name, kind in types.items()}, {"pt": "float32", "n": "int16", "x": "float64"})
        types = {}
        next(reader.iter_table(self.csv("id,x\n1,0.5\n"), types=types))
        self.assertEqual(types, {"id": None, "x": None})

    def test_chunks_joined_equal_the_table(self):
        rows = 25
        values = np.random.default_rng(1).normal(size=rows)
        ids = [f"e{i}" for i in range(rows)]
        for path in (self.csv("id,x\n" + "".join(f"{i},{float(v)!r}\n" for i, v in zip(ids, values))),
                     self.archive(id=np.array(ids), x=values)):
            for size in (1, 7, 25, 100, None):
                with self.subTest(path=path.suffix, size=size):
                    chunks = list(reader.iter_table(path, as_stored="id", chunk_rows=size))
                    self.assertEqual([len(c["x"]) for c in chunks][:-1], [size] * (len(chunks) - 1))
                    self.assertEqual(np.concatenate([c["x"] for c in chunks]).tobytes(), values.tobytes())
                    self.assertEqual(np.concatenate([c["id"] for c in chunks]).tolist(), ids)

    def test_no_rows_gives_empty_columns(self):
        for path in (self.csv("id,x\n"), self.archive(id=np.array([], dtype=str), x=np.array([]))):
            chunks = list(reader.iter_table(path, as_stored=["id"]))
            self.assertEqual([(list(c), len(c["id"]), len(c["x"])) for c in chunks], [(["id", "x"], 0, 0)])

    def test_arrays_with_more_axes(self):
        path = self.archive(p=np.zeros((3, 4, 2)), mask=np.ones((3, 4), dtype=bool))
        self.assertEqual(reader.read_table(path, as_stored="mask")["mask"].dtype, bool)
        self.assertEqual([c["p"].shape for c in reader.iter_table(path, "p", chunk_rows=2)], [(2, 4, 2), (1, 4, 2)])

    def test_csv_details(self):
        table = reader.read_table(self.csv('id,x\n"a,b",nan\nc,-inf\n', encoding="utf-8-sig"), as_stored="id")
        self.assertEqual(table["id"].tolist(), ["a,b", "c"])
        self.assertTrue(np.isnan(table["x"][0]) and table["x"][1] == -np.inf)

    def test_blank_lines(self):
        """Refused between rows, and everywhere with one column, where a blank line may be an empty cell."""
        for text in ("a,b\n1,2\n\n3,4\n", "a\n1\n\n3\n", "a\n1\n\n", "a,b\n\n1,2\n"):
            with self.subTest(text=text), self.assertRaisesRegex(reader.TableError, "blank line"):
                list(reader.iter_table(self.csv(text), chunk_rows=1))
        self.assertEqual(reader.read_table(self.csv("a,b\n1,2\n\n\n"))["a"].tolist(), [1.0])  # only after the last row

    def test_unnamed_columns(self):
        """The index column of pandas and commas at the end of the header: left out, not converted, but counted."""
        path = self.csv(",id,x,,\nrow a,007,1.5,,?\nrow b,8,2,,?\n")
        self.assertEqual(reader.table_columns(path), ["id", "x"])
        for size in (1, None):
            chunks = list(reader.iter_table(path, as_stored="id", chunk_rows=size))
            self.assertEqual({tuple(c) for c in chunks}, {("id", "x")})
            self.assertEqual(np.concatenate([c["x"] for c in chunks]).tolist(), [1.5, 2.0])
        self.assertEqual(reader.read_cells(path), {"id": ["007", "8"], "x": ["1.5", "2"]})
        self.assertEqual(list(reader.read_table(path, ["x"])), ["x"])
        for arguments in ({"columns": ["x", ""]}, {"columns": ""}, {"as_stored": ["id", ""]}):
            with self.subTest(arguments=arguments), self.assertRaisesRegex(reader.TableError, r"\[''\] not found"):
                reader.read_table(path, **arguments)
        with self.assertRaisesRegex(reader.TableError, "row 1 has 2 cells, the header 3"):
            reader.read_table(self.csv(",id,x\n007,1\n"))
        with self.assertRaisesRegex(reader.TableError, "no named column"):
            reader.table_columns(self.csv(",,\n1,2,3\n"))
        with self.assertRaisesRegex(reader.TableError, "repeated"):
            reader.table_columns(self.csv(",a,a\n1,2,3\n"))

    def test_other_suffixes_are_read_as_csv(self):
        for name in ("t.txt", "t.dat", "t.CSV", "t.csv.bak", "table"):
            with self.subTest(name=name):
                path = self.csv("id,x\n007,1\n", name)
                self.assertEqual((reader.table_columns(path), reader.read_cells(path)["id"]), (["id", "x"], ["007"]))
                self.assertEqual(reader.read_table(path, "x")["x"].tolist(), [1.0])
        hint = r"no text.*other than \.npz, \.parquet and \.root is read as CSV"
        for name, content in (("t.h5", b"\x89HDF\r\n\x1a\n"), ("t.bin", b"a,b\x00\n1,2\n"), ("late.txt", b"a\n" + b"1\n" * 50000 + b"\xff\n")):
            (self.dir / name).write_bytes(content)
            for read in (reader.read_table, reader.read_cells):
                with self.subTest(name=name), self.assertRaisesRegex(reader.TableError, hint):
                    read(self.dir / name)
        with self.assertRaisesRegex(reader.TableError, "ROOT files only"):
            reader.read_table(path, tree="events")

    def test_no_comment_syntax(self):
        table = reader.read_table(self.csv("id,x\n#7,1\n"), as_stored="id")
        self.assertEqual(table["id"].tolist(), ["#7"])
        with self.assertRaisesRegex(reader.TableError, "row 1 has 1 cells"):
            reader.read_table(self.csv("id,x\n# made by x\n7,1\n"))

    def test_integer_dtype_is_exact(self):
        """2^53 + 1 keeps its last digit; what is no integer of the type is refused, not cut."""
        for path in (self.csv(f"n\n{BIG}\n2.0\n"), self.archive(n=np.array([BIG, 2]))):
            got = reader.read_table(path, dtype="int64")["n"]
            self.assertEqual((got.tolist(), got.dtype), ([BIG, 2], np.dtype("int64")))
        self.assertEqual(reader.read_table(self.archive(n=np.array([1.0, 2.0])), dtype="int32")["n"].tolist(), [1, 2])
        cells = [("1.7", "int64"), ("nan", "int64"), ("300", "uint8"), ("1e300", "int64"), ("inf", "int32")]
        arrays = [([1.7], "int64"), ([2.0 ** 60], "int64"), ([-1], "uint64"), ([np.nan], "int64"), ([[1.0, 2.5]], "int64")]
        cases = [(self.csv(f"n\n{cell}\n", f"{i}.csv"), dtype) for i, (cell, dtype) in enumerate(cells)]
        cases += [(self.archive(f"{i}.npz", n=np.array(values)), dtype) for i, (values, dtype) in enumerate(arrays)]
        for path, dtype in cases:
            with self.subTest(path=path.name), self.assertRaisesRegex(reader.TableError, "column 'n'.*row 1"):
                reader.read_table(path, dtype=dtype)
        for dtype in ("bool", "str", "complex128", "nonsense"):
            with self.subTest(dtype=dtype), self.assertRaisesRegex(reader.TableError, "dtype"):
                reader.read_table(self.csv("n\n1\n"), dtype=dtype)

    def test_flags_in_every_type(self):
        path = self.archive(b=np.array([True, False]))
        for dtype in ("float32", "int8", "uint8", "int64", "uint64"):
            column = reader.read_table(path, dtype=dtype)["b"]
            self.assertEqual((column.tolist(), column.dtype), ([1, 0], np.dtype(dtype)))

    def test_text_with_a_nul_character(self):
        """An array would drop a NUL at the end, and two ids would become one."""
        path = self.csv("id,x\na\0,1\na,2\n")
        with self.assertRaisesRegex(reader.TableError, "column 'id' has a text with a NUL"):
            reader.read_table(path, as_stored="id")
        self.assertEqual(reader.read_cells(path, "id"), {"id": ["a\0", "a"]})

    def test_damaged_archives(self):
        whole = self.archive(id=np.array(["007", "8"]), x=np.arange(200.0)).read_bytes()
        flipped = bytearray(whole)
        flipped[whole.find(b"NUMPY") + 140] ^= 0xFF
        packed = self.dir / "packed.npz"
        np.savez_compressed(packed, x=np.random.default_rng(0).normal(size=200))
        squashed = bytearray(packed.read_bytes())
        squashed[len(squashed) // 2] ^= 0xFF
        for name, content in (("cut", whole[:-60]), ("flipped", flipped), ("garbage", b"PK\x03\x04garbage"),
                              ("squashed", squashed)):
            path = self.dir / f"{name}.npz"
            path.write_bytes(bytes(content))
            for read in (reader.read_table, reader.read_cells):
                with self.subTest(name=name), self.assertRaisesRegex(reader.TableError, "cannot read"):
                    read(path)

    def test_refused_tables(self):
        cases = {
            "row 2 has 1 cells": self.csv("a,b\n1,2\n3\n", "short.csv"),
            "row 1 has 3 cells": self.csv("a,b\n1,2,3\n", "long.csv"),
            "repeated": self.csv("a,a\n1,2\n", "twice.csv"),
            "no header": self.csv("", "empty.csv"),
            "row 2: '' is not a number": self.csv("a\n1\n\"\"\n", "blank.csv"),
            "row 1: '0x1' is not a number": self.csv("a\n0x1\n", "hex.csv"),
            "different length": self.archive("length.npz", a=[1, 2], b=[1]),
            "single value": self.archive("scalar.npz", a=np.float64(1)),
            "not numbers": self.archive("text.npz", a=np.array(["x"])),
            "cannot read column": self.archive("pickle.npz", a=np.array([{"x": 1}], dtype=object)),
            "cannot read": self.dir / "missing.csv",
        }
        (self.dir / "no.npz").write_text("no archive")
        for message, path in [*cases.items(), ("cannot read", self.dir / "no.npz"), ("cannot read", self.dir / "none.npz")]:
            with self.subTest(message=message), self.assertRaisesRegex(reader.TableError, message):
                reader.read_table(path)

    def test_refused_arguments(self):
        path = self.csv("a,b\n1,2\n")
        for arguments in ({"columns": ["a", "z"]}, {"as_stored": "z"}, {"chunk_rows": 0}, {"tree": "events"}):
            with self.subTest(arguments=arguments), self.assertRaises(reader.TableError):
                list(reader.iter_table(path, **arguments))

    def test_csv_cells_need_the_standard_library_only(self):
        path = self.csv("id,x\n007,1\n")
        code = ("import sys; sys.modules['numpy'] = None; sys.path.insert(0, sys.argv[1]); import table_reader as r; "
                "print(r.read_cells(sys.argv[2])['id'], r.table_columns(sys.argv[2]))\n"
                "try: r.read_table(sys.argv[2])\nexcept r.MissingDependency as exc: print(exc.package, exc.install)")
        res = subprocess.run([sys.executable, "-B", "-c", code, str(ASSETS), str(path)], capture_output=True, text=True,
                             timeout=120)
        self.assertEqual(res.stdout.splitlines(), ["['007'] ['id', 'x']", "numpy pip install 'numpy>=2.4,<3'"], res.stderr)


if __name__ == "__main__":
    unittest.main()
