"""check_paper_plan.py --mode argument (references/paper-argument-design.md, "Checking the map") and the plan template
(assets/paper/paper-plan-template.json and its Markdown rendering). Oracles: the two structural checks the reference
states, and nothing else: (a) every abstract and conclusion claim reaches artifacts or citations through its support,
with no cycle; (b) each carries the qualifier ids, the assumptions (by used_by) and the non-observed statuses of the
claims it rests on, or a removed_qualifiers entry; with a communication record, every claim_id exists there. Findings
are advisory (exit code unchanged); a plan without claims exits 3; a missing record exits 2. Every plan and record
here is SYNTHETIC; ids and text are placeholders, not physics."""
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
TEMPLATE = SKILL / "assets" / "paper" / "paper-plan-template.json"
RENDERING = SKILL / "assets" / "paper" / "paper-plan-template.md"
REFERENCE = SKILL / "references" / "paper-argument-design.md"
sys.path.insert(0, str(PLUGIN))
from contracts.schema import validate  # noqa: E402


def run(*args):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=600)
    return p.returncode, json.loads(p.stdout) if p.stdout.strip() else None


def chain_plan():
    """abstract claim -> body interpreted claim -> measured claim -> artifact; an assumption used by the measured claim."""
    return {
        "schema_version": "1.0.0",
        "claims": [
            {"id": "c-measured", "claim_id": "claim:M", "type": "measured", "location": "body",
             "support": [{"artifact_id": "syn-result"}], "qualifiers": ["q-range"], "status": ["preliminary"]},
            {"id": "c-interpreted", "type": "interpreted", "location": "body",
             "support": [{"claim": "c-measured"}, {"citation_key": "Synthetic:2026aa"}], "warrant": "placeholder warrant",
             "qualifiers": ["q-range", "q-model", "a-approx"], "status": ["preliminary"]},
            {"id": "c-abstract", "claim_id": "claim:A", "type": "interpreted", "location": "abstract",
             "support": [{"claim": "c-interpreted"}], "qualifiers": ["q-range", "q-model", "a-approx"],
             "status": ["preliminary"]},
        ],
        "assumptions": [{"id": "a-approx", "statement": "placeholder approximation", "stated_at": "analysis",
                         "used_by": ["c-measured"], "basis": "adopted"}],
    }


def codes(rep):
    return sorted(f["code"] for f in rep["findings"])


class ArgumentMode(unittest.TestCase):
    def setUp(self):
        self.work_dir = tempfile.TemporaryDirectory()
        self.d = Path(self.work_dir.name)

    def tearDown(self):
        self.work_dir.cleanup()

    def plan(self, plan, name="paper-plan.json"):
        p = self.d / name
        p.write_text(json.dumps(plan, indent=1), encoding="utf-8")
        return p

    def record(self, ids, name="record.json"):
        doc = {"artifact_id": "syn-comm", "artifact_type": "communication", "status": ["synthetic"],
               "extension": {"claims": [{"id": i, "claim_type": "measured"} for i in ids]}}
        p = self.d / name
        p.write_text(json.dumps(doc), encoding="utf-8")
        return p

    def test_consistent_map_has_no_findings(self):
        plan = chain_plan()
        self.assertTrue(validate(plan, str(SCHEMA)).ok)
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(code, 0, rep)
        arg = rep["modes"]["argument"]
        self.assertTrue(arg["ran"])
        self.assertEqual(rep["findings"], [])
        row = arg["checked_claims"][0]
        self.assertEqual(row["id"], "c-abstract")
        self.assertTrue(row["grounded"])
        self.assertEqual(sorted(row["rests_on"]), ["c-interpreted", "c-measured"])
        self.assertEqual(row["qualifiers_required"], ["a-approx", "q-model", "q-range"])
        self.assertEqual(row["statuses_required"], ["preliminary"])
        self.assertFalse(arg["record"]["checked"])
        self.assertIn("consistent, not sound", arg["note"])

    def test_dropped_qualifier_and_status_are_reported_and_advisory(self):
        plan = chain_plan()
        plan["claims"][2]["qualifiers"] = ["q-range"]  # drops q-model and the inherited assumption a-approx
        plan["claims"][2]["status"] = []  # drops preliminary
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(code, 0)
        self.assertEqual(codes(rep), ["argument.qualifier_dropped", "argument.qualifier_dropped",
                                      "argument.status_dropped"])
        row = rep["modes"]["argument"]["checked_claims"][0]
        self.assertEqual(row["missing_qualifiers"], ["a-approx", "q-model"])
        self.assertEqual(row["missing_statuses"], ["preliminary"])
        self.assertTrue(all(f["severity"] == "advisory" and f["label"] == "declared-fields" for f in rep["findings"]))

    def test_assumption_is_inherited_through_used_by(self):
        plan = chain_plan()
        plan["claims"][1]["qualifiers"] = ["q-range", "q-model"]  # no explicit a-approx on the intermediate claim
        plan["claims"][2]["qualifiers"] = ["q-range", "q-model"]
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(code, 0)
        self.assertEqual(rep["modes"]["argument"]["checked_claims"][0]["missing_qualifiers"], ["a-approx"])
        plan["assumptions"][0]["used_by"].append("c-abstract")  # the abstract claim uses it itself
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(rep["findings"], [])

    def test_explicit_removal_entry_satisfies_transport(self):
        plan = chain_plan()
        plan["claims"][2]["qualifiers"] = ["q-range", "a-approx"]
        plan["claims"][2]["status"] = []
        plan["claims"][2]["removed_qualifiers"] = [{"qualifier": "q-model", "reason": "author decision: stated in the "
                                                    "first sentence of the conclusions instead"},
                                                   {"qualifier": "preliminary", "reason": "placeholder author decision"}]
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(code, 0)
        self.assertEqual(rep["findings"], [])
        self.assertEqual(rep["modes"]["argument"]["checked_claims"][0]["removed_qualifiers"], ["preliminary", "q-model"])

    def test_observed_status_need_not_travel(self):
        plan = chain_plan()
        for c in plan["claims"]:
            c["status"] = ["observed"]
        plan["claims"][2]["status"] = []
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(rep["findings"], [])

    def test_unsupported_claim_unknown_id_and_cycle_are_not_grounded(self):
        plan = chain_plan()
        plan["claims"][0]["support"] = []  # the measured claim has no evidence
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(code, 0)
        self.assertIn("argument.not_grounded", codes(rep))
        self.assertIn("no support: c-measured", rep["findings"][0]["message"])
        plan = chain_plan()
        plan["claims"][1]["support"] = [{"claim": "c-absent"}, {"citation_key": "Synthetic:2026aa"}]
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertIn("argument.unknown_claim", codes(rep))
        self.assertIn("argument.not_grounded", codes(rep))
        plan = chain_plan()
        plan["claims"][0]["support"] = [{"claim": "c-interpreted"}]  # measured <-> interpreted
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(code, 0)
        self.assertIn("argument.not_grounded", codes(rep))
        self.assertTrue(rep["modes"]["argument"]["cycles"])
        self.assertIn("cycle", next(f for f in rep["findings"] if f["code"] == "argument.not_grounded")["message"])

    def test_one_grounded_chain_is_not_enough_when_another_is_open(self):
        plan = chain_plan()
        plan["claims"].append({"id": "c-open", "type": "assumed", "location": "body"})
        plan["claims"][2]["support"].append({"claim": "c-open"})
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(codes(rep), ["argument.not_grounded"])
        self.assertIn("c-open", rep["findings"][0]["message"])

    def test_conclusions_claims_are_checked_and_roots_used_without_summary_claims(self):
        plan = chain_plan()
        plan["claims"][2]["location"] = "conclusions"
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual([r["id"] for r in rep["modes"]["argument"]["checked_claims"]], ["c-abstract"])
        for c in plan["claims"]:
            c["location"] = "body"
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        arg = rep["modes"]["argument"]
        self.assertEqual([r["id"] for r in arg["checked_claims"]], ["c-abstract"])  # the only claim nothing rests on
        self.assertIn("top-level", arg["checked_set"])

    def test_claim_ids_against_the_record(self):
        plan = chain_plan()
        code, rep = run("--plan", self.plan(plan), "--mode", "argument", "--record", self.record(["claim:M", "claim:A"]))
        self.assertEqual(code, 0)
        self.assertTrue(rep["modes"]["argument"]["record"]["checked"])
        self.assertEqual(rep["findings"], [])
        code, rep = run("--plan", self.plan(plan), "--mode", "argument", "--record", self.record(["claim:M"]))
        self.assertEqual(codes(rep), ["argument.claim_id_absent"])
        self.assertEqual(rep["modes"]["argument"]["record"]["absent"], ["claim:A"])
        plan["communication_record"] = "record.json"  # the plan's own record, relative to the plan file
        code, rep = run("--plan", self.plan(plan), "--mode", "argument")
        self.assertEqual(codes(rep), ["argument.claim_id_absent"])

    def test_missing_inputs_and_partial_plans(self):
        code, rep = run("--plan", self.plan({"schema_version": "1.0.0", "sections": [
            {"id": "s", "title": "Results", "status": "planned"}]}), "--mode", "argument")
        self.assertEqual(code, 3)
        self.assertFalse(rep["modes"]["argument"]["ran"])
        self.assertEqual(run("--mode", "argument")[0], 2)
        self.assertEqual(run("--plan", self.plan(chain_plan()), "--mode", "argument", "--record", self.d / "absent.json")[0], 2)
        plan = chain_plan()
        plan["communication_record"] = "absent.json"
        self.assertEqual(run("--plan", self.plan(plan), "--mode", "argument")[0], 2)
        (self.d / "broken.json").write_text("{", encoding="utf-8")
        self.assertEqual(run("--plan", self.plan(chain_plan()), "--mode", "argument", "--record", self.d / "broken.json")[0], 2)
        for i, bad in enumerate(([], "x", {"artifact_type": "communication", "extension": [1]})):  # not an object
            (self.d / f"bad{i}.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.subTest(bad=bad):
                code, rep = run("--plan", self.plan(chain_plan()), "--mode", "argument", "--record", self.d / f"bad{i}.json")
                self.assertEqual((code, rep["status"]), (2, "input-error"))

    def test_reference_states_both_checks_and_their_limit(self):
        text = REFERENCE.read_text(encoding="utf-8")
        for phrase in ("**Reachability.**", "**Qualifier transport.**", "consistent with itself", "`removed_qualifiers`",
                       "[WARRANT NEEDED"):
            self.assertIn(phrase, text)


class Template(unittest.TestCase):
    def test_template_validates_and_its_map_is_consistent(self):
        plan = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.assertTrue(validate(plan, str(SCHEMA)).ok)
        self.assertIn("SYNTHETIC", plan["content"]["notes"])
        with tempfile.TemporaryDirectory() as plan_dir:  # the template's record path, with a synthetic record behind it
            d = Path(plan_dir)
            (d / "paper-plan.json").write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
            rec = d / plan["communication_record"]
            rec.parent.mkdir(parents=True)
            rec.write_text(json.dumps({"artifact_id": "syn-communication", "artifact_type": "communication",
                                       "status": ["synthetic"], "extension": {"claims": [{"id": "syn-claim-ratio"}]}}),
                           encoding="utf-8")
            code, rep = run("--plan", d / "paper-plan.json", "--mode", "argument")
            self.assertEqual(code, 0, rep)
            self.assertEqual(rep["findings"], [])
            self.assertTrue(rep["modes"]["argument"]["record"]["checked"])

    def test_rendering_names_every_id_of_the_template(self):
        plan = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        text = RENDERING.read_text(encoding="utf-8")
        self.assertIn("SYNTHETIC", text)
        ids = [i["id"] for i in plan["content"]["items"]] + [s["id"] for s in plan["sections"]] + \
              [c["id"] for c in plan["claims"]] + [a["id"] for a in plan["assumptions"]] + \
              [f["label"] for s in plan["sections"] for f in s.get("floats", [])]
        for i in ids:
            self.assertIn(i, text)


if __name__ == "__main__":
    unittest.main()
