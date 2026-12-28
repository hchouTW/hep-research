"""Lane F2: bdt_inputs.py and bdt_backends.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class BdtInputsAndBackendsTests(unittest.TestCase):
    def test_table_fixture(self):
        """The table reader this lane uses (I1): ids and periods as stored."""
        import table_reader
        table = table_reader.read_table(checks.FIXTURES / "scored_sample.csv", ["id", "period", "mass"], as_stored=("id", "period"))
        self.assertEqual((table["id"][0], table["period"][0], table["mass"][0]), ("1-9007199254740993", "001", 86.496))

    @unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
    def test_xgboost_is_there(self):
        """Marks the module for the jobs that install xgboost. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("xgboost").__version__)


if __name__ == "__main__":
    unittest.main()
