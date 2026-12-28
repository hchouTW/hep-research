"""Join JN-1 with Parquet and ROOT: the split tool gives the manifest of the CSV file, and the scores of the chain are those of CSV.

The jobs for the table formats run without the package of the trainer; there the manifests are compared and the scores are not."""
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml.test_join_bdt_chain import OF_DATA, Chain, part, toy  # noqa: E402

try:
    import xgboost
except ImportError:
    xgboost = None


class ChainFormatsTests(Chain):
    def compare(self, suffix, write, more=(), empty=None):
        """empty: the group of every seventh event is missing, stored as this value."""
        train, fresh = toy(1500, range(100, 130), 2), toy(700, range(110, 150), 3, first=90000)
        rows = {"train": train, "fresh": fresh, "lost": part(train, range(200))}
        nulls = empty is not None
        if nulls:
            for columns in (train, fresh):
                columns["run"] = ["" if i % 7 == 0 else r for i, r in enumerate(columns["run"])]
            rows["lost"] = {**part(train, range(200)), "run": [""] * 200}  # these events lost their group later
        options = ["--null-group-policy", "own-group"] if nulls else []
        tables, manifests = {}, {}
        for name, columns in rows.items():
            tables[name] = {"csv": self.table(f"{name}.csv", columns), "binary": self.folder / f"{name}{suffix}"}
            write(tables[name]["binary"], columns, empty)
        for kind, path in tables["train"].items():
            path_of, manifests[kind] = self.split(path, *options, *(more if kind == "binary" else ()), name=f"{kind}.json")
        for part_of in ("fold0", "fold1", "fold2", "groups"):
            self.assertEqual(manifests["binary"][part_of], manifests["csv"][part_of])
        self.assertEqual(sum(g.startswith("<null>:") for g in manifests["csv"]["groups"].values()), 215 * nulls)
        if xgboost is None:
            return
        run = self.train(tables["train"]["csv"], path_of)
        for name, how in (("train", ()), ("fresh", OF_DATA)):
            for kind, path in tables[name].items():
                self.apply(run, path, f"{name}_{kind}.csv", kind="data" if how else "simulation", more=[*how, *(more if kind == "binary" else ())])
            self.assert_same(self.scored(f"{name}_binary.csv"), self.scored(f"{name}_csv.csv"))
        self.assert_same(self.scored("train_binary.csv"), self.out_of_fold(run))
        if nulls:
            moved = [self.apply(run, path, code=1, more=more if kind == "binary" else ())["moved_events"] for kind, path in tables["lost"].items()]
            self.assertEqual(moved[0], moved[1])
            self.assertGreater(moved[0], 0)

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow not installed")
    def test_parquet(self):
        import pyarrow
        import pyarrow.parquet

        def write(path, columns, empty):
            kinds = {"null": pyarrow.int64(), "null text": pyarrow.string(), "null float": pyarrow.float64()}
            columns = dict(columns)
            if empty:
                convert = {"null": int, "null text": str, "null float": float}[empty]
                columns["run"] = pyarrow.array([None if r == "" else convert(r) for r in columns["run"]], type=kinds[empty])
            pyarrow.parquet.write_table(pyarrow.table(columns), path)
        for empty in (None, "null", "null text", "null float"):
            with self.subTest(empty):
                self.setUp()
                self.compare(".parquet", write, empty=empty)

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot not installed")
    def test_root(self):
        """ROOT has no nulls: a missing group is NaN in a branch of floats."""
        import numpy as np
        import uproot

        def write(path, columns, empty):
            arrays = {n: v if n == "id" else np.array([np.nan if x == "" else x for x in v]) for n, v in columns.items()}
            with uproot.recreate(path) as handle:
                handle["events"] = arrays
        for empty in (None, "nan"):
            with self.subTest(empty):
                self.setUp()
                self.compare(".root", write, more=["--tree", "events"], empty=empty)


if __name__ == "__main__":
    unittest.main()
