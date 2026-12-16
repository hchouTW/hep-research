"""check_manuscript.py --structure: float references and order, definitions before use, abstract and conclusion numbers
absent from the body, on LaTeX (through --main includes) and on Markdown (a reader of its own). Oracles: each planted
defect is reported with its code; a clean draft reports none of them; findings never change the exit code; --numbers
keeps its own exit behaviour; a Markdown main is read only by --structure. Every manuscript is SYNTHETIC; numbers are
placeholders."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-authoring" / "scripts"
SCRIPT = SCRIPTS / "check_manuscript.py"
PATTERNS_FILE = PLUGIN / "skills" / "hep-authoring" / "assets" / "paper" / "manuscript-definition-patterns.json"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(SCRIPTS))
from communication_lib import manuscript_text as T  # noqa: E402
from communication_lib import structure as S  # noqa: E402

MAIN = r"""\documentclass{article}
\usepackage{siunitx}
\input{numbers}
\newcommand{\pair}[2]{#1/#2}
\begin{document}
\title{A SYNTHETIC measurement (LHC)}
\begin{abstract}
We measure $R = \RatioFull$ at \SI{13.6}{\TeV} with a BDT. The total uncertainty is 0.25 and the yield is \num{4.2e3}.
A further value is 9.87 and \pair{1}{2} and \Hidden.
\end{abstract}
\section{Introduction}
A boosted decision tree (BDT) is used, and the MVA output is cut. See Fig.~\ref{fig:second} and Fig.~\ref{fig:first}.
\input{sections/results}
\section{Conclusions}
The ratio is $R = 1.0$, the total uncertainty 0.25 and the energy \SI{13.6}{\TeV}.
\end{document}
"""
NUMBERS = r"""% written by render_results.py (SYNTHETIC)
\newcommand{\RatioValue}{1.02}
\newcommand{\RatioUnc}{0.05}
\newcommand{\RatioFull}{\RatioValue \pm \RatioUnc}
"""
RESULTS = r"""\section{Results}
The transverse momentum $p_{\mathrm{T}}$ is required to be large; $\kappa$ is used before it is defined.
Here $\kappa$ denotes the coupling. The data were taken at \SI{13.6}{\TeV}, giving a yield of 4200 events.
The ratio is $R = \RatioValue \pm 0.15\,(\mathrm{stat}) \pm 0.20\,(\mathrm{syst})$, i.e. \num{1.02(5)} overall.
\begin{figure}\caption{First figure (SYNTHETIC).}\label{fig:first}\end{figure}
\begin{figure}\caption{Second figure (SYNTHETIC), cf. Fig.~\ref{fig:second}.}\label{fig:second}\end{figure}
\begin{table}\caption{Referenced only here: Table~\ref{tab:own} (SYNTHETIC).}\label{tab:own}\end{table}
\begin{figure}\caption{Never referenced (SYNTHETIC).}\label{fig:never}\end{figure}
"""
CLEAN = r"""\documentclass{article}
\begin{document}
\begin{abstract}
We measure the ratio $R$, defined as the placeholder ratio, to be $R = 1.02 \pm 0.05$ (SYNTHETIC).
\end{abstract}
\section{Introduction}
The ratio $R$ is the quantity of interest, shown in Fig.~\ref{fig:a} and Table~\ref{tab:b}.
\section{Results}
The measured ratio is $R = 1.02 \pm 0.05$.
\begin{figure}\caption{Placeholder (SYNTHETIC).}\label{fig:a}\end{figure}
\begin{table}\caption{Placeholder (SYNTHETIC).}\label{tab:b}\end{table}
\section{Conclusions}
The ratio is $R = 1.02 \pm 0.05$.
\end{document}
"""
MD = """# 合成論文（SYNTHETIC）

## 摘要

本文以增強決策樹（BDT）量測比值 $R = 1.02 \\pm 0.05$，總不確定度 0.25，並使用 MC 模擬。另有 6.66。

## 引言

大型強子對撞機（LHC）的資料。見 @fig:b 與 @fig:a。蒙地卡羅（MC）模擬。

## 結果

橫動量 $p_T$ 為主要變數，而 $\\eta$ 未定義。比值 $R = 1.02 \\pm 0.15 \\pm 0.20$。

![第一張圖（SYNTHETIC）](a.png){#fig:a}

![第二張圖（SYNTHETIC）](b.png){#fig:b}

: 只在自身標題中引用 @tbl:c {#tbl:c}

## 結論

比值為 1.02，總不確定度 0.25。
"""


def run(*args):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout, p.stderr


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class Tex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        d = Path(cls.scratch.name)
        cls.main = write(d / "main.tex", MAIN)
        write(d / "numbers.tex", NUMBERS)
        write(d / "sections" / "results.tex", RESULTS)
        cls.clean = write(d / "clean" / "main.tex", CLEAN)
        code, out, _ = run("--main", cls.main, "--structure", "--format", "json")
        cls.code, cls.rep = code, json.loads(out)
        cls.st = cls.rep["structure"]

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def codes(self, part):
        return [f["code"] for f in self.st[part]["findings"]]

    def test_exit_code_is_unaffected(self):
        code0, _, _ = run("--main", self.main)
        self.assertEqual(self.code, code0)
        self.assertIn("structure (advisory)", self.rep["checks_run"])
        self.assertTrue(all(f["severity"] == "advisory" and f["label"] == "heuristic" for f in self.st["findings"]))

    def test_floats_read_through_includes(self):
        msgs = " ".join(f["message"] for f in self.st["float_references"]["findings"])
        self.assertIn("tab:own is referenced only from its own caption", msgs)
        self.assertIn("fig:never is never referenced", msgs)
        self.assertIn("fig:first is placed where fig:second is expected", msgs)
        locs = {r["label"]: r["location"] for r in self.st["float_references"]["floats"]}
        self.assertTrue(locs["fig:first"].startswith("results.tex:"), locs)

    def test_definitions_abstract_on_its_own(self):
        terms = {(t["scope"], t["term"]): t for t in self.st["definitions"]["terms"]}
        self.assertEqual(terms[("abstract", "BDT")]["status"], "no-definition-found")
        self.assertNotIn(("body", "BDT"), terms)  # defined at first use in the body
        self.assertEqual(terms[("body", "MVA")]["status"], "no-definition-found")
        self.assertEqual(terms[("body", "\\kappa")]["status"], "used-before-definition")
        self.assertNotIn(("body", "p_{T}"), terms)  # "the transverse momentum $p_T$"
        self.assertNotIn(("abstract", "LHC"), terms)  # the title block is not checked
        self.assertNotIn(("abstract", "CL"), terms)
        for t in self.st["definitions"]["terms"]:
            self.assertNotIn(t["term"], ("GeV", "TeV", "\\sigma", "\\pm"))

    def test_summary_numbers_with_macros_siunitx_and_quadrature(self):
        rows = {(r["region"], r["number"]): r for r in self.st["summary_numbers"]["numbers"]}
        self.assertEqual(rows[("abstract", "1.02")]["status"], "in-body")          # \RatioFull expanded
        self.assertEqual(rows[("abstract", "0.25")]["status"], "derived")          # 0.15 (+) 0.20
        self.assertEqual(rows[("abstract", "13.6")]["status"], "in-body")          # \SI expanded on both sides
        self.assertEqual(rows[("abstract", "4.2e3")]["status"], "in-body")         # \num{4.2e3} vs 4200
        self.assertEqual(rows[("abstract", "0.05")]["status"], "in-body")          # \num{1.02(5)} -> 1.02 +- 0.05
        self.assertEqual(rows[("abstract", "9.87")]["status"], "not-in-body")
        self.assertEqual(rows[("conclusions", "1.0")]["status"], "in-body")        # rounding of 1.02
        unexp = {u["what"]: u["reason"] for u in self.st["summary_numbers"]["unexpanded"]}
        self.assertIn("argument", unexp["\\pair"])
        self.assertIn("not defined", unexp["\\Hidden"])

    def test_clean_draft_has_no_structure_findings(self):
        code, out, _ = run("--main", self.clean, "--structure", "--format", "json")
        rep = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(rep["structure"]["findings"], [], rep["structure"]["findings"])
        code, text, _ = run("--main", self.clean, "--structure")
        self.assertEqual(code, 0)
        self.assertIn("Structure (advisory", text)

    def test_numbers_option_keeps_its_exit_behaviour(self):
        d = Path(self.scratch.name) / "mismatch"
        main = write(d / "main.tex", CLEAN.replace(r"The ratio is $R = 1.02 \pm 0.05$.", r"The ratio is $R = 1.03 \pm 0.05$."))
        self.assertEqual(run("--main", main, "--numbers")[0], 1)
        self.assertEqual(run("--main", main, "--numbers", "--structure")[0], 1)
        self.assertEqual(run("--main", main, "--structure")[0], 0)

    def test_structure_needs_main(self):
        code, _, err = run(Path(self.scratch.name) / "clean", "--structure")
        self.assertEqual(code, 2)
        self.assertIn("--main", err)


class Markdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.md = write(Path(cls.scratch.name) / "paper.md", MD)
        cls.ms = T.read_manuscript(cls.md)
        cls.res = S.run(cls.ms)

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def test_reader_regions_and_floats(self):
        self.assertEqual([h["title"] for h in self.ms.headings], ["摘要", "引言", "結果", "結論"])
        self.assertTrue(self.ms.headings[0].get("abstract"))
        self.assertEqual([f["labels"][0] for f in self.ms.floats], ["fig:a", "fig:b", "tbl:c"])
        self.assertEqual(self.ms.conclusions(T.load_data())[0][0], self.ms.headings[3]["content_start"])

    def test_chinese_definitions_and_floats(self):
        terms = {(t["scope"], t["term"]): t["status"] for t in self.res["definitions"]["terms"]}
        self.assertEqual(terms.get(("abstract", "MC")), "no-definition-found")
        self.assertNotIn(("body", "MC"), terms)        # 蒙地卡羅（MC）
        self.assertNotIn(("abstract", "BDT"), terms)   # 增強決策樹（BDT）
        self.assertNotIn(("body", "p_{T}"), terms)     # $p_T$ 為 ...
        self.assertEqual(terms.get(("body", "\\eta")), "no-definition-found")
        codes = [f["code"] for f in self.res["float_references"]["findings"]]
        self.assertIn("structure.float_only_own_caption", codes)
        self.assertIn("structure.float_order", codes)

    def test_numbers(self):
        rows = {(r["region"], r["number"]): r["status"] for r in self.res["summary_numbers"]["numbers"]}
        self.assertEqual(rows[("abstract", "0.25")], "derived")
        self.assertEqual(rows[("abstract", "6.66")], "not-in-body")
        self.assertEqual(rows[("conclusions", "1.02")], "in-body")

    def test_cli_reads_markdown_only_with_structure(self):
        code, out, _ = run("--main", self.md, "--structure", "--format", "json")
        self.assertEqual(code, 0)
        rep = json.loads(out)
        self.assertEqual(rep["scope"]["mode"], "markdown")
        self.assertTrue(any(c["check"] == "citations" for c in rep["checks_not_run"]))
        self.assertTrue(rep["findings"])
        self.assertEqual(run("--main", self.md)[0], 2)
        self.assertEqual(run("--main", self.md, "--structure", "--numbers")[0], 2)


class DefinitionPatterns(unittest.TestCase):
    def test_patterns_cover_english_and_chinese_and_compile(self):
        import re
        d = json.loads(PATTERNS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(set(d["definition_patterns"]), {"en", "zh"})
        for lang, v in d["definition_patterns"].items():
            for kind in ("acronym", "symbol_before", "symbol_after"):
                self.assertTrue(v[kind], (lang, kind))
                for p in v[kind]:
                    re.compile(p.replace("{term}", "ABC"))
        conv = d["conventionally_undefined"]
        for x in ("GeV", "CL", "\\sigma"):
            self.assertTrue(x in conv["units"] or x in conv["acronyms"] or x in conv["symbols"], x)
        self.assertTrue(any(re.search(p, "結論") for p in d["section_titles"]["conclusions"]))

    def test_extending_the_data_suppresses_a_term(self):
        with tempfile.TemporaryDirectory() as scratch:
            md = write(Path(scratch) / "p.md", "## Abstract\n\nA synthetic test with the XYZ method.\n")
            patterns = T.load_data()
            terms = S.definitions(T.read_manuscript(md), patterns)["terms"]
            self.assertEqual([t["term"] for t in terms], ["XYZ"])
            patterns["conventionally_undefined"]["acronyms"].append("XYZ")
            self.assertEqual(S.definitions(T.read_manuscript(md), patterns)["terms"], [])


class Counting(unittest.TestCase):
    """Review fix: COUNTING_CONVENTION counts a word of any non-CJK script, accents included, as one unit, and a
    hyphen, en-dash or apostrophe compound as one."""
    def units(self, name, text):
        with tempfile.TemporaryDirectory() as d:
            ms = T.read_manuscript(write(Path(d) / name, text))
            h = [h for h in ms.headings if not h.get("abstract")][-1]
            return T.count_units(ms, h["content_start"], h["end"])

    def test_accented_and_compound_words_count_once(self):
        md = "# T\n\n## Intro\n\nM\u00fcller and Schr\u00f6dinger\u2019s na\u00efve Bethe\u2013Bloch formula.\n"
        self.assertEqual(self.units("a.md", md), 6)
        self.assertEqual(self.units("b.md", "# T\n\n## Intro\n\nMu\u0308ller wrote.\n"), 2)  # decomposed accent
        tex = "\\documentclass{article}\n\\begin{document}\n\\section{Intro}\nThe Bethe--Bloch formula of M\u00fcller.\n\\end{document}\n"
        self.assertEqual(self.units("c.tex", tex), 5)
        self.assertEqual(self.units("d.md", "# T\n\n## \u5f15\u8a00\n\n\u5408\u6210 W boson\u3002\n"), 4)  # CJK per character


if __name__ == "__main__":
    unittest.main()
