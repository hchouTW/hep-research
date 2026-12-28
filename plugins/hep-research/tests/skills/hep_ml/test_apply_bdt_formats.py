"""Lane C1: apply_bdt.py with Parquet and ROOT input: the same folds and scores as from CSV, as soon as the shared reader
has these formats; until then a clean refusal."""
import base64
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402
from tests.skills.hep_ml.test_apply_bdt import Workspace, read_csv, write_csv  # noqa: E402

sys.path.insert(0, str(checks.ML / "assets"))
import table_reader  # noqa: E402

try:
    import xgboost
except ImportError:  # the jobs for the table formats run without it; the comparison then runs in the jobs that have both
    xgboost = None


class ApplyBdtFormatsTests(Workspace):
    def compare(self, suffix, write, more=()):
        import numpy as np
        rng = np.random.default_rng(6)
        rows = 400
        x = rng.normal(size=(rows, 2))
        columns = {"event": np.arange(rows) + 2 ** 40, "pt": x[:, 0], "eta": x[:, 1]}
        path = self.folder / f"events{suffix}"
        write(path, columns)
        if xgboost is None or suffix not in table_reader.FORMATS:  # what can be said without the reader or the backend
            (self.folder / "run_summary.json").write_text("{}")
            self.apply(self.folder / "run_summary.json", path, code=2, more=more)
            if suffix not in table_reader.FORMATS:
                with self.assertRaises(table_reader.TableError):
                    table_reader.table_columns(path)
            return
        from tests.skills.hep_ml.test_apply_bdt import make_run
        numbers = columns["event"].tolist()
        run, _ = make_run(self.folder / "run", x, np.arange(rows) % 3 // 2, [str(n) for n in numbers], [n % 3 for n in numbers],
                          method="event number mod 3", key_columns=["event"], key_forms=["integer"])
        self.apply(run, path, "binary.csv", more=[*more, "--keep-columns", "pt"])
        self.apply(run, write_csv(self.folder / "events.csv", {n: v.tolist() for n, v in columns.items()}), "text.csv",
                   more=["--keep-columns", "pt"])
        self.assertEqual(read_csv(self.folder / "binary.csv"), read_csv(self.folder / "text.csv"))

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow not installed")
    def test_parquet(self):
        import pyarrow
        import pyarrow.parquet
        self.compare(".parquet", lambda path, columns: pyarrow.parquet.write_table(pyarrow.table(columns), path))

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot not installed")
    def test_root(self):
        import uproot

        def write(path, columns):
            with uproot.recreate(path) as handle:
                handle["events"] = columns
        self.compare(".root", write, more=["--tree", "events"])

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot not installed")
    def test_a_branch_made_after_the_first_events_is_refused(self):
        """Also before anything else is checked with it: the file has the columns f0, late, event of 60 events; late has 20."""
        if xgboost is None:
            self.skipTest("xgboost not installed")
        import numpy as np
        from tests.skills.hep_ml.test_apply_bdt import make_run
        (self.folder / "late.root").write_bytes(base64.b64decode((checks.FIXTURES.parent / "late_branch.root.b64").read_text()))
        x = np.random.default_rng(1).normal(size=(300, 2))
        run, _ = make_run(self.folder / "run", x, np.arange(300) % 3 // 2, [str(1000 + i) for i in range(300)], [i % 2 for i in range(300)],
                          method="event number mod 2", key_columns=["event"], key_forms=["integer"], features=("f0", "late"))
        report = self.apply(run, self.folder / "late.root", code=2, more=["--tree", "twenty"])
        self.assertRegex(report["error"], "number of rows.*'late'")


if __name__ == "__main__":
    unittest.main()
