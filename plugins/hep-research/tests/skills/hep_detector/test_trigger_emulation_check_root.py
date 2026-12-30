"""trigger_emulation_check.py and ROOT files: formulas (aliases) stored in a TTree are not evaluated.

uproot evaluates the aliases of a TTree as Python in arrays() and iterate(). uproot cannot write aliases, so a stand-in gives them;
the formula is harmless, and its value 12345 is the marker. The control shows that arrays() does evaluate it. The first test needs no
uproot. All data are SYNTHETIC."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-detector" / "scripts"))
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_UPROOT = all(importlib.util.find_spec(name) for name in ("numpy", "uproot", "awkward"))
if HAS_NUMPY:
    import coincidence_logic  # noqa: E402
    import trigger_emulation_check as tool  # noqa: E402


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class BranchByBranch(unittest.TestCase):
    def test_a_tree_is_never_asked_for_its_expressions(self):
        def branch(kind, values):
            return SimpleNamespace(interpretation=type(kind, (), {})(), array=lambda library: values)
        listed = [("x", branch("AsDtype", [1.0])), ("parent", branch("AsGrouped", None)), ("odd", branch("UnknownInterpretation", None)),
                  ("x", branch("AsDtype", [10.0])), ("n", branch("AsJagged", [[1, 2]]))]
        decides = {"x": branch("AsDtype", [100.0]), "n": listed[-1][1]}     # tree["x"] decides, not the last branch of that name
        tree = mock.MagicMock(spec=["classname", "iteritems", "arrays", "iterate", "aliases", "__getitem__"], classname="TTree")
        tree.iteritems.return_value = listed
        tree.__getitem__.side_effect = decides.__getitem__
        self.assertEqual(tool._root_columns(tree), {"x": [100.0], "n": [[1, 2]]})
        tree.arrays.assert_not_called()
        tree.iterate.assert_not_called()


@unittest.skipUnless(HAS_UPROOT, "uproot and awkward not installed")
class RootFiles(unittest.TestCase):
    ALIASES = {"get('HLT.a')": "event * 0 + 12345", "HLT.a": "event * 0 + 12345"}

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

    def stored(self):
        import uproot
        return mock.patch.object(uproot.TTree, "aliases", new_callable=mock.PropertyMock, return_value=self.ALIASES)

    def test_stored_formulas_are_not_evaluated(self):
        import numpy as np
        import uproot
        path = self.write("events.root", {"event": np.array([1, 2]), "HLT.a": np.array([1, 0])})
        with self.stored() as stored:
            with uproot.open(path) as file:     # the control: here the formula takes the place of the branch
                self.assertEqual(file["events"].arrays(library="np")["HLT.a"].tolist(), [12345, 12345])
            self.assertEqual(stored.call_count, 1)
            stored.reset_mock()
            for reader in (tool.read_input, coincidence_logic.read_input):
                doc, _digest = reader(path, "events")
                self.assertEqual({key: value.tolist() for key, value in doc.items()}, {"event": [1, 2], "HLT.a": [1, 0]})
            self.assertEqual(stored.call_count, 0)

    def test_the_command_counts_the_stored_decisions(self):
        import numpy as np
        recorded = self.write("recorded.root", {"event": np.array([1, 2, 3]), "HLT.a": np.array([1, 0, 1])})
        emulation = self.write("emulation.root", {"event": np.array([3, 2, 1]), "HLT.a": np.array([0, 0, 1])})
        out = io.StringIO()
        with self.stored(), contextlib.redirect_stdout(out):
            tool.main(["bits", "--recorded", str(recorded), "--emulation", str(emulation), "--key", "event", "--tree", "events", "--status", "synthetic"])
        result = json.loads(out.getvalue())
        self.assertEqual(result["events_compared"], 3, result)
        path, = result["paths"]
        self.assertEqual((path["path"], path["disagreeing_events"]), ("HLT.a", 1))

    def test_a_file_without_formulas_gives_the_same_columns_as_before(self):
        import awkward as ak
        import numpy as np
        import uproot
        columns = {"x": np.array([1.5, -2.0, np.nan]), "f": np.array([0.1, 0.2, 0.3], np.float32), "event": np.array([2 ** 53 + 1, 7, 8]),
                   "flag": np.array([True, False, True]), "v": np.arange(6.0).reshape(3, 2), "hits": ak.Array([[1.0], [], [2.0, 3.0]])}
        path = self.write("events.root", columns, {**{k: v.dtype for k, v in columns.items() if k not in ("v", "hits")},
                                                   "v": ("f8", (2,)), "hits": "var * float64"})
        with uproot.open(path) as file:
            before = dict(file["events"].arrays(library="np"))
        now, _digest = tool.read_input(path, "events")
        self.assertEqual(list(now), list(before))
        self.assertGreaterEqual(set(now), set(columns))
        for name in before:
            self.assertEqual((now[name].dtype, repr(now[name].tolist())), (before[name].dtype, repr(before[name].tolist())), name)

    def test_what_is_no_tree_is_refused(self):
        import numpy as np
        import uproot
        path = self.write("events.root", {"x": np.array([1.0])})
        with uproot.update(path) as handle:
            handle["h"] = np.histogram([1.0], bins=2)
        for name, message in (("events/x", ""), ("h", "not a TTree")):
            with self.subTest(name), self.assertRaisesRegex(tool.InputError, message):
                tool.read_input(path, name)


if __name__ == "__main__":
    unittest.main()
