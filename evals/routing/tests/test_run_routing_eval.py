"""The routing harness without model calls: a fake `claude` emits canned streams; the harness must parse, score,
budget, refuse contamination, keep transcripts out of the scored summary, and compare with a baseline."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_routing_eval as rre

FAKE = HERE / "fake_claude.py"
CASES = {"note": "test", "cases": [
    {"id": "a", "lang": "en", "kind": "direct", "prompt": "ALPHA tag-and-probe", "expected_primary": "hep-detector", "trigger_terms": [],
     "inputs": {"sub/dir/in.csv": "x,y\n"}},
    {"id": "b", "lang": "de", "kind": "negative", "prompt": "BETA limits", "expected_primary": "hep-statistics", "not": "hep-theory", "trigger_terms": []},
    {"id": "c", "lang": "en", "kind": "direct", "variant": "quick", "prompt": "GAMMA quick", "expected_primary": "hep-theory", "trigger_terms": []},
    {"id": "d", "lang": "en", "kind": "underspecified", "prompt": "DELTA compare", "expected_primary": "ask", "trigger_terms": []},
    {"id": "e", "lang": "en", "kind": "multi-turn", "prompt": "EPS first", "expected_primary": "hep-ml", "trigger_terms": [],
     "turns": [{"prompt": "ZETA second", "expected": "hep-measurement", "trigger_terms": []}]},
    {"id": "f", "lang": "en", "kind": "theory-no-experiment", "prompt": "ETA theory", "expected_primary": "hep-measurement", "profiles": [], "trigger_terms": []},
]}
ROUTES = {"ALPHA": [["hep-research:hep-detector"], "ANSWER-ALPHA"], "BETA": [["hep-research:hep-theory", "hep-research:hep-statistics"], "ANSWER-BETA"],
          "GAMMA": [[], "ANSWER-GAMMA from memory"], "DELTA": [[], "Which two experiments do you mean?"],
          "EPS": [["hep-research:hep-ml"], "ANSWER-EPS"], "ZETA": [["hep-research:hep-measurement"], "ANSWER-ZETA"],
          "ETA": [["hep-research:hep-measurement"], "ANSWER-ETA"]}


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name)
        (self.dir / "cases.json").write_text(json.dumps(CASES))
        (self.dir / "routes.json").write_text(json.dumps(ROUTES))
        self.env = {"FAKE_ROUTES": str(self.dir / "routes.json"), "FAKE_LOG": str(self.dir / "calls.log"), "FAKE_COST": "0.05",
                    "FAKE_PLUGINS": "hep-research"}
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.td.cleanup()

    def run_eval(self, *extra):
        argv = ["run", "--cli-path", str(FAKE), "--model", "fake-model", "--cases", str(self.dir / "cases.json"),
                "--out", str(self.dir / "runs"), "--results", str(self.dir / "results"), "--run-id", "r1", "--jobs", "2", *extra]
        code = rre.main(argv)
        path = self.dir / "results" / "r1.json"
        return code, json.loads(path.read_text()) if path.exists() else None

    def test_scores_every_kind(self):
        code, res = self.run_eval()
        self.assertEqual(code, 0)
        rows = {r["id"]: r for r in res["cases"]}
        self.assertEqual(rows["a"]["outcome"], "pass")
        self.assertEqual((rows["b"]["outcome"], rows["b"]["strict"], rows["b"]["lenient"]), ("excluded-skill", False, True))
        self.assertEqual(rows["c"]["outcome"], "no-skill")
        self.assertEqual(rows["d"]["outcome"], "pass")
        self.assertTrue(rows["d"]["turns"][0]["heuristic"])
        self.assertEqual(rows["e"]["outcome"], "pass")
        self.assertEqual([t["skills"] for t in rows["e"]["turns"]], [["hep-ml"], ["hep-measurement"]])
        self.assertTrue(rows["f"]["loading_violation"])
        self.assertEqual(res["summary"]["loading_violations"], ["f"])
        self.assertEqual(res["summary"]["overall"], {"cases": 6, "strict_pass": 4, "lenient_pass": 5})
        self.assertEqual(res["meta"]["cli_version"], "9.9.9")
        self.assertEqual((rows["a"]["plugins_reported"], rows["a"]["builtin_plugins"]), (["hep-research"], ["cc-plugin-telemetry"]))
        self.assertEqual(res["contaminated"], [])  # built-in CLI plugins are not contamination
        self.assertAlmostEqual(res["summary"]["cost_usd"]["total"], 0.35, places=6)  # 7 calls: case e has two turns

    def test_commands_are_isolated_and_read_only(self):
        self.run_eval("--ids", "a,e")
        calls = [json.loads(l) for l in (self.dir / "calls.log").read_text().splitlines()]
        for argv in calls:
            for flag in ("--plugin-dir", "--strict-mcp-config", "--setting-sources", "--max-budget-usd", "--max-turns"):
                self.assertIn(flag, argv)
            allowed = argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")]
            self.assertEqual(allowed, ["Skill", "Read", "Glob", "Grep"])
            self.assertIn("Bash", argv[argv.index("--disallowedTools") + 1:])
        resumed = [a for a in calls if "--resume" in a]
        self.assertEqual(len(resumed), 1)  # the second turn of the multi-turn case resumes its session
        self.assertNotIn("--no-session-persistence", calls[next(i for i, a in enumerate(calls) if "EPS first" in a)])

    def test_no_prompt_or_answer_text_in_the_summary(self):
        _, res = self.run_eval()
        text = json.dumps(res)
        for c in CASES["cases"]:
            self.assertNotIn(c["prompt"], text)
        for _, answer in ROUTES.values():
            self.assertNotIn(answer, text)
        self.assertTrue((self.dir / "runs" / "r1" / "raw" / "a.jsonl").is_file())

    def test_reuse_raw_calls_nothing_and_scores_the_same(self):
        _, first = self.run_eval()
        before = (self.dir / "calls.log").read_text()
        _, again = self.run_eval("--reuse-raw")
        self.assertEqual((self.dir / "calls.log").read_text(), before)
        self.assertEqual(first["summary"]["overall"], again["summary"]["overall"])
        self.assertEqual(first["summary"]["cost_usd"], again["summary"]["cost_usd"])

    def test_budget_stops_new_cases(self):
        os.environ["FAKE_COST"] = "1.0"
        _, res = self.run_eval("--jobs", "1", "--budget-usd", "1.5")
        self.assertEqual(res["meta"]["completed"], 2)
        self.assertTrue(res["meta"]["stopped_early"])

    def test_resume_budget_counts_only_new_spending(self):
        """Resuming a run stopped by its budget: the 2 recorded cases are re-scored and their 2.0 USD does not count,
        so a 1.5 budget still starts the missing cases (before, the re-scored cost alone stopped the resume)."""
        os.environ["FAKE_COST"] = "1.0"
        self.run_eval("--jobs", "1", "--budget-usd", "1.5")
        _, res = self.run_eval("--jobs", "1", "--budget-usd", "1.5", "--reuse-raw")
        self.assertEqual(res["meta"]["reused_cases"], 2)
        self.assertEqual(res["meta"]["completed"], 4)
        self.assertAlmostEqual(res["meta"]["spent_usd"], 2.0)
        self.assertAlmostEqual(res["summary"]["cost_usd"]["total"], 4.0)  # the summary still reports every case's cost

    def test_contamination_stops_the_run(self):
        os.environ["FAKE_PLUGINS"] = "hep-research,other-plugin"
        code, res = self.run_eval("--jobs", "1")
        self.assertEqual(code, 1)
        self.assertEqual(res["meta"]["completed"], 1)
        self.assertEqual(res["contaminated"], [res["cases"][0]["id"]])

    def test_missing_plugin_stops_the_run(self):
        os.environ["FAKE_PLUGINS"] = ""
        code, res = self.run_eval("--jobs", "1")
        self.assertEqual(code, 1)
        self.assertEqual(res["meta"]["completed"], 1)
        self.assertIn("not loaded", res["cases"][0]["contaminated"])

    def test_relative_plugin_dir_is_resolved(self):
        cwd = os.getcwd()
        os.chdir(rre.REPO)
        try:
            self.run_eval("--ids", "a", "--plugin-dir", "plugins/hep-research")
        finally:
            os.chdir(cwd)
        argv = json.loads((self.dir / "calls.log").read_text().splitlines()[0])
        self.assertTrue(Path(argv[argv.index("--plugin-dir") + 1]).is_absolute())

    def test_baseline_and_compare(self):
        self.run_eval()
        result = self.dir / "results" / "r1.json"
        self.assertEqual(rre.main(["baseline", str(result), "--baselines", str(self.dir / "base")]), 0)
        base = self.dir / "base" / "claude-9.9.9-fake-model.json"
        self.assertTrue(base.is_file())
        self.assertEqual(rre.main(["compare", str(result), "--baselines", str(self.dir / "base")]), 0)
        doc = json.loads(result.read_text())
        doc["cases"][0]["strict"] = False  # case a now fails
        rep = rre.compare(doc, json.loads(base.read_text()))
        self.assertEqual((rep["regressions"], rep["same_case_file"]), (["a"], True))
        partial = dict(doc, meta=dict(doc["meta"], full_set=False))
        result.write_text(json.dumps(partial))
        self.assertEqual(rre.main(["baseline", str(result), "--baselines", str(self.dir / "base")]), 2)

    def test_estimate_and_dry_run(self):
        self.run_eval()
        code = rre.main(["estimate", "--from", str(self.dir / "results" / "r1.json"), "--cases", str(self.dir / "cases.json")])
        self.assertEqual(code, 0)
        before = (self.dir / "calls.log").read_text()
        self.assertEqual(rre.main(["run", "--cli-path", str(FAKE), "--model", "m", "--cases", str(self.dir / "cases.json"), "--dry-run"]), 0)
        self.assertEqual((self.dir / "calls.log").read_text(), before)  # nothing was called

    def test_parsers(self):
        self.assertEqual(rre.skill_name("hep-research:hep-theory"), ("hep-theory", True))
        self.assertEqual(rre.skill_name("superpowers:brainstorming"), ("brainstorming", False))
        codex = [json.dumps({"type": "thread.started", "thread_id": "t1"}),
                 json.dumps({"type": "item.completed", "item": {"type": "command_execution",
                             "command": "sed -n 1,80p /p/plugins/hep-research/skills/hep-statistics/SKILL.md"}}),
                 json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": "cat profiles/experiments/x/index.md"}}),
                 json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "Which one?"}}),
                 json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}})]
        f = rre.parse_codex(codex)
        self.assertEqual((f["session_id"], f["skills"], f["profile_reads"], f["tokens"]), ("t1", ["hep-statistics"], ["profiles/experiments/x/index.md"], 15))

    def test_real_case_file_loads(self):
        cases, sha = rre.load_cases(rre.CASES)
        self.assertGreaterEqual(len(cases), 150)
        self.assertEqual(len(sha), 64)
        self.assertTrue(all(len(rre.turns_of(c)) >= 1 for c in cases))
        with self.assertRaises(rre.EvalError):
            rre.load_cases(rre.CASES, ["no-such-case"])


if __name__ == "__main__":
    unittest.main()


class AskAfterTests(unittest.TestCase):
    """An underspecified case may name one skill the run loads before it asks (ask_after)."""

    def outcome(self, skills, text, **case):
        facts = {"skills": skills, "is_error": False, "final_text": text}
        return rre.score_turn("ask", facts, case)["outcome"]

    def test_only_the_named_skill_may_load_before_the_question(self):
        self.assertEqual(self.outcome(["hep-detector"], "Which detector?", ask_after="hep-detector"), "pass")
        self.assertEqual(self.outcome([], "Which detector?", ask_after="hep-detector"), "pass")
        self.assertEqual(self.outcome(["hep-detector"], "It is 1%.", ask_after="hep-detector"), "no-question")
        self.assertEqual(self.outcome(["hep-theory"], "Which one?", ask_after="hep-detector"), "skill-instead-of-question")
        self.assertEqual(self.outcome(["hep-detector", "hep-theory"], "Which one?", ask_after="hep-detector"),
                         "skill-instead-of-question")

    def test_a_request_without_a_question_mark_is_a_question(self):
        for text in ("Tell me which configuration you mean.", "To get a number, I need to know:\n1. the release",
                     "**What I need from you:** the eta range.", "請告訴我是哪個實驗。"):
            self.assertTrue(rre.asks(text), text)
        for text in ("It is 1%.", "The paper does not tell which release was used.", "I need more memory for this job."):
            self.assertFalse(rre.asks(text), text)

    def test_without_the_field_no_skill_may_load(self):
        self.assertEqual(self.outcome(["hep-detector"], "Which detector?"), "skill-instead-of-question")
        self.assertEqual(self.outcome([], "Which detector?"), "pass")


class HandoverTests(unittest.TestCase):
    """A case may name one skill that opens first and hands over to the owner (handover_from)."""

    def score(self, skills, **case):
        return rre.score_turn("hep-statistics", {"skills": skills, "is_error": False, "final_text": ""}, case)

    def test_the_owner_must_be_opened(self):
        case = {"handover_from": "hep-detector"}
        self.assertTrue(self.score(["hep-statistics"], **case)["strict"])
        both = self.score(["hep-detector", "hep-statistics"], **case)
        self.assertEqual((both["strict"], both["first_skill"], both["outcome"]), (True, "hep-detector", "pass-handover"))
        self.assertEqual(self.score(["hep-detector", "hep-theory", "hep-statistics"], **case)["outcome"], "wrong-skill")
        self.assertEqual(self.score(["hep-detector"], **case)["outcome"], "wrong-skill")
        self.assertEqual(self.score(["hep-theory", "hep-statistics"], **case)["outcome"], "wrong-skill")
        self.assertEqual(self.score([], **case)["outcome"], "no-skill")

    def test_compare_names_a_case_that_now_needs_the_handover(self):
        row = {"id": "c", "strict": True, "lenient": True, "outcome": "pass-handover"}
        base = {"meta": {}, "cases": {"c": {"strict": True, "lenient": True, "outcome": "pass"}}}
        report = rre.compare({"meta": {}, "cases": [row]}, base)
        self.assertEqual((report["now_by_handover"], report["regressions"]), (["c"], []))

    def test_without_the_field_the_order_counts(self):
        self.assertEqual(self.score(["hep-detector", "hep-statistics"])["outcome"], "wrong-skill")


class SessionDirTests(unittest.TestCase):
    def test_session_dir_is_the_cli_encoding_of_the_working_directory(self):
        class A:
            cli, config_dir = "claude", Path("/cfg")
        d = rre.session_dir(A, Path("/tmp"))
        self.assertEqual(d.parent, Path("/cfg/projects"))
        self.assertNotIn("/", d.name)
        A.cli = "codex"
        self.assertIsNone(rre.session_dir(A, Path("/tmp")))


class CodexCommandTests(unittest.TestCase):
    def test_every_turn_skips_the_git_repo_check(self):
        """The throwaway case folder is not a git repository: codex refuses a turn without the skip, and the resumed
        later turns of a multi-turn case failed that way (t19-turns-2, 2026-10-23)."""
        class A:
            model = "m"
        first = rre.codex_cmd("codex", "p", A, Path("/tmp/case"))
        later = rre.codex_cmd("codex", "q", A, Path("/tmp/case"), session="s1")
        self.assertIn("--skip-git-repo-check", first)
        self.assertEqual(later[:4], ["codex", "exec", "resume", "s1"])
        self.assertIn("--skip-git-repo-check", later)
