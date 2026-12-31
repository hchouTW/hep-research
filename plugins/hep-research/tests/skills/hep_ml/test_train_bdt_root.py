"""train_bdt.py and ROOT files: formulas (aliases) stored in a TTree are not evaluated, and exactly the named file is opened.

uproot evaluates the aliases of a TTree as Python in arrays(), iterate() and cut=. uproot cannot write aliases, so a stand-in gives
them; the formula is harmless, and its value 12345 is the marker. The control shows that arrays() does evaluate it. The first tests
need no uproot. train_bdt.py reads through table_reader.py and, where that refuses a table, through convertible_chunks of
bdt_inputs.py; every case runs with both. All data are SYNTHETIC."""
import contextlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"))
import bdt_inputs  # noqa: E402
import table_reader  # noqa: E402

HAS_UPROOT = all(importlib.util.find_spec(name) for name in ("numpy", "uproot", "awkward"))


class BranchByBranch(unittest.TestCase):
    """A stand-in for uproot and a tree: `listed` are its branches in the order of the file, with their full names and their members."""

    def columns(self, listed, names):
        class Tree(mock.MagicMock):
            pass
        branches = {name: SimpleNamespace(branches=members, array=lambda library, entry_start, entry_stop, name=name, values=values:
                                          self.read.append(name) or self.np.array(values)) for name, members, values in listed}
        tree = Tree(spec=["classname", "iteritems", "arrays", "iterate", "aliases", "num_entries", "__getitem__"], classname="TTree", num_entries=2)
        tree.iteritems.return_value = list(branches.items())
        tree.__getitem__.side_effect = branches.__getitem__
        uproot = SimpleNamespace(open=lambda files: {"events": tree}, behaviors=SimpleNamespace(TTree=SimpleNamespace(TTree=Tree)))
        self.read = []
        with mock.patch.dict(sys.modules, {"uproot": uproot}):
            _, chunks = bdt_inputs.convertible_chunks(Path("events.root"), ".root", "events", names, [], [])
        tree.arrays.assert_not_called()
        tree.iterate.assert_not_called()
        tree.aliases.assert_not_called()
        return {name: bdt_inputs.whole_column(self.np, chunks, name) for name in chunks[0]}

    def setUp(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("numpy not installed")
        self.np = numpy

    def test_a_tree_is_never_asked_for_its_expressions(self):
        found = self.columns([("x", [], [1.0, 2.0]), ("parent", ["parent/n"], None), ("parent/n", [], [3, 4]), ("odd", [], None)], ["x", "n"])
        self.assertEqual({name: values.tolist() for name, values in found.items()}, {"x": [1.0, 2.0], "n": [3, 4]})
        self.assertEqual(self.read, ["x", "parent/n"])      # no other branch is read

    def test_a_name_that_occurs_twice_is_never_the_wrong_branch(self):
        twice = [("a", ["a/x"], None), ("a/x", [], [1.0, 2.0]), ("b", ["b/x"], None), ("b/x", [], [10.0, 20.0])]
        with self.assertRaisesRegex(table_reader.TableError, "'x' is ambiguous"):
            self.columns(twice, ["x"])
        self.assertEqual(self.columns(twice, ["a/x"])["a/x"].tolist(), [1.0, 2.0])
        self.assertEqual(self.columns(twice, ["b/x"])["b/x"].tolist(), [10.0, 20.0])
        self.assertEqual(self.columns([*twice, ("x", [], [100.0, 200.0])], ["x"])["x"].tolist(), [100.0, 200.0])      # a top-level x


@unittest.skipUnless(HAS_UPROOT, "uproot and awkward not installed")
class RootFiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, columns, kinds=None):
        import uproot
        path = self.folder / name
        with uproot.recreate(path) as handle:
            handle.mktree("events", kinds or {key: values.dtype for key, values in columns.items()}).extend(columns)
        return path

    def read(self, path, names, lists=()):
        """{name: values} as train_bdt.py gets them, the same from both of its readers. The second one refuses the columns of lists."""
        import numpy as np
        path, single = Path(path), [name for name in names if name not in lists]
        second = bdt_inputs.convertible_chunks(path, ".root", "events", single, [], [])[1]
        with self.no_second_reader():
            first = bdt_inputs.read_columns(path, {"tree": "events"}, names, [], [], [])[1]
        first, second = ({name: self.plain(bdt_inputs.whole_column(np, chunks, name)) for name in wanted}
                         for chunks, wanted in ((first, names), (second, single)))
        self.assertEqual(repr({name: first[name] for name in single}), repr(second))
        return first

    @staticmethod
    def no_second_reader():
        return mock.patch.object(bdt_inputs, "convertible_chunks", side_effect=AssertionError("the shared reader refused the table"))

    @staticmethod
    def plain(values):
        return [v.tolist() if hasattr(v, "tolist") else v for v in values]

    def test_stored_formulas_are_not_evaluated(self):
        import numpy as np
        import uproot
        from uproot.language.python import PythonLanguage
        path = self.write("events.root", {"x.y": np.array([1.0, 2.0]), "z": np.array([5.0, 6.0])})
        aliases = {"get('x.y')": "z * 0 + 12345", "x.y": "z * 0 + 12345"}
        evaluate = PythonLanguage.compute_expressions
        with mock.patch.object(uproot.TTree, "aliases", new_callable=mock.PropertyMock, return_value=aliases) as stored, \
                mock.patch.object(PythonLanguage, "compute_expressions", autospec=True, side_effect=evaluate) as language:
            with uproot.open(path) as file:     # the control: here the formula takes the place of the branch
                self.assertEqual(file["events"].arrays(library="np")["x.y"].tolist(), [12345.0, 12345.0])
            self.assertEqual((stored.call_count, language.call_count), (1, 1))
            stored.reset_mock()
            language.reset_mock()
            self.assertEqual(self.read(path, ["x.y", "z"]), {"x.y": [1.0, 2.0], "z": [5.0, 6.0]})
            self.assertEqual((stored.call_count, language.call_count), (0, 0))

    def test_a_file_without_formulas_gives_the_same_columns_as_before(self):
        import awkward as ak
        import numpy as np
        import uproot
        columns = {"x": np.array([1.5, -2.0, np.nan]), "f": np.array([0.1, 0.2, 0.3], np.float32), "event": np.array([2 ** 53 + 1, 7, 8]),
                   "flag": np.array([True, False, True]), "v": np.arange(6.0).reshape(3, 2), "hits": ak.Array([[1.0], [], [2.0, 3.0]])}
        path = self.write("events.root", columns, {**{k: v.dtype for k, v in columns.items() if k not in ("v", "hits")},
                                                   "v": ("f8", (2,)), "hits": "var * float64"})
        with uproot.open(path) as file:
            before = {k: self.plain(v.tolist()) for k, v in file["events"].arrays(library="np").items()}
        self.assertEqual(table_reader.table_columns(path, tree="events"), list(before))
        now = self.read(path, list(before), lists=["hits"])
        self.assertGreaterEqual(set(now), set(columns))
        self.assertEqual(repr(now), repr(before))
        self.assertEqual(now["event"][0], 2 ** 53 + 1)

    def split(self, first, second):
        """A tree with the parents a and b, each with one member, and a top-level branch z: the layout of split objects, which uproot cannot write."""
        import numpy as np
        import uproot
        one = np.array([1.0, 2.0])
        path = self.write("split.root", {"a": one, "b": one, "p": one, "q": one * 10, "z": one * 100})
        tree = uproot.open(path)["events"]
        a, b, p, q, z = tree.branches
        for parent, child, name in ((a, p, first), (b, q, second)):
            child._members["fName"], child._parent, child._cache_key = name, parent, None
            parent._members["fBranches"], parent._lookup = [child], {name: child}
            parent._interpretation = uproot.interpretation.grouped.AsGrouped(parent, {name: child.interpretation})
        tree._members["fBranches"], tree._lookup = [a, b, z], {"a": a, "b": b, "z": z}
        return tree, z

    @contextlib.contextmanager
    def opened(self, tree):
        """uproot.open gives a file with this tree."""
        import uproot

        class File(dict):
            def classnames(self, cycle):
                return {name: item.classname for name, item in self.items()}

            def __enter__(self):
                return self

            def __exit__(self, *error):
                return None
        with mock.patch.object(uproot, "open", return_value=File(events=tree)):
            yield self.folder / "split.root"

    def same(self, tree, expected):
        before = {k: v.tolist() for k, v in tree.arrays(library="np").items()}
        with self.opened(tree) as path:
            now = self.read(path, list(before))
        self.assertEqual((list(now), now), (list(before), before))
        self.assertEqual(now, expected)

    def test_split_objects_give_the_same_columns_as_before(self):
        self.same(self.split("x", "y")[0], {"x": [1.0, 2.0], "y": [10.0, 20.0], "z": [100.0, 200.0]})
        with self.opened(self.split("x", "x")[0]) as path:                              # a/x and b/x: refused, not the wrong one
            for read in (lambda: self.read(path, ["x"]), lambda: bdt_inputs.read_columns(path, {"tree": "events"}, ["x"], [], [], [])):
                with self.assertRaisesRegex(ValueError, "'x' is ambiguous"):
                    read()
            self.assertEqual(self.read(path, ["a/x", "b/x"]), {"a/x": [1.0, 2.0], "b/x": [10.0, 20.0]})
        tree, z = self.split("x", "y")                                                  # a/x stands before a top-level x
        z._members["fName"], z._cache_key = "x", None
        tree._lookup = {"a": tree.branches[0], "b": tree.branches[1], "x": z}
        self.same(tree, {"x": [100.0, 200.0], "y": [10.0, 20.0]})

    def test_a_branch_with_other_entries_than_the_tree(self):
        """TBranch::Fill on one branch: the tree says how many entries count, as with arrays(), in one piece and in chunks of any size."""
        import numpy as np
        import uproot
        path = self.write("split.root", {"x": np.arange(6.0), "event": np.arange(6)})
        with uproot.update(path) as handle:
            handle.mktree("more", {"x": "f8", "event": "i8"})
            for first, last in ((0, 6), (6, 9), (9, 15)):                # baskets that end before, at and after the last row of the tree
                handle["more"].extend({"x": np.arange(float(first), last), "event": np.arange(first, last)})
        for entries in (8, 9, 10, 14):                                  # both branches hold more
            tree = uproot.open(path)["more"]
            tree._members["fEntries"] = entries
            expected = {"x": list(range(entries)), "event": list(range(entries))}
            self.same(tree, expected)
            for rows in (1, 2, 4, 7, 9, 10, 12, None):
                with self.subTest(entries=entries, rows=rows), self.opened(tree) as file:
                    chunks = list(table_reader.iter_table(file, ["x", "event"], as_stored=["event"], tree="events", chunk_rows=rows))
                    self.assertEqual({name: [v for c in chunks for v in c[name].tolist()] for name in expected}, expected)
                    with mock.patch.object(bdt_inputs, "CHUNK_ROWS", rows or 100):
                        self.assertEqual(self.read(file, ["x", "event"]), expected)
        tree = uproot.open(path)["more"]
        tree._members["fEntries"] = 20                                  # both hold less: the rows that exist, from the second reader
        with self.opened(tree) as file:
            with self.assertRaisesRegex(table_reader.TableError, "differ in their number of rows"):
                table_reader.read_table(file, ["x", "event"], tree="events")
            for rows in (4, 5, 100):
                with self.subTest(rows=rows), mock.patch.object(bdt_inputs, "CHUNK_ROWS", rows):
                    _, chunks = bdt_inputs.read_columns(file, {"tree": "events"}, ["x", "event"], [], [], notes := [])
                    self.assertEqual([v for c in chunks for v in c["event"].tolist()], list(range(15)))
                    self.assertEqual(len(notes), 1)
                    self.assertRegex(notes[0], "has 20 entries.* hold only 15: 15 rows were read")
            whole = table_reader.branch_array                           # x holds 12, event 15: refused, and no warning about rows that were read
            with mock.patch.object(table_reader, "branch_array", side_effect=lambda found, name, library, start, stop:
                                   whole(found, name, library, start, min(stop, 12) if name == "x" else stop)), self.assertRaisesRegex(bdt_inputs.InputError, "differ in their number of rows"):
                bdt_inputs.read_columns(file, {"tree": "events"}, ["x", "event"], [], [], notes := [])
            self.assertEqual(notes, [])

    def test_what_is_no_tree_is_refused(self):
        import numpy as np
        import uproot
        path = self.write("events.root", {"x": np.array([1.0])})
        with uproot.update(path) as handle:
            handle["h"] = np.histogram([1.0], bins=2)
        for name in ("events/x", "h"):
            with self.subTest(name), self.assertRaisesRegex(bdt_inputs.InputError, "not a TTree"):
                bdt_inputs.read_columns(path, {"tree": name}, ["x"], [], [], [])

    def test_a_class_derived_from_ttree_is_read(self):
        import numpy as np
        import uproot
        path = self.write("events.root", {"x": np.array([1.0, 2.0])})
        with uproot.open(path) as file:
            tree = file["events"]
            tree.__class__ = type("MyTree", (type(tree),), {"classname": "MyTree"})
            with self.opened(tree):
                _, chunks = bdt_inputs.read_columns(path, {"tree": "events"}, ["x"], [], [], [])
                self.assertEqual(chunks[0]["x"].tolist(), [1.0, 2.0])

    def test_a_colon_in_the_path_names_no_object(self):
        import numpy as np
        self.write("good.root", {"x": np.array([1.0])})
        named = self.write("good.root:events.root", {"x": np.array([3.0])})
        self.assertEqual(self.read(named, ["x"])["x"], [3.0])
        missing = self.folder / "good.root:x.root"
        with self.assertRaises(FileNotFoundError):
            self.read(missing, ["x"])
        with self.assertRaisesRegex(bdt_inputs.InputError, "no such file"):
            bdt_inputs.read_columns(missing, {"tree": "events"}, ["x"], [], [], [])


if __name__ == "__main__":
    unittest.main()
