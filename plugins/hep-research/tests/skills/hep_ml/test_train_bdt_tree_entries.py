"""train_bdt.py takes from each branch of a TTree as many entries as the tree has (sci-fix BDT-ROOT-ENTRIES-BEYOND-TREE).

TBranch::Fill can give branches more entries than their tree. In 0.99.1 a run trained on them, without a warning, when label, weight, event number,
mass and all features held them. Oracles: what ROOT itself reads from a file that ROOT wrote (fixtures/root_tree_entries), and every number of
entries of the tree from 18 to 40 with 40 entries in each branch. All runs go through main() of the script. All data are SYNTHETIC."""
import contextlib
import csv
import importlib.util
import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "scripts"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "root_tree_entries"
HAS_BACKENDS = all(importlib.util.find_spec(name) for name in ("numpy", "xgboost", "uproot", "awkward"))


@unittest.skipUnless(HAS_BACKENDS, "xgboost, uproot and awkward not installed")
class TreeEntries(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.root = json.loads((FIXTURE / "root_values.json").read_text(encoding="utf-8"))["trees"]

    def train(self, path, tree, name="run", expected=0):
        """The text of scores.csv of a run on this tree, and its rows."""
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        import train_bdt
        config = {"features": ["x1", "x2"], "label": "label", "signal_label": 1, "weight": "weight", "event_number": "event", "id": "event", "mass_column": "mass",
                  "tree": tree, "folds": 3, "backend": "xgboost", "seed": 3, "n_threads": 1, "objective": "auc",
                  "hyperparameters": {"max_depth": [2], "learning_rate": [0.3], "n_estimators": [5]}}
        (self.folder / "config.json").write_text(json.dumps(config), encoding="utf-8")
        said, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(errors):
            code = train_bdt.main(["--data", str(path), "--config", str(self.folder / "config.json"), "--negative-weights", "reject",
                                   "--out-dir", str(self.folder / name)])
        self.said = said.getvalue()
        self.assertEqual(code, expected, self.said + errors.getvalue())
        if code:
            return None
        text = (self.folder / name / "scores.csv").read_text(encoding="utf-8")
        return text, list(csv.DictReader(io.StringIO(text)))

    def as_root_reads(self, name):
        rows = self.train(FIXTURE / "trees.root", name)[1]
        columns = self.root[name]["columns"]
        self.assertEqual(len(rows), self.root[name]["entries"])
        self.assertEqual([(int(r["id"]), int(r["label"]), float(r["weight"])) for r in rows],
                         list(zip(columns["event"], columns["label"], columns["weight"])))

    def test_the_rows_are_those_that_root_reads(self):
        self.as_root_reads("all_longer")

    def test_a_longer_label_alone(self):
        self.as_root_reads("label_longer")

    def written(self):
        """A function that writes a file whose tree says that it has n entries, while each branch has 40, and the columns."""
        import numpy as np
        import uproot
        rng = np.random.default_rng(8)
        path = self.folder / "written.root"
        columns = {"event": np.arange(40), "label": np.arange(40) % 2, "weight": np.ones(40), "mass": rng.normal(5.0, size=40),
                   "x1": rng.normal(np.arange(40) % 2), "x2": rng.normal(size=40)}
        with uproot.recreate(path, compression=None) as handle:
            handle.mktree("events", {name: values.dtype for name, values in columns.items()})
            for first in range(0, 40, 10):
                handle["events"].extend({name: values[first:first + 10] for name, values in columns.items()})
        with uproot.open(path) as handle:
            stored = struct.pack(">qqq", 40, *(handle["events"].member(name) for name in ("fTotBytes", "fZipBytes")))
        content = path.read_bytes()
        self.assertEqual(content.count(stored), 1)      # fEntries of the tree and the two members after it

        def write(entries):
            path.write_bytes(content.replace(stored, struct.pack(">q", entries) + stored[8:]))
        return write, path, columns

    def test_every_number_of_entries_of_the_tree(self):
        """The events are numbered from 0, so a tree with n entries has the events 0 to n - 1; the baskets end at 10, 20, 30 and 40.
        With fewer than 18 the run is refused: too few events for three folds with a validation part."""
        import uproot
        write, path, columns = self.written()
        for entries in range(18, 41):
            write(entries)
            with uproot.open(path) as handle:           # the control: the tree has n entries, and each branch, read alone, still has 40
                self.assertEqual(handle["events"].num_entries, entries)
                self.assertEqual({len(handle["events"][name].array(library="np")) for name in columns}, {40})
            with self.subTest(entries=entries):
                rows = self.train(path, "events", f"run{entries}")[1]
                self.assertEqual([int(row["id"]) for row in rows], list(range(entries)))

    def test_a_tree_with_more_entries_than_its_branches(self):
        """The rows that exist are used, and the output says how many the tree has. A tree that fits its branches gives no such warning."""
        write, path, _ = self.written()
        for entries, warned in ((55, 1), (40, 0), (30, 0)):
            with self.subTest(entries=entries):
                write(entries)
                rows = self.train(path, "events", f"run{entries}")[1]
                self.assertEqual([int(row["id"]) for row in rows], list(range(min(entries, 40))))
                found = [text for text in json.loads(self.said)["warnings"] if "entries" in text and "needed branches" in text]
                self.assertEqual(len(found), warned, found)
                if warned:
                    self.assertIn("has 55 entries, but the needed branches hold only 40: 40 rows were read", found[0])

    def test_short_branches_of_a_file_from_root(self):
        """All needed branches equally short: used, with a warning. One short and the others longer than the tree: refused, with the lengths within the
        tree, and no word on rows that were read."""
        self.assertEqual(self.root["all_short"], {"entries": 60, "branch_entries": dict.fromkeys(self.root["plain"]["columns"], 40)})
        rows = self.train(FIXTURE / "trees.root", "all_short")[1]
        self.assertEqual([int(row["id"]) for row in rows], self.root["plain"]["columns"]["event"][:40])
        self.assertIn("has 60 entries, but the needed branches hold only 40: 40 rows were read", self.said)
        self.assertEqual(self.root["short_label"]["branch_entries"], {**self.root["all_longer"]["branch_entries"], "label": 20})
        self.train(FIXTURE / "trees.root", "short_label", "refused", expected=2)
        self.assertRegex(self.said, "differ in their number of rows.*'label': 20")
        self.assertRegex(self.said, "'event': 60")
        self.assertNotIn("rows were read", self.said)
        self.assertFalse((self.folder / "refused" / "scores.csv").exists())

    def test_entries_beyond_the_tree_change_nothing(self):
        """The invariant: the two trees agree in their 60 entries and differ in what the branches hold after them."""
        self.assertEqual(self.root["all_longer"]["columns"], self.root["plain"]["columns"])
        self.assertEqual(self.train(FIXTURE / "trees.root", "all_longer", "longer")[0], self.train(FIXTURE / "trees.root", "plain", "plain")[0])

    def test_the_file_holds_further_entries(self):
        """The negative control: a branch read by itself, as 0.99.1 did, gives 90 entries, and ROOT counts them, too."""
        import uproot
        with uproot.open(FIXTURE / "trees.root") as handle:
            tree = handle["all_longer"]
            self.assertEqual((tree.num_entries, self.root["all_longer"]["entries"]), (60, 60))
            read = {name: len(tree[name].array(library="np")) for name in self.root["all_longer"]["columns"]}
        self.assertEqual(read, self.root["all_longer"]["branch_entries"])
        self.assertEqual(set(read.values()), {90})


if __name__ == "__main__":
    unittest.main()
