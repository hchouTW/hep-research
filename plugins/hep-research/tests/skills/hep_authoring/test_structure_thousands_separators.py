"""Numbers with thousands separators in check_manuscript.py --structure: 20,062 is one number, not 20 and 062. Oracle:
the value written by hand in each case. Every manuscript is SYNTHETIC; numbers are placeholders."""
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-authoring" / "scripts"))
from communication_lib import manuscript_text as T  # noqa: E402
from communication_lib import structure as S  # noqa: E402


def values(text):
    return [n["value"] for n in S._numbers(text)]


def summary(abstract, body):
    with tempfile.TemporaryDirectory() as folder:
        main = Path(folder) / "main.tex"
        main.write_text("\\documentclass{article}\n\\begin{document}\n\\begin{abstract}\n" + abstract
                        + "\n\\end{abstract}\n\\section{Results}\n" + body + "\n\\end{document}\n", encoding="utf-8")
        return S.run(T.read_manuscript(main))["summary_numbers"]


class ReadingNumbers(unittest.TestCase):
    def test_a_separator_joins_groups_of_three_digits(self):
        for text in ("20,062", "20{,}062", "20\\,062", "20\u2009062", "20\u202f062", "20\u200a062"):
            with self.subTest(text=text):
                self.assertEqual(values(f"We select {text} events."), [Decimal(20062)])
        self.assertEqual(values("1,234,567.89 s"), [Decimal("1234567.89")])

    def test_the_text_and_the_precision_stay_as_written(self):
        [number] = S._numbers("We select 20,062 events.")
        self.assertEqual((number["text"], number["decimals"], number["pos"]), ("20,062", 0, 10))

    def test_powers_of_ten_and_uncertainties(self):
        self.assertEqual(values(r"$1,200 \times 10^{3}$"), [Decimal(1200000)])
        self.assertEqual(S._uncertainty_groups(r"$20,062 \pm 1,200 \pm 3{,}400$"), [[Decimal(1200), Decimal(3400)]])

        self.assertEqual(S._uncertainty_groups(r"$5 \pm 20,0625 \pm 3$"), [])

    def test_a_number_directly_after_a_command(self):
        for text, expected in ((r"$\sim20,062$", [20062]), (r"$\approx20{,}062$", [20062]), (r"$5\pm1,200$", [5, 1200]),
                               (r"$2\times10^{3}$", [2000]), (r"$3\times20,062$", [3, 20062]), (r"$\tfrac12$", []), (r"$\sqrt13$", [])):
            with self.subTest(text=text):
                self.assertEqual(values(text), [Decimal(v) for v in expected])
        self.assertEqual([n["pos"] for n in S._numbers(r"$\sim20,062$")], [5])

    def test_a_tight_list_of_three_digit_numbers_is_read_as_one(self):
        self.assertEqual(values("100,200,300"), [Decimal(100200300)])  # ambiguous; numbers.py reads it the same way

    def test_lists_and_other_groups_stay_apart(self):
        for text, expected in (("10, 20 and 062", [10, 20, 62]), ("bins 1,2,3", [1, 2, 3]), ("20,0625", [20, 625]),
                               ("2024,062", [2024, 62]), ("20, 062", [20, 62]), ("1.5\\,300", [Decimal("1.5"), 300])):
            with self.subTest(text=text):
                self.assertEqual(values(text), [Decimal(v) for v in expected])


class SummaryNumbers(unittest.TestCase):
    def test_the_same_number_written_differently_is_found(self):
        result = summary("We select 20,062 events.", "The selection keeps $20062$ events.")
        self.assertEqual([(r["number"], r["status"]) for r in result["numbers"]], [("20,062", "in-body")])
        self.assertEqual(result["findings"], [])

    def test_a_number_directly_after_a_command_is_found(self):
        self.assertEqual(summary(r"We select $\sim20,062$ events.", "We keep 20,062 events.")["findings"], [])

    def test_a_group_of_digits_is_not_taken_for_the_number(self):
        result = summary("We select 20,062 events.", "There are 20 runs and 62 files.")
        self.assertEqual([(r["number"], r["status"]) for r in result["numbers"]], [("20,062", "not-in-body")])

    def test_equal_values_of_different_quantities_give_no_finding(self):
        result = summary("We select 20,062 events in 20,062 s.", "The run of 20,062 s holds 20,062 events.")
        self.assertEqual(result["findings"], [])


if __name__ == "__main__":
    unittest.main()
