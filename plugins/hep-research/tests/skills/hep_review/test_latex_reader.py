"""hep-review minimal LaTeX material reader (paper-quality RV2; contracts CV-RV2): raw bytes stay the material of record,
the plain-text view is derived and reproducible, findings cite source file and line, nothing is silently dropped.

All LaTeX here is synthetic and names no collaboration or experiment."""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-review" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contracts import hep_review as H  # noqa: E402
from contracts.schema import validate as schema_validate  # noqa: E402
from hep_review_support import continuity as C  # noqa: E402
from hep_review_support import evaluation as E  # noqa: E402
from hep_review_support import latex_reader as L  # noqa: E402
from hep_review_support import materials as M  # noqa: E402
from hep_review_support import store as S  # noqa: E402
import store_fixtures as F  # noqa: E402

# Synthetic manuscript: result macros, siunitx numbers, a literal include, a non-literal include, TeX programming.
MAIN = rb"""\documentclass{article}
\usepackage{siunitx}
\newcommand{\sigmaobs}{\num{3.1}}
\newcommand\xsec[1]{\SI{#1}{\pico\barn}}
\newcommand{\split}{first line
\begin{document}
\section{Results}
We measure $\sigma = \xsec{12.3 \pm 0.4}$ at \qty{13}{\TeV}.
The excess has a local significance of \sigmaobs{} standard deviations.
\input{sections/syst}
\input{\sectiondir/other}
\catcode`\@=11
\SI{2}{\furlong} and \undefinedresult.
\end{document}
"""
SYST = rb"""Systematic uncertainty: \num{1.5e-2} relative.
Second line of the include.
"""


def manifest_object(materials: list[dict]) -> dict:
    return F.header("manifest", "manifest-1") | {"materials": materials}


class Base(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.d = Path(self.temp_dir.name)
        self.root = self.d / "paper"
        (self.root / "sections").mkdir(parents=True)
        (self.root / "main.tex").write_bytes(MAIN)
        (self.root / "sections" / "syst.tex").write_bytes(SYST)
        self.snap = self.d / "blobs"

    def tearDown(self):
        self.temp_dir.cleanup()

    def snapshot(self):
        return M.snapshot(self.root, ["main.tex"], self.snap)


class Snapshot(Base):
    def test_tex_and_its_literal_include_are_raw_materials_of_record(self):
        out = self.snapshot()
        ids = [m["material_id"] for m in out["materials"]]
        self.assertEqual(ids, ["main.tex", "sections/syst.tex"])
        for m, raw in zip(out["materials"], (MAIN, SYST)):
            self.assertEqual(m["raw_ref"]["digest"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(m["raw_ref"]["profile_id"], "raw-bytes/1")
            self.assertEqual(M.read_snapshot(self.snap, m["raw_ref"]["digest"]), raw)
        self.assertIn("captured as a literal include of main.tex", out["materials"][1]["limitations"])
        self.assertNotIn("rendering", out["materials"][1])

    def test_rendering_records_method_version_view_digest_and_line_map(self):
        mat = self.snapshot()["materials"][0]
        r = mat["rendering"]
        self.assertEqual((r["method"], r["method_version"]), (L.METHOD, L.METHOD_VERSION))
        view = M.read_snapshot(self.snap, r["view_ref"]["digest"]).decode("utf-8")
        self.assertEqual(hashlib.sha256(view.encode()).hexdigest(), r["view_ref"]["digest"])
        self.assertEqual(r["included"], ["sections/syst.tex"])
        lines = view.splitlines()
        n = next(i for i, t in enumerate(lines, 1) if "Systematic uncertainty" in t)
        self.assertEqual(L.source_location(r["line_map"], n), ("sections/syst.tex", 1))
        n = next(i for i, t in enumerate(lines, 1) if "local significance" in t)
        self.assertEqual(L.source_location(r["line_map"], n), ("main.tex", 9))
        self.assertEqual(L.source_location(r["line_map"], 10_000), None)

    def test_result_macros_and_siunitx_are_expanded(self):
        mat = self.snapshot()["materials"][0]
        view = M.read_snapshot(self.snap, mat["rendering"]["view_ref"]["digest"]).decode("utf-8")
        self.assertIn("12.3 ± 0.4 pb", view)
        self.assertIn("13 TeV", view)
        self.assertIn("significance of 3.1 standard deviations", view)
        self.assertIn("1.5 × 10^-2 relative", view)

    def test_unsupported_and_unexpanded_constructs_are_listed_not_dropped(self):
        out = self.snapshot()
        r = out["materials"][0]["rendering"]
        view = M.read_snapshot(self.snap, r["view_ref"]["digest"]).decode("utf-8")
        unsupported = {(u["construct"], u["line"]) for u in r["unsupported"]}
        self.assertIn(("\\input{\\sectiondir/other}", 11), unsupported)
        self.assertIn(("\\catcode", 12), unsupported)
        self.assertIn(("\\undefinedresult", 13), unsupported)
        unexpanded = {(u["macro"], u["line"]) for u in r["unexpanded"]}
        self.assertIn(("\\furlong", 13), unexpanded)
        self.assertIn(("\\split", 5), unexpanded)
        for kept in ("\\input{\\sectiondir/other}", "\\undefinedresult", "\\furlong", "\\catcode"):
            self.assertIn(kept, view)  # verbatim in the view, never silently removed
        self.assertFalse(out["coverage_gaps"])

    def test_a_one_line_verbatim_environment_closes_on_its_own_line(self):
        for env, body in (("comment", "x"), ("verbatim", "\\num{9}")):
            with self.subTest(env=env):
                src = (f"\\begin{{{env}}} {body} \\end{{{env}}}\n"
                       "After: \\num{2.5e3} here.\n\\input{sections/syst}\n").encode()
                (self.root / "main.tex").write_bytes(src)
                r = self.snapshot()["materials"][0]["rendering"]
                lines = M.read_snapshot(self.snap, r["view_ref"]["digest"]).decode("utf-8").splitlines()
                self.assertEqual(lines[0], src.decode().splitlines()[0])  # the verbatim line itself stays raw
                self.assertIn("After: 2.5 × 10^3 here.", lines)
                self.assertIn("sections/syst.tex", r["included"])
                self.assertIn(("environment:" + env, 1), {(u["construct"], u["line"]) for u in r["unsupported"]})

    def test_view_is_reproducible_from_raw_bytes(self):
        out = self.snapshot()
        mat = out["materials"][0]
        self.assertTrue(M.rerender(mat, out["materials"], self.snap)["reproduced"])
        again = M.snapshot(self.root, ["main.tex"], self.d / "blobs2")["materials"][0]
        self.assertEqual(again["rendering"], mat["rendering"])
        tampered = copy.deepcopy(mat)
        tampered["rendering"]["view_ref"]["digest"] = "0" * 64
        self.assertFalse(M.rerender(tampered, out["materials"], self.snap)["reproduced"])
        newer = dict(mat, rendering=dict(mat["rendering"], method_version="999"))
        self.assertFalse(M.rerender(newer, out["materials"], self.snap)["reproduced"])

    def test_missing_include_and_escape_from_root_are_gaps_or_listed(self):
        (self.root / "main.tex").write_bytes(b"\\input{absent}\n\\input{../outside}\n\\input{main}\nText.\n")
        out = self.snapshot()
        self.assertEqual([g["path"] for g in out["coverage_gaps"]], ["absent.tex"])
        r = out["materials"][0]["rendering"]
        self.assertEqual(r["missing_includes"], [{"path": "absent.tex", "material_id": "main.tex", "line": 1}])
        constructs = {u["construct"] for u in r["unsupported"]}
        self.assertIn("\\input{../outside}", constructs)
        self.assertIn("\\input{main}", constructs)  # a cycle is not followed

    def test_a_non_tex_file_gets_no_rendering_and_rendering_can_be_switched_off(self):
        (self.root / "notes.txt").write_bytes(b"\\input{sections/syst}\n")
        out = M.snapshot(self.root, ["notes.txt"], self.snap)
        self.assertEqual([m["material_id"] for m in out["materials"]], ["notes.txt"])
        self.assertNotIn("rendering", out["materials"][0])
        out = M.snapshot(self.root, ["main.tex"], self.snap, render_latex=False)
        self.assertEqual([m["material_id"] for m in out["materials"]], ["main.tex"])
        self.assertNotIn("rendering", out["materials"][0])


class T9Fixes(Base):
    """T9 review findings F-tools-1, -2, -3, -14, -15, -16 (synthetic sources)."""

    def view(self, src: bytes, files: dict[str, bytes] | None = None):
        (self.root / "main.tex").write_bytes(src)
        for rel, content in (files or {}).items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_bytes(content)
        out = self.snapshot()
        r = out["materials"][0]["rendering"]
        return out, r, M.read_snapshot(self.snap, r["view_ref"]["digest"]).decode("utf-8")

    def test_nested_includes_resolve_against_the_root_folder_as_tex_does(self):
        out, r, view = self.view(b"\\input{sec/a}\n", {"sec/a.tex": b"\\input{b}\n", "b.tex": b"Root-level b.\n",
                                                         "sec/b.tex": b"Nested b, not read by TeX.\n"})
        self.assertEqual(r["included"], ["sec/a.tex", "b.tex"])
        self.assertIn("Root-level b.", view)
        self.assertNotIn("Nested b", view)
        self.assertNotIn("sec/b.tex", [m["material_id"] for m in out["materials"]])
        self.assertFalse(out["coverage_gaps"])

    def test_line_map_counts_only_line_endings(self):
        src = "First\x0cstill first\u2028and still\x85first.\nSecond line.\r\nThird\x0bline.\rFourth.\n"
        _, r, view = self.view(src.encode("utf-8"))
        lines = view.split("\n")  # the view joins with \n only
        for text, source_line in (("Second line.", 2), ("Fourth.", 4)):
            n = next(i for i, t in enumerate(lines, 1) if t == text)
            self.assertEqual(L.source_location(r["line_map"], n), ("main.tex", source_line), text)
        self.assertTrue(any("\\r\\n and \\r only" in x for x in r["limitations"]))

    def test_undefined_commands_in_math_are_listed_as_possible_result_macros(self):
        src = (b"$\\sigma = \\xsecValue \\pm \\xsecUnc$ and \\textValue.\n"
               b"\\begin{equation} R = \\frac{\\ratioValue}{2} \\end{equation}\n")
        _, r, view = self.view(src)
        unexpanded = {(u["macro"], u["line"]): u["reason"] for u in r["unexpanded"]}
        for macro, line in (("\\xsecValue", 1), ("\\xsecUnc", 1), ("\\ratioValue", 2)):
            self.assertIn("may be a result macro", unexpanded[(macro, line)], macro)
            self.assertIn(macro, view)
        for standard in ("\\sigma", "\\pm", "\\frac"):
            self.assertFalse(any(m == standard for m, _ in unexpanded), standard)
        self.assertIn(("\\textValue", 1), {(u["construct"], u["line"]) for u in r["unsupported"]})

    def test_a_percent_inside_verb_is_kept(self):
        _, r, view = self.view(b"Use \\verb|50%| of \\verb+\\num{3}+ here. % a comment\n")
        self.assertIn("Use \\verb|50%| of \\verb+\\num{3}+ here.", view)
        self.assertNotIn("a comment", view)
        self.assertIn(("\\verb", 1), {(u["construct"], u["line"]) for u in r["unsupported"]})

    def test_bare_input_and_dotted_names_follow_tex_lookup(self):
        out, r, view = self.view(b"\\input intro\n\\input{tables/v1.2}\n\\input{tables/v2.0}\n",
                                 {"intro.tex": b"Intro text.\n", "tables/v1.2": b"Table one.\n",
                                  "tables/v2.0.tex": b"Table two.\n", "tables/v2.0": b"Not read.\n"})
        self.assertEqual(r["included"], ["intro.tex", "tables/v1.2", "tables/v2.0.tex"])
        for text in ("Intro text.", "Table one.", "Table two."):
            self.assertIn(text, view)
        self.assertNotIn("Not read.", view)
        self.assertFalse(out["coverage_gaps"])
        out, r, _ = self.view(b"\\input absent\n")
        self.assertEqual([g["path"] for g in out["coverage_gaps"]], ["absent.tex"])

    def test_siunitx_prefix_power_and_bracketed_uncertainty_exponent(self):
        _, r, view = self.view(b"Area \\SI{2}{\\square\\kilo\\metre}, rate \\SI{3}{\\per\\square\\second}, "
                               b"value \\num{1.23(3)e-4}, \\si{\\metre\\second}, \\si{\\kilo\\gram\\square}.\n")
        self.assertIn("Area 2 km^2, rate 3 /s^2, value 1.23(3) × 10^-4, m s,", view)
        self.assertNotIn("^2?", view)
        self.assertIn(("\\square", 1), {(u["macro"], u["line"]) for u in r["unexpanded"]})


class Contract(Base):
    def test_manifest_schema_admits_rendering_and_old_manifests_stay_valid(self):
        mats = self.snapshot()["materials"]
        for m in mats:
            m["material_id"] = m["material_id"].replace("/", "-")
        mats[0]["rendering"]["view_ref"]["logical_id"] = "view-main"
        for m in mats:
            m["raw_ref"]["logical_id"] = m["material_id"]
        rep = schema_validate(manifest_object(mats), "hep_review_manifest.json")
        self.assertTrue(rep.ok, rep.errors)
        H.metadata_digest(manifest_object(mats))  # inside the metadata encoding domain
        old = [{k: v for k, v in m.items() if k != "rendering"} for m in mats]
        self.assertTrue(schema_validate(manifest_object(old), "hep_review_manifest.json").ok)
        bad = copy.deepcopy(mats)
        bad[0]["rendering"]["extra"] = 1
        self.assertFalse(schema_validate(manifest_object(bad), "hep_review_manifest.json").ok)
        bad = copy.deepcopy(mats)
        del bad[0]["rendering"]["line_map"]
        self.assertFalse(schema_validate(manifest_object(bad), "hep_review_manifest.json").ok)

    def test_store_admits_a_manifest_with_a_rendering(self):
        s = S.Store(self.d / "store", location=F.TEMP_LOCATION)
        try:
            out = M.snapshot(self.root, ["main.tex"], s.dir / "blobs")
            mats = out["materials"]
            for m in mats:
                m["material_id"] = m["raw_ref"]["logical_id"] = m["material_id"].replace("/", "-")
            mats[0]["rendering"]["view_ref"]["logical_id"] = "view-main"
            st = C.start_session(s, "ctx-1", "s")
            C.append(s, st, [F.intent()], "op-1")
            res = C.append(s, st, [manifest_object(mats)], "op-2")
            self.assertEqual(res.status, "committed")
        finally:
            s.close()


class Fingerprint(unittest.TestCase):
    def test_the_reader_module_is_part_of_the_reader_fingerprint(self):
        self.assertIn("latex_reader.py", E.READER_FILES)
        self.assertIn("materials.py", E.READER_FILES)


if __name__ == "__main__":
    unittest.main()
