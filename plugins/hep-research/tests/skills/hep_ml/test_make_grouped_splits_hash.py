"""Lane O2: the hash mode of make_grouped_splits.py. Skeleton from step S1, to be filled by the lane."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class MakeGroupedSplitsHashTests(unittest.TestCase):
    def test_split_manifest_fixture(self):
        """The split manifest this lane writes (I4)."""
        manifest = checks.strict_json(checks.FIXTURES / "split_manifest_hash.json")
        self.assertEqual(checks.manifest_problems(manifest), [])


if __name__ == "__main__":
    unittest.main()
