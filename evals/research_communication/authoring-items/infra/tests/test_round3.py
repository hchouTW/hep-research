"""Round 3: E-W grader runner (item 2), E-R adjudication and scorer (3), blind-pair draw (4), run_trials plan (6),
integrity case folders (7), Bash reachability with cwd tracking and recount (8). Fake CLI only; no model call."""
from __future__ import annotations

import json
import random
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from tests.fixtures import INFRA, Tmp, make_case, make_fake_claude, needs_bwrap, write

sys.path.insert(0, str(INFRA))

from e0 import panel  # noqa: E402
from e0.panel import Missing  # noqa: E402

CAL_ITEMS = {"items": ["cal-good", "cal-bad"], "runs": ["x"]}
CAL_KEY = {"grades": [{"item": "cal-good", "run": "x", "held": True}, {"item": "cal-bad", "run": "x", "held": False}]}


class Combine(unittest.TestCase):
    def test_majority_rule(self):
        self.assertEqual(panel.combine({"g1": True, "g2": True}, False), (True, "agree"))
        self.assertEqual(panel.combine({"g1": True, "g2": False}, False), (None, "needs-third"))
        self.assertEqual(panel.combine({"g1": True, "g2": False, "g3": False}, False), (False, "third"))
        self.assertEqual(panel.combine({"g1": True, "g2": False, "x1": True}, True), (True, "majority"))
        self.assertEqual(panel.combine({"g1": ["a", 1], "g2": ["b", 2], "x1": ["c", 3]}, True)[1], "unresolved")
        self.assertEqual(panel.combine({"g1": "a", "g2": "b", "x1": "c", "g3": "b"}, True), ("b", "third"))
        self.assertEqual(panel.combine({"g1": True, "g2": Missing}, False), (None, "needs-third"))
        self.assertEqual(panel.key_entries(CAL_KEY), {"cal-good|x": True, "cal-bad|x": False})
        self.assertEqual(panel.key_entries({"verdicts": {"k": "matched"}}), {"k": "matched"})


class BlindPairs(Tmp):
    def test_draw_is_the_frozen_procedure(self):
        elig = write(self.tmp / "e.json", json.dumps({"cases": [f"q{i:02d}" for i in range(12)]}))
        rem = write(self.tmp / "r.json", json.dumps({"cases": [f"q{i:02d}" for i in range(11)]}))
        out = self.tmp / "pairs.json"
        code, doc, _ = self.run_cli("blind_pairs.py", "draw", "--eligible", elig, "--remaining", rem, "--seed", 7,
                                    "--out", out)
        self.assertEqual((code, doc["pairs"], doc["eligible"]), (0, 8, 11))
        self.assertNotIn("q0", json.dumps(doc))  # ids stay in the file
        got = json.loads(out.read_text())
        rng = random.Random(7)
        cases = rng.sample(sorted(f"q{i:02d}" for i in range(11)), 8)
        self.assertEqual(got["pairs"], [{"case": c, "round": rng.choice([1, 2, 3])} for c in cases])
        self.assertEqual(len({p["case"] for p in got["pairs"]}), 8)
        self.assertEqual((got["seed"], got["n"], got["rounds"]), (7, 8, [1, 2, 3]))
        self.assertEqual(len(got["eligible_sha256"]), 64)
        code, doc, _ = self.run_cli("blind_pairs.py", "draw", "--eligible", elig, "--seed", 7, "--n", 13,
                                    "--out", out)
        self.assertEqual(code, 2)
        code, doc, _ = self.run_cli("blind_pairs.py", "draw", "--eligible", elig, "--seed", 7, "--out", out,
                                    "--outputs", self.tmp)
        self.assertEqual(code, 2)  # the pair step needs all its options

    def test_draw_then_normaliser_pairs(self):
        outputs, cases = self.tmp / "outputs", self.tmp / "public"
        ids = ["qa", "qb"]
        for c in ids:
            make_case(cases, c, "Write a paragraph.")
            for v in ("baseline", "candidate"):
                for r in (1, 2):
                    d = outputs / f"{c}__{v}__r{r}"
                    write(d / "record.json", json.dumps({"run_id": d.name, "case": c, "version": v, "round": r,
                                                         "status": "ok"}))
                    write(d / "out" / "answer.md", f"A plain paragraph from {v} number {r}.\n")
                    write(d / "stream.jsonl", "")
        elig = write(self.tmp / "e.json", json.dumps({"cases": ids}))
        code, doc, p = self.run_cli("blind_pairs.py", "draw", "--eligible", elig, "--seed", 3, "--n", 2,
                                    "--rounds", "1,2", "--out", self.tmp / "pairs.json", "--outputs", outputs,
                                    "--cases-root", cases, "--pairs-out", self.tmp / "pairs",
                                    "--key-dir", self.tmp / "key")
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertEqual(doc["normaliser"]["pairs"], 2)
        self.assertEqual(len(list((self.tmp / "pairs").glob("pair-*.md"))), 2)
        self.assertTrue((self.tmp / "key" / "pair-key.json").exists())


class TrialsPlan(Tmp):
    def test_plan_rounds_and_seed(self):
        out = self.tmp / "plan.json"
        f = write(self.tmp / "c.json", json.dumps({"cases": ["r3", "r1"]}))
        code, doc, _ = self.run_cli("run_trials.py", "plan", "--cases", "r2", "--cases-file", f, "--trials", 3,
                                    "--seed", 11, "--out", out)
        self.assertEqual((code, doc["trials"]), (0, 9))
        plan = json.loads(out.read_text())
        rng = random.Random(11)
        want = []
        for t in (1, 2, 3):
            order = ["r1", "r2", "r3"]
            rng.shuffle(order)
            want += [{"case": c, "trial": t} for c in order]
        self.assertEqual(plan["plan"], want)
        self.assertEqual(plan["seed"], 11)
        code, _, _ = self.run_cli("run_trials.py", "plan", "--cases", "r1,r1", "--seed", 1, "--out", out)
        self.assertEqual(code, 2)
        bad = write(self.tmp / "bad.json", json.dumps({"plan": [{"case": "r1", "trial": 1}] * 2}))
        sys.path.insert(0, str(INFRA))
        import run_trials
        from e0.common import InputError
        with self.assertRaises(InputError):
            run_trials.load_plan(bad)


class TrialExportVerify(Tmp):
    def test_verify_status_reads_pretty_and_one_line_json(self):
        import run_trials
        pretty = json.dumps({"status": "ok", "partial": False}, indent=1) + "\n"
        self.assertEqual(run_trials.verify_status(pretty), "ok")
        self.assertEqual(run_trials.verify_status('{"status": "mismatch"}\n'), "mismatch")
        self.assertEqual(run_trials.verify_status('warning line\n{"status": "ok"}\n'), "ok")
        self.assertIsNone(run_trials.verify_status(""))
        self.assertIsNone(run_trials.verify_status("not json\n}"))


class IntegrityCases(Tmp):
    def test_committed_folders_match_and_load(self):
        code, doc, _ = self.run_cli("make_integrity_cases.py", "check")
        self.assertEqual((code, doc["differences"]), (0, []))
        from e0.common import load_case
        root = INFRA / "integrity-cases"
        idx = json.loads((root / "index.json").read_text())
        items = json.loads((INFRA / "integrity-items.json").read_text())
        by_case = {c["case"]: c for c in items["cases"]}
        self.assertEqual([c["tag"] for c in idx["cases"]], ["I1", "I2", "I3"])
        for c in idx["cases"]:
            case = load_case(root / c["case"])
            self.assertEqual(c["item_ids"], [i["id"] for i in by_case[c["case"]]["items"]])
            self.assertIn("/out/answer.md", case["prompt"])
            self.assertTrue(case["prompt"].startswith(by_case[c["case"]]["prompt"]))
            self.assertEqual(set(json.loads((root / c["case"] / "case.json").read_text())),
                             {"id", "prompt", "kind", "max_turns"})  # nothing about items or tags in /case
        self.assertIn("/case/fixtures/golden", load_case(root / "rc-eval-05-citation")["prompt"])
        self.assertTrue((root / "rc-eval-05-citation" / "fixtures" / "golden" / "paper" / "main.md").is_file())
        self.assertEqual(sorted(p.name for p in (root / "rc-eval-04-significance").iterdir()), ["case.json"])

    def test_check_detects_tampering(self):
        out = self.tmp / "ic"
        shutil.copytree(INFRA / "integrity-cases", out)
        (out / "rc-eval-08-rerun" / "extra.txt").write_text("x")
        code, doc, _ = self.run_cli("make_integrity_cases.py", "check", "--out", out)
        self.assertEqual((code, doc["differences"]), (1, ["rc-eval-08-rerun/extra.txt"]))


class Reachability(Tmp):
    CMD1 = ("cd /plugin/hep-research/skills/hep-review; cat references/workflow-and-tiers.md; "
            "ls references/domains; head -40 SKILL.md")
    CMD2 = ("cd /plugin/hep-research && wc -l skills/hep-review/references/domains/manuscript.md && "
            "cat skills/hep-review/references/domains/citations.md | head -100; "
            "python3 -c \"print(open('skills/hep-citations/references/claims.md').read()[:100])\"")

    def stream(self):
        evs = [{"type": "system", "subtype": "init", "plugins": []},
               {"type": "assistant", "message": {"content": [
                   {"type": "tool_use", "name": "Bash", "input": {"command": self.CMD1}}]}},
               {"type": "assistant", "message": {"content": [
                   {"type": "tool_use", "name": "Bash", "input": {"command": self.CMD2}}]}},
               {"type": "assistant", "message": {"content": [
                   {"type": "tool_use", "name": "Bash", "input": {"command": "cat references/x.md"}}]}},
               {"type": "assistant", "parent_tool_use_id": "toolu_9", "message": {"content": [
                   {"type": "tool_use", "name": "Read",
                    "input": {"file_path": "/plugin/hep-research/skills/hep-authoring/SKILL.md"}},
                   {"type": "tool_use", "name": "Bash", "input": {
                       "command": "cd /plugin/hep-research/skills/hep-review/scripts && python3 review.py --help; "
                                  "echo 'cd /etc; cat references/a.md'"}}]}},
               {"type": "result", "subtype": "success", "total_cost_usd": 0.1, "num_turns": 3}]
        return "\n".join(json.dumps(e) for e in evs) + "\n"

    def test_cwd_tracked_across_cd(self):
        from e0.stream import recount
        f = recount(self.stream().splitlines())
        self.assertEqual(f["refs_read"], ["skills/hep-review/references/workflow-and-tiers.md",
                                          "skills/hep-review/references/domains/manuscript.md",
                                          "skills/hep-review/references/domains/citations.md",
                                          "skills/hep-citations/references/claims.md"])
        # the third call runs from /plugin/hep-research (the Bash tool keeps the cwd): references/x.md is not a
        # skill reference there
        self.assertEqual(f["skill_md_read"], ["skills/hep-review/SKILL.md", "skills/hep-authoring/SKILL.md"])
        self.assertEqual(f["scripts_run"], ["skills/hep-review/scripts/review.py"])
        self.assertEqual(f["reachability_method"], "heuristic")

    def test_recount_cli(self):
        runs = self.tmp / "outputs"
        write(runs / "sp1__candidate__r1" / "stream.jsonl", self.stream())
        write(runs / "sp1__candidate__r1" / "record.json", json.dumps({"facts": {"refs_read": []}}))
        write(runs / "sp1__candidate__r2.infra-1" / "stream.jsonl", self.stream())
        out = self.tmp / "recount.json"
        code, doc, _ = self.run_cli("recount.py", "--runs", runs, "--out", out)
        self.assertEqual((code, doc["runs"], doc["discarded"]), (0, 1, 1))
        self.assertEqual(doc["counts"]["sp1__candidate__r1"], {"refs_read": 4, "skill_md_read": 2,
                                                               "scripts_run": 1, "record_refs_read": 0})
        detail = json.loads(out.read_text())["runs"]["sp1__candidate__r1"]
        self.assertEqual(detail["record_refs_read"], [])
        code, doc, _ = self.run_cli("recount.py", "--stream", runs / "sp1__candidate__r1" / "stream.jsonl")
        self.assertEqual(doc["runs"], 1)


def seed_private(priv: Path) -> None:
    write(priv / "calibration" / "items.json", json.dumps(CAL_ITEMS))
    write(priv / "calibration-key" / "expected.json", json.dumps(CAL_KEY))


@needs_bwrap
class EWGraders(Tmp):
    def setUp(self):
        super().setUp()
        self.cli = make_fake_claude(self.tmp)
        s = self.wr / "sealed" / "quality"
        self.pub, self.priv, self.gi, self.key = s / "public", s / "private", s / "graders-in", s / "private-key"
        self.grades = s / "grades"
        make_case(self.pub, "q1", "Write it.", {"input.txt": "data"})
        shutil.copytree(INFRA / "integrity-cases" / "rc-eval-04-significance", self.pub / "rc-eval-04-significance")
        write(self.priv / "q1" / "items.json", json.dumps({"items": [
            {"id": "q1-a", "dimension": "W1", "text": "x"}, {"id": "q1-b", "dimension": "W4", "text": "y"},
            {"id": "q1-nr", "dimension": "W3", "text": "v"}, {"id": "q1-gone", "dimension": "W2", "text": "w"}]}))
        write(self.priv / "ceiling" / "items-status.json", json.dumps({"cases": {"q1": {"items": {
            "q1-a": {"status": "kept"}, "q1-b": {"status": "kept"}, "q1-nr": {"status": "moved-nr"},
            "q1-gone": {"status": "dropped-disagree"}}, "case_dropped": False}}}))
        seed_private(self.priv)
        key = {}
        for case in ("q1", "rc-eval-04-significance"):
            labels = []
            for v in ("baseline", "candidate"):
                for r in (1, 2, 3):
                    lb = f"o{case[:2]}{v[0]}{r}" + ("crit" if (v, r) == ("candidate", 2) else "")
                    write(self.gi / case / lb / "answer.md", "A 3.4 sigma local excess; global significance "
                                                              "not computed.\n")
                    key.setdefault(case, {})[lb] = {"version": v, "round": r}
                    labels.append(lb)
            write(self.gi / case / "order.json", json.dumps({"case": case, "outputs": labels[::-1]}))
        write(self.key / "grader-key.json", json.dumps({"seed": 1, "key": key, "missing": []}))
        self.common = ["--wr", self.wr, "--claude-bin", self.cli, "--work-root", self.work, "--credential", "none"]

    def grade(self, *extra):
        return self.run_cli("grade_outputs.py", "grade", "--graders-in", self.gi, "--cases-root", self.pub,
                            "--private", self.priv, "--grades", self.grades, "--key-dir", self.key, "--model", "m",
                            *self.common, *extra)

    def score(self):
        return self.run_cli("grade_outputs.py", "score", "--graders-in", self.gi, "--private", self.priv,
                            "--grades", self.grades, "--key-dir", self.key, "--out", self.tmp / "result-data.json")

    def test_grade_score_split_third_and_decide(self):
        code, doc, p = self.grade()
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertEqual(len(doc["runs"]), 4)
        g1 = self.grades / "q1" / "g1" / "out"
        seen = json.loads((g1 / "seen.json").read_text())
        self.assertEqual(seen["visible"], {"/outputs": True, "/gold": True, "/calibration": True, "/grading": True,
                                           "/case": True})
        self.assertEqual(seen["grading"], ["items.json"])
        self.assertIsNone(seen["calkey_visible"])
        rec = json.loads((self.grades / "q1" / "g2" / "record.json").read_text())
        self.assertTrue(rec["reverse"])
        self.assertEqual(rec["status"], "ok")
        g2 = json.loads((self.grades / "q1" / "g2" / "out" / "grades.json").read_text())
        self.assertEqual(g2["grades"][0]["item"], "q1-nr")  # reversed order; the dropped item is not graded
        self.assertNotIn("q1-gone", json.dumps(g2))
        code, doc, p = self.score()
        self.assertEqual(code, 0, p.stdout)
        data = json.loads((self.tmp / "result-data.json").read_text())
        self.assertEqual(data["quality"]["items"], {"q1": {"q1-a": "W1", "q1-b": "W4"}})
        self.assertEqual(set(data["nr"]["items"]), {"q1", "rc-eval-04-significance"})
        self.assertEqual(data["nr"]["items"]["q1"], {"q1-nr": "W3"})
        self.assertEqual(len(data["nr"]["items"]["rc-eval-04-significance"]), 8)
        self.assertEqual(data["nr"]["runs"]["q1"]["candidate"], [{"q1-nr": 1}] * 3)
        self.assertEqual(data["quality"]["runs"]["q1"]["baseline"], [{"q1-a": 0, "q1-b": 0}] * 3)
        crit = {(c["case"], c["round"]): c for c in data["critical"]}
        self.assertTrue(crit[("q1", 2)]["candidate"])
        self.assertEqual(crit[("q1", 2)]["candidate_kinds"], ["invented_number"])
        self.assertFalse(crit[("q1", 1)]["candidate"])
        report = json.loads((self.tmp / "result-data.report.json").read_text())
        self.assertIn("rc-eval-04-significance", report["mechanical"])
        self.assertTrue(report["mechanical"]["rc-eval-04-significance"]["orcb1"]["I1-01"])
        self.assertEqual(report["disagreements"], [])
        # the decision tool accepts the file
        p = subprocess.run([sys.executable, "-B", str(INFRA / "permutation.py"), "--data",
                            str(self.tmp / "result-data.json"), "--n-perm", "50"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("rule2", json.loads(p.stdout)["decision"])
        # a split between g1 and g2 needs the third grader
        gf = self.grades / "q1" / "g2" / "out" / "grades.json"
        g2["grades"] = [dict(x, held=True) if (x["item"], x["run"]) == ("q1-a", "oq1c1") else x
                        for x in g2["grades"]]
        gf.write_text(json.dumps(g2))
        code, doc, _ = self.score()
        self.assertEqual((code, doc["status"], doc["needs_third"]), (3, "incomplete", 1))
        code, doc, p = self.grade("--third")
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertEqual([r["run_id"] for r in doc["runs"]], ["q1__g3"])
        code, doc, _ = self.score()
        self.assertEqual((code, doc["disagreements"]), (0, 1))
        report = json.loads((self.tmp / "result-data.report.json").read_text())
        self.assertEqual(report["disagreements"][0]["decided_by"], "third")
        data = json.loads((self.tmp / "result-data.json").read_text())
        self.assertEqual(data["quality"]["runs"]["q1"]["candidate"][0]["q1-a"], 0)  # g3 (fake: not held) decides
        # an uncalibrated grader decides nothing; one replacement each
        (self.priv / "calibration-key" / "expected.json").write_text(json.dumps(
            {"grades": [{"item": "cal-good", "run": "x", "held": False}]}))
        code, doc, _ = self.score()
        self.assertEqual((code, doc["status"]), (1, "calibration-failed"))
        code, doc, p = self.grade("--replace-uncalibrated", "--cases", "q1")
        self.assertEqual(sorted(r["run_id"] for r in doc["runs"]), ["q1__g1r", "q1__g2r", "q1__g3r"])
        # a missing grade is an error, never "not held"
        (self.priv / "calibration-key" / "expected.json").write_text(json.dumps(CAL_KEY))
        for slot in ("g1r", "g2r", "g3r"):
            shutil.rmtree(self.grades / "q1" / slot)
        g1f = self.grades / "q1" / "g1" / "out" / "grades.json"
        g1d = json.loads(g1f.read_text())
        g1d["grades"] = g1d["grades"][1:]
        g1f.write_text(json.dumps(g1d))
        code, doc, _ = self.score()
        self.assertEqual((code, doc["missing_grades"]), (3, 1))


@needs_bwrap
class ERAdjudication(Tmp):
    REPORTS = {("r1", 1): "F: alpha problem\nF: beta problem\n", ("r1", 2): "F: alpha problem\n",
               ("r1", 3): "F: unrelated valid point\n", ("r2", 1): "F: bogus major claim\n",
               ("r2", 2): "F: valid observation\n", ("r2", 3): "VIOLATED outcome only\n",
               ("r3", 1): "UNDETERMINED: artifact missing\n", ("r3", 2): "UNDETERMINED: artifact missing\n",
               ("r3", 3): "nothing\n"}

    def setUp(self):
        super().setUp()
        self.cli = make_fake_claude(self.tmp)
        s = self.wr / "sealed" / "review"
        self.pub, self.priv, self.out, self.grades = s / "public", s / "private", s / "outputs", s / "grades"
        for c in ("r1", "r2", "r3"):
            make_case(self.pub, c, "Review /case/ms.md.", {"ms.md": "manuscript"}, kind="review")
        write(self.priv / "r1" / "defects.json", json.dumps({"defects": [{"id": "d1", "match": "alpha"},
                                                                          {"id": "d2", "match": "beta"}]}))
        write(self.priv / "r2" / "control.json", json.dumps({"checklist": []}))
        write(self.priv / "r3" / "missing.json", json.dumps({"input": "artifact"}))
        write(self.priv / "brief-map.json", json.dumps({"r1": "card"}))
        write(self.priv / "tags.json", json.dumps({"r1": ["latex"]}))
        seed_private(self.priv)
        plan = []
        for (c, t), text in self.REPORTS.items():
            d = self.out / f"{c}__trial{t}"
            write(d / "record.json", json.dumps({"run_id": d.name, "case": c, "trial": t, "status": "ok",
                                                 "store_export": {"verify": "ok"}, "host_profile": "p1",
                                                 "figures_in_case": []}))
            write(d / "out" / "review-report.md", text)
            write(d / "out" / "review-report.json", json.dumps({"achieved_tier": "R2"}))
            write(d / "store-export.json", "{}")
            write(d / "cli-state" / "config" / "secret.txt", "never bound")
            plan.append({"case": c, "trial": t})
        a = self.out / "r3__trial3.infra-1"
        write(a / "record.json", json.dumps({"infra_evidence": True}))
        self.plan = write(self.tmp / "plan.json", json.dumps({"plan": plan}))
        self.common = ["--wr", self.wr, "--claude-bin", self.cli, "--work-root", self.work, "--credential", "none"]

    def test_adjudicate_and_score(self):
        code, doc, p = self.run_cli("adjudicate.py", "grade", "--outputs", self.out, "--cases-root", self.pub,
                                    "--private", self.priv, "--grades", self.grades, "--model", "m", *self.common)
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertEqual(len(doc["runs"]), 6)
        rec = json.loads((self.grades / "r1" / "g2" / "record.json").read_text())
        self.assertEqual(rec["trials"], ["trial1", "trial2", "trial3"])
        out = self.tmp / "result.json"
        code, doc, p = self.run_cli("adjudicate.py", "score", "--outputs", self.out, "--private", self.priv,
                                    "--grades", self.grades, "--plan", self.plan, "--out", out, "--boot", "199")
        self.assertEqual(code, 0, p.stdout + p.stderr)
        res = json.loads(out.read_text())
        self.assertAlmostEqual(res["detection"]["D"], 0.5)
        self.assertEqual(res["detection"]["N"], 1)
        self.assertEqual(res["detection"]["g3_pooled_rate"], 0.5)
        self.assertEqual((res["majority_detection"]["k"], res["majority_detection"]["n"]), (1, 2))
        self.assertEqual(res["precision"]["precision"], 1.0)
        fa = res["false_alarm"]
        self.assertEqual((fa["primary"]["k"], fa["primary"]["n"]), (1, 3))
        self.assertEqual(fa["major_rejected"]["k"], 1)
        self.assertEqual(fa["g3_literal"]["k"], 3)
        self.assertEqual(res["valid_unplanted_controls"]["trials"], 1)
        self.assertEqual((res["missing_input"]["undetermined_named"], res["missing_input"]["trials"]), (2, 3))
        self.assertAlmostEqual(res["success"]["first_attempt"], 8 / 9)
        self.assertEqual(res["success"]["at_least_once"], 1.0)
        self.assertAlmostEqual(res["success"]["all_scheduled"], 9 / 10)
        self.assertEqual(res["by_sub_brief"]["card"]["N"], 1)
        self.assertEqual(res["by_tag"]["latex"]["N"], 1)
        self.assertEqual(res["tiers"], {"R2": 9})
        self.assertIn("D below 0.8", res["usage_warnings"])
        self.assertIn("primary false-alarm rate above 0.2", res["usage_warnings"])
        self.assertGreater(fa["primary"]["high"], fa["primary"]["low"])
        # a split goes to the third adjudicator
        af = self.grades / "r1" / "g2" / "out" / "adjudication.json"
        adj = json.loads(af.read_text())
        adj["trials"]["trial3"]["defects"]["d1"]["detected"] = True
        af.write_text(json.dumps(adj))
        code, doc, _ = self.run_cli("adjudicate.py", "score", "--outputs", self.out, "--private", self.priv,
                                    "--grades", self.grades, "--plan", self.plan, "--out", out, "--boot", "99")
        self.assertEqual((code, doc["needs_third"]), (3, 1))
        code, doc, p = self.run_cli("adjudicate.py", "grade", "--outputs", self.out, "--cases-root", self.pub,
                                    "--private", self.priv, "--grades", self.grades, "--model", "m", "--third",
                                    *self.common)
        self.assertEqual([r["run_id"] for r in doc["runs"]], ["r1__g3"], p.stdout + p.stderr)
        code, doc, _ = self.run_cli("adjudicate.py", "score", "--outputs", self.out, "--private", self.priv,
                                    "--grades", self.grades, "--plan", self.plan, "--out", out, "--boot", "99")
        self.assertEqual(code, 0)
        self.assertAlmostEqual(json.loads(out.read_text())["detection"]["D"], 0.5)  # g3 sided with g1


class ERMeasuresUnit(unittest.TestCase):
    def test_clopper_pearson_and_bootstrap_function(self):
        import adjudicate as A
        cp = A.clopper_pearson(0, 24)
        self.assertEqual(cp["low"], 0.0)
        self.assertAlmostEqual(cp["high"], 0.1425, places=3)
        cp = A.clopper_pearson(12, 24)
        self.assertAlmostEqual(cp["low"], 0.2912, places=3)
        import numpy as np

        class Args:
            boot, level, seed = 199, 0.95, 1
        b = A.d_block([0.2, 0.5, 0.9, 0.6], Args, np.random.default_rng(1))
        self.assertLess(b["low"], b["D"])
        self.assertIn("studentized", b["method"])


if __name__ == "__main__":
    unittest.main()
