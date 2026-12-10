"""E0 items 2, 6 and 9 in real bwrap with a fake CLI: the E-R trial runner, the ceiling check and author mode."""
from __future__ import annotations

import json
import os
import shutil
import unittest

from tests.fixtures import Tmp, make_case, make_fake_claude, make_repo, needs_bwrap, write


@needs_bwrap
class Trials(Tmp):
    def test_trial_store_export_and_figures(self):
        repo, commit = make_repo(self.tmp)
        cli = make_fake_claude(self.tmp)
        cases = self.wr / "sealed" / "review" / "public"
        make_case(cases, "i1", "Review the manuscript.", {"fig.png": b"\x89PNG\r\n", "ms.md": "text"}, kind="review")
        prompt = write(self.tmp / "coord.md", "@CASE_PROMPT@ Use @REVIEW@ STORE:@STORE@ CONTEXT:@CONTEXT@ FIGURE")
        plan = write(self.tmp / "plan.json", json.dumps({"plan": [{"case": "i1", "trial": 1}]}))
        store_root = self.tmp / "stores"
        code, doc, p = self.run_cli("run_trials.py", "run", "--plan", plan, "--cases-root", cases, "--outputs",
                                    self.wr / "sealed" / "review" / "outputs", "--repo", repo, "--commit", commit,
                                    "--model", "m", "--prompt", prompt, "--host-profile", "linux-local",
                                    "--store-root", store_root, "--wr", self.wr, "--claude-bin", cli,
                                    "--work-root", self.work, "--credential", "none")
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertTrue(doc["runs"][0]["store_export_verified"])
        dest = self.wr / "sealed" / "review" / "outputs" / "i1__trial1"
        rec = json.loads((dest / "record.json").read_text())
        self.assertEqual(rec["facts"]["figures_opened"], ["fig.png"])
        self.assertEqual(rec["figures_in_case"], ["fig.png"])
        self.assertTrue(rec["store_deleted"])
        self.assertEqual(list(store_root.iterdir()), [])
        self.assertTrue((dest / "store-export.json").exists())
        self.assertTrue((dest / "out" / "report.md").exists())
        self.assertEqual(len(rec["coordinator_prompt_sha256"]), 64)
        seen = json.loads((dest / "out" / "seen.json").read_text())
        self.assertIn("HEP_REVIEW_HOST_PROFILE", seen["env_keys"])


@needs_bwrap
class Ceiling(Tmp):
    def setUp(self):
        super().setUp()
        self.repo, self.commit = make_repo(self.tmp)
        self.cli = make_fake_claude(self.tmp)
        self.ev = self.tmp / "author" / "quality"
        for c, other in (("q1", "q2"), ("q2", "q1")):
            make_case(self.ev / "public", c, f"Write it. PROBE:{self.ev / 'private'} PROBE:{self.ev / 'public' / other}")
            items = [{"id": f"{c}-a", "dimension": "W1", "text": "x"}, {"id": f"{c}-b", "dimension": "W4", "text": "y"},
                     {"id": f"{c}-c", "dimension": "W9", "text": "z"}, {"id": f"{c}-d", "dimension": "W2", "text": "w"},
                     {"id": f"{c}-nr", "dimension": "W3", "text": "v"}]
            write(self.ev / "private" / c / "items.json", json.dumps({"items": items,
                                                                       "assigned_dimensions": ["W1", "W4"]}))
        write(self.ev / "private" / "calibration" / "items.json",
              json.dumps({"items": ["cal-good", "cal-bad"], "runs": ["x"]}))
        self.key = write(self.ev / "private" / "calibration-key" / "expected.json", json.dumps({"grades": [
            {"item": "cal-good", "run": "x", "held": True}, {"item": "cal-bad", "run": "x", "held": False}]}))
        os.chmod(self.tmp / "author", 0o700)
        self.common = ["--wr", self.wr, "--claude-bin", self.cli, "--work-root", self.work, "--credential", "none"]

    def test_full_cycle(self):
        code, doc, p = self.run_cli("ceiling_check.py", "baseline", "--author-eval", self.ev, "--repo", self.repo,
                                    "--commit", self.commit, "--model", "m", *self.common)
        self.assertEqual(code, 0, p.stdout + p.stderr)
        runs = self.ev / "private" / "ceiling" / "runs"
        self.assertEqual(sorted(x.name for x in runs.iterdir()),
                         ["q1__baseline__r1", "q1__baseline__r2", "q2__baseline__r1", "q2__baseline__r2"])
        seen = json.loads((runs / "q1__baseline__r1" / "out" / "seen.json").read_text())
        self.assertFalse(any(seen["probes"].values()), seen["probes"])
        code, doc, p = self.run_cli("ceiling_check.py", "grade", "--author-eval", self.ev, "--model", "m",
                                    *self.common)
        self.assertEqual(code, 0, p.stdout + p.stderr)
        g2 = self.ev / "private" / "ceiling" / "graders" / "q1__g2"
        seen = json.loads((g2 / "out" / "seen.json").read_text())
        self.assertEqual(seen["graders_visible"], [])
        self.assertEqual(seen["calkey_visible"], [])  # the calibration answers are masked from graders
        self.assertTrue((g2 / "out" / "grades.json").exists())
        code, doc, p = self.run_cli("ceiling_check.py", "score", "--author-eval", self.ev)
        self.assertEqual(code, 0, p.stdout + p.stderr)
        st = json.loads((self.ev / "private" / "ceiling" / "items-status.json").read_text())["cases"]["q1"]
        self.assertEqual(st["items"]["q1-nr"]["status"], "moved-nr")
        self.assertEqual(st["items"]["q1-a"]["status"], "kept")
        self.assertFalse(st["case_dropped"])
        # a disagreement drops the item; the case then has 3 kept items and is dropped
        gfile = self.ev / "private" / "ceiling" / "graders" / "q2__g1" / "out" / "grades.json"
        g = json.loads(gfile.read_text())
        for x in g["grades"]:
            if x["item"] == "q2-a":
                x["held"] = True
        gfile.write_text(json.dumps(g))
        self.run_cli("ceiling_check.py", "score", "--author-eval", self.ev)
        shares = json.loads((self.ev / "private" / "ceiling" / "shares.json").read_text())
        self.assertEqual(shares["cases"]["q2"]["dropped-disagree"], 1)
        self.assertTrue(shares["cases"]["q2"]["case_dropped"])
        self.assertEqual(shares["dropped_cases"], 1)
        self.assertTrue(all(c["passed"] for c in shares["calibration"].values()))
        # a grader whose calibration verdicts miss the key decides nothing
        self.key.write_text(json.dumps({"grades": [{"item": "cal-good", "run": "x", "held": False}]}))
        code, doc, _ = self.run_cli("ceiling_check.py", "score", "--author-eval", self.ev)
        self.assertEqual((code, doc["status"]), (1, "calibration-failed"))
        # a missing grade is an error, not "not held"
        self.key.write_text(json.dumps({"grades": [{"item": "cal-good", "run": "x", "held": True}]}))
        g = json.loads(gfile.read_text())
        g["grades"] = g["grades"][1:]
        gfile.write_text(json.dumps(g))
        code, doc, _ = self.run_cli("ceiling_check.py", "score", "--author-eval", self.ev)
        self.assertEqual((code, doc["incomplete_grades"]), (3, ["q2"]))


@needs_bwrap
class Author(Tmp):
    def setUp(self):
        super().setUp()
        self.cli = make_fake_claude(self.tmp)
        self.brief = write(self.tmp / "brief.md", "Write cases.")

    def start(self, author, *extra):
        return self.run_cli("author_mode.py", "start", "--author", author, "--evaluation", "quality",
                            "--brief", self.brief, "--wr", self.wr,
                            "--work-root", self.work, "--credential", "none",
                            "--prompt-extra", f"PROBE:{self.wr} PROBE:/plugin/hep-research PROBE:/brief/brief.md "
                                              f"PROBE:{self.main}", *extra)

    def check(self, author, rec_status="ok"):
        self.assertEqual(sorted(p.name for p in author.iterdir()), ["quality"])  # nothing outside the evaluation
        states = list((author / "quality" / "private" / "_author-cli-state").iterdir())
        self.assertEqual(len(states), 1)
        seen = json.loads((states[0] / "out" / "seen.json").read_text())
        p = seen["probes"]
        self.assertTrue(p.pop("/brief/brief.md"))
        self.assertFalse(any(p.values()), p)
        self.assertEqual(json.loads((states[0] / "record.json").read_text())["status"], rec_status)

    def test_claude_author_node_local(self):
        author = self.tmp / "author"
        author.mkdir(mode=0o700)
        code, doc, p = self.start(author, "--engine", "claude", "--model", "m", "--claude-bin", self.cli)
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.check(author)
        # sealing covers the author's CLI state: it lies in private/, and nothing is left outside the evaluation
        (author / "quality" / "public").mkdir()
        code, doc, _ = self.run_cli("seal.py", "commands", author / "quality", "--sealed", self.tmp / "sealed")
        self.assertEqual(code, 0, doc)
        (author / ".cli-state").mkdir()
        code, doc, _ = self.run_cli("seal.py", "commands", author / "quality", "--sealed", self.tmp / "sealed")
        self.assertEqual((code, doc["strays"]), (1, [".cli-state"]))

    def test_codex_author_fallback_under_wr(self):
        author = self.wr / "author"
        author.mkdir(mode=0o700)
        codex = self.tmp / "cbin" / "codex"
        codex.parent.mkdir()
        shutil.copy(self.cli, codex)
        code, doc, p = self.start(author, "--engine", "codex", "--codex-bin", codex)
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.check(author)

    def test_mask_inside_hides_ceiling_runs(self):
        author = self.tmp / "author"
        author.mkdir(mode=0o700)
        runs = author / "quality" / "private" / "ceiling" / "runs"
        runs.mkdir(parents=True)
        (runs / "x.txt").write_text("baseline output")
        status = write(author / "quality" / "private" / "ceiling" / "items-status.json", "{}")
        code, doc, p = self.run_cli(
            "author_mode.py", "start", "--author", author, "--evaluation", "quality", "--brief", self.brief,
            "--wr", self.wr, "--work-root", self.work, "--credential", "none", "--engine", "claude", "--model", "m",
            "--claude-bin", self.cli, "--mask-inside", "/author/quality/private/ceiling/runs",
            "--prompt-extra", "PROBE:/author/quality/private/ceiling/runs/x.txt "
                              "PROBE:/author/quality/private/ceiling/items-status.json")
        self.assertEqual(code, 0, p.stdout + p.stderr)
        state = next((author / "quality" / "private" / "_author-cli-state").iterdir())
        probes = json.loads((state / "out" / "seen.json").read_text())["probes"]
        self.assertFalse(probes["/author/quality/private/ceiling/runs/x.txt"])
        self.assertTrue(probes["/author/quality/private/ceiling/items-status.json"])
        self.assertEqual((runs / "x.txt").read_text(), "baseline output")  # hidden, not removed
        self.assertTrue(status.exists())
        for bad in ("/author/review/private", "/author/quality/../x", "/author/quality/private/nope"):
            code, doc, _ = self.run_cli(
                "author_mode.py", "start", "--author", author, "--evaluation", "quality", "--brief", self.brief,
                "--wr", self.wr, "--work-root", self.work, "--credential", "none", "--engine", "claude",
                "--model", "m", "--claude-bin", self.cli, "--mask-inside", bad)
            self.assertEqual(code, 2, bad)

    def test_mode_must_be_0700(self):
        author = self.tmp / "author"
        author.mkdir(mode=0o755)
        os.chmod(author, 0o755)
        code, doc, _ = self.start(author, "--engine", "claude", "--model", "m", "--claude-bin", self.cli)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
