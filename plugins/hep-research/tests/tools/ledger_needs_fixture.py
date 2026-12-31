"""Tests for test_run_required_backends.py, which reads from their code what they need. They are not run: no package
hep_fixture_* exists."""
import importlib.util
import unittest

try:
    import hep_fixture_top
except ImportError:
    hep_fixture_top = None


def skip_for_awkward(case):
    case.skipTest("awkward not installed")


class Needs(unittest.TestCase):
    def test_nothing(self):
        """A docstring that names pyarrow is not a need."""

    @unittest.skipUnless(importlib.util.find_spec("hep_fixture_sought"), "a package is missing")
    def test_skip_condition(self):
        pass

    @unittest.skipIf(True, "PyTorch and scikit-learn are not installed")
    def test_skip_reason(self):
        pass

    def test_reason_in_a_helper(self):
        skip_for_awkward(self)

    def load(self):
        import hep_fixture_imported.part as part
        return part

    def test_import_in_a_method(self):
        self.load()

    @unittest.skipIf(hep_fixture_top is None, "a package is missing")
    def test_import_at_the_top(self):
        pass


@unittest.skipUnless(importlib.util.find_spec("pyhf"), "a package is missing")
class Base(unittest.TestCase):
    pass


class Inherits(Base):
    def test_nothing(self):
        pass
