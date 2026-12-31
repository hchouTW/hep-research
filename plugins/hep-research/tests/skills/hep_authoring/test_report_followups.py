"""Leftovers of the technical-reports task: thousands separators in audit_claims.py --compare, a leftover
[WARRANT NEEDED] marker in check_manuscript.py, and the font of the Chinese thesis skeleton."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT / "skills" / "hep-authoring"


def script(name, *args):
    p = subprocess.run([sys.executable, str(SKILL / "scripts" / name), *map(str, args)], capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout, p.stderr


class CompareThousands(unittest.TestCase):
    def differences(self, a, b):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("a.txt", a), ("b.txt", b)):
                (Path(d) / name).write_text(text, encoding="utf-8")
            _, out, err = script("audit_claims.py", "--compare", Path(d) / "a.txt", Path(d) / "b.txt")
        self.assertNotIn("Traceback", err)
        return [x for x in json.loads(out)["differences"] if x["check"] == "numbers"]

    def test_one_number_in_every_spelling(self):
        for text in ("1,500", "1{,}500", r"1\,500", "1\u2009500", "1\u202f500"):
            with self.subTest(text=text):
                self.assertEqual(self.differences(f"We use {text} events.", "我們使用 1500 個事例。"), [])

    def test_large_and_decimal(self):
        self.assertEqual(self.differences("N = 12,345,678 and 20,062.5 ns", "N = 12345678, 20062.5 ns"), [])

    def test_a_changed_number_is_still_found(self):
        got = self.differences("We use 1,500 events.", "我們使用 1501 個事例。")
        self.assertEqual((got[0]["only_in_a"], got[0]["only_in_b"]), (["1500"], ["1501"]))

    def test_lists_and_groups_that_are_not_thousands_stay_apart(self):
        for a, b in (("bins 1, 500", "bins 1 and 500"), ("(3,50)", "3 and 50"), ("1,5000", "1 and 5000"), ("0,500", "0 and 500"),
                     ("5,10,100 GeV", "5、10、100 GeV"), ("bins 10,20,300", "10, 20, 300"), ("runs 1,500,20", "1, 500, 20"),
                     ("10{,}20{,}300", "10, 20, 300")):
            with self.subTest(text=a):
                self.assertEqual(self.differences(a, b), [])

    def test_a_group_that_can_be_both_is_read_as_the_other_text_shows_it(self):
        for a, b in (("the point (100,200)", "(100, 200)"), (r"\cite{12,130}", "[12, 130]"), ("x_{1,200}", "1 and 200"),
                     ("(100,200) and 1,500 events", "(100, 200) and 1500 events")):
            with self.subTest(text=a):
                self.assertEqual(self.differences(a, b), [])
                self.assertEqual(self.differences(b, a), [])
        got = self.differences("1,500 events", "1 of 501 events")
        self.assertEqual((got[0]["only_in_a"], got[0]["only_in_b"]), (["1500"], ["1", "501"]))

    def test_signs_and_powers_as_before(self):
        self.assertEqual(self.differences("-1.5e-3 and +2", "-0.0015 and 2"), [])


class WarrantMarker(unittest.TestCase):
    def test_a_leftover_marker_is_reported(self):
        for marker in ("[WARRANT NEEDED: why the noise is Gaussian]", "[WARRANT NEEDED]"):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as d:
                (Path(d) / "paper.tex").write_text("\\documentclass{article}\\begin{document}\nIt holds " + marker +
                                                   ".\n\\end{document}\n", encoding="utf-8")
                code, out, err = script("check_manuscript.py", d)
                self.assertEqual(code, 1, out + err)
                self.assertIn("WARRANT NEEDED", out)


    def test_a_marker_over_two_lines_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "paper.tex").write_text("\\documentclass{article}\\begin{document}\nIt holds [WARRANT NEEDED: why the\nnoise is "
                                               "Gaussian].\n\\end{document}\n", encoding="utf-8")
            code, out, err = script("check_manuscript.py", d)
        self.assertEqual(code, 1, out + err)
        self.assertIn("WARRANT NEEDED", out)


class TraditionalFont(unittest.TestCase):
    TEX = SKILL / "assets" / "paper" / "thesis-skeleton-zh.tex"

    def test_the_guide_names_the_font(self):
        self.assertIn("bsmi00lp.ttf", (SKILL / "references" / "latex-venue-setup.md").read_text(encoding="utf-8"))

    def test_the_thesis_skeleton_loses_no_character(self):
        if shutil.which("xelatex") is None or shutil.which("kpsewhich") is None:
            self.skipTest("xelatex is not installed")
        for name in ("ctexbook.cls", "bsmi00lp.ttf"):
            if not subprocess.run(["kpsewhich", name], capture_output=True, text=True, timeout=120).stdout.strip():
                self.skipTest(f"{name} is not installed")
        text = self.TEX.read_text(encoding="utf-8")
        self.assertIn("\\chapter{緒論}", text)
        without = self.missing(text.replace("bsmi00lp.ttf", "no-such-font.ttf"))
        self.assertNotIn("錄", "".join(without))  # the headings stay complete without the font
        # 決 and other common characters that the default fonts of TeX Live lack
        self.assertEqual(self.missing(text.replace("\\chapter{緒論}", "\\chapter{緒論}\n決定、為了、說明、峰值、裡面、線性。")), [])

    def missing(self, text):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "t.tex").write_text(text, encoding="utf-8")
            p = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "t.tex"], cwd=d, capture_output=True,
                               text=True, errors="replace", timeout=600)
            self.assertEqual(p.returncode, 0, p.stdout[-2000:])
            log = (Path(d) / "t.log").read_text(encoding="utf-8", errors="replace")
        return re.findall(r"Missing character:.*", log)


if __name__ == "__main__":
    unittest.main()
