"""tests/_outputs.py numeric_differences (H-XPLAT): a fresh run and a committed output agree when the structure and
every non-numeric value are equal and the numbers are within the tolerance (default 1e-12 relative, or one step in
the 12th significant digit, the most two hosts can differ by after core/repro rounding). Negative controls: a moved
number, a changed word, a changed key, a changed type and a changed length are each reported."""
import unittest

from tests._outputs import numeric_differences, numbers_close, text_differences


class Numbers(unittest.TestCase):
    def test_default_relative_tolerance(self):
        self.assertTrue(numbers_close(1.0, 1.0 + 4e-13))
        self.assertFalse(numbers_close(1.0, 1.0 + 3e-11))
        self.assertTrue(numbers_close(0.0, 0.0))
        self.assertFalse(numbers_close(0.0, 1e-300))
        self.assertTrue(numbers_close(0.0, 1e-300, abs_tol=1e-200))

    def test_one_rounding_step_at_twelve_digits(self):
        """Neighbouring 12-digit values (a rounding-boundary flip between two C libraries) agree; two steps do not."""
        self.assertTrue(numbers_close(5.04664926974e-55, 5.04664926973e-55))
        self.assertTrue(numbers_close(1.00000000001, 1.0))
        self.assertFalse(numbers_close(1.00000000002, 1.0))
        self.assertTrue(numbers_close(9.99999999999e3, 9.99999999998e3))

    def test_non_finite(self):
        self.assertTrue(numbers_close(float("inf"), float("inf")))
        self.assertFalse(numbers_close(float("inf"), 1e308))


class Trees(unittest.TestCase):
    BASE = {"value": 6.43941094278e-06, "n": 3, "ok": True, "label": "SYNTHETIC", "none": None,
            "argv": ["python3", "tool.py", "--sigma-inv-r", "0.00043942516868300004"],
            "command": "python3 tool.py --edges 1000.0 2000.0 --sigma 0.000229244548009 --status synthetic",
            "rows": [{"x": 0.1, "y": [1.5, 2.5]}]}

    def edited(self, **kw):
        import copy
        doc = copy.deepcopy(self.BASE)
        doc.update(kw)
        return doc

    def test_equal_and_within_tolerance(self):
        self.assertEqual(numeric_differences(self.BASE, self.edited()), [])
        near = self.edited(value=6.43941094279e-06, argv=["python3", "tool.py", "--sigma-inv-r", "0.000439425168683"],
                           command="python3 tool.py --edges 1000.0 2000.0 --sigma 0.000229244548008 --status synthetic")
        self.assertEqual(numeric_differences(near, self.BASE), [])

    def test_negative_controls(self):
        cases = {"$.value": self.edited(value=6.4394e-06),
                 "$.label": self.edited(label="OBSERVED"),
                 "$.ok": self.edited(ok=False),
                 "$.n": self.edited(n=4),
                 "$.none": self.edited(none=0),
                 "$.argv[3]": self.edited(argv=["python3", "tool.py", "--sigma-inv-r", "0.000439"]),
                 "$.command": self.edited(command=self.BASE["command"].replace("synthetic", "observed")),
                 "$.rows[0].y": self.edited(rows=[{"x": 0.1, "y": [1.5]}]),
                 "$: keys": {**self.BASE, "extra": 1}}
        for where, doc in cases.items():
            with self.subTest(where=where):
                found = numeric_differences(doc, self.BASE)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(where), found)

    def test_bool_is_not_a_number(self):
        self.assertTrue(numeric_differences({"a": True}, {"a": 1}))
        self.assertTrue(numeric_differences({"a": 1}, {"a": True}))

    def test_digests_compare_exactly(self):
        a, b = "9" * 63 + "8", "9" * 64
        self.assertTrue(numeric_differences({"sha256": a}, {"sha256": b}))
        self.assertTrue(numeric_differences({"sha256": "a1" * 32}, {"sha256": "a2" * 32}))

    def test_path_overrides(self):
        a, b = {"toys": {"p": 0.051}, "fit": 1.0}, {"toys": {"p": 0.05}, "fit": 1.0}
        self.assertTrue(numeric_differences(a, b))
        self.assertEqual(numeric_differences(a, b, overrides={"$.toys.*": {"rel": 0.05}}), [])
        self.assertTrue(numeric_differences({"fit": 1.01}, {"fit": 1.0}, overrides={"$.toys.*": {"rel": 0.05}}))
        self.assertEqual(numeric_differences({"z": 1e-15}, {"z": 0.0}, overrides={"$.z": {"abs": 1e-14}}), [])


class Text(unittest.TestCase):
    def test_lines_token_by_token(self):
        old = "\\newcommand{\\muhat}{1.23456789012}\n| a | 0.5 |\n"
        self.assertEqual(text_differences("\\newcommand{\\muhat}{1.23456789013}\n| a | 0.5 |\n", old), [])
        self.assertTrue(text_differences("\\newcommand{\\muhat}{1.2346}\n| a | 0.5 |\n", old))
        self.assertTrue(text_differences("\\newcommand{\\muhat}{1.23456789012}\n| b | 0.5 |\n", old))
        self.assertEqual(text_differences("x\ny", "x"), ["line count 2 != 1"])


if __name__ == "__main__":
    unittest.main()
