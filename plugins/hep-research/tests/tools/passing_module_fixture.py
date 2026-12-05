"""Fixture for tests/tools/test_run_all_checks.py: a test module that always passes quickly, the positive control
next to sleeping_module_fixture (not discovered: the file name does not start with test_). A real test module there
made the control fail whenever that module failed for its own reasons (a stale reference inventory, 2026-12-02)."""
import unittest


class Passes(unittest.TestCase):
    def test_passes(self):
        self.assertTrue(True)
