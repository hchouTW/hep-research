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
arXiv:0000.00001v1,alpha2020,page,ratio R,R = N_a/N_b,units=1; cl=68%,2-200 GV,0.03,stat+syst,published,v1,experiment=EXP-A; period=P1,1.02,Table 2,
doi:10.9999/synthetic.b,beta2019,abstract+metadata,ratio R,R = N_a/N_b,units=1; cl=95%,1-100 GV,0.05,total,superseded,published,experiment=EXP-B,0.98,,arXiv:0000.00009
arXiv:0000.00009v2,eps2021,full-text,ratio R,R = N_a/N_b,units=1; CL=68%,2-200 GV,0.02,stat+syst,published,v2,experiment=EXP-B,1.00,Fig. 4,
arXiv:0000.00003v2,gamma2018,metadata-only,flux,dN/dR,units=m^-2 s^-1 sr^-1 GV^-1,1-1000 GV,0.1,syst,preliminary,v2,experiment=EXP-A; period=P0,,,
"""
DRAFT = "Synthetic draft: R was measured~\\cite{alpha2020,beta2019}. Also \\cite{gamma2018}.\n"
BIB = "@article{alpha2020, eprint={0000.00001v3}, archivePrefix={arXiv}}\n@article{beta2019, doi={10.9999/synthetic.b}}\n"
POSITIONING = {
    "quantity": "ratio R", "regime": "2-200 GV", "gap_type": "precision",
    "closest_prior": [{"identifier": "arXiv:0000.00001v1"}, {"identifier": "doi:10.9999/synthetic.b", "value": "0.98"}],
    "advance_axis": "precision",
    "coverage": {"statement": "no other result on R above 200 GV in the sources searched",
                 "sources_searched": ["INSPIRE-HEP"], "queries": ["t ratio R"], "date": "2026-12-07"},
    "priority_claims": [
        {"claim": "most precise measurement of R", "location": "draft.tex:1", "verdict": "partially supported",
         "sources_searched": ["INSPIRE-HEP"], "query": "t ratio R", "date": "2026-12-07",
         "sources": ["arXiv:0000.00001v1"], "recorded_by": "reader-1"},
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
        self.assertEqual((code, rep["status"]), (3, "incomplete"))  # T9 F-src-5: nothing positioned is no pass
        self.assertIn("no --positioning input: nothing was positioned", rep["problems"])
        self.assertIn("equal declared fields do not prove", rep["comparability"]["statement"])
        cl = self.pair(rep, "arXiv:0000.00001v1", "doi:10.9999/synthetic.b")["flags"]
        self.assertIn({"field": "convention.cl", "kind": "convention-differs", "values": ["68%", "95%"]}, cl)
        same = [p for p in rep["comparability"]["flags"] if p["rows"] == ["arXiv:0000.00001v1", "arXiv:0000.00009v2"]]
        self.assertEqual([f["kind"] for p in same for f in p["flags"]], [])  # CL=68% equals cl=68%: no flag
        q = self.pair(rep, "arXiv:0000.00001v1", "arXiv:0000.00003v2")["flags"]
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
        self.assertEqual({r["identifier"] for r in rep["read_needed"]}, {"doi:10.9999/synthetic.b", "arXiv:0000.00003v2"})

    def test_advance_axis_needs_the_user_result(self):
        code, rep = self.run_compare()
        self.assertIsNone(rep["positioning"]["advance_axis"])
        self.assertTrue(any("--user-result" in p for p in rep["problems"]))

    def test_completeness_list(self):
        _, rep = self.run_compare("--draft", self.draft, "--draft", self.bib)
        comp = rep["completeness"]
        self.assertEqual([e["identifier"] for e in comp["prior_results"]],
                         ["arXiv:0000.00001v1", "doi:10.9999/synthetic.b", "arXiv:0000.00009v2"])
        self.assertEqual(comp["not_cited"], ["arXiv:0000.00009v2"])
        self.assertEqual(comp["cited_superseded"], ["doi:10.9999/synthetic.b"])
        alpha = comp["prior_results"][0]
        self.assertIn("cited-in-another-arxiv-version", alpha["marks"])
        self.assertTrue(alpha["regime_declared_equal"])
        cross = comp["cross_experiment_differences"]
        self.assertEqual(cross[0]["experiments"], ["EXP-A", "EXP-B"])
        self.assertIn("convention.cl", cross[0]["fields"])
        self.assertIn("does not judge", comp["note"])

    def test_complete_positioning_passes(self):
        claim = dict(POSITIONING["priority_claims"][0], sources=["arXiv:0000.00009v2"])  # read at full-text
        pos = dict(POSITIONING, priority_claims=[claim], advance_axis=None,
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
            plain = self.write("plain.csv", "identifier,read_level\narXiv:0000.00001,page\n")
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

    # --- T9 review fixes -------------------------------------------------------------------------------------------
    def complete(self, **changes):
        claim = dict(POSITIONING["priority_claims"][0], sources=["arXiv:0000.00009v2"])
        base = dict(POSITIONING, priority_claims=[claim], advance_axis=None, closest_prior=POSITIONING["closest_prior"][:1])
        return dict(base, **changes)

    def claim_problems(self, **claim_changes):
        claim = dict(POSITIONING["priority_claims"][0], **claim_changes)
        code, rep = self.run_compare(positioning=self.complete(priority_claims=[claim]))
        return code, rep["positioning"]["priority_claims"][0]["problems"]

    def test_priority_floor_equals_the_policy(self):
        policy = json.loads((SKILL_ROOT / "assets" / "citation-claim-policy.json").read_text(encoding="utf-8"))
        self.assertEqual(blm.PRIORITY_FLOOR, policy["claim_types"]["priority"]["min_read_level"])

    def test_supported_priority_claim_needs_full_text_matrix_rows(self):
        """F-src-3: a page read, a source outside the matrix and a supported claim with no source are problems."""
        code, problems = self.claim_problems(verdict="supported", sources=["arXiv:0000.00001v1"])
        self.assertEqual((code, problems), (3, ["arXiv:0000.00001v1 was read at page, below full-text"]))
        code, problems = self.claim_problems(verdict="supported", sources=["arXiv:0000.99999"])
        self.assertEqual((code, problems), (3, ["arXiv:0000.99999 is not a row of the matrix (no read level)"]))
        code, problems = self.claim_problems(verdict="supported", sources=[])
        self.assertEqual((code, problems), (3, ["a supported priority claim names no source read"]))
        code, problems = self.claim_problems(verdict="unsupported", sources=["arXiv:0000.99999"])
        self.assertEqual((code, problems), (0, []))

    def test_retracted_and_erratum_rows_are_acted_on(self):
        """F-src-4: a retracted closest prior result or priority source is a problem, an erratum a note; the draft's
        citation of either is marked in the completeness list."""
        self.csv = self.write("r.csv", COMPARE_CSV.replace(",published,v1,", ",retracted,v1,").replace(
            ",published,v2,", ",erratum,v2,"))
        pos = self.complete()
        code, rep = self.run_compare("--draft", self.draft, "--draft", self.bib, positioning=pos)
        self.assertEqual(code, 3)
        self.assertIn("closest prior result arXiv:0000.00001v1 has status retracted", rep["problems"])
        self.assertTrue(any("arXiv:0000.00009v2 has an erratum" in n for n in rep["notes"]), rep["notes"])
        alpha = rep["completeness"]["prior_results"][0]
        self.assertIn("cited-retracted", alpha["marks"])
        self.assertEqual(rep["completeness"]["cited_retracted"], ["arXiv:0000.00001v1"])
        claim = dict(POSITIONING["priority_claims"][0], verdict="supported", sources=["arXiv:0000.00001v1"])
        self.csv = self.write("r2.csv", COMPARE_CSV.replace(",page,ratio R", ",full-text,ratio R", 1).replace(
            ",published,v1,", ",retracted,v1,"))
        _, rep = self.run_compare(positioning=self.complete(priority_claims=[claim], closest_prior=[]))
        self.assertEqual(rep["positioning"]["priority_claims"][0]["problems"],
                         ["source arXiv:0000.00001v1 has status retracted"])
        self.csv = self.write("r3.csv", COMPARE_CSV.replace(",page,ratio R", ",full-text,ratio R", 1).replace(
            ",published,v1,", ",erratum,v1,"))
        _, rep = self.run_compare("--draft", self.draft, "--draft", self.bib, positioning=self.complete())
        self.assertIn("cited-with-erratum", rep["completeness"]["prior_results"][0]["marks"])

    def test_empty_matrix_is_incomplete(self):
        """F-src-5: a header-only CSV gives no pass."""
        self.csv = self.write("empty.csv", COMPARE_CSV.splitlines()[0] + "\n")
        code, rep = self.run_compare(positioning=self.complete(closest_prior=[]))
        self.assertEqual((code, rep["status"], rep["comparability"]["rows_compared"]), (3, "incomplete", 0))
        self.assertIn("the matrix has no rows", rep["problems"])

    def test_optional_field_declared_in_one_row_only_is_flagged(self):
        """F-src-7: energy_variable or phase_space declared by one row only is flagged, as key=value sub-keys are."""
        csv = COMPARE_CSV.splitlines()
        csv[0] += ",energy_variable,phase_space"
        csv[1] += ",rigidity,total"
        csv[2] += ",,"
        csv[3] += ",rigidity,"
        csv[4] += ",,"
        self.csv = self.write("opt.csv", "\n".join(csv) + "\n")
        _, rep = self.run_compare(positioning=None)
        flags = self.pair(rep, "arXiv:0000.00001v1", "doi:10.9999/synthetic.b")["flags"]
        self.assertIn({"field": "energy_variable", "kind": "declared-in-one-row-only", "values": ["rigidity", None]},
                      flags)
        self.assertIn({"field": "phase_space", "kind": "declared-in-one-row-only", "values": ["total", None]}, flags)
        same = self.pair(rep, "arXiv:0000.00001v1", "arXiv:0000.00009v2")["flags"]
        self.assertEqual([f["field"] for f in same], ["phase_space"])

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = blm.main([str(a) for a in argv])
        return code, out.getvalue(), err.getvalue()

    def test_malformed_positioning_input_exit_2(self):
        """F-tools-9: wrong types in the positioning input are exit 2 with a JSON status, never a traceback."""
        cases = [{"closest_prior": [{"identifier": ["arXiv:0000.00001v1"]}]},
                 {"priority_claims": [{"claim": "first", "verdict": True}]},
                 {"priority_claims": [{"claim": "first", "verdict": "supported", "sources": 3}]},
                 {"quantity": 3}, {"coverage": ["x"]}, {"coverage": {"sources_searched": "INSPIRE-HEP"}},
                 {"closest_prior": [{"identifier": "arXiv:0000.00001v1", "value": 1.02}]}]
        for bad in cases:
            with self.subTest(bad=bad):
                pos = self.write("bad.json", json.dumps(bad))
                code, out, _ = self.run_cli([self.csv, "--compare", "--positioning", pos,
                                             "--positioning-out", self.work_dir / "p.json"])
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(out)["status"], "input-error")

    def test_every_exit_2_prints_one_json_status(self):
        """F-tools-10: every refused input and a usage error print one JSON object with a status on stdout."""
        for argv in ([self.work_dir / "missing.csv"], [self.csv, "--compare"], [self.csv, "--draft", self.draft],
                     [self.csv, "--no-such-option"], [self.csv, "--sort-by", "nope"],
                     [self.csv, "--compare", "--positioning-out", self.csv]):
            with self.subTest(argv=argv):
                code, out, _ = self.run_cli(argv)
                self.assertEqual(code, 2)
                doc = json.loads(out)
                self.assertEqual((doc["status"], doc["exit_code"], doc["tool"]), ("input-error", 2, "build_lit_matrix"))
        code, out, _ = self.run_cli([self.csv, "--help"])
        self.assertEqual(code, 0)

    def test_compare_with_output_prints_one_json_summary_line(self):
        """F-tools-10: in --compare with -o stdout holds exactly one JSON summary line."""
        pos = self.write("pos.json", json.dumps(self.complete()))
        code, out, _ = self.run_cli([self.csv, "--compare", "--positioning", pos, "-o", self.work_dir / "m.md"])
        self.assertEqual(len(out.splitlines()), 1)
        doc = json.loads(out)
        self.assertEqual((code, doc["status"], doc["exit_code"], doc["rows"]), (0, "pass", 0, 4))
        self.assertEqual(doc["positioning_out"], str(self.work_dir / "m.positioning.json"))


if __name__ == "__main__":
    unittest.main()
