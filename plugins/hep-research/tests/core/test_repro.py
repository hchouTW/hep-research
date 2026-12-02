"""core/repro.py: the HEP_RESEARCH_REPRODUCIBLE switch, 12-significant-digit rounding and the host-neutral
environment block (H-XPLAT)."""
import json
import math
import os
import platform
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core import repro  # noqa: E402


class Switch(unittest.TestCase):
    def test_only_exactly_one_is_on(self):
        for value, want in (("1", True), ("0", False), ("", False), ("true", False), ("yes", False), (" 1", False)):
            with mock.patch.dict(os.environ, {repro.VARIABLE: value}):
                self.assertIs(repro.reproducible(), want, value)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(repro.VARIABLE, None)
            self.assertFalse(repro.reproducible())

    def test_on_restores_the_previous_value(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(repro.VARIABLE, None)
            with repro.on():
                self.assertTrue(repro.reproducible())
            self.assertNotIn(repro.VARIABLE, os.environ)
            os.environ[repro.VARIABLE] = "0"
            with repro.on():
                self.assertTrue(repro.reproducible())
            self.assertEqual(os.environ[repro.VARIABLE], "0")

    def test_on_restores_after_an_exception(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(repro.VARIABLE, None)
            with self.assertRaises(RuntimeError), repro.on():
                raise RuntimeError("boom")
            self.assertNotIn(repro.VARIABLE, os.environ)


class Rounding(unittest.TestCase):
    def test_floats_to_twelve_significant_digits(self):
        self.assertEqual(repro.round_float(0.1 + 0.2), 0.3)
        self.assertEqual(repro.round_float(6.4394109427811344e-06), 6.43941094278e-06)
        self.assertEqual(repro.round_float(-123456.78901234567), -123456.789012)
        self.assertEqual(repro.round_float(5e-324), 5e-324)
        self.assertEqual(repro.round_float(0.0), 0.0)
        self.assertEqual(math.copysign(1.0, repro.round_float(-0.0)), -1.0)

    def test_idempotent(self):
        for x in (math.pi, 1 / 3, 2.0 ** 0.5 * 1e-200, 1.7976931348623157e308, 6.02214076e23):
            once = repro.round_float(x)
            self.assertEqual(repro.round_float(once), once)
            self.assertLessEqual(abs(once - x), 5e-12 * abs(x))

    def test_tree_leaves_other_types(self):
        doc = {"a": [1, True, None, "0.30000000000000004", 0.1 + 0.2, (2.0 / 3.0,)], "b": {"n": 7, "x": False},
               "inf": math.inf, "ninf": -math.inf}
        got = repro.round_floats(doc)
        self.assertEqual(got["a"][:4], [1, True, None, "0.30000000000000004"])
        self.assertIs(got["a"][1], True)
        self.assertIsInstance(got["a"][0], int)
        self.assertEqual(got["a"][4], 0.3)
        self.assertEqual(got["a"][5], [0.666666666667])
        self.assertEqual(got["b"], {"n": 7, "x": False})
        self.assertEqual((got["inf"], got["ninf"]), (math.inf, -math.inf))
        self.assertTrue(math.isnan(repro.round_floats([math.nan])[0]))
        self.assertEqual(doc["a"][4], 0.1 + 0.2)  # the input is not changed

    def test_maybe_round_follows_the_switch(self):
        with mock.patch.dict(os.environ, {repro.VARIABLE: "0"}):
            self.assertEqual(repro.maybe_round({"x": 0.1 + 0.2})["x"], 0.1 + 0.2)
        with mock.patch.dict(os.environ, {repro.VARIABLE: "1"}):
            self.assertEqual(repro.maybe_round({"x": 0.1 + 0.2})["x"], 0.3)

    def test_written_text_reads_back_to_the_rounded_value(self):
        x = repro.round_floats({"v": 1.0 / 7.0})
        self.assertEqual(json.loads(json.dumps(x)), x)
        self.assertEqual(json.dumps(x), '{"v": 0.142857142857}')


class Environment(unittest.TestCase):
    def test_normal_run_keeps_the_host(self):
        with mock.patch.dict(os.environ, {repro.VARIABLE: "0"}):
            self.assertEqual(repro.environment(), {"python": platform.python_version(),
                                                   "platform": platform.platform(terse=True)})
            self.assertEqual(repro.environment(platform=False, numpy="2.4.6"),
                             {"python": platform.python_version(), "numpy": "2.4.6"})
            self.assertEqual(repro.host_value("2.4.6"), "2.4.6")

    def test_reproducible_run_records_no_host(self):
        with mock.patch.dict(os.environ, {repro.VARIABLE: "1"}):
            self.assertEqual(repro.environment(), {"python": "3", "platform": repro.NOT_RECORDED})
            self.assertEqual(repro.environment(platform=False, numpy="2.4.6", scipy="1.16"),
                             {"python": "3", "numpy": repro.NOT_RECORDED, "scipy": repro.NOT_RECORDED})
            self.assertEqual(repro.host_value("2.4.6"), repro.NOT_RECORDED)
            text = json.dumps(repro.environment(sympy="1.14.0"))
            for host in (platform.python_version(), platform.platform(terse=True), "1.14.0"):
                self.assertNotIn(host, text)


if __name__ == "__main__":
    unittest.main()
