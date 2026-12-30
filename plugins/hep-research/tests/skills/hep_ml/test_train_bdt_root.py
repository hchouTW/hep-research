"""train_bdt.py and ROOT files: formulas (aliases) stored in a TTree are not evaluated, and exactly the named file is opened.

uproot evaluates the aliases of a TTree as Python in arrays(), iterate() and cut=. uproot cannot write aliases, so a stand-in gives
them; the formula is harmless, and its value 12345 is the marker. The control shows that arrays() does evaluate it. The first test
needs no uproot. All data are SYNTHETIC."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "scripts"))
import train_bdt  # noqa: E402

HAS_UPROOT = all(importlib.util.find_spec(name) for name in ("numpy", "uproot", "awkward"))


class BranchByBranch(unittest.TestCase):
    """A stand-in for a tree: `listed` are its branches in the order of the file, `found` is what tree[name] gives."""

    def columns(self, listed, found=()):
        def branch(kind, values):
            return SimpleNamespace(interpretation=type(kind, (), {})(), array=lambda library, entry_stop: values[:entry_stop] if values else values)
        listed = [(name, branch(kind, values)) for name, kind, values in listed]
        first = {}
        for name, item in listed:
            first.setdefault(name, item)
        first.update({name: branch("AsDtype", values) for name, values in dict(found).items()})
        tree = mock.MagicMock(spec=["classname", "iteritems", "arrays", "iterate", "aliases", "num_entries", "__getitem__"], classname="TTree",
                              num_entries=1)
        tree.iteritems.return_value = listed
        tree.__getitem__.side_effect = first.__getitem__
        columns = train_bdt.root_columns(tree)
        tree.arrays.assert_not_called()
        tree.iterate.assert_not_called()
        return columns

    def test_a_tree_is_never_asked_for_its_expressions(self):
        self.assertEqual(self.columns([("x", "AsDtype", [1.0]), ("parent", "AsGrouped", None), ("odd", "UnknownInterpretation", None),
                                       ("n", "AsJagged", [[1, 2]])]), {"x": [1.0], "n": [[1, 2]]})

    def test_a_name_that_occurs_twice_is_the_branch_of_that_name(self):
        twice = [("a", "AsGrouped", None), ("x", "AsDtype", [1.0]), ("b", "AsGrouped", None), ("x", "AsDtype", [10.0])]
        self.assertEqual(self.columns(twice), {"x": [1.0]})                         # a/x and b/x: the first
        self.assertEqual(self.columns(twice, {"x": [100.0]}), {"x": [100.0]})       # tree["x"] decides, for example a top-level x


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

    def read(self, path):
        return train_bdt.read_table(Path(path), {"tree": "events"})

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
            self.assertEqual(self.read(path), {"x.y": [1.0, 2.0], "z": [5.0, 6.0]})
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
            before = {k: v.tolist() for k, v in file["events"].arrays(library="np").items()}
        now = self.read(path)
        self.assertEqual(list(now), list(before))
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

    def same(self, tree, expected):
        before = {k: v.tolist() for k, v in tree.arrays(library="np").items()}
        now = {k: v.tolist() for k, v in train_bdt.root_columns(tree).items()}
        self.assertEqual((list(now), now), (list(before), before))
        self.assertEqual(now, expected)

    def test_split_objects_give_the_same_columns_as_before(self):
        self.same(self.split("x", "y")[0], {"x": [1.0, 2.0], "y": [10.0, 20.0], "z": [100.0, 200.0]})
        self.same(self.split("x", "x")[0], {"x": [1.0, 2.0], "z": [100.0, 200.0]})      # a/x and b/x: the first
        tree, z = self.split("x", "y")                                                  # a/x stands before a top-level x
        z._members["fName"], z._cache_key = "x", None
        tree._lookup = {"a": tree.branches[0], "b": tree.branches[1], "x": z}
        self.same(tree, {"x": [100.0, 200.0], "y": [10.0, 20.0]})

    def test_a_branch_with_other_entries_than_the_tree(self):
        """TBranch::Fill on one branch: the tree says how many entries count, as with arrays()"""
        import numpy as np
        import uproot
        path = self.write("events.root", {"x": np.arange(15.0), "event": np.arange(15)})
        with uproot.open(path) as file:
            tree = file["events"]
            tree._members["fEntries"] = 10                      # both branches hold 5 more
            self.same(tree, {"x": list(range(10)), "event": list(range(10))})
            tree._members["fEntries"] = 20                      # both branches hold 5 less
            self.same(tree, {"x": list(range(15)), "event": list(range(15))})

    def test_what_is_no_tree_is_refused(self):
        import numpy as np
        import uproot
        path = self.write("events.root", {"x": np.array([1.0])})
        with uproot.update(path) as handle:
            handle["h"] = np.histogram([1.0], bins=2)
        for name in ("events/x", "h"):
            with self.subTest(name), self.assertRaisesRegex(train_bdt.InputError, "not a TTree"):
                train_bdt.read_table(path, {"tree": name})

    def test_a_class_derived_from_ttree_is_read(self):
        import numpy as np
        import uproot
        path = self.write("events.root", {"x": np.array([1.0, 2.0])})
        with uproot.open(path) as file:
            tree = file["events"]
            tree.__class__ = type("MyTree", (type(tree),), {"classname": "MyTree"})
            with mock.patch.object(uproot, "open", return_value={"events": tree}):
                self.assertEqual(self.read(path), {"x": [1.0, 2.0]})

    def test_a_colon_in_the_path_names_no_object(self):
        import numpy as np
        self.write("good.root", {"x": np.array([1.0])})
        named = self.write("good.root:events.root", {"x": np.array([3.0])})
        self.assertEqual(self.read(named)["x"], [3.0])
        with self.assertRaises(FileNotFoundError):
            self.read(self.folder / "good.root:x.root")


if __name__ == "__main__":
    unittest.main()
