"""The committed discrete-profiling study is reproduced for the true background pow1 (slow tier;
tests/examples/discrete_profile_study.py)."""
import unittest

from tests.examples.discrete_profile_study import REASON, SLOW, check_truth


class DiscreteProfileStudyPow1(unittest.TestCase):
    @unittest.skipUnless(SLOW, REASON)
    def test_study_reproduces(self):
        check_truth(self, "pow1")


if __name__ == "__main__":
    unittest.main()
