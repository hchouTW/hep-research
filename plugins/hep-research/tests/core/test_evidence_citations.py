"""core/evidence/citations.py (paper-quality C2): the citation parser moved from hep-authoring's check_citations.py.
The script re-exports the same objects (one implementation), extract() reads .tex/.bib/.md as before, and
citation_spans() gives the same keys with offsets. Synthetic drafts only; no real paper or experiment is named."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-authoring" / "scripts"))
from core.evidence import citations as C  # noqa: E402

TEX = ("\\documentclass{article}\n% \\cite{commented}\n\\begin{document}\n"
       "A synthetic value~\\cite{a2020,b2019}. A method \\citep[see][p.~3]{c2018}.\n\\end{document}\n")
MD = "Synthetic claim [@a2020; @d2021]. Bare arXiv:0000.00001v2 and doi:10.9999/synthetic.x.\n"
BIB = ("@article{a2020, eprint={0000.00001}, archivePrefix={arXiv}}\n@string{x = {y}}\n"
       "@article{b2019, doi={https://doi.org/10.9999/SYNTHETIC.B}}\n")


class CitationParser(unittest.TestCase):
    def setUp(self):
        self.work_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work_dir, ignore_errors=True)

    def write(self, name, text):
        p = self.work_dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def test_check_citations_uses_the_core_objects(self):
        import check_citations as cc
        for name in ("CITE_RE", "PANDOC_RE", "PANDOC_KEY_RE", "ARXIV_TEXT_RE", "DOI_TEXT_RE", "BIB_ENTRY_RE",
                     "BIB_FIELD_RE", "strip_tex_comments", "parse_bib", "extract", "load_sources", "match"):
            self.assertIs(getattr(cc, name), getattr(C, name), name)

    def test_extract_tex_bib_md(self):
        cites, bib = C.extract([self.write("d.tex", TEX), self.write("r.bib", BIB), self.write("n.md", MD)])
        values = {(c["kind"], c["value"]) for c in cites}
        self.assertEqual(values, {("key", "a2020"), ("key", "b2019"), ("key", "c2018"), ("key", "d2021"),
                                  ("arxiv", "0000.00001v2"), ("doi", "10.9999/synthetic.x")})
        self.assertNotIn("commented", {c["value"] for c in cites})
        a = next(c for c in cites if c["value"] == "a2020")
        self.assertEqual(a["locations"], ["d.tex:4", "n.md:1"])
        self.assertEqual(bib["b2019"]["doi"], "10.9999/synthetic.b")
        self.assertNotIn("x", bib)

    def test_unsupported_suffix(self):
        with self.assertRaises(ValueError):
            C.extract([self.write("d.txt", "x")])

    def test_citation_spans_offsets_and_groups(self):
        text = C.strip_tex_comments(TEX)
        spans = C.citation_spans(text, ".tex")
        self.assertEqual([s["values"] for s in spans], [["a2020", "b2019"], ["c2018"]])
        for s in spans:
            self.assertTrue(text[s["start"]:s["end"]].startswith("\\cite"))
        md = C.citation_spans(MD, ".md")
        self.assertEqual([s["kind"] for s in md], ["key", "arxiv", "doi"])
        self.assertEqual(md[0]["values"], ["a2020", "d2021"])
        self.assertEqual(md[1]["identifiers"], {"arxiv": "0000.00001", "arxiv_version": "v2"})
        self.assertEqual(MD[md[2]["start"]:md[2]["end"]], "doi:10.9999/synthetic.x")
        with self.assertRaises(ValueError):
            C.citation_spans("x", ".bib")

    def test_match_identifier_then_key(self):
        sources = [{"id": "S1", "key": None, "ids": {"arxiv": "0000.00001"}, "level": "page"},
                   {"id": "S2", "key": "k2", "ids": {}, "level": "page"}]
        self.assertEqual(C.match({"kind": "key", "value": "a", "identifiers": {"arxiv": "0000.00001"}}, sources)[0]["id"], "S1")
        self.assertEqual(C.match({"kind": "key", "value": "k2", "identifiers": {}}, sources), (sources[1], "citation key"))
        self.assertEqual(C.match({"kind": "doi", "value": "k2", "identifiers": {}}, sources), (None, ""))

    def test_biblatex_and_multicite_commands(self):
        """Review fix: biblatex/natbib variants, capitalised forms, optional arguments and multicite groups."""
        text = ("\\parencite{p1} \\textcite[p.~3]{t1} \\autocite[see][]{a1} \\footcite{f1} \\Cite{c1} \\Citep{c2} "
                "\\cites{m1}{m2,m3} \\parencites(pre)(post)[see][p.~2]{m4}[][]{m5} \\nocite{n1} \\citep*{s1} "
                "\\supercite{u1} \\cite{x1} {not-a-key} \\ref{fig:a} \\label{lab}")
        spans = C.citation_spans(text, ".tex")
        self.assertEqual([s["values"] for s in spans],
                         [["p1"], ["t1"], ["a1"], ["f1"], ["c1"], ["c2"], ["m1", "m2", "m3"], ["m4", "m5"], ["n1"],
                          ["s1"], ["u1"], ["x1"]])
        cites, _ = C.extract([self.write("bl.tex", text)])
        self.assertEqual({c["value"] for c in cites},
                         {"p1", "t1", "a1", "f1", "c1", "c2", "m1", "m2", "m3", "m4", "m5", "n1", "s1", "u1", "x1"})

    def test_load_sources_rejects_non_object_sources(self):
        rec = self.write("rec.json", '{"record_version": "1.0.0", "sources": {"a": "x"}}')
        with self.assertRaises(ValueError):
            C.load_sources([rec], [])

    def test_match_prefers_the_highest_read_level(self):
        """Review fix: the result never depends on the order of the records and ledgers."""
        low = {"id": "R1", "key": "k", "ids": {"arxiv": "0000.00001"}, "level": "metadata-only"}
        high = {"id": "L1", "key": "k", "ids": {"arxiv": "0000.00001"}, "level": "full-text"}
        none = {"id": "N1", "key": "k", "ids": {"arxiv": "0000.00001"}, "level": None}
        cite = {"kind": "key", "value": "k", "identifiers": {"arxiv": "0000.00001"}}
        for order in ([low, high, none], [high, none, low], [none, low, high]):
            self.assertEqual(C.match(cite, order), (high, "identifier"))
        key_only = {"kind": "key", "value": "k", "identifiers": {}}
        self.assertEqual(C.match(key_only, [low, high])[0]["id"], "L1")
        tie = [dict(low, id="T1"), dict(low, id="T2")]
        self.assertEqual(C.match(cite, tie)[0]["id"], "T1")  # ties: first in the given order
        page = dict(low, id="P1", level="page")
        self.assertEqual(C.match(cite, [page, dict(low, id="A1", level="abstract+metadata")])[0]["id"], "P1")

    def test_read_levels_equal_the_vocabulary(self):
        import json
        vocab = json.loads((ROOT / "contracts" / "vocab" / "core.json").read_text(encoding="utf-8"))
        self.assertEqual(list(C.READ_LEVELS), list(vocab["vocabularies"]["verification_levels"]))


if __name__ == "__main__":
    unittest.main()
