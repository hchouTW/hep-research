"""EV4 on synthetic sources: pool rules, inspection, mutations decidable by construction, case building. No network."""
import argparse
import io
import json
import random
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

INFRA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(INFRA))

import mutate as M  # noqa: E402
import paper_pool as P  # noqa: E402

TEX = r"""\documentclass{article}
\begin{document}
\title{A synthetic search}
\begin{abstract}
We measure a cross section of 48.3 pb and set an upper limit at 95\% CL on the signal strength.
% old value 48.3 pb cross section upper limit
The excess has a local significance of 2.9 standard deviations and the data suggest that the resonance model is viable.
Limits are given assuming a narrow resonance width, and the spectrum shape is consistent with the resonance prediction.
\end{abstract}
\section{Results}
The measured cross section is 48.3 pb, and the signal strength upper limit is set at 95\% CL.
The local significance of the excess is 2.9 standard deviations.
We take a narrow resonance width throughout. The spectrum shape is consistent with the resonance prediction, which may
suggest that the resonance model is viable for these data.
\begin{table}\caption{Systematic uncertainties in percent.}
\begin{tabular}{lc}
Source & Value \\
Luminosity & 1.7 \\
Energy scale & 4.0 \\
Trigger & 0.5 \\
Background & 2.2 \\
Total & 5.0 \\
\end{tabular}\end{table}
\section{Conclusions}
The cross section is 48.3 pb. An unrelated count is 777.
\begin{thebibliography}{9}
\bibitem{a} A. Author, arXiv:2001.00001
\end{thebibliography}
\end{document}
"""


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)

    def source(self, tex=TEX):
        (self.tmp / "s").mkdir(exist_ok=True)
        (self.tmp / "s" / "main.tex").write_text(tex, encoding="utf-8")
        return M.Source(self.tmp / "s", "main.tex")


class Pool(Tmp):
    REC = ("<record><id>2601.0000{n}</id><version version=\"v1\"><date>Mon, 5 Jan 2026 10:00:00 GMT</date></version>"
           "<title>T</title><categories>{c}</categories><license>{l}</license></record>")

    def test_only_open_licence_primary_category_and_window(self):
        by, arx = "http://creativecommons.org/licenses/by/4.0/", "http://arxiv.org/licenses/nonexclusive-distrib/1.0/"
        rows = [("hep-ex hep-ph", by), ("hep-ex", arx), ("hep-lat hep-ex", by), ("hep-ph", "http://creativecommons.org/licenses/by-nc-sa/4.0/")]
        recs = P.parse_records("".join(self.REC.format(n=i, c=c, l=lic) for i, (c, lic) in enumerate(rows)))
        self.assertEqual([P.eligible(r, "2026-01-01", "2026-01-31") for r in recs], [True, False, False, False])
        self.assertFalse(P.eligible(recs[0], "2026-01-06", "2026-01-31"))

    def test_unpack_refuses_paths_outside(self):
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w") as t:
            i = tarfile.TarInfo("../evil.tex")
            i.size = 1
            t.addfile(i, io.BytesIO(b"x"))
        with self.assertRaises(tarfile.TarError):
            P.unpack(b.getvalue(), self.tmp / "u")
        self.assertFalse((self.tmp / "evil.tex").exists())

    def test_inspect_length_and_reasons(self):
        self.source()
        self.assertEqual(P.inspect(self.tmp / "s", 2000, 6000)["why"], "length")
        self.assertTrue(P.inspect(self.tmp / "s", 20, 6000)["ok"])
        (self.tmp / "s" / "two.tex").write_text(TEX)
        self.assertEqual(P.inspect(self.tmp / "s", 20, 6000)["why"], "not exactly one main .tex")


class Mutations(Tmp):
    def test_types_found_and_every_one_has_an_untouched_conflict(self):
        s = self.source()
        c = M.candidates(s)
        self.assertLessEqual({"number-changed", "cl-changed", "local-as-global", "qualifier-removed", "overstated-agreement",
                              "systematic-removed"}, {x["type"] for x in c})
        for x in c:
            self.assertTrue(x["conflicts"])
            self.assertFalse(s.commented(x["file"], x["start"]))
            if x["type"] != "systematic-removed":
                self.assertTrue(s.in_span(x["file"], x["start"]))
        self.assertNotIn("777", [s.files[x["file"]][x["start"]:x["end"]] for x in c], "a number the body does not have is no candidate")

    def test_the_largest_systematic_goes_and_the_total_stays(self):
        s = self.source()
        x = next(x for x in M.candidates(s) if x["type"] == "systematic-removed")
        files, d = M.apply(s, [x], "c1")
        self.assertNotIn("Energy scale", files["main.tex"])
        self.assertIn("Total & 5.0", files["main.tex"])
        self.assertIn("Energy scale", d[0]["original_text"])
        self.assertIn("Energy scale", s.files["main.tex"].split("\n")[d[0]["locations"][0]["line"] - 1])

    def test_each_mutation_is_the_only_difference(self):
        s, src = self.source(), M.strip_comments(TEX)
        for x in M.candidates(s):
            files, d = M.apply(s, [dict(x)], "c1")
            t = files["main.tex"]
            self.assertEqual(t.count("\n"), TEX.count("\n"), x["type"])
            self.assertEqual(t[:x["start"]], src[:x["start"]])
            self.assertTrue(t.endswith(src[x["end"]:]))
            self.assertNotEqual(t, src)
            self.assertEqual(d[0]["locations"][0]["line"], src.count("\n", 0, x["start"]) + 1)

    def test_changed_number_is_new_plausible_and_of_the_same_form(self):
        self.assertEqual(M.changed_number("48.3", set()), "45.3")
        self.assertNotEqual(M.changed_number("48.3", {"45.3"}), "45.3")
        for x in ("13", "0.33", "138", "0.009", "95", "1400", "20.3", "100"):
            y = M.changed_number(x, set())
            self.assertEqual(len(y), len(x))
            self.assertTrue(0.5 < float(y) / float(x) < 1.7 and abs(float(y) / float(x) - 1) > 0.02, (x, y))

    def kinds(self, abstract, body):
        s = self.source("\\documentclass{article}\n\\begin{document}\n\\begin{abstract}\n" + abstract +
                        "\n\\end{abstract}\n\\section{Results}\n" + body + "\n\\end{document}\n")
        return [(x["type"], s.files["main.tex"][x["start"]:x["end"]]) for x in M.candidates(s)]

    def test_names_dates_and_powers_are_no_numbers(self):
        for x in ("the bright nearby galaxy NGC 1068 was observed", r"the decays $D\to\gamma K_1(1270)^+$ were searched",
                  "the Crab pulsar PSR B0531+21 was monitored", "a burst seen on October 21 with telescopes",
                  r"the coupling scale reaches $10^6$ GeV in models"):
            self.assertEqual(self.kinds(x, x), [], x)

    def test_deletion_never_leaves_a_dangling_word(self):
        x = "Stability is ensured by assuming a light pseudo-Goldstone boson."
        self.assertEqual(self.kinds(x, x), [])

    def test_an_unrelated_passage_is_no_conflict(self):
        self.assertEqual(self.kinds(r"Reactor searches exclude sterile mixing at 95\% confidence level.",
                                    r"Lattice spacing errors were propagated and quoted at 95\% confidence level."), [])

    def test_a_confidence_level_is_never_changed_as_a_plain_number(self):
        x = r"We exclude axion couplings above this value at 95\% confidence level."
        self.assertEqual({k for k, _ in self.kinds(x, x)}, {"cl-changed"})

    def test_a_table_that_does_not_add_up_is_no_systematics_table(self):
        s = self.source(TEX.replace("Total & 5.0", "Total & 9.9"))
        self.assertNotIn("systematic-removed", {x["type"] for x in M.candidates(s)})

    def test_author_comments_are_dropped_and_lines_kept(self):
        t = "a % the referee says this is wrong\nb 5\\% c\n\\url{http://x/a%20b} d\n"
        self.assertEqual(M.strip_comments(t), "a %\nb 5\\% c\n\\url{http://x/a%20b} d\n")

    def test_choice_is_seeded_distinct_and_apart(self):
        s = self.source()
        c = M.candidates(s)
        a, b = (M.choose(c, 3, random.Random(5), {}) for _ in range(2))
        self.assertEqual(a, b)
        self.assertEqual(len({x["type"] for x in a}), 3)


class Build(Tmp):
    def test_control_equals_the_source_and_the_prompt_does_not_tell_kinds(self):
        papers = self.tmp / "papers"
        (papers / "p1" / "src").mkdir(parents=True)
        (papers / "p1" / "src" / "main.tex").write_text(TEX)
        (papers / "p1" / "meta.json").write_text(json.dumps({"id": "2601.00001", "version": "v1", "license": "by", "primary": "hep-ex",
                                                             "words": 100, "main": "main.tex"}))
        a, use, out = argparse.Namespace(no_figures=True, literature=False), {}, self.tmp / "out"
        for i, kind in (("r1", "control"), ("r2", "defect")):
            self.assertEqual(M.build_one({"id": i, "paper": "p1", "kind": kind, "mutations": 2}, papers, out, 3, use, a)["status"], "ok")
        self.assertEqual((out / "public/r1/main.tex").read_text(), M.strip_comments(TEX))
        self.assertNotEqual((out / "public/r2/main.tex").read_text(), TEX)
        pr = [json.loads((out / f"public/{i}/case.json").read_text())["prompt"] for i in ("r1", "r2")]
        self.assertEqual(pr[0], pr[1])
        self.assertEqual(len(json.loads((out / "private/r2/defects.json").read_text())["defects"]), 2)
        self.assertEqual(M.build_one({"id": "r3", "paper": "p1", "kind": "defect", "mutations": 9}, papers, out, 3, use, a)["status"],
                         "too-few-candidates")
        self.assertFalse((out / "public/r3").exists())

    def test_only_vetted_candidates_are_used(self):
        s = self.source()
        key = next(M.key(s, x) for x in M.candidates(s) if x["type"] == "local-as-global")
        self.assertRegex(key, r"^local-as-global:main\.tex:\d+:local$")
        (self.tmp / "papers" / "p1").mkdir(parents=True)
        (self.tmp / "s").rename(self.tmp / "papers" / "p1" / "src")
        (self.tmp / "papers" / "p1" / "meta.json").write_text(json.dumps({"id": "2601.00001", "version": "v1", "license": "by",
                                                                         "primary": "hep-ex", "words": 100, "main": "main.tex"}))
        a = argparse.Namespace(no_figures=True, literature=False)
        e = {"id": "r1", "paper": "p1", "kind": "defect", "mutations": 1, "vetted": [key]}
        self.assertEqual(M.build_one(e, self.tmp / "papers", self.tmp / "out", 1, {}, a)["status"], "ok")
        d = json.loads((self.tmp / "out/private/r1/defects.json").read_text())["defects"]
        self.assertEqual([x["class"] for x in d], ["local-as-global"])
        with self.assertRaises(M.InputError):
            M.build_one({**e, "id": "r2", "vetted": ["cl-changed:main.tex:1:95"]}, self.tmp / "papers", self.tmp / "out", 1, {}, a)

    def test_figures_from_includegraphics_and_overpic(self):
        s = self.source(TEX.replace("The local significance", r"\includegraphics[width=1cm]{a}\begin{overpic}[width=1cm]{p/b.png}\end{overpic} The local significance", 1))
        (s.src / "p").mkdir()
        for f in ("a.pdf", "p/b.png"):
            (s.src / f).write_bytes(b"x")
        self.assertEqual([p.name for p in M.graphics(s)], ["a.pdf", "b.png"])

    def test_literature_records_and_the_citation_scope(self):
        src = self.tmp / "papers" / "p1" / "src"
        src.mkdir(parents=True)
        (src / "main.tex").write_text(TEX.replace("The measured cross", "Earlier work~\\cite{a,nokey} exists. The measured cross"))
        (src.parent / "meta.json").write_text(json.dumps({"id": "2601.00001", "version": "v1", "license": "by", "primary": "hep-ex",
                                                          "words": 100, "main": "main.tex"}))
        rec = {"title": "T", "abstract": "A", "authors": [], "arxiv": ["2001.00001"]}
        with mock.patch.object(M, "inspire", lambda ref: rec if "2001.00001" in ref else None):
            r = M.build_one({"id": "r1", "paper": "p1", "kind": "missing", "missing": {"what": "w", "where": "x", "ask": "Also check Z."}},
                            self.tmp / "papers", self.tmp / "out", 1, {}, argparse.Namespace(no_figures=True, literature=True))
        self.assertEqual(r["records"], 1)
        doc = json.loads((self.tmp / "out/public/r1/literature/records.json").read_text())
        self.assertEqual([x["key"] for x in doc["records"]], ["a"])
        prompt = json.loads((self.tmp / "out/public/r1/case.json").read_text())["prompt"]
        self.assertIn("these references only: a;", prompt)
        self.assertIn("Also check Z.", prompt)
        self.assertEqual(json.loads((self.tmp / "out/private/r1/missing.json").read_text())["missing"], "w")


if __name__ == "__main__":
    unittest.main()
