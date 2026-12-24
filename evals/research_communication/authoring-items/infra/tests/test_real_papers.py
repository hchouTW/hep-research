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
        self.assertNotIn("777", [TEX[x["start"]:x["end"]] for x in c], "a number the body does not have is no candidate")

    def test_the_largest_systematic_goes_and_the_total_stays(self):
        s = self.source()
        x = next(x for x in M.candidates(s) if x["type"] == "systematic-removed")
        files, d = M.apply(s, [x], "c1")
        self.assertNotIn("Energy scale", files["main.tex"])
        self.assertIn("Total & 5.0", files["main.tex"])
        self.assertIn("Energy scale", d[0]["original_text"])

    def test_each_mutation_is_the_only_difference(self):
        s = self.source()
        for x in M.candidates(s):
            files, d = M.apply(s, [dict(x)], "c1")
            t = files["main.tex"]
            self.assertEqual(t.count("\n"), TEX.count("\n"), x["type"])
            self.assertEqual(t[:x["start"]], TEX[:x["start"]])
            self.assertTrue(t.endswith(TEX[x["end"]:]))
            self.assertNotEqual(t, TEX)
            self.assertEqual(d[0]["locations"][0]["line"], TEX.count("\n", 0, x["start"]) + 1)

    def test_changed_number_is_new_and_of_the_same_form(self):
        self.assertEqual(M.changed_number("48.3", set()), "68.3")
        self.assertEqual(M.changed_number("48.3", {"68.3"}), "28.3")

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
        self.assertEqual((out / "public/r1/main.tex").read_text(), TEX)
        self.assertNotEqual((out / "public/r2/main.tex").read_text(), TEX)
        pr = [json.loads((out / f"public/{i}/case.json").read_text())["prompt"] for i in ("r1", "r2")]
        self.assertEqual(pr[0], pr[1])
        self.assertEqual(len(json.loads((out / "private/r2/defects.json").read_text())["defects"]), 2)
        self.assertEqual(M.build_one({"id": "r3", "paper": "p1", "kind": "defect", "mutations": 9}, papers, out, 3, use, a)["status"],
                         "too-few-candidates")
        self.assertFalse((out / "public/r3").exists())


if __name__ == "__main__":
    unittest.main()
