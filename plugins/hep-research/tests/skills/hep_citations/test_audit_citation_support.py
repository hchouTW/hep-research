"""audit_citation_support.py (paper-quality C2): one row per (citing sentence, key), group citations one row per key
with a shared locator, paragraph-level marking, heuristic claim types from the policy, read gaps against the policy's
minimum read level, verdict always unresolved, unsourced candidates labelled heuristic, depth quick/standard/audit,
sentence splitting at 。！？ as well as . ! ?, and a valid report and policy. Synthetic drafts and sources only."""
from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-citations" / "scripts"))
import audit_citation_support as acs  # noqa: E402
from contracts.schema import validate  # noqa: E402

ASSETS = ROOT / "skills" / "hep-citations" / "assets"
TEX = r"""\documentclass{article}
\newcommand{\x}{y} % \cite{preamble}
\begin{document}
% synthetic draft: no real experiment or paper
The flux was measured up to 2 TeV with a precision of 3\%~\cite{alpha2020}.
Earlier work used a template method, e.g. a fit of shapes~\cite{beta2019,gamma2018}.
This is the first measurement in this range \cite{delta2021}. Such spectra are expected to soften.

As shown in Fig.~\ref{fig:a}, the spectrum is expected to harden. Et al. style and A. Author stay in one sentence.\cite{alpha2020}

本文的結果與先前的結果一致\cite{beta2019}。宇宙線通量預期在高能區變軟。這是首次測量\cite{delta2021}！
\end{document}
"""
BIB = """@article{alpha2020, eprint={0000.00001}, archivePrefix={arXiv}}
@article{beta2019, doi={10.9999/synthetic.b}}
@article{gamma2018, eprint={0000.00003}}
"""
LEDGER = {"sources": [
    {"id": "S1", "verification_level": "page", "verification_date": "2026-12-01", "arxiv_ids": ["0000.00001v1"]},
    {"id": "S2", "verification_level": "full-text", "verification_date": "2026-12-01", "dois": ["10.9999/synthetic.b"]},
    {"id": "S3", "verification_level": "metadata-only", "verification_date": "2026-12-01", "arxiv_ids": ["0000.00003"]}]}
MD = "Synthetic value 1.5 GeV [@alpha2020]. A general fact is well known.\n"


class AuditCitationSupport(unittest.TestCase):
    def setUp(self):
        self.work_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work_dir, ignore_errors=True)
        self.tex = self.write("draft.tex", TEX)
        self.bib = self.write("refs.bib", BIB)
        self.ledger = self.write("sources.json", json.dumps(LEDGER))

    def write(self, name, text):
        p = self.work_dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = acs.main([str(a) for a in argv])
        return code, json.loads(out.getvalue())

    def report(self, depth="standard", *extra):
        code, rep = self.run_main(self.tex, self.bib, "--ledger", self.ledger, "--depth", depth, *extra)
        self.assertEqual(validate(rep, str(ASSETS / "citation-support-report.schema.json")).errors, [])
        return code, rep

    def rows(self, rep, key):
        return [r for r in rep["rows"] if r["key"] == key]

    def test_policy_is_valid_and_covers_the_claim_types(self):
        policy = json.loads((ASSETS / "citation-claim-policy.json").read_text(encoding="utf-8"))
        self.assertEqual(validate(policy, str(ASSETS / "citation-claim-policy.schema.json")).errors, [])
        self.assertEqual(set(policy["claim_types"]), {"attribution", "existence", "method", "quoted-number",
                                                      "comparison-interpretation", "priority"})
        acs.load_policy(ASSETS / "citation-claim-policy.json")  # every cue compiles

    def test_rows_per_sentence_and_key(self):
        code, rep = self.report()
        self.assertEqual(code, 3)
        self.assertEqual(rep["status"], "incomplete")
        self.assertNotIn("preamble", {r["key"] for r in rep["rows"]})
        self.assertEqual(len(rep["rows"]), 7)
        self.assertTrue(all(r["verdict"] == "unresolved" for r in rep["rows"]))
        self.assertNotIn('"supported"', json.dumps(rep))

    def test_group_citation_shares_locator(self):
        _, rep = self.report()
        beta, gamma = self.rows(rep, "beta2019")[0], self.rows(rep, "gamma2018")[0]
        self.assertEqual(beta["locator"], gamma["locator"])
        self.assertEqual(beta["group"], gamma["group"])
        self.assertEqual(beta["group"]["size"], 2)
        self.assertEqual(beta["sentence"], gamma["sentence"])

    def test_claim_types_heuristic_and_read_gaps(self):
        _, rep = self.report()
        alpha = self.rows(rep, "alpha2020")
        self.assertEqual((alpha[0]["claim_type"], alpha[0]["claim_type_basis"]), ("quoted-number", "heuristic"))
        self.assertEqual(alpha[0]["min_read_level"], "page")
        self.assertIsNone(alpha[0]["read_gap"])
        gamma = self.rows(rep, "gamma2018")[0]
        self.assertEqual(gamma["claim_type"], "method")
        self.assertEqual(gamma["read_gap"], "read-needed")
        self.assertIn(gamma["row_id"], rep["read_needed"])
        delta = self.rows(rep, "delta2021")
        self.assertEqual([d["claim_type"] for d in delta], ["priority", "priority"])
        self.assertEqual({d["read_gap"] for d in delta}, {"source-not-found"})
        self.assertEqual(alpha[1]["claim_type_basis"], "policy-default")

    def test_paragraph_level_and_abbreviations(self):
        _, rep = self.report()
        last = self.rows(rep, "alpha2020")[1]
        self.assertTrue(last["paragraph_level"])
        self.assertTrue(last["sentence"].startswith("Et al. style and A. Author stay in one sentence."))
        self.assertFalse(self.rows(rep, "alpha2020")[0]["paragraph_level"])

    def test_chinese_sentence_splitting(self):
        _, rep = self.report()
        beta_zh = [r for r in self.rows(rep, "beta2019") if "一致" in r["sentence"]][0]
        self.assertTrue(beta_zh["sentence"].endswith("。"))
        self.assertNotIn("預期", beta_zh["sentence"])
        self.assertEqual(beta_zh["claim_type"], "comparison-interpretation")
        self.assertEqual(beta_zh["read_gap"], None)
        zh = [u for u in rep["unsourced_statements"] if "預期" in u["sentence"]]
        self.assertEqual(len(zh), 1)

    def test_unsourced_candidates_heuristic_and_artifact_links_skipped(self):
        _, rep = self.report()
        sents = [u["sentence"] for u in rep["unsourced_statements"]]
        self.assertIn("Such spectra are expected to soften.", sents)
        self.assertFalse(any("Fig." in s for s in sents))
        self.assertTrue(all(u["basis"] == "heuristic" for u in rep["unsourced_statements"]))

    def test_depths(self):
        _, quick = self.report("quick")
        self.assertIsNone(quick["unsourced_statements"])
        self.assertFalse(any(r["verdict_needed"] for r in quick["rows"]))
        _, std = self.report("standard")
        self.assertEqual({r["claim_type"] for r in std["rows"] if r["verdict_needed"]}, {"quoted-number", "priority"})
        _, audit = self.report("audit")
        self.assertTrue(all(r["verdict_needed"] for r in audit["rows"]))
        self.assertEqual(len(audit["traceability_rows"]), len(audit["rows"]))
        self.assertIsNone(audit["traceability_rows"][0]["evidence_edge_candidate"]["role"])

    def test_traceability_record_links_claims(self):
        record = {"traceability_version": "1.0.0", "occurrences": [
            {"id": "occ:1", "claim_id": "claim:C1", "document_id": "doc:p", "locator": "line:5",
             "passage": "with a precision of 3\\%", "state": "mapped"}]}
        rec = self.write("comm.json", json.dumps(record))
        _, rep = self.report("audit", "--traceability", rec)
        self.assertEqual(self.rows(rep, "alpha2020")[0]["traceability_claim_ids"], ["claim:C1"])

    def test_markdown_and_tunable_policy(self):
        md = self.write("note.md", MD)
        policy = json.loads((ASSETS / "citation-claim-policy.json").read_text(encoding="utf-8"))
        policy["claim_types"]["quoted-number"]["min_read_level"] = "full-text"
        pol = self.write("policy.json", json.dumps(policy))
        code, rep = self.run_main(md, self.bib, "--ledger", self.ledger, "--policy", pol)
        self.assertEqual(code, 3)
        self.assertEqual(rep["rows"][0]["read_gap"], "read-needed")
        self.assertEqual(rep["unsourced_statements"][0]["sentence"], "A general fact is well known.")

    def test_pass_when_every_source_is_read_enough(self):
        tex = self.write("ok.tex", "A method was proposed~\\cite{beta2019}.\n")
        code, rep = self.run_main(tex, self.bib, "--ledger", self.ledger)
        self.assertEqual((code, rep["status"]), (0, "pass"))

    def test_input_errors(self):
        code, rep = self.run_main(self.bib)
        self.assertEqual((code, rep["status"]), (2, "input-error"))
        code, rep = self.run_main(self.work_dir / "missing.tex")
        self.assertEqual(code, 2)
        bad = self.write("bad.json", json.dumps({"policy_version": "1.0.0"}))
        code, rep = self.run_main(self.tex, "--policy", bad)
        self.assertEqual(code, 2)
        code, rep = self.run_main(self.tex, "--out", self.tex)
        self.assertEqual(code, 2)

    def test_out_file(self):
        out = self.work_dir / "report.json"
        code, summary = self.run_main(self.tex, self.bib, "--ledger", self.ledger, "--out", out)
        self.assertEqual(summary["status"], "incomplete")
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["schema_version"], "1.1.0")

    def test_biblatex_commands_give_rows(self):
        """Review fix: biblatex citation commands and multicite groups are read (they gave 0 rows and a pass)."""
        tex = self.write("bl.tex", "\\begin{document}\nA synthetic value of 2 GeV \\parencite[p.~3]{alpha2020}. "
                         "A method \\textcite{beta2019} used. Shown before \\autocites[see][]{gamma2018}[][]{delta2021}.\n"
                         "\\end{document}\n")
        code, rep = self.run_main(tex, self.bib, "--ledger", self.ledger)
        self.assertEqual(sorted(r["key"] for r in rep["rows"]), ["alpha2020", "beta2019", "delta2021", "gamma2018"])
        self.assertEqual(code, 3)

    def test_zero_rows_is_incomplete_not_pass(self):
        """Review fix: an audit with no citing sentence (\\input not followed) never reads as a clean pass."""
        main = self.write("main.tex", "\\begin{document}\n\\input{sections/intro}\n\\include{results}\n\\end{document}\n")
        code, rep = self.run_main(main, self.bib, "--ledger", self.ledger)
        self.assertEqual(validate(rep, str(ASSETS / "citation-support-report.schema.json")).errors, [])
        self.assertEqual((code, rep["status"], rep["counts"]["rows"]), (3, "incomplete", 0))
        self.assertTrue(any("no citing sentence found" in n and "\\input" in n for n in rep["notes"]), rep["notes"])

    def test_unwritable_out_exit_2(self):
        """Review fix: --out in a missing directory gives the exit-2 JSON, not a traceback."""
        code, rep = self.run_main(self.tex, self.bib, "--ledger", self.ledger,
                                  "--out", self.work_dir / "no-such-dir" / "r.json")
        self.assertEqual((code, rep["status"]), (2, "input-error"))

    def test_bad_record_source_exit_2(self):
        """Review fix: a literature record whose sources are not objects gives the exit-2 JSON."""
        rec = self.write("rec.json", json.dumps({"record_version": "1.0.0", "sources": {"a": "x"}}))
        code, rep = self.run_main(self.tex, self.bib, "--record", rec)
        self.assertEqual((code, rep["status"]), (2, "input-error"))

    # --- T9 review fixes -------------------------------------------------------------------------------------------
    def audit_text(self, text, *extra, name="t9.tex"):
        tex = self.write(name, text)
        code, rep = self.run_main(tex, self.bib, "--ledger", self.ledger, *extra)
        self.assertEqual(validate(rep, str(ASSETS / "citation-support-report.schema.json")).errors, [])
        return code, rep

    def test_strictest_matching_claim_type_is_prefilled(self):
        """F-src-1: a quoted number that is also interpreted gets comparison-interpretation (full-text), not page."""
        code, rep = self.audit_text("\\begin{document}\nThe ratio was measured as $0.31 \\pm 0.03$ and agrees with the "
                                    "model prediction~\\cite{alpha2020}.\n\\end{document}\n")
        row = rep["rows"][0]
        self.assertEqual(row["claim_type_candidates"], ["comparison-interpretation", "quoted-number"])
        self.assertEqual((row["claim_type"], row["min_read_level"], row["read_gap"]),
                         ("comparison-interpretation", "full-text", "read-needed"))
        self.assertEqual(code, 3)

    def test_support_needs_page_and_abstract_only_for_a_bare_pointer(self):
        """F-src-2: a sentence without a cue attributes a finding (attribution, page); abstract+metadata suffices only
        for a citation that points to a source and makes no support claim (existence)."""
        ledger = self.write("abs.json", json.dumps({"sources": [
            {"id": "A1", "verification_level": "abstract+metadata", "arxiv_ids": ["0000.00001"]}]}))
        tex = self.write("abs.tex", "\\begin{document}\nA significant excess was observed by Ref.~\\cite{alpha2020}.\n"
                         "\nFor a review of such spectra, see Ref.~\\cite{alpha2020}.\n\\end{document}\n")
        code, rep = self.run_main(tex, self.bib, "--ledger", ledger)
        attributed, pointer = rep["rows"]
        self.assertEqual((attributed["claim_type"], attributed["claim_type_basis"], attributed["min_read_level"],
                          attributed["read_gap"]), ("attribution", "policy-default", "page", "read-needed"))
        self.assertEqual((pointer["claim_type"], pointer["min_read_level"], pointer["read_gap"]),
                         ("existence", "abstract+metadata", None))
        self.assertEqual(code, 3)
        policy = acs.load_policy(ASSETS / "citation-claim-policy.json")
        support = [n for n, t in policy["claim_types"].items() if t["min_read_level"] == "abstract+metadata"]
        self.assertEqual(support, ["existence"])  # every other type carries a support claim: page or full-text
        # a pointer phrase inside a sentence that also attributes something is not a bare pointer
        self.assertEqual(acs.prefill_claim_type("An excess was reported (see  ).", policy)[0], "attribution")

    def test_policy_schema_refuses_a_level_below_abstract(self):
        """F-src-13: a minimum read level of not-verified, not-opened or metadata-only is refused (exit 2)."""
        for level in ("not-verified", "not-opened", "metadata-only"):
            policy = json.loads((ASSETS / "citation-claim-policy.json").read_text(encoding="utf-8"))
            policy["claim_types"]["attribution"]["min_read_level"] = level
            pol = self.write("low.json", json.dumps(policy))
            code, rep = self.run_main(self.tex, "--policy", pol)
            self.assertEqual((code, rep["status"]), (2, "input-error"), level)

    def test_nocite_gives_no_row(self):
        """F-src-8, F-tools-20: \\nocite (and \\nocite{*}) cites no sentence; its keys are named in the notes."""
        code, rep = self.audit_text("\\begin{document}\nA method was proposed~\\cite{beta2019}. \\nocite{*}\\nocite{gamma2018}\n"
                                    "\\end{document}\n")
        self.assertEqual([r["key"] for r in rep["rows"]], ["beta2019"])
        self.assertEqual((code, rep["status"]), (0, "pass"))
        self.assertTrue(any("nocite" in n and "*" in n and "gamma2018" in n for n in rep["notes"]), rep["notes"])

    def test_macro_containing_cite_is_not_a_citation(self):
        """F-src-9: \\excited{X} and \\recited{Q} are user macros, not citations."""
        code, rep = self.audit_text("\\begin{document}\nThe excited state \\excited{X} is long lived \\recited{Q}. "
                                    "A method was proposed~\\cite{beta2019}.\n\\end{document}\n")
        self.assertEqual([r["key"] for r in rep["rows"]], ["beta2019"])
        self.assertEqual(code, 0)

    def test_structure_lines_end_paragraphs_and_never_drive_the_claim_type(self):
        """F-src-10: a heading is blanked and ends the paragraph; \\end{...} closes the last paragraph; nothing after
        \\end{document} is read."""
        code, rep = self.audit_text("\\begin{document}\n\\section{Best practice}\nA method was described in~\\cite{beta2019}.\n"
                                    "One more sentence. Another one closes it \\cite{beta2019}.\n\\end{document}\n"
                                    "Trailing text \\cite{zzz}.\n")
        first, last = rep["rows"]
        self.assertEqual(first["sentence"], "A method was described in~\\cite{beta2019}.")
        self.assertEqual(first["claim_type"], "method")
        self.assertTrue(last["paragraph_level"])
        self.assertNotIn("zzz", [r["key"] for r in rep["rows"]])
        _, rep = self.audit_text("\\begin{document}\nA first one. A method closes it \\cite{beta2019}.\n\\begin{figure}\n"
                                 "\\end{figure}\n\\end{document}\n")
        self.assertTrue(rep["rows"][0]["paragraph_level"])

    def test_citation_in_a_heading_or_item_label_gets_a_row(self):
        """N-rr-1: a structure command's words are blanked but a citation in its argument keeps its row, so an unread
        or unknown source cited only in a heading or an \\item label makes the audit incomplete (exit 3)."""
        code, rep = self.audit_text("\\begin{document}\n\\section{Comparison with the excess of~\\cite{gamma2018}}\n"
                                    "A method was described in~\\cite{beta2019}.\n\\end{document}\n")
        heading = self.rows(rep, "gamma2018")
        self.assertEqual(len(heading), 1, rep["rows"])
        self.assertEqual((heading[0]["read_gap"], heading[0]["locator"]["line"]), ("read-needed", 2))
        self.assertEqual(heading[0]["claim_type"], "attribution")  # heading words never drive the claim type
        self.assertEqual(self.rows(rep, "beta2019")[0]["sentence"], "A method was described in~\\cite{beta2019}.")
        self.assertEqual((code, rep["status"]), (3, "incomplete"))
        code, rep = self.audit_text("\\begin{document}\n\\subsection*{Data from~\\cite{zzzUnknown}}\n\\begin{description}\n"
                                    "\\item[Note~\\cite{yyyUnknown}] A method was described in~\\cite{beta2019}.\n"
                                    "\\end{description}\n\\end{document}\n")
        self.assertEqual(sorted(rep["source_not_found"]), sorted(
            r["row_id"] for r in rep["rows"] if r["key"] in ("zzzUnknown", "yyyUnknown")))
        self.assertEqual(len(rep["source_not_found"]), 2, rep["rows"])
        self.assertEqual(code, 3)

    def test_nocite_is_not_part_of_the_sentence_text(self):
        """F-src-8 residual: \\nocite{...} is stripped from the text of the sentence it follows."""
        _, rep = self.audit_text("\\begin{document}\nA method was proposed~\\cite{beta2019}. \\nocite{*}\n\\end{document}\n")
        self.assertEqual(rep["rows"][0]["sentence"], "A method was proposed~\\cite{beta2019}.")

    def test_input_not_named_as_draft_is_incomplete(self):
        """F-tools-5: an \\input/\\include target that is not a DRAFT makes the audit incomplete (exit 3)."""
        (self.work_dir / "sec").mkdir()
        section = self.write("sec/intro.tex", "A method was proposed~\\cite{beta2019}.\n")
        main = self.write("main.tex", "\\begin{document}\nA method was proposed~\\cite{beta2019}.\n\\input{sec/intro}\n"
                          "\\include{results}\n\\includegraphics{fig}\n\\end{document}\n")
        code, rep = self.run_main(main, self.bib, "--ledger", self.ledger)
        self.assertEqual(validate(rep, str(ASSETS / "citation-support-report.schema.json")).errors, [])
        self.assertEqual([n["target"] for n in rep["not_followed"]], ["sec/intro", "results"])
        self.assertEqual(rep["not_followed"][0]["locator"], {"file": "main.tex", "line": 3})
        self.assertEqual((code, rep["status"]), (3, "incomplete"))
        results = self.write("results.tex", "A method was proposed~\\cite{beta2019}.\n")
        code, rep = self.run_main(main, section, results, self.bib, "--ledger", self.ledger)
        self.assertEqual((code, rep["not_followed"]), (0, []))

    def test_lines_counted_at_line_endings_only(self):
        """F-tools-2: a form feed or U+2028 is not a line break for the locator."""
        for sep in ("\x0c", "\u2028"):
            code, rep = self.audit_text(f"\\begin{{document}}\nA method{sep}was proposed~\\cite{{beta2019}}.\n\\end{{document}}\n")
            self.assertEqual(rep["rows"][0]["locator"]["line"], 2, repr(sep))

    def test_malformed_records_ledgers_and_traceability_exit_2_or_are_skipped(self):
        """F-tools-8: malformed values give the exit-2 JSON, never a traceback; a non-string passage is ignored."""
        for bad in ({"sources": [{"id": "S1", "verification_level": ["page"], "arxiv_ids": ["0000.00001"]}]},
                    {"sources": [{"id": "S1", "verification_level": "page", "dois": 7}]}):
            led = self.write("bad-ledger.json", json.dumps(bad))
            code, rep = self.run_main(self.tex, self.bib, "--ledger", led)
            self.assertEqual((code, rep["status"]), (2, "input-error"), bad)
        rec = self.write("bad-rec.json", json.dumps({"record_version": "1.0.0", "sources": {
            "a": {"verification_level": "page", "identifiers": {"doi": ["10.9999/x"]}}}}))
        code, rep = self.run_main(self.tex, self.bib, "--record", rec)
        self.assertEqual((code, rep["status"]), (2, "input-error"))
        trace = self.write("trace.json", json.dumps({"traceability_version": "1.0.0", "occurrences": [
            {"claim_id": "claim:C1", "passage": ["x"]}, {"claim_id": 3, "passage": "precision"}]}))
        code, rep = self.report("audit", "--traceability", trace)
        self.assertEqual(code, 3)
        self.assertTrue(all(r.get("traceability_claim_ids", []) == [] for r in rep["rows"]))


if __name__ == "__main__":
    unittest.main()
