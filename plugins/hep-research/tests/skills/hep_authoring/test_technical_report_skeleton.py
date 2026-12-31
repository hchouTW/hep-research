"""The technical-report skeleton holds all chapters and the seven items as labels, its open markers are found by
check_manuscript.py, and it compiles as it is, as a report on a whole piece of work, and as a Chinese report."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PAPER = ROOT / "skills" / "hep-authoring" / "assets" / "paper"
SKELETON = PAPER / "technical-report-skeleton.tex"
CHECK = ROOT / "skills" / "hep-authoring" / "scripts" / "check_manuscript.py"

ITEMS = ("question", "inputs", "method", "reasoning", "intermediate", "checks", "result")
CHAPTERS = ("sec:summary", "sec:scope", "sec:shared", "sec:r1", "sec:together", "app:inputs")
WHOLE_WORK = ("sec:corrected", "sec:open", "app:variants", "app:derivations", "app:requests", "app:files",
              "tab:variants", "tab:requests", "tab:replaced")
# Simplified: the Fandol fonts, the fallback of ctex, lack some Traditional characters.
ZH_TITLES = {
    "Summary": "摘要", "Question and scope": "问题与范围", "Shared inputs and method": "共用输入与方法",
    "First main result": "第一项主要结果",
    "The results together, open points and next steps": "结果的整体意义、未决问题与后续工作",
    "What was corrected": "更正事项", "What is not done": "尚未完成的工作", "Input values": "输入数值",
    "Checks and variants": "检查与变体", "Long derivations": "详细推导",
    "Requests and replaced values": "要求与被取代的数值", "Files": "文件",
}
ZH_ITEMS = {
    "question": "本结果回答的问题。", "inputs": "输入与假设。", "method": "步骤、方程与设置。",
    "reasoning": "各步骤成立的理由。", "intermediate": "中间结果。", "checks": "已做与未做的检查。",
    "result": "结果、不确定度与适用范围。",
}
HEADING = re.compile(r"\\(?:sub)?section\{([^}]*)\}")


def source():
    return SKELETON.read_text(encoding="utf-8")


def whole_work(tex):
    return re.sub(r"^%W ?", "", tex, flags=re.M)


def chinese(tex):
    """Switch to the commented Chinese class, then put Chinese headings and one Chinese sentence for each item."""
    tex, n = re.subn(r"^(\\documentclass.*\{article\})$", r"% \1", tex, flags=re.M)
    tex, m = re.subn(r"^% (\\documentclass.*\{ctexart\})$", r"\1", tex, flags=re.M)
    assert (n, m) == (1, 1), "the two document classes were not found"
    tex = HEADING.sub(lambda h: h.group(0).replace(h.group(1), ZH_TITLES[h.group(1)]), tex)
    return re.sub(r"^\\label\{item:r1:(\w+)\}$", lambda i: f"{i.group(0)}\n{ZH_ITEMS[i.group(1)]}", tex, flags=re.M)


def active(tex):
    return "\n".join(line for line in tex.splitlines() if not line.startswith("%"))


def has_ctex():
    if not (shutil.which("xelatex") and shutil.which("kpsewhich")):
        return False
    probe = subprocess.run(["kpsewhich", "ctexart.cls"], capture_output=True, text=True, timeout=120)
    return bool(probe.stdout.strip())


class TechnicalReportSkeleton(unittest.TestCase):
    def assert_labels(self, text, names, form="\\label{%s}"):
        for name in names:
            with self.subTest(label=name):
                self.assertEqual(text.count(form % name), 1)

    def compile(self, engine, tex):
        """Compile twice; every chapter and item is in the .aux file, no reference and no character is missing."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "main.tex").write_text(tex, encoding="utf-8")
            for _ in range(2):
                res = subprocess.run([engine, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape",
                                      "main.tex"], capture_output=True, text=True, errors="replace", timeout=600, cwd=d)
                self.assertEqual(res.returncode, 0, res.stdout[-2000:])
            self.assertTrue((d / "main.pdf").is_file())
            log = (d / "main.log").read_text(encoding="utf-8", errors="replace")
            aux = (d / "main.aux").read_text(encoding="utf-8", errors="replace")
        for bad in ("Missing character", "undefined references", "multiply defined", "Overfull \\hbox"):
            with self.subTest(log=bad):
                self.assertEqual([line for line in log.splitlines() if bad in line], [])
        self.assert_labels(aux, CHAPTERS + tuple(f"item:r1:{i}" for i in ITEMS), "\\newlabel{%s}")
        return aux

    def test_chapters_and_items(self):
        tex = active(source())
        self.assert_labels(tex, CHAPTERS + tuple(f"item:r1:{i}" for i in ITEMS))
        places = [tex.index("\\label{%s}" % c) for c in CHAPTERS]
        self.assertEqual(places, sorted(places))
        self.assertEqual(len(re.findall(r"\\label\{item:", tex)), len(ITEMS))

    def test_whole_work_parts_are_commented(self):
        self.assertNotRegex(active(source()), "|".join(WHOLE_WORK))
        self.assert_labels(active(whole_work(source())), CHAPTERS + WHOLE_WORK)

    def test_open_markers_are_reported(self):
        tex = source()
        for marker in ("VALUE", "CITATION", "WARRANT"):
            self.assertRegex(active(tex), r"\[%s NEEDED: [^\]]+\]" % marker)
        # check_manuscript.py reports each line with one of the first two; it does not know the third.
        expected = {f"main.tex:{n}" for n, line in enumerate(tex.splitlines(), 1)
                    if re.search(r"\[(?:VALUE|CITATION) NEEDED", line)}
        with tempfile.TemporaryDirectory() as td:
            shutil.copy(SKELETON, Path(td) / "main.tex")
            res = subprocess.run([sys.executable, "-I", str(CHECK), td, "--format", "json"], capture_output=True,
                                 text=True, timeout=300)
        findings = json.loads(res.stdout)["findings"]
        self.assertEqual({f["code"] for f in findings}, {"manuscript.todo_marker"})
        self.assertEqual({f["location"] for f in findings}, expected)

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_compiles_with_pdflatex(self):
        self.compile("pdflatex", source())

    @unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
    def test_whole_work_alternative_compiles(self):
        aux = self.compile("pdflatex", whole_work(source()))
        self.assert_labels(aux, WHOLE_WORK, "\\newlabel{%s}")

    def test_chinese_report_keeps_chapters_and_items(self):
        if not has_ctex():
            self.skipTest("xelatex or the ctex bundle is not installed")
        for name, tex in (("one topic", source()), ("whole work", whole_work(source()))):
            with self.subTest(report=name):
                zh = chinese(tex)
                aux = self.compile("xelatex", zh)
                for title in HEADING.findall(active(zh)):
                    self.assertIn(title, aux)


if __name__ == "__main__":
    unittest.main()
