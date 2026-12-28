"""Fold rules (interface I9): twelve keys with their folds, computed with sha256sum and Perl and not with the module, and
the form of the keys."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"))
import fold_rules as rules  # noqa: E402

# (values of the key columns of one event, number of folds, form of each column, method, fold)
# Hashed keys: hex(first 16 digits of `printf '%s' KEY | sha256sum`) mod K, in Perl's unsigned 64-bit integers.
TABLE = [
    ((12,), 5, ["integer"], "event number mod 5", 2),
    (("12",), 5, ["integer"], "event number mod 5", 2),
    ((1.0,), 5, ["integer"], "event number mod 5", 1),
    ((9007199254740993,), 5, ["integer"], "event number mod 5", 3),  # 2^53 + 1; through a float it would be fold 2
    (("-0.0",), 5, ["integer"], "event number mod 5", 0),  # as the number -0.0 of an .npz array
    (("-0.0", 12), 7, ["integer", "integer"], "sha256(event key) mod 7", 2),  # hashed: ["0", "12"]
    (("007",), 5, ["text"], "event number mod 5", 2),
    (("ev-7",), 7, ["text"], "sha256(event key) mod 7", 2),
    (("Run7",), 7, ["text"], "sha256(event key) mod 7", 6),
    ((1, "12.0"), 7, ["integer", "integer"], "sha256(event key) mod 7", 2),
    (("1", 9007199254740993), 7, ["integer", "integer"], "sha256(event key) mod 7", 4),
    (("007", "A"), 7, ["text", "text"], "sha256(event key) mod 7", 6),
]
# (group, salt, fold of 5, fold of 3, number in [0, 1))
GROUPS = [("run7", "s1", 1, 0, 0.128066945614), ("run7", "s2", 1, 0, 0.076165957655),
          ('["7", "12"]', "s1", 0, 2, 0.675188115721), ("\u00e9", "s1", 1, 0, 0.418113291076)]


class EventFoldTests(unittest.TestCase):
    def test_table_computed_outside_the_module(self):
        for values, folds, forms, method, fold in TABLE:
            with self.subTest(values=values):
                got = rules.assign_event_folds([[v] for v in values], folds)
                self.assertEqual((got["forms"], got["method"], got["folds"]), (forms, method, [fold]))

    def test_event_fold_of_a_single_key(self):
        self.assertEqual(rules.event_fold(12, 5), 2)
        self.assertEqual(rules.event_fold('["1", "12"]', 7), 2)
        for key, folds in ((1.0, 5), (True, 5), ("a", 1), ("a", 2.0)):
            with self.assertRaises(ValueError):
                rules.event_fold(key, folds)

    def test_one_text_value_changes_the_method_for_the_whole_column(self):
        got = rules.assign_event_folds([["12", "ev-7"]], 7)
        self.assertEqual(got["method"], "sha256(event key) mod 7")
        self.assertEqual(got["folds"][1], 2)

    def test_recorded_rule_is_applied_not_derived_again(self):
        """A new sample that holds only numbers keeps the hash of the training run; the reverse case is refused."""
        kept = rules.assign_event_folds([["12"]], 7, forms=["text"], method="sha256(event key) mod 7")
        self.assertEqual(kept["folds"], [rules.event_fold("12", 7)])
        with self.assertRaisesRegex(ValueError, "no whole number"):
            rules.assign_event_folds([["ev-7"]], 7, forms=["text"], method="event number mod 7")
        with self.assertRaisesRegex(ValueError, "does not fit"):
            rules.assign_event_folds([["1.5"]], 7, forms=["integer"])
        with self.assertRaisesRegex(ValueError, "unknown fold method"):
            rules.assign_event_folds([["1"]], 7, method="event number mod 5")

    def test_validation_part(self):
        """Hash of "validation:12" is 0.743464 of 2^64, of 'validation:["1", "12"]' 0.716486 (sha256sum and Perl)."""
        self.assertEqual([rules.is_validation("12", f) for f in (0.7434, 0.7435)], [False, True])
        self.assertEqual([rules.is_validation('["1", "12"]', f) for f in (0.7164, 0.7165)], [False, True])


class PresentCodeTests(unittest.TestCase):
    def test_same_keys_and_folds_as_train_bdt(self):
        """train_bdt.py for ordinary keys: its models and the new scripts agree on the fold of every event."""
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "scripts"))
        import train_bdt
        numbers, runs = list(range(1000, 1200)), [7 + i % 3 for i in range(200)]
        texts = [f"ev-{i}" for i in numbers]
        for names, columns in ((["event"], [numbers]), (["event"], [texts]), (["run", "event"], [runs, numbers]),
                               (["run", "event"], [texts, numbers])):
            table = dict(zip(names, columns))
            keys, how, folds = train_bdt.event_keys(table, {"event_number": names, "folds": 5}, 200)
            got = rules.assign_event_folds(columns, 5)
            method = how["method"] if isinstance(how, dict) else how
            self.assertEqual((got["keys"], got["method"], got["folds"]), (keys, method, folds))
            self.assertEqual([rules.is_validation(k, 0.25) for k in keys], [train_bdt.is_validation(k, 0.25) for k in keys])


class KeyFormTests(unittest.TestCase):
    def test_storage_does_not_matter(self):
        """Integer, whole-number float, text and text with a zero fraction: one form and the same keys."""
        for column in ([3, 0, -5], [3.0, 0.0, -5.0], ["3", "0", "-5"], ["3.0", "0.", " -5.00 "], np.array([3, 0, -5]),
                       np.array([3, 0, -5], dtype="float32"), np.array(["3", "0", "-5"])):
            self.assertEqual(rules.key_form(column), ("integer", ["3", "0", "-5"]))

    def test_negative_zero_is_zero(self):
        for column in ([-0.0], ["-0"], ["-0.0"], np.array([-0.0]), [0]):
            self.assertEqual(rules.key_form(column), ("integer", ["0"]))
            self.assertEqual(rules.keys_in_form(column, "integer"), ["0"])

    def test_text_columns(self):
        for column, keys in ((["007", "8"], ["007", "8"]), (["007.0"], ["007"]), (["+5"], ["+5"]), (["RunA"], ["RunA"]),
                             ([1.5, 2.0], ["1.5", "2"]), ([2.0 ** 53], ["9007199254740992"]), (["1e3"], ["1e3"])):
            self.assertEqual(rules.key_form(column), ("text", keys))

    def test_no_integer_passes_through_float(self):
        big = 2 ** 53 + 1
        for column in ([big], [str(big)], np.array([big]), np.array([2 ** 64 - 1], dtype="uint64")):
            form, keys = rules.key_form(column)
            self.assertEqual((form, int(keys[0]) % 2), ("integer", 1))

    def test_refused(self):
        for bad in ([True], [[1]], [{"a": 1}]):
            with self.assertRaises(ValueError):
                rules.key_form(bad)
        with self.assertRaises(ValueError):
            rules.keys_in_form([1], "number")
        with self.assertRaises(ValueError):
            rules.assign_event_folds([[1, 2], [1]], 2)

    def test_composite_key_is_a_json_list(self):
        self.assertEqual(json.loads(rules.event_key(["1", "a,b"])), ["1", "a,b"])
        self.assertEqual(rules.event_key(["1"]), "1")


class GroupFoldTests(unittest.TestCase):
    def test_table_computed_outside_the_module(self):
        for group, salt, of_five, of_three, place in GROUPS:
            with self.subTest(group=group, salt=salt):
                self.assertEqual((rules.group_fold(group, salt, 5), rules.group_fold(group, salt, 3)), (of_five, of_three))
                self.assertAlmostEqual(rules.group_fraction(group, salt), place, delta=1e-11)

    def test_salt_and_group_cannot_be_exchanged(self):
        self.assertNotEqual(rules.group_hash("a", "b"), rules.group_hash("b", "a"))
        self.assertNotEqual(rules.group_hash('x", "y', "s"), rules.group_hash("y", 's", "x'))

    def test_uniform(self):
        """3,000 groups in 5 folds: chi2 with 4 degrees of freedom below 23.5 (probability 1e-4 above), another salt moves
        most groups."""
        first = [rules.group_fold(f"run{i}", "a", 5) for i in range(3000)]
        counts = np.bincount(first, minlength=5)
        self.assertLess(float(((counts - 600) ** 2 / 600).sum()), 23.5)
        moved = np.mean([rules.group_fold(f"run{i}", "b", 5) != first[i] for i in range(3000)])
        self.assertAlmostEqual(moved, 0.8, delta=4 * (0.8 * 0.2 / 3000) ** 0.5)

    def test_group_must_be_text(self):
        with self.assertRaises(ValueError):
            rules.group_fold(7, "s", 5)


if __name__ == "__main__":
    unittest.main()
