"""The committed discrete-profiling study is reproduced for the true background outside_family (slow tier;
tests/examples/discrete_profile_study.py)."""
import unittest

from tests.examples.discrete_profile_study import REASON, SLOW, check_truth


class DiscreteProfileStudyOutsideFamily(unittest.TestCase):
    @unittest.skipUnless(SLOW, REASON)
    def test_study_reproduces(self):
        check_truth(self, "outside_family")


if __name__ == "__main__":
    unittest.main()
