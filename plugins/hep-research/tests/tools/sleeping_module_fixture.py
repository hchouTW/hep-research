"""Fixture for tests/tools/test_run_all_checks.py: a test module that never finishes in time and prints first, without
flushing (not discovered: the file name does not start with test_)."""
import sys
import time
import unittest


class Sleeps(unittest.TestCase):
    def test_sleeps(self):
        print("a line of stdout")
        print("fixture: seed 20261231", *(f"line {i}" for i in range(30)), sep="\n", end="", file=sys.stderr)
        time.sleep(60)
