"""Robustness and contract of the hep-authoring plan and manuscript tools (paper-quality T9 review fixes).
Oracles: the plan schema refuses the common number forms the review found passing (hyphenated units, $\\sigma$,
name = number, percent words, full-width digits), ids with a decimal and a unit or a percentage, and draft or record
paths that are not plain paths, while a title may name an integer run condition and the shipped template still
validates; check_paper_plan.py never crashes on malformed artifacts, records or project config (exit 2 or a skipped
file, one JSON object), refuses options of a mode not requested, reports a partial plan as exit 3 without a
manuscript, compares budget shares over the same sections, counts evidence without a status like caution, refuses a
float label planned twice, and checks a map whose claims all lie on a cycle; blueprint variants must name ids the type
has, and a comparison with earlier measurements is owned by hep-statistics and is not satisfied by a literature record
alone; a % after \\\\ (a line break) starts a comment in the manuscript readers; check_manuscript.py prints one JSON
object with status input-error on every refused input. Every plan, manuscript and artifact here is SYNTHETIC."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SKILL = PLUGIN / "skills" / "hep-authoring"
PLAN_SCRIPT = SKILL / "scripts" / "check_paper_plan.py"
MANUSCRIPT_SCRIPT = SKILL / "scripts" / "check_manuscript.py"
SCHEMA = SKILL / "assets" / "paper" / "paper-plan.schema.json"
TEMPLATE = SKILL / "assets" / "paper" / "paper-plan-template.json"
for _p in (str(PLUGIN), str(SKILL / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from contracts.schema import validate  # noqa: E402
from communication_lib import blueprints as B  # noqa: E402
from communication_lib import manuscript_text as T  # noqa: E402

MAIN = r"""\documentclass{article}
\begin{document}
\section{Introduction}
one two three four five six seven eight nine ten
\section{Results}
one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen
nineteen twenty
\section{Conclusions}
one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen
nineteen twenty twenty-one twenty-two twenty-three twenty-four twenty-five twenty-six twenty-seven twenty-eight
\end{document}
"""


def run(script, *args):
    p = subprocess.run([sys.executable, "-B", str(script), *map(str, args)], capture_output=True, text=True, timeout=600)
    return p.returncode, json.loads(p.stdout) if p.stdout.strip() else None


def write(path: Path, content) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content, indent=1), encoding="utf-8")
    return path


def valid(plan) -> bool:
    return validate(plan, str(SCHEMA)).ok


class PlanSchemaNumbers(unittest.TestCase):
    def role(self, text):
        return {"schema_version": "1.0.0", "sections": [{"id": "s", "title": "S", "status": "planned", "role": text}]}

    def test_widened_prose_pattern(self):
        for bad in ("a 3-sigma excess", "the 125-GeV resonance mass", "N = 1234 selected", "chi2/ndf = 12/10",
                    "a 5$\\sigma$ observation", "１２５ GeV", "a １.５ ratio", "40 percent",
                    "a 3 per cent shift", "data at 13 TeV"):
            with self.subTest(bad=bad):
                self.assertFalse(valid(self.role(bad)))
        for good in ("Run 2 data", "the 2026 sample", "e+e- collisions", "events with 2 b-tagged jets",
                     "figures 2 and 3", "Section 3 describes the selection", "Z' boson decays"):
            with self.subTest(good=good):
                self.assertTrue(valid(self.role(good)))

    def test_ids_and_paths(self):
        for bad in ("mass-125.1GeV", "xsec_2.3pb", "eff-95%"):
            with self.subTest(bad=bad):
                self.assertFalse(valid({"schema_version": "1.0.0", "content": {"items": [{"id": bad}]}}))
        for good in ("sec-3.2", "run2-13TeV", "Synthetic:2026aa"):
            with self.subTest(good=good):
                self.assertTrue(valid({"schema_version": "1.0.0", "content": {"items": [{"id": good}]}}))
        for key in ("draft", "communication_record"):
            for bad in ("mass = 125.1 GeV", "a 3% effect.tex", "two words.tex"):
                with self.subTest(key=key, bad=bad):
                    self.assertFalse(valid({"schema_version": "1.0.0", key: bad}))
            self.assertTrue(valid({"schema_version": "1.0.0", key: "paper/v2/main-2026.tex"}))

    def test_template_still_validates(self):
        self.assertTrue(valid(json.loads(TEMPLATE.read_text(encoding="utf-8"))))


class PlanCheckerInputs(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)
        write(self.d / "main.tex", MAIN)

    def tearDown(self):
        self.scratch.cleanup()

    def cover(self, *extra):
        return run(PLAN_SCRIPT, "--mode", "content-coverage", "--blueprint", "precision-measurement", *extra)

    def test_malformed_artifacts_and_records_never_crash(self):
        arts = self.d / "arts"
        write(arts / "list-id.json", {"artifact_id": ["a"], "artifact_type": "statistical-result", "status": ["observed"]})
        write(arts / "int-type.json", {"artifact_id": "syn-x", "artifact_type": 3, "status": ["observed"]})
        write(arts / "comm.json", {"artifact_id": "syn-comm", "artifact_type": "communication", "status": ["synthetic"],
                                   "extension": {"claims": [{"id": ["claim:L"], "claim_type": "measurement"},
                                                            {"id": "claim:ok", "claim_type": "measurement",
                                                             "status": ["observed"]}]}})
        write(arts / "comm-int.json", {"artifact_id": "syn-comm2", "artifact_type": "communication",
                                       "status": ["synthetic"], "extension": {"claims": 7}})
        code, rep = self.cover("--artifacts-dir", arts)
        self.assertEqual(code, 0, rep)
        skipped = {Path(s["path"]).name for s in rep["modes"]["content-coverage"]["skipped_files"]}
        self.assertEqual(skipped, {"list-id.json", "int-type.json"})
        bad = write(self.d / "rec-int.json", {"extension": {"claims": 7}})
        code, rep = self.cover("--artifacts-dir", arts, "--record", bad)
        self.assertEqual((code, rep["status"]), (2, "input-error"))
        self.assertIn("extension.claims is not a list", rep["message"])
        plan = write(self.d / "plan.json", {"schema_version": "1.0.0", "claims": [
            {"id": "c", "claim_id": "claim:ok", "location": "abstract", "support": [{"artifact_id": "syn-a"}]}]})
        code, rep = run(PLAN_SCRIPT, "--plan", plan, "--mode", "argument", "--record", arts / "comm.json")
        self.assertEqual(code, 0, rep)
        self.assertEqual(rep["modes"]["argument"]["record"]["absent"], [])
        code, rep = run(PLAN_SCRIPT, "--plan", plan, "--mode", "argument", "--record", bad)
        self.assertEqual(code, 2)

    def test_malformed_project_config_is_an_input_error(self):
        for cfg in ({"artifacts_dir": 3}, ["arts"], {"artifacts_dir": ""}):
            with self.subTest(cfg=cfg):
                write(self.d / "hep-research.project.json", cfg)
                code, rep = self.cover("--project-root", self.d)
                self.assertEqual((code, rep["status"]), (2, "input-error"), rep)
                self.assertIn("project config", rep["message"])

    def test_options_of_modes_not_requested_are_refused(self):
        plan = write(self.d / "plan.json", {"schema_version": "1.0.0", "sections": [
            {"id": "intro", "title": "Introduction", "status": "planned"}]})
        for extra in (("--stage", "public-paper"), ("--blueprint", "search"), ("--artifacts-dir", self.d),
                      ("--record", self.d / "r.json"), ("--manuscript", self.d / "main.tex"),
                      ("--project-root", self.d)):
            with self.subTest(extra=extra):
                code, rep = run(PLAN_SCRIPT, "--plan", plan, *extra)
                self.assertEqual((code, rep["status"]), (2, "input-error"), rep)
                self.assertIn("applies only to --mode", rep["message"])
        code, rep = run(PLAN_SCRIPT, "--plan", plan, "--mode", "plan-structure", "--stage", "public-paper")
        self.assertEqual(code, 2)
        code, rep = run(PLAN_SCRIPT, "--mode", "no-such-mode")
        self.assertEqual((code, rep["status"]), (2, "input-error"))  # argparse errors are JSON too

    def test_partial_plan_without_manuscript_is_incomplete(self):
        plan = write(self.d / "plan.json", {"schema_version": "1.0.0", "content": {"items": [{"id": "item-a"}]}})
        code, rep = run(PLAN_SCRIPT, "--plan", plan, "--mode", "plan-structure")
        self.assertEqual((code, rep["status"]), (3, "incomplete"), rep)
        self.assertFalse(rep["modes"]["plan-structure"]["ran"])

    def test_budget_shares_use_the_budgeted_sections_as_denominator(self):
        plan = write(self.d / "plan.json", {"schema_version": "1.0.0", "draft": "main.tex", "sections": [
            {"id": "intro", "title": "Introduction", "status": "planned", "budget_share": 0.33},
            {"id": "results", "title": "Results", "status": "planned", "budget_share": 0.67},
            {"id": "conclusions", "title": "Conclusions", "status": "planned"}]})
        code, rep = run(PLAN_SCRIPT, "--plan", plan, "--mode", "plan-structure")
        self.assertEqual(code, 0, rep)
        lengths = rep["modes"]["plan-structure"]["lengths"]
        rows = {r["id"]: r for r in lengths["sections"]}
        self.assertEqual(lengths["budgeted_total"], rows["intro"]["units"] + rows["results"]["units"])
        self.assertAlmostEqual(rows["intro"]["budgeted_share"], 1 / 3, places=2)
        # planned 33/67 against actual 10/20 units: no length finding; over all sections intro would be 10/58
        self.assertEqual([f for f in rep["findings"] if f["code"] == "plan.section_length"], [])
        self.assertNotIn("budgeted_share", rows["conclusions"])

    def test_evidence_without_status_counts_like_caution(self):
        arts = self.d / "arts"
        write(arts / "statres.json", {"artifact_id": "syn-statres", "artifact_type": "statistical-result",
                                      "extension": {"uncertainty_breakdown": {"stat": "placeholder"}}})
        code, rep = self.cover("--artifacts-dir", arts, "--stage", "public-paper")
        self.assertEqual(code, 0, rep)
        items = {i["id"]: i for i in rep["modes"]["content-coverage"]["items"]}
        row = items["uncertainty-breakdown"]
        self.assertEqual(row["artifacts"][0]["stage"], "status-missing")
        self.assertEqual(row["verdict"], "satisfied-with-caution")
        self.assertIn("content.status_missing", {f["code"] for f in rep["findings"]})

    def test_literature_record_alone_does_not_satisfy_the_comparison(self):
        """N-rr-3: earlier values are an input; the comparison itself (spec, prediction or claim) is required."""
        arts = self.d / "arts"
        write(arts / "lit.json", {"artifact_id": "syn-lit", "artifact_type": "literature-record", "status": ["observed"]})
        code, rep = self.cover("--artifacts-dir", arts, "--stage", "public-paper")
        items = {i["id"]: i for i in rep["modes"]["content-coverage"]["items"]}
        self.assertNotIn(items["comparison"]["verdict"], ("satisfied", "satisfied-with-caution"), items["comparison"])
        self.assertIn(items["relation-to-previous-work"]["verdict"], ("satisfied", "satisfied-with-caution"))

    def test_float_label_planned_twice_is_refused(self):
        plan = write(self.d / "plan.json", {"schema_version": "1.0.0", "sections": [
            {"id": "intro", "title": "Introduction", "status": "planned", "floats": [{"label": "fig:a"}]},
            {"id": "results", "title": "Results", "status": "planned", "floats": [{"label": "fig:a"}]}]})
        code, rep = run(PLAN_SCRIPT, "--plan", plan)
        self.assertEqual(code, 2)
        self.assertIn("plan.duplicate_id", {e["code"] for e in rep["plan_errors"]})


class ArgumentCycles(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.d = Path(self.scratch.name)

    def tearDown(self):
        self.scratch.cleanup()

    def test_map_of_cycles_only_is_checked(self):
        plan = write(self.d / "plan.json", {"schema_version": "1.0.0", "claims": [
            {"id": "c-a", "location": "body", "support": [{"claim": "c-b"}]},
            {"id": "c-b", "location": "body", "support": [{"claim": "c-a"}]}]})
        code, rep = run(PLAN_SCRIPT, "--plan", plan, "--mode", "argument")
        self.assertEqual(code, 0, rep)
        arg = rep["modes"]["argument"]
        self.assertEqual(sorted(r["id"] for r in arg["checked_claims"]), ["c-a", "c-b"])
        self.assertIn("every claim", arg["checked_set"])
        self.assertTrue(arg["cycles"])
        self.assertEqual([f["code"] for f in rep["findings"]], ["argument.not_grounded"] * 2)

    def test_cycle_outside_the_checked_set_is_reported(self):
        plan = write(self.d / "plan.json", {"schema_version": "1.0.0", "claims": [
            {"id": "c-top", "location": "abstract", "support": [{"artifact_id": "syn-a"}]},
            {"id": "c-x", "location": "body", "support": [{"claim": "c-y"}]},
            {"id": "c-y", "location": "body", "support": [{"claim": "c-x"}]}]})
        code, rep = run(PLAN_SCRIPT, "--plan", plan, "--mode", "argument")
        self.assertEqual(code, 0, rep)
        self.assertEqual([f["code"] for f in rep["findings"]], ["argument.cycle"])
        self.assertEqual(rep["findings"][0]["severity"], "advisory")


class BlueprintVariants(unittest.TestCase):
    DOC = {"types": {"t": {"genre_section": "g", "items": [{"id": "a"}, {"id": "b"}],
                           "variants": {"ok": {"omit": ["a"], "add": [{"id": "c"}]},
                                        "bad-omit": {"omit": ["zz"]},
                                        "bad-replace": {"replace": [{"id": "zz"}]},
                                        "dup-add": {"add": [{"id": "c"}, {"id": "c"}]},
                                        "kept-add": {"add": [{"id": "b"}]}}}}}

    def test_variant_ids_are_checked(self):
        self.assertEqual([i["id"] for i in B.resolve(self.DOC, "t", "ok")["items"]], ["b", "c"])
        for name in ("bad-omit", "bad-replace", "dup-add", "kept-add"):
            with self.subTest(name=name), self.assertRaises(KeyError):
                B.resolve(self.DOC, "t", name)

    def test_every_shipped_variant_resolves(self):
        doc = B.load()
        for t, bp in doc["types"].items():
            for v in bp.get("variants", {}):
                with self.subTest(type=t, variant=v):
                    ids = [i["id"] for i in B.resolve(doc, t, v)["items"]]
                    self.assertEqual(len(ids), len(set(ids)))


class ComparisonOwners(unittest.TestCase):
    def test_comparison_with_earlier_measurements_is_owned_by_statistics(self):
        doc = B.load()
        owners = {t: next(i for i in bp["items"] if i["id"] == "comparison") for t, bp in doc["types"].items()
                  if any(i["id"] == "comparison" for i in bp["items"])}
        for t in ("precision-measurement", "cosmic-ray-flux-measurement", "time-series-measurement", "oscillation"):
            with self.subTest(type=t):
                self.assertEqual(owners[t]["owner_skill"], "hep-statistics")
                self.assertNotIn({"artifact_type": "literature-record"}, owners[t]["satisfied_by"])  # N-rr-3
        for t in ("differential-measurement", "phenomenology"):  # predictions or calculations only
            with self.subTest(type=t):
                self.assertEqual(owners[t]["owner_skill"], "hep-theory")


class CommentAfterLineBreak(unittest.TestCase):
    def test_percent_after_double_backslash_is_a_comment(self):
        src = "kept \\\\% dropped\nescaped \\% kept\nthree \\\\\\% kept too\n"
        for out in (T.strip_tex(src), B.strip_comments(src)):
            with self.subTest(out=out):
                self.assertNotIn("dropped", out)
                self.assertIn("kept \\\\", out)
                self.assertIn("escaped \\% kept", out)
                self.assertIn("three \\\\\\% kept too", out)


class ManuscriptInputErrors(unittest.TestCase):
    def test_refused_input_is_json_in_either_format(self):
        with tempfile.TemporaryDirectory() as d:
            for fmt in ((), ("--format", "text"), ("--format", "json")):
                for args in ((Path(d) / "absent",), ("--main", Path(d) / "absent.tex"), ("--bogus-flag",), ()):
                    with self.subTest(fmt=fmt, args=args):
                        code, rep = run(MANUSCRIPT_SCRIPT, *args, *fmt)
                        self.assertEqual(code, 2)
                        self.assertEqual(rep["status"], "input-error")
                        self.assertEqual(rep["exit_code"], 2)


if __name__ == "__main__":
    unittest.main()
