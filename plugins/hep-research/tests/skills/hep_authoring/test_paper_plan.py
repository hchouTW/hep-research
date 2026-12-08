"""Paper plan file (assets/paper/paper-plan.schema.json) and check_paper_plan.py: shape first, then the plan-structure
and content-coverage modes. Oracles: a full plan, a partial plan (only content, only sections) and invalid plans
(a decimal or an uncertainty in free text, a bare number as an id, a bad status, a duplicate id) behave as the schema
and references/paper-planning.md say; invalid plans exit 2 before any mode runs; findings never change the exit code;
content coverage matches by declared kinds and fields only and applies the stage rules of assets/paper/stage-rules.json.
Every manuscript, plan and artifact here is SYNTHETIC; values are placeholders, not physics."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SKILL = PLUGIN / "skills" / "hep-authoring"
SCRIPT = SKILL / "scripts" / "check_paper_plan.py"
SCHEMA = SKILL / "assets" / "paper" / "paper-plan.schema.json"
STAGES = SKILL / "assets" / "paper" / "stage-rules.json"
LIFECYCLE = SKILL / "references" / "collaboration-results-lifecycle.md"
sys.path.insert(0, str(PLUGIN))
from contracts.schema import validate  # noqa: E402

MAIN = r"""\documentclass{article}
\begin{document}
\begin{abstract}
A SYNTHETIC measurement of a placeholder ratio.
\end{abstract}
\section{Introduction}
Some words of introduction for the synthetic fixture, enough to count, see Fig.~\ref{fig:ratio}.
\section{Results}
The ratio is shown in Fig.~\ref{fig:ratio} and listed in Table~\ref{tab:yields}. More words follow here in the results
section so that it has the largest share of the counted text of this synthetic manuscript by a clear margin of words.
\begin{figure}\caption{Placeholder ratio (SYNTHETIC).}\label{fig:ratio}\end{figure}
\begin{table}\caption{Placeholder yields (SYNTHETIC).}\label{tab:yields}\end{table}
\section{Conclusions}
Short conclusions.
\end{document}
"""

FULL_PLAN = {
    "schema_version": "1.0.0", "plan_id": "plan-synthetic", "draft": "main.tex", "language": "en",
    "blueprint": "precision-measurement", "intended_stage": "public-paper",
    "length_budget": {"total": 400, "unit": "words", "convention": "words of running text", "tolerance": 0.5},
    "content": {"items": [
        {"id": "item-ratio", "kind": "result", "artifact_id": "syn-statres", "blueprint_item": "uncertainty-breakdown",
         "stage": "approved-for-publication", "placement": "main", "reason": "central result of the brief"},
        {"id": "item-check", "kind": "cross-check", "artifact_id": "syn-crosscheck", "stage": "internal",
         "placement": "supplement", "reason": "secondary check"}],
        "publication_unit": "one paper"},
    "sections": [
        {"id": "abstract", "title": "Abstract", "kind": "abstract", "status": "drafted", "budget_share": 0.1},
        {"id": "intro", "title": "Introduction", "status": "drafted", "budget_share": 0.2, "citations": ["Synthetic:2026aa"]},
        {"id": "results", "title": "Results", "status": "planned", "budget_share": 0.6, "claims": ["claim:C1"],
         "artifacts": ["syn-statres"], "floats": [{"label": "fig:ratio", "kind": "figure", "artifact_id": "syn-statres"},
                                                  {"label": "tab:yields", "kind": "table"}]},
        {"id": "conclusions", "title": "Conclusions", "status": "planned", "budget_share": 0.03}],
    "claims": [{"id": "map-c1", "claim_id": "claim:C1", "type": "measured", "location": "abstract",
                "support": [{"artifact_id": "syn-statres"}], "qualifiers": ["q-scope"]}],
    "assumptions": [{"id": "q-scope", "statement": "the synthetic sample is representative", "used_by": ["map-c1"],
                     "basis": "adopted"}],
    "open_markers": [{"marker": "[CITATION NEEDED]", "section": "intro", "handed_to": "hep-citations"}],
}


def run(*args):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=600)
    return p.returncode, json.loads(p.stdout) if p.stdout.strip() else None


def envelope(aid, atype, status, extension=None):
    return {"artifact_id": aid, "artifact_type": atype, "status": status, "objective": "SYNTHETIC fixture",
            "extension": extension or {}}


def write(path: Path, content) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content, indent=1), encoding="utf-8")
    return path


class Shape(unittest.TestCase):
    def check(self, plan):
        return validate(plan, str(SCHEMA)).ok

    def test_full_and_partial_plans_are_valid(self):
        self.assertTrue(self.check(FULL_PLAN))
        self.assertTrue(self.check({"schema_version": "1.0.0"}))
        self.assertTrue(self.check({"schema_version": "1.0.0", "content": FULL_PLAN["content"]}))
        self.assertTrue(self.check({"schema_version": "1.0.0", "sections": FULL_PLAN["sections"]}))

    def test_numbers_of_results_are_refused(self):
        for bad in ({"role": "the ratio is 1.02"}, {"role": "a 3% effect"}, {"role": "R within +- 5"},
                    {"role": "value \\SI{3}{\\GeV}"}):
            plan = {"schema_version": "1.0.0", "sections": [dict({"id": "s", "title": "S", "status": "planned"}, **bad)]}
            with self.subTest(bad=bad):
                self.assertFalse(self.check(plan))
        self.assertFalse(self.check({"schema_version": "1.0.0", "content": {"items": [{"id": "1.02"}]}}))
        self.assertFalse(self.check({"schema_version": "1.0.0", "result": 1.02}))
        self.assertFalse(self.check({"schema_version": "1.0.0", "sections": [{"id": "s", "title": "S", "status": "planned",
                                                                                 "value": 1.02}]}))
        # integers in prose (a section count, a year) and ids with digits are allowed
        self.assertTrue(self.check({"schema_version": "1.0.0", "sections": [
            {"id": "sec-2", "title": "Results", "status": "planned", "role": "two results from the 2026 run"}]}))

    def test_free_text_titles_and_aliases_refuse_result_numbers(self):
        def sec(**kw):
            return {"schema_version": "1.0.0", "sections": [dict({"id": "s", "title": "Results", "status": "planned"}, **kw)]}
        self.assertFalse(self.check(sec(title="Cross section 3.2 pb")))
        self.assertFalse(self.check(sec(aliases=["Results at 125 pb"])))
        self.assertTrue(self.check(sec(title="W boson production", aliases=["\u6458\u8981", "Section 3 results"])))
        # T9 F-tools-6: an integer run condition with TeV or GeV may name a section, in titles and aliases only
        for good in ("Results at 13 TeV", "Data at $\\sqrt{s} = 13$ TeV", "Results at sqrt(s) = 13 TeV", "The 13-TeV data"):
            with self.subTest(good=good):
                self.assertTrue(self.check(sec(title=good)))
                self.assertTrue(self.check(sec(aliases=[good])))
        self.assertFalse(self.check(sec(role="data at 13 TeV")))  # elsewhere free text still refuses it
        for bad in ("Data at 13.6 TeV", "A 5 sigma excess", "N = 12 candidates", "A 3% effect", "Mass = 125"):
            with self.subTest(bad=bad):
                self.assertFalse(self.check(sec(title=bad)))

    def test_prose_refuses_numbers_with_units_and_exponent_forms(self):
        def plan(text):
            return {"schema_version": "1.0.0", "sections": [{"id": "s", "title": "S", "status": "planned", "role": text}]}
        for bad in ("a peak at 125 GeV", "we see 17 events", "a rate of 3e-5", "a rate of 3\\times10^{-5}",
                    "at 125\\,GeV", "at 13~TeV", "a 5 sigma excess", "a 5\\sigma excess", "with 36 fb^{-1}",
                    "a rate of 3 \u00d7 10^-5", "about 10^{-5}", "a 2.5E3 yield", "at 13 \\TeV"):
            with self.subTest(bad=bad):
                self.assertFalse(self.check(plan(bad)))
        for good in ("W boson", "two results from the 2026 run", "Run 2 data", "Run 2 events", "Section 3 describes the "
                     "selection", "e+e- collisions", "events with 2 b-tagged jets", "the 3 models compared",
                     "Z' boson decays", "figures 2 and 3", "the 2026 sample"):
            with self.subTest(good=good):
                self.assertTrue(self.check(plan(good)))

    def test_ids_refuse_number_forms(self):
        for bad in ("2.3pb", "0.5%", "sigma=3.2", "+3", "-0.5x", "3e-5"):
            with self.subTest(bad=bad):
                self.assertFalse(self.check({"schema_version": "1.0.0", "content": {"items": [{"id": bad}]}}))
        for good in ("sec-3.2", "claim:C1", "Synthetic:2026aa", "fig:ratio", "sec-2", "item-ratio"):
            with self.subTest(good=good):
                self.assertTrue(self.check({"schema_version": "1.0.0", "content": {"items": [{"id": good}]}}))

    def test_claim_status_labels_and_language_codes(self):
        def claim(status):
            return {"schema_version": "1.0.0", "claims": [{"id": "c", "status": status}]}
        self.assertTrue(self.check(claim(["observed", "preliminary"])))
        self.assertFalse(self.check(claim(["3.2 pb"])))
        self.assertTrue(self.check({"schema_version": "1.0.0", "language": "zh-Hant"}))
        self.assertFalse(self.check({"schema_version": "1.0.0", "language": "English at 3.2"}))

    def test_bad_status_and_missing_version(self):
        self.assertFalse(self.check({"sections": []}))
        self.assertFalse(self.check({"schema_version": "1.0.0", "sections": [{"id": "s", "title": "S", "status": "done"}]}))


class Cli(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)
        write(self.d / "paper" / "main.tex", MAIN)

    def tearDown(self):
        self.scratch.cleanup()

    def plan(self, content) -> Path:
        return write(self.d / "paper" / "paper-plan.json", content)

    def test_invalid_plan_exits_2_before_any_mode(self):
        for bad in ({"schema_version": "1.0.0", "sections": [{"id": "s", "title": "S", "status": "planned",
                                                               "role": "gives 1.02 +- 0.05"}]},
                    {"schema_version": "1.0.0", "sections": [{"id": "s", "title": "A", "status": "planned"},
                                                             {"id": "s", "title": "B", "status": "planned"}]},
                    {"schema_version": "2.0.0"}):
            with self.subTest(bad=bad):
                code, rep = run("--plan", self.plan(bad), "--mode", "plan-structure")
                self.assertEqual(code, 2)
                self.assertEqual(rep["status"], "input-error")
                self.assertTrue(rep["plan_errors"])
                self.assertNotIn("modes", rep)
        (self.d / "paper" / "broken.json").write_text("{", encoding="utf-8")
        self.assertEqual(run("--plan", self.d / "paper" / "broken.json")[0], 2)

    def test_full_plan_structure_passes_without_findings(self):
        code, rep = run("--plan", self.plan(FULL_PLAN), "--mode", "plan-structure")
        self.assertEqual(code, 0, rep)
        ps = rep["modes"]["plan-structure"]
        self.assertEqual([s["found"] is not None for s in ps["sections"]], [True] * 4)
        self.assertEqual(rep["findings"], [], rep["findings"])
        self.assertIn("CJK", ps["lengths"]["convention"])
        self.assertNotIn("argument", rep["modes"])  # the argument mode runs only when requested (test_paper_plan_argument.py)

    def test_structure_findings_are_advisory(self):
        plan = json.loads(json.dumps(FULL_PLAN))
        plan["sections"][1], plan["sections"][2] = plan["sections"][2], plan["sections"][1]  # order swapped
        plan["sections"][1]["floats"].append({"label": "fig:absent"})
        next(f for f in plan["sections"][1]["floats"] if f["label"] == "tab:yields")["placement"] = "supplement"
        plan["sections"].append({"id": "syst", "title": "Systematic uncertainties", "status": "planned"})
        plan["sections"][3]["budget_share"] = 0.6  # conclusions planned large, written short
        code, rep = run("--plan", self.plan(plan), "--mode", "plan-structure")
        self.assertEqual(code, 0)
        codes = {f["code"] for f in rep["findings"]}
        self.assertTrue({"plan.section_order", "plan.float_missing", "plan.float_placement", "plan.section_missing",
                         "plan.section_length"} <= codes, codes)
        self.assertTrue(all(f["severity"] == "advisory" and f["label"] for f in rep["findings"]))

    def test_float_in_wrong_section_and_unplanned_section(self):
        plan = json.loads(json.dumps(FULL_PLAN))
        plan["sections"][1]["floats"] = [{"label": "fig:ratio"}]
        plan["sections"][2]["floats"] = []
        plan["sections"] = [s for s in plan["sections"] if s["id"] != "conclusions"]
        code, rep = run("--plan", self.plan(plan), "--mode", "plan-structure")
        self.assertEqual(code, 0)
        msgs = " ".join(f["message"] for f in rep["findings"])
        self.assertIn("fig:ratio is planned in section intro but is in results", msgs)
        self.assertIn("'Conclusions' is not in the plan", msgs)

    def test_markdown_manuscript_and_cjk_counting(self):
        md = ("# 合成論文（SYNTHETIC）\n\n## 摘要\n\n合成量測。\n\n## 引言\n\n這是引言文字，用來計數。\n\n## 結果\n\n"
              "結果見 @fig:r。\n\n![合成比值](r.png){#fig:r}\n")
        write(self.d / "paper" / "main.md", md)
        plan = {"schema_version": "1.0.0", "language": "zh-Hant", "sections": [
            {"id": "a", "title": "Abstract", "aliases": ["摘要"], "kind": "abstract", "status": "drafted"},
            {"id": "i", "title": "引言", "status": "drafted"},
            {"id": "r", "title": "結果", "status": "drafted", "floats": [{"label": "fig:r"}]}]}
        code, rep = run("--plan", self.plan(plan), "--mode", "plan-structure", "--manuscript", self.d / "paper" / "main.md")
        self.assertEqual(code, 0, rep)
        self.assertEqual(rep["findings"], [])
        units = {r["id"]: r["units"] for r in rep["modes"]["plan-structure"]["lengths"]["sections"]}
        self.assertEqual(units["i"], 10)  # one unit per CJK character, punctuation not counted

    def test_partial_plan_runs_only_supported_modes(self):
        code, rep = run("--plan", self.plan({"schema_version": "1.0.0", "content": FULL_PLAN["content"]}),
                        "--mode", "plan-structure", "--manuscript", self.d / "paper" / "main.tex")
        self.assertEqual(code, 3)
        self.assertEqual(rep["modes"]["plan-structure"]["ran"], False)
        code, rep = run("--plan", self.plan({"schema_version": "1.0.0", "sections": FULL_PLAN["sections"]}))
        self.assertEqual(code, 0)
        self.assertEqual(rep["plan_parts"], ["sections"])

    def test_missing_inputs_exit_2(self):
        self.assertEqual(run("--plan", self.d / "absent.json")[0], 2)
        self.assertEqual(run()[0], 2)
        self.assertEqual(run("--mode", "plan-structure")[0], 2)
        self.assertEqual(run("--plan", self.plan(FULL_PLAN), "--mode", "plan-structure", "--manuscript", self.d / "x.tex")[0], 2)
        self.assertEqual(run("--mode", "content-coverage", "--blueprint", "search")[0], 2)
        self.assertEqual(run("--mode", "content-coverage", "--blueprint", "novel", "--artifacts-dir", self.d)[0], 2)
        self.assertEqual(run("--mode", "content-coverage", "--blueprint", "search", "--artifacts-dir", self.d / "none")[0], 2)
        self.assertEqual(run("--mode", "content-coverage", "--blueprint", "search", "--artifacts-dir", self.d,
                             "--stage", "press-release")[0], 2)


class Coverage(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)
        write(self.d / "hep-research.project.json", {"artifacts_dir": "./arts/"})
        self.arts = self.d / "arts"
        write(self.arts / "statres.json", envelope("syn-statres", "statistical-result", ["observed"],
                                                   {"uncertainty_breakdown": {"stat": "placeholder"}}))
        write(self.arts / "mspec.json", envelope("syn-mspec", "measurement-spec", ["synthetic"],
                                                 {"observable": {"name": "placeholder"}, "corrections": [],
                                                  "systematics": [{"name": "placeholder"}]}))
        write(self.arts / "pred.json", envelope("syn-pred", "prediction", ["preliminary"], {"observable": {}}))
        write(self.arts / "notes.json", {"not": "an artifact"})
        rec = envelope("syn-comm", "communication", ["synthetic"], {
            "claims": [{"id": "claim:C1", "claim_type": "measurement", "status": ["observed"]}],
            "reporting_context": {"fields": {"systematic_uncertainty": {"state": "not-applicable", "reason": "fixture"}}}})
        write(self.arts / "comm.json", rec)

    def tearDown(self):
        self.scratch.cleanup()

    def coverage(self, *extra):
        code, rep = run("--mode", "content-coverage", "--blueprint", "precision-measurement", "--project-root", self.d, *extra)
        self.assertEqual(code, 0, rep)
        return rep["modes"]["content-coverage"], {i["id"]: i for i in rep["modes"]["content-coverage"]["items"]}

    def test_items_matched_by_declared_kind_and_field(self):
        res, items = self.coverage()
        self.assertIn("no text is read", res["note"])
        self.assertEqual(items["uncertainty-breakdown"]["verdict"], "satisfied")
        self.assertEqual([a["artifact_id"] for a in items["uncertainty-breakdown"]["artifacts"]], ["syn-statres"])
        # measured-quantity: measurement-spec with extension.observable
        self.assertEqual(items["measured-quantity"]["artifacts"][0]["via"], "measurement-spec with extension.observable")
        # corrections: an empty extension.corrections list does not count; no response artifact either
        self.assertEqual(items["corrections"]["verdict"], "none")
        self.assertEqual(items["corrections"]["owner_skill"], "hep-measurement")
        self.assertEqual(items["data-availability"]["verdict"], "none")
        self.assertEqual(items["abstract"]["verdict"], "not-declared")
        self.assertEqual(res["counts"]["artifacts_read"], 4)
        self.assertEqual(len(res["skipped_files"]), 1)
        unsat = [f for f in res["findings"] if f["code"] == "content.item_unsatisfied"]
        self.assertTrue(any("ask hep-measurement" in f["suggested_action"] for f in unsat))

    def test_stage_rules_block_items_whose_only_evidence_cannot_appear(self):
        _, items = self.coverage("--stage", "public-paper")
        self.assertEqual(items["comparison"]["verdict"], "stage-blocked")  # only a preliminary prediction
        self.assertEqual(items["measured-quantity"]["verdict"], "stage-blocked")  # only a synthetic spec
        self.assertEqual(items["uncertainty-breakdown"]["verdict"], "satisfied")
        _, items = self.coverage("--stage", "approved-preliminary")
        self.assertEqual(items["comparison"]["verdict"], "satisfied")
        _, items = self.coverage("--stage", "internal-note")
        self.assertEqual(items["measured-quantity"]["verdict"], "satisfied")

    def test_plan_content_items_and_explicit_record(self):
        plan = write(self.d / "paper" / "paper-plan.json", {
            "schema_version": "1.0.0", "blueprint": "precision-measurement", "intended_stage": "public-paper",
            "content": {"items": [
                {"id": "it-1", "artifact_id": "syn-statres", "blueprint_item": "uncertainty-breakdown",
                 "stage": "approved-for-publication", "placement": "main"},
                {"id": "it-2", "artifact_id": "syn-missing", "stage": "internal", "placement": "main"}]}})
        code, rep = run("--plan", plan, "--mode", "content-coverage", "--project-root", self.d,
                        "--record", self.arts / "comm.json")
        self.assertEqual(code, 0, rep)
        res = rep["modes"]["content-coverage"]
        self.assertEqual(res["intended_stage"], "public-paper")
        items = {i["id"]: i for i in res["items"]}
        self.assertEqual(items["uncertainty-breakdown"]["planned"][0]["content_item"], "it-1")
        codes = [f["code"] for f in res["findings"]]
        self.assertIn("content.unknown_artifact", codes)
        self.assertIn("content.item_stage_not_allowed", codes)

    def test_letter_central_results_by_claim_type(self):
        code, rep = run("--mode", "content-coverage", "--blueprint", "letter", "--artifacts-dir", self.arts)
        self.assertEqual(code, 0)
        items = {i["id"]: i for i in rep["modes"]["content-coverage"]["items"]}
        self.assertEqual(items["central-results"]["claims"][0]["claim_id"], "claim:C1")

    def test_string_and_malformed_statuses_are_read_as_labels(self):
        rec = envelope("syn-comm2", "communication", ["observed"], {"claims": [
            {"id": "claim:S", "claim_type": "measurement", "status": "synthetic"}]})
        p = write(self.d / "rec-string.json", rec)
        (self.d / "empty-arts").mkdir()
        code, rep = run("--mode", "content-coverage", "--blueprint", "letter", "--artifacts-dir", self.d / "empty-arts",
                        "--record", p, "--stage", "public-paper")
        self.assertEqual(code, 0, rep)
        items = {i["id"]: i for i in rep["modes"]["content-coverage"]["items"]}
        self.assertEqual(items["central-results"]["claims"][0]["status"], ["synthetic"])
        self.assertEqual(items["central-results"]["claims"][0]["stage"], "blocked")
        self.assertEqual(items["central-results"]["verdict"], "stage-blocked")
        f = [f for f in rep["findings"] if f["code"] == "content.item_stage_blocked"]
        self.assertIn("carries synthetic,", f[0]["message"])
        rec["extension"]["claims"][0]["status"] = ["synthetic", {"not": "a label"}]
        code, rep = run("--mode", "content-coverage", "--blueprint", "letter", "--artifacts-dir", self.d / "empty-arts",
                        "--record", write(p, rec), "--stage", "public-paper")
        self.assertEqual(code, 0, rep)
        self.assertIn("content.status_not_label", [f["code"] for f in rep["findings"]])
        write(self.arts / "pred.json", envelope("syn-pred", "prediction", "preliminary", {"observable": {}}))
        _, items = self.coverage("--stage", "public-paper")
        self.assertEqual(items["comparison"]["verdict"], "stage-blocked")

    def test_malformed_record_is_an_input_error(self):
        for i, bad in enumerate(([], "x", {"artifact_type": "communication", "extension": [1]},
                                 {"artifact_type": "communication", "extension": "x"})):
            with self.subTest(bad=bad):
                code, rep = run("--mode", "content-coverage", "--blueprint", "letter", "--artifacts-dir", self.arts,
                                "--record", write(self.d / f"bad{i}.json", json.dumps(bad)))
                self.assertEqual(code, 2)
                self.assertEqual(rep["status"], "input-error")
        write(self.arts / "comm.json", envelope("syn-comm", "communication", ["synthetic"], "not-a-dict"))
        self.assertEqual(run("--mode", "content-coverage", "--blueprint", "letter", "--artifacts-dir", self.arts)[0], 0)

    def test_no_artifacts_lists_every_declared_item_as_missing(self):
        empty = self.d / "empty"
        empty.mkdir()
        code, rep = run("--mode", "content-coverage", "--blueprint", "search", "--artifacts-dir", empty)
        self.assertEqual(code, 0)
        res = rep["modes"]["content-coverage"]
        declared = [i for i in res["items"] if i["declared"]]
        self.assertTrue(declared and all(i["verdict"] == "none" for i in declared))


class StageRules(unittest.TestCase):
    def test_stage_rules_cite_the_lifecycle_and_use_known_labels(self):
        rules = json.loads(STAGES.read_text(encoding="utf-8"))
        self.assertIn("collaboration-results-lifecycle.md", rules["source"])
        self.assertTrue(LIFECYCLE.is_file())
        vocab = json.loads((PLUGIN / "contracts" / "vocab" / "core.json").read_text(encoding="utf-8"))
        labels = set(vocab["vocabularies"]["artifact_statuses"])
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        stages = schema["properties"]["intended_stage"]["enum"]
        item_stages = schema["$defs"]["content_item"]["properties"]["stage"]["enum"]
        self.assertEqual(sorted(rules["stages"]), sorted(stages))
        for name, r in rules["stages"].items():
            with self.subTest(stage=name):
                self.assertLessEqual(set(r["blocked_statuses"]) | set(r["caution_statuses"]), labels)
                self.assertLessEqual(set(r["allowed_item_stages"]), set(item_stages))
                self.assertIn("failed", r["blocked_statuses"])
        self.assertIn("preliminary", rules["stages"]["public-paper"]["blocked_statuses"])
        self.assertNotIn("internal", rules["stages"]["public-paper"]["allowed_item_stages"])


if __name__ == "__main__":
    unittest.main()
