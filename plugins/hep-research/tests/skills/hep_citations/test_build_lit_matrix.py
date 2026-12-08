"""Unit tests for skills/hep-citations/scripts/build_lit_matrix.py.

Run with:
    python -m unittest discover -s tests -t .

from the plugin root (plugins/hep-research).
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

SKILL_ROOT = Path(__file__).resolve().parents[3] / "skills" / "hep-citations"
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import build_lit_matrix as blm  # noqa: E402
from contracts.schema import validate  # noqa: E402


class TestBuildLitMatrix(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmpdir, ignore_errors=True)

    def _write_csv(self, name: str, content: str) -> Path:
        p = self.tmpdir / name
        p.write_text(content, encoding="utf-8")
        return p

    def test_read_rows_basic(self):
        csv_path = self._write_csv(
            "notes.csv",
            "key,year,method\nA:2020,2020,cut-based\nB:2019,2019,BDT\n",
        )
        fieldnames, rows = blm.read_rows(csv_path)
        self.assertEqual(fieldnames, ["key", "year", "method"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["key"], "A:2020")

    def test_sort_by_numeric_column_ascending(self):
        rows = [{"year": "2021"}, {"year": "2019"}, {"year": "2020"}]
        sorted_rows = blm.sort_rows(rows, "year", descending=False)
        self.assertEqual([r["year"] for r in sorted_rows], ["2019", "2020", "2021"])

    def test_sort_by_numeric_column_descending(self):
        rows = [{"year": "2021"}, {"year": "2019"}, {"year": "2020"}]
        sorted_rows = blm.sort_rows(rows, "year", descending=True)
        self.assertEqual([r["year"] for r in sorted_rows], ["2021", "2020", "2019"])

    def test_sort_by_text_column(self):
        rows = [{"method": "unfolding"}, {"method": "BDT"}, {"method": "cut-based"}]
        sorted_rows = blm.sort_rows(rows, "method", descending=False)
        self.assertEqual([r["method"] for r in sorted_rows], ["BDT", "cut-based", "unfolding"])

    def test_no_sort_preserves_order(self):
        rows = [{"year": "2021"}, {"year": "2019"}]
        result = blm.sort_rows(rows, None, descending=False)
        self.assertEqual(result, rows)

    def test_escape_cell_handles_pipe_and_newline(self):
        self.assertEqual(blm.escape_cell("125.3 | 0.4"), "125.3 \\| 0.4")
        self.assertEqual(blm.escape_cell("line one\nline two"), "line one line two")

    def test_to_markdown_table_shape(self):
        table = blm.to_markdown_table(
            ["key", "year"],
            [{"key": "A", "year": "2020"}, {"key": "B", "year": "2019"}],
        )
        lines = table.splitlines()
        self.assertEqual(lines[0], "| key | year |")
        self.assertEqual(lines[1], "| --- | --- |")
        self.assertEqual(lines[2], "| A | 2020 |")
        self.assertEqual(lines[3], "| B | 2019 |")

    def test_main_writes_output_file(self):
        csv_path = self._write_csv(
            "notes.csv",
            "key,year,method\nA:2020,2020,cut-based\nB:2019,2019,BDT\n",
        )
        out_path = self.tmpdir / "out.md"
        code = blm.main([str(csv_path), "--sort-by", "year", "-o", str(out_path)])
        self.assertEqual(code, 0)
        content = out_path.read_text(encoding="utf-8")
        self.assertIn("| key | year | method |", content)
        # 2019 (B) should sort before 2020 (A) with ascending sort
        self.assertLess(content.index("B:2019"), content.index("A:2020"))

    def test_main_rejects_unknown_sort_column(self):
        csv_path = self._write_csv("notes.csv", "key,year\nA,2020\n")
        code = blm.main([str(csv_path), "--sort-by", "not_a_column"])
        self.assertEqual(code, 2)

    def test_main_rejects_missing_file(self):
        code = blm.main([str(self.tmpdir / "does_not_exist.csv")])
        self.assertEqual(code, 2)

    # Malformed-CSV cases found with a realistic 18-paper notes file (2026-09-26).

    def test_excel_bom_is_not_part_of_first_column(self):
        p = self.tmpdir / "bom.csv"
        p.write_text("key,year\nA,2020\n", encoding="utf-8-sig")
        fieldnames, _ = blm.read_rows(p)
        self.assertEqual(fieldnames[0], "key")

    def test_short_row_gives_empty_cells(self):
        _, rows = blm.read_rows(self._write_csv("short.csv", "key,year,method\nB,2019\n"))
        self.assertEqual(rows, [{"key": "B", "year": "2019", "method": ""}])
        self.assertIn("| B | 2019 |  |", blm.to_markdown_table(["key", "year", "method"], rows))

    def test_extra_cells_dropped_with_warning(self):
        p = self._write_csv("extra.csv", "key,year\nA,2020,surplus\n")
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            _, rows = blm.read_rows(p)
        self.assertEqual(rows, [{"key": "A", "year": "2020"}])
        self.assertIn("more than the header", err.getvalue())

    def test_empty_and_non_utf8_files_exit_2_without_traceback(self):
        empty = self._write_csv("empty.csv", "")
        latin1 = self.tmpdir / "latin1.csv"
        latin1.write_bytes("key\nMüller\n".encode("latin-1"))
        for p in (empty, latin1):
            with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                self.assertEqual(blm.main([str(p)]), 2)
            self.assertTrue(err.getvalue().startswith("error:"))

    def test_semicolon_file_warns(self):
        p = self._write_csv("semi.csv", "key;year\nA;2020\n")
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            blm.read_rows(p)
        self.assertIn("semicolon", err.getvalue())

    def test_pipe_in_header_and_carriage_return_escaped(self):
        table = blm.to_markdown_table(["in|out"], [{"in|out": "a\r\nb"}])
        self.assertEqual(table.splitlines()[0], "| in\\|out |")
        self.assertEqual(table.splitlines()[2], "| a  b |")


# --- comparison mode (paper-quality C1); synthetic rows and drafts, invented experiments EXP-A and EXP-B -------------
COMPARE_CSV = """identifier,key,read_level,quantity,quantity_definition,convention,regime,uncertainty,uncertainty_type,status,version,dataset,value,locator,superseded_by
arXiv:2001.00001v1,alpha2020,page,ratio R,R = N_a/N_b,units=1; cl=68%,2-200 GV,0.03,stat+syst,published,v1,experiment=EXP-A; period=P1,1.02,Table 2,
doi:10.9999/synthetic.b,beta2019,abstract+metadata,ratio R,R = N_a/N_b,units=1; cl=95%,1-100 GV,0.05,total,superseded,published,experiment=EXP-B,0.98,,arXiv:2101.00009
arXiv:2101.00009v2,eps2021,full-text,ratio R,R = N_a/N_b,units=1; CL=68%,2-200 GV,0.02,stat+syst,published,v2,experiment=EXP-B,1.00,Fig. 4,
arXiv:1801.00003v2,gamma2018,metadata-only,flux,dN/dR,units=m^-2 s^-1 sr^-1 GV^-1,1-1000 GV,0.1,syst,preliminary,v2,experiment=EXP-A; period=P0,,,
"""
DRAFT = "Synthetic draft: R was measured~\\cite{alpha2020,beta2019}. Also \\cite{gamma2018}.\n"
BIB = "@article{alpha2020, eprint={2001.00001v3}, archivePrefix={arXiv}}\n@article{beta2019, doi={10.9999/synthetic.b}}\n"
POSITIONING = {
    "quantity": "ratio R", "regime": "2-200 GV", "gap_type": "precision",
    "closest_prior": [{"identifier": "arXiv:2001.00001v1"}, {"identifier": "doi:10.9999/synthetic.b", "value": "0.98"}],
    "advance_axis": "precision",
    "coverage": {"statement": "no other result on R above 200 GV in the sources searched",
                 "sources_searched": ["INSPIRE-HEP"], "queries": ["t ratio R"], "date": "2026-12-07"},
    "priority_claims": [
        {"claim": "most precise measurement of R", "location": "draft.tex:1", "verdict": "partially supported",
         "sources_searched": ["INSPIRE-HEP"], "query": "t ratio R", "date": "2026-12-07",
         "sources": ["arXiv:2001.00001v1"], "recorded_by": "reader-1"},
        {"claim": "first measurement above 200 GV", "location": "draft.tex:1"}]}


class TestComparisonMode(unittest.TestCase):
    def setUp(self):
        self.work_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work_dir, ignore_errors=True)
        self.csv = self.write("notes.csv", COMPARE_CSV)
        self.draft = self.write("draft.tex", DRAFT)
        self.bib = self.write("refs.bib", BIB)

    def write(self, name, text):
        p = self.work_dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def run_compare(self, *extra, positioning=POSITIONING):
        argv = [str(self.csv), "--compare", "-o", str(self.work_dir / "m.md")]
        if positioning is not None:
            argv += ["--positioning", str(self.write("pos.json", json.dumps(positioning)))]
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = blm.main(argv + [str(x) for x in extra])
        out = self.work_dir / "m.positioning.json"
        rep = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        if rep is not None:
            schema = SKILL_ROOT / "assets" / "literature-positioning.schema.json"
            self.assertEqual(validate(rep, str(schema)).errors, [])
        return code, rep

    def pair(self, rep, a, b):
        return next(p for p in rep["comparability"]["flags"] if p["rows"] == [a, b])

    def test_default_mode_unchanged(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(blm.main([str(self.csv), "-o", str(self.work_dir / "plain.md")]), 0)
        self.assertFalse((self.work_dir / "plain.positioning.json").exists())

    def test_declared_field_flags_never_rank_or_convert(self):
        code, rep = self.run_compare(positioning=None)
        self.assertEqual(code, 0)
        self.assertIn("equal declared fields do not prove", rep["comparability"]["statement"])
        cl = self.pair(rep, "arXiv:2001.00001v1", "doi:10.9999/synthetic.b")["flags"]
        self.assertIn({"field": "convention.cl", "kind": "convention-differs", "values": ["68%", "95%"]}, cl)
        same = [p for p in rep["comparability"]["flags"] if p["rows"] == ["arXiv:2001.00001v1", "arXiv:2101.00009v2"]]
        self.assertEqual([f["kind"] for p in same for f in p["flags"]], [])  # CL=68% equals cl=68%: no flag
        q = self.pair(rep, "arXiv:2001.00001v1", "arXiv:1801.00003v2")["flags"]
        self.assertIn("quantity-differs", {f["kind"] for f in q})
        self.assertIn("may-share-data", {f["kind"] for f in q})
        text = json.dumps(rep)
        for word in ("rank", "compatible", "better"):
            self.assertNotIn(f'"{word}', text)
        self.assertIsNone(rep["positioning"])

    def test_positioning_assembles_recorded_inputs(self):
        code, rep = self.run_compare("--draft", self.draft, "--draft", self.bib, "--user-result", self.bib)
        self.assertEqual(code, 3)
        pos = rep["positioning"]
        self.assertEqual(pos["gap_type"], {"value": "precision", "basis": "recorded by a reader"})
        first, second = pos["closest_prior"]
        self.assertEqual((first["locator"], first["read_level"], first["value"]), ("Table 2", "page", "1.02"))
        self.assertIsNone(second["value"])
        self.assertTrue(second["read_needed"])
        self.assertEqual(pos["advance_axis"]["axis"], "precision")
        self.assertIn("never proof of absence", pos["coverage"]["caveat"])
        recorded, missing = pos["priority_claims"]
        self.assertEqual((recorded["verdict"], recorded["verdict_basis"]), ("partially-supported", "recorded by a reader"))
        self.assertEqual((missing["verdict"], missing["verdict_basis"]), ("unresolved", "missing"))
        self.assertEqual(len(missing["problems"]), 2)
        self.assertEqual({r["identifier"] for r in rep["read_needed"]}, {"doi:10.9999/synthetic.b", "arXiv:1801.00003v2"})

    def test_advance_axis_needs_the_user_result(self):
        code, rep = self.run_compare()
        self.assertIsNone(rep["positioning"]["advance_axis"])
        self.assertTrue(any("--user-result" in p for p in rep["problems"]))

    def test_completeness_list(self):
        _, rep = self.run_compare("--draft", self.draft, "--draft", self.bib)
        comp = rep["completeness"]
        self.assertEqual([e["identifier"] for e in comp["prior_results"]],
                         ["arXiv:2001.00001v1", "doi:10.9999/synthetic.b", "arXiv:2101.00009v2"])
        self.assertEqual(comp["not_cited"], ["arXiv:2101.00009v2"])
        self.assertEqual(comp["cited_superseded"], ["doi:10.9999/synthetic.b"])
        alpha = comp["prior_results"][0]
        self.assertIn("cited-in-another-arxiv-version", alpha["marks"])
        self.assertTrue(alpha["regime_declared_equal"])
        cross = comp["cross_experiment_differences"]
        self.assertEqual(cross[0]["experiments"], ["EXP-A", "EXP-B"])
        self.assertIn("convention.cl", cross[0]["fields"])
        self.assertIn("does not judge", comp["note"])

    def test_complete_positioning_passes(self):
        pos = dict(POSITIONING, priority_claims=POSITIONING["priority_claims"][:1], advance_axis=None,
                   closest_prior=POSITIONING["closest_prior"][:1])
        code, rep = self.run_compare(positioning=pos)
        self.assertEqual((code, rep["status"]), (0, "pass"))

    def test_missing_field_and_bad_status_exit_1(self):
        self.csv = self.write("bad.csv", COMPARE_CSV.replace(",published,v1,", ",accepted,v1,").replace("total", ""))
        with redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()):
            code = blm.main([str(self.csv), "--compare", "--positioning-out", str(self.work_dir / "p.json")])
        self.assertEqual(code, 1)
        self.assertIn("accepted", err.getvalue())
        self.assertIn("no uncertainty_type", err.getvalue())

    def test_input_errors_exit_2(self):
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            self.assertEqual(blm.main([str(self.csv), "--compare"]), 2)  # nowhere to write the JSON
            self.assertEqual(blm.main([str(self.csv), "--draft", str(self.draft)]), 2)  # needs --compare
            plain = self.write("plain.csv", "identifier,read_level\narXiv:2001.00001,page\n")
            self.assertEqual(blm.main([str(plain), "--compare", "--positioning-out", str(self.work_dir / "p.json")]), 2)
            bad = self.write("badpos.json", json.dumps({"gap_type": "novelty"}))
            self.assertEqual(blm.main([str(self.csv), "--compare", "--positioning", str(bad),
                                       "--positioning-out", str(self.work_dir / "p.json")]), 2)
            self.assertEqual(blm.main([str(self.csv), "--compare", "--positioning-out", str(self.csv)]), 2)

    def test_output_never_overwrites_a_compare_input(self):
        """Review fix: -o is checked against every input, not only the CSV (draft, positioning, user result)."""
        pos = self.write("pos.json", json.dumps(POSITIONING))
        before = {p: p.read_bytes() for p in (self.bib, self.draft, pos)}
        for target, extra in ((self.bib, ["--draft", self.draft, "--draft", self.bib]),
                              (pos, ["--positioning", pos]), (self.bib, ["--user-result", self.bib])):
            with self.subTest(target=target.name, extra=extra), redirect_stderr(io.StringIO()), \
                    redirect_stdout(io.StringIO()):
                code = blm.main([str(self.csv), "--compare", "--positioning-out", str(self.work_dir / "p.json"),
                                 "-o", str(target)] + [str(x) for x in extra])
                self.assertEqual(code, 2)
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_unwritable_outputs_exit_2(self):
        """Review fix: an output in a missing directory is exit 2 (bad input), not a traceback."""
        missing = self.work_dir / "no-such-dir"
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            self.assertEqual(blm.main([str(self.csv), "-o", str(missing / "m.md")]), 2)
            self.assertEqual(blm.main([str(self.csv), "--compare", "-o", str(self.work_dir / "m.md"),
                                       "--positioning-out", str(missing / "p.json")]), 2)


if __name__ == "__main__":
    unittest.main()
