"""Part 9 of 9 of the committed covariance set, rebuilt (slow tier; covariance_set_members.py)."""
import unittest

from tests.skills.hep_statistics.covariance_set_members import READY, REASON, check_part


class CovarianceSetPart9(unittest.TestCase):
    @unittest.skipUnless(READY, REASON)
    def test_members_rebuild_and_pass(self):
        check_part(self, 9)


if __name__ == "__main__":
    unittest.main()
