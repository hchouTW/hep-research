"""Metamorphic suite (hep-statistics T1; Part B §7.3): every case registered through tests/core/metamorphic.py runs as
its own test method (test_<id>), and the registry itself is checked. Register new cases there, not here.
Run from the plugin root with `python3 -m unittest tests.core.test_metamorphic`.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.core import metamorphic as mm  # noqa: E402

CASES, PENDING = mm.load()


class Registry(unittest.TestCase):
    def test_ids_are_unique_and_well_formed(self):
        ids = [c.id for c in CASES]
        self.assertEqual(len(ids), len(set(ids)), "duplicate case ids")
        for i in ids:
            self.assertRegex(i, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_transformations_are_known(self):
        for c in CASES:
            self.assertIn(c.transformation, mm.TRANSFORMATIONS, c.id)
            self.assertTrue(callable(c.check), c.id)
        for p in PENDING:
            self.assertIn(p.transformation, mm.TRANSFORMATIONS)
            self.assertTrue(p.owner and p.reason)

    def test_every_transformation_is_covered(self):
        """Each §7.3 row and each deferred transformation has a case, or a Pending entry naming who adds it."""
        with_case = {c.transformation for c in CASES}
        pending = {p.transformation for p in PENDING}
        uncovered = sorted(set(mm.TRANSFORMATIONS) - with_case - pending)
        self.assertEqual(uncovered, [], "transformations with neither a case nor a pending entry")

    def test_case_modules_are_listed_once(self):
        self.assertEqual(len(mm.CASE_MODULES), len(set(mm.CASE_MODULES)))
        for name in mm.CASE_MODULES:
            self.assertTrue(re.fullmatch(r"tests\.[a-z0-9_.]+", name), name)


class Cases(unittest.TestCase):
    """One test method per registered case (added below)."""


def _method(case):
    def run_case(self):
        absent = mm.missing(case.needs)
        if absent:
            self.skipTest(f"{case.id}: needs {', '.join(absent)} (optional)")
        case.check(self)
    run_case.__doc__ = f"{case.transformation}: {case.id}"
    return run_case


for _case in CASES:
    setattr(Cases, "test_" + _case.id.replace("-", "_"), _method(_case))


if __name__ == "__main__":
    unittest.main()
