"""Feldman and Cousins (1998) Table VI (95% CL) in full against core/stats/intervals.py (slow tier); see
tests/core/test_intervals_tables.py, which has Table IV and the entries of the fast tier."""
import unittest

from tests.core.test_intervals_tables import SLOW, TableCheck


class FeldmanCousinsTableCl95(TableCheck, unittest.TestCase):
    @unittest.skipUnless(SLOW, "slow: set HEP_SLOW_TESTS=1")
    def test_full_table_cl95(self):
        self.check_table("VI")


if __name__ == "__main__":
    unittest.main()
