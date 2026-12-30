"""E0 items 1 and 5: the sandboxed answer runner end to end in real bwrap with a fake CLI (no model call)."""
from __future__ import annotations

import json
import os
import re
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.fixtures import INFRA, Tmp, make_case, make_fake_claude, make_repo, needs_bwrap

sys.path.insert(0, str(INFRA))

from e0 import sandbox  # noqa: E402
from e0.sandbox import Spec, build_snapshot, default_forbidden, read_credential, CredentialBlocked  # noqa: E402

HEX = re.compile(r"^[0-9a-f]{64}$")


class Base(Tmp):
    def setUp(self):
        super().setUp()
        self.repo, self.commit = make_repo(self.tmp)
        self.cli = make_fake_claude(self.tmp)
        self.cases = self.wr / "sealed" / "quality" / "public"
        self.outputs = self.wr / "sealed" / "quality" / "outputs"
        make_case(self.cases, "c2", "the other case")
        (self.wr / "sealed" / "quality" / "private").mkdir(parents=True)

    def plan(self, entries) -> Path:
        p = self.tmp / "plan.json"
        p.write_text(json.dumps({"plan": [{"case": c, "version": v, "round": r} for c, v, r in entries]}))
        return p

    def run_plan(self, entries, *extra):
        return self.run_cli("run_answers.py", "run", "--plan", self.plan(entries), "--cases-root", self.cases,
                            "--outputs", self.outputs, "--repo", self.repo, "--model", "m",
                            "--baseline-commit", self.commit, "--candidate-commit", self.commit, "--wr", self.wr,
                            "--claude-bin", self.cli, "--work-root", self.work, *(extra or ("--credential", "none")))


@needs_bwrap
class AnswerRunner(Base):
    def test_run_records_digests_only(self):
        make_case(self.cases, "c1", f"Answer. PROBE:/case/input.txt PROBE:{self.cases / 'c2'} "
                                    f"PROBE:{self.wr} PROBE:{os.path.expanduser('~')} PROBE:{self.main} "
                                    f"PROBE:{self.outputs} PROBE:/plugin/hep-research/docs/dev",
                  {"input.txt": "secret-input-content\n"})
        code, doc, p = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertNotIn("secret-input-content", p.stdout)
        run = doc["runs"][0]
        self.assertEqual(run["status"], "ok")
        self.assertTrue(HEX.match(run["run_digest"]))
        self.assertTrue(all(HEX.match(d) for d in run["file_digests"]))
        self.assertAlmostEqual(doc["spent_usd"], 0.0123)
        dest = self.outputs / "c1__baseline__r1"
        for f in ("out/answer.md", "stream.jsonl", "stderr.txt", "selftest.json", "record.json", "DIGESTS",
                  "cli-state/config/projects/transcript.jsonl"):
            self.assertTrue((dest / f).exists(), f)
        seen = json.loads((dest / "out" / "seen.json").read_text())
        probes = seen["probes"]
        self.assertTrue(probes["/case/input.txt"])
        self.assertFalse(any(v for k, v in probes.items() if k != "/case/input.txt"), probes)
        self.assertFalse(seen["has_credential"])
        self.assertNotIn("WR", seen["env_keys"])
        rec = json.loads((dest / "record.json").read_text())
        self.assertEqual(rec["facts"]["refs_read"], ["skills/demo/references/guide.md"])
        self.assertEqual(rec["facts"]["scripts_run"], ["skills/demo/scripts/tool.py"])
        self.assertEqual(rec["facts"]["model"], "fake-model-1")
        self.assertTrue(rec["run_folder_deleted"])
        self.assertEqual([p.name for p in self.work.iterdir()], ["snapshots"])
        st = json.loads((dest / "selftest.json").read_text())
        self.assertTrue(st["ok"])
        self.assertLessEqual(st["checks"]["pids"], 8)
        self.assertIn(st["checks"]["sbatch"], ("fails", "absent"))
        # rerun: never repeated
        code, doc, _ = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(doc["runs"][0]["status"], "done-before")

    def test_later_run_cannot_see_earlier_transcript(self):
        first = self.outputs / "c1__baseline__r1"
        make_case(self.cases, "c1", f"Answer. PROBE:{first} PROBE:{self.work} PROBE:/state/config/projects")
        code, doc, p = self.run_plan([("c1", "baseline", 1), ("c1", "candidate", 1)])
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertTrue((first / "cli-state" / "config" / "projects" / "transcript.jsonl").exists())
        seen = json.loads((self.outputs / "c1__candidate__r1" / "out" / "seen.json").read_text())
        self.assertEqual(seen["config_at_start"], [])
        self.assertEqual(seen["home_at_start"], [])
        self.assertFalse(any(seen["probes"].values()), seen["probes"])

    def test_other_plugin_stops_before_first_turn(self):
        make_case(self.cases, "c1", "FAKE:otherplugin")
        code, doc, _ = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(code, 1)
        self.assertEqual(doc["runs"][0]["status"], "isolation-stop")
        self.assertTrue((self.outputs / "c1__baseline__r1" / "infra-evidence.json").exists())

    def test_auth_error_is_infra_evidence(self):
        make_case(self.cases, "c1", "FAKE:auth")
        code, doc, _ = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(doc["runs"][0]["status"], "infra-failure")

    def test_selftest_failure_means_no_session_then_retry_then_blocked(self):
        make_case(self.cases, "c1", "Answer.")
        args = ("--credential", "none", "--protect", str(self.cases / "c1"))
        code, doc, _ = self.run_plan([("c1", "baseline", 1)], *args)
        self.assertEqual((code, doc["runs"][0]["status"]), (1, "selftest-failed"))
        dest = self.outputs / "c1__baseline__r1"
        self.assertFalse((dest / "stream.jsonl").exists())
        self.assertTrue((dest / "infra-evidence.json").exists())
        code, doc, _ = self.run_plan([("c1", "baseline", 1)], *args)  # second attempt allowed
        self.assertEqual(doc["runs"][0]["status"], "selftest-failed")
        self.assertTrue((self.outputs / "c1__baseline__r1.infra-1").exists())
        code, doc, _ = self.run_plan([("c1", "baseline", 1)], *args)  # third: blocked
        self.assertEqual((code, doc["runs"][0]["status"]), (3, "blocked"))

    def test_budget_cap(self):
        make_case(self.cases, "c1", "Answer.", budget_usd=0.5)
        code, doc, _ = self.run_plan([("c1", "baseline", 1), ("c1", "candidate", 1)], "--credential", "none",
                                "--budget-cap-usd", "0.01")
        self.assertEqual(code, 3)
        self.assertEqual([r["status"] for r in doc["runs"]], ["ok", "budget-cap-reached"])
        rec = json.loads((self.outputs / "c1__baseline__r1" / "record.json").read_text())
        self.assertIn("0.5", rec["command"])

    def test_oauth_token_passed_never_written(self):
        token = "tok-" + "x" * 40
        creds = self.tmp / "creds.json"
        creds.write_text(json.dumps({"claudeAiOauth": {"accessToken": token, "refreshToken": "REFRESH-SECRET",
                                                       "expiresAt": int((time.time() + 7200) * 1000)}}))
        make_case(self.cases, "c1", "Answer.")
        code, doc, p = self.run_plan([("c1", "baseline", 1)], "--credentials-file", creds)
        self.assertEqual(code, 0, p.stdout + p.stderr)
        self.assertNotIn(token, p.stdout + p.stderr)
        dest = self.outputs / "c1__baseline__r1"
        seen = json.loads((dest / "out" / "seen.json").read_text())
        self.assertTrue(seen["has_credential"])
        for f in dest.rglob("*"):
            if f.is_file():
                data = f.read_bytes()
                self.assertNotIn(token.encode(), data, f)
                self.assertNotIn(b"REFRESH-SECRET", data, f)

    def test_expiring_token_blocks_before_session(self):
        creds = self.tmp / "creds.json"
        creds.write_text(json.dumps({"claudeAiOauth": {"accessToken": "t", "expiresAt":
                                                       int((time.time() + 600) * 1000)}}))
        make_case(self.cases, "c1", "Answer.")
        code, doc, _ = self.run_plan([("c1", "baseline", 1)], "--credentials-file", creds)
        self.assertEqual((code, doc["runs"][0]["status"]), (3, "blocked"))
        self.assertTrue((self.outputs / "c1__baseline__r1" / "infra-evidence.json").exists())
        self.assertFalse((self.outputs / "c1__baseline__r1" / "stream.jsonl").exists())

    def test_timeout(self):
        make_case(self.cases, "c1", "FAKE:sleep")
        code, doc, _ = self.run_plan([("c1", "baseline", 1)], "--credential", "none", "--wall-s", "3")
        self.assertEqual(doc["runs"][0]["status"], "timeout")

    def test_in_sandbox_visibility_detected(self):
        snap = build_snapshot(self.repo, self.commit, self.work / "snapshots")
        self.assertFalse(any(f.startswith(("docs/dev/", "tests/skills/hep_review/")) for f in snap["files"]))
        self.assertIn("tests/skills/hep_detector/k.py", snap["files"])
        forb, envf = default_forbidden(self.wr)
        rd = self.tmp / "rd"
        for n in ("out", "config", "home", "tmp"):
            (rd / n).mkdir(parents=True)
        spec = Spec(bwrap="/usr/bin/bwrap", cli=str(self.cli), interp_prefix=sys.prefix, plugin=snap, case=None,
                    run_dir=rd, forbidden=forb, env_forbidden=envf)
        env = sandbox.session_env(spec, None)
        py = os.path.join(sys.prefix, "bin", "python3")
        self.assertTrue(sandbox.selftest(spec, env, py)["ok"])
        with mock.patch.object(sandbox, "absent_paths", return_value=["/usr/bin"]):
            res = sandbox.selftest(spec, env, py)
        self.assertFalse(res["ok"])
        self.assertIn("/usr/bin", res["checks"]["visible"])
        (Path(snap["path"]) / "extra.txt").write_text("x")
        res = sandbox.selftest(spec, env, py)
        self.assertFalse(res["ok"])
        self.assertEqual(res["checks"]["stage"], "host")


@needs_bwrap
class Robustness(Base):
    """Review fixes M1 (signals, partial outputs, stale folders, post-session errors), M2 (symlinks), m3 (leak)."""

    def start(self, entries, *extra):
        import subprocess
        p = self.tmp / "plan.json"
        p.write_text(json.dumps({"plan": [{"case": c, "version": v, "round": r} for c, v, r in entries]}))
        proc = subprocess.Popen([sys.executable, "-B", str(INFRA / "run_answers.py"), "run", "--plan", str(p),
                                 "--cases-root", str(self.cases), "--outputs", str(self.outputs), "--repo",
                                 str(self.repo), "--model", "m", "--baseline-commit", self.commit,
                                 "--candidate-commit", self.commit, "--wr", str(self.wr), "--claude-bin",
                                 str(self.cli), "--work-root", str(self.work), "--credential", "none", *extra],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        return proc

    def wait_for(self, path: Path, timeout=60):
        t0 = time.time()
        while not path.exists():
            if time.time() - t0 > timeout:
                self.fail(f"{path} never appeared")
            time.sleep(0.2)

    def test_sigterm_records_killed_run_and_cleans_up(self):
        import signal
        make_case(self.cases, "c1", "FAKE:latesleep")
        make_case(self.cases, "c3", "FAKE:sleep")
        proc = self.start([("c1", "baseline", 1)])
        t0 = time.time()
        while not any(p.name.startswith("run-") and (p / "out" / "partial.md").exists()
                      for p in (self.work.iterdir() if self.work.exists() else [])):
            self.assertLess(time.time() - t0, 60)
            time.sleep(0.2)
        proc.send_signal(signal.SIGTERM)
        out, err = proc.communicate(timeout=60)
        self.assertEqual(proc.returncode, 3, out + err)
        self.assertEqual(json.loads(out.splitlines()[-1])["status"], "interrupted")
        dest = self.outputs / "c1__baseline__r1"
        rec = json.loads((dest / "record.json").read_text())
        self.assertEqual((rec["status"], rec["model_session_started"]), ("killed", True))
        self.assertTrue((dest / "out" / "partial.md").exists())
        self.assertFalse((dest / "infra-evidence.json").exists())
        self.assertEqual([p.name for p in self.work.iterdir() if p.name.startswith("run-")], [])
        self.assertTrue(rec["interrupted"])  # stopped from outside: repeated once, and the first attempt is kept
        code, doc, _ = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(doc["runs"][0]["status"], "ok")
        self.assertTrue((self.outputs / "c1__baseline__r1.interrupted-1/record.json").exists())
        self.assertEqual(self.run_plan([("c1", "baseline", 1)])[1]["runs"][0]["status"], "done-before")
        # killed before the first model turn: infrastructure evidence, retryable
        proc = self.start([("c3", "baseline", 1)])
        self.wait_for(self.outputs / "c3__baseline__r1" / "selftest.json")
        time.sleep(2)  # the fake CLI has emitted its init event and sleeps before any model turn
        proc.send_signal(signal.SIGTERM)
        proc.communicate(timeout=60)
        rec = json.loads((self.outputs / "c3__baseline__r1" / "record.json").read_text())
        self.assertEqual((rec["status"], rec["infra_evidence"]), ("killed", True))

    def test_partial_destination_does_not_halt_plan(self):
        make_case(self.cases, "c1", "Answer.")
        (self.outputs / "c1__baseline__r1").mkdir(parents=True)
        code, doc, _ = self.run_plan([("c1", "baseline", 1), ("c1", "candidate", 1)])
        self.assertEqual(code, 3)
        self.assertEqual([r["status"] for r in doc["runs"]], ["partial-output", "ok"])

    def test_stale_run_folder_swept_beside_destination(self):
        import subprocess
        make_case(self.cases, "c1", "Answer.")
        dead = subprocess.Popen(["true"])
        dead.wait()
        rd = self.work / "run-deadbeef"
        (rd / "side").mkdir(parents=True)
        (rd / "side" / "stream.jsonl").write_text('{"type": "assistant"}\n')
        dest = self.outputs / "c1__baseline__r1"
        dest.mkdir(parents=True)
        import socket
        (rd / "owner.json").write_text(json.dumps({"pid": dead.pid, "host": socket.gethostname(),
                                                   "dest": str(dest)}))
        code, doc, _ = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(code, 2)
        self.assertIn("--sweep", doc["error"])
        code, doc, _ = self.run_plan([("c1", "baseline", 1)], "--credential", "none", "--sweep")
        self.assertEqual(doc["runs"][0]["status"], "done-before")  # the killed run counts; never repeated
        self.assertFalse(rd.exists())
        self.assertEqual(len(list(self.outputs.glob("c1__baseline__r1.stale-*"))), 1)
        self.assertEqual(json.loads((dest / "record.json").read_text())["status"], "killed")

    def test_post_session_error_keeps_outputs(self):
        from e0.session import execute, new_run_dir, claude_cmd
        make_case(self.cases, "c1", "Answer.")
        snap = build_snapshot(self.repo, self.commit, self.work / "snapshots")
        forb, envf = default_forbidden(self.wr)
        dest = self.outputs / "x"
        spec = Spec(bwrap="/usr/bin/bwrap", cli=str(self.cli), interp_prefix=sys.prefix, plugin=snap,
                    case=str(self.cases / "c1"), run_dir=new_run_dir(self.work, dest), forbidden=forb,
                    env_forbidden=envf)

        def boom(*_):
            raise TimeoutError("export took too long")
        rec = execute(run_id="x", spec=spec, cmd=claude_cmd(spec.cli_inside, "m", 5, 1, [], [], True),
                      prompt="Answer.", dest=dest, credential=None,
                      python_inside=os.path.join(sys.prefix, "bin", "python3"), after=boom)
        self.assertEqual(rec["status"], "ok")
        self.assertIn("TimeoutError", rec["after_error"])
        self.assertTrue((dest / "out" / "answer.md").exists())

    def test_symlinked_case_refused(self):
        priv = self.wr / "sealed" / "quality" / "private" / "c1"
        priv.mkdir(parents=True)
        (priv / "case.json").write_text(json.dumps({"id": "c1", "prompt": "Answer."}))
        (priv / "gold.json").write_text('{"gold": 1}')
        (self.cases / "c1").symlink_to(priv)
        code, doc, _ = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(doc["runs"][0]["status"], "selftest-failed")
        st = json.loads((self.outputs / "c1__baseline__r1" / "selftest.json").read_text())
        self.assertTrue(any("symlink" in p or "resolves" in p for p in st["problems"]), st)
        self.assertFalse((self.outputs / "c1__baseline__r1" / "stream.jsonl").exists())

    def test_symlink_inside_case_refused(self):
        make_case(self.cases, "c1", "Answer.")
        os.symlink(self.cases / "c2" / "case.json", self.cases / "c1" / "other.json")
        code, doc, _ = self.run_plan([("c1", "baseline", 1)])
        self.assertEqual(doc["runs"][0]["status"], "selftest-failed")

    def test_token_written_by_session_is_redacted(self):
        token = "tok-" + "y" * 40
        creds = self.tmp / "creds.json"
        creds.write_text(json.dumps({"claudeAiOauth": {"accessToken": token,
                                                       "expiresAt": int((time.time() + 9000) * 1000)}}))
        make_case(self.cases, "c1", "FAKE:leak")
        code, doc, _ = self.run_plan([("c1", "baseline", 1)], "--credentials-file", creds)
        dest = self.outputs / "c1__baseline__r1"
        rec = json.loads((dest / "record.json").read_text())
        self.assertTrue(rec["token_leak"])
        self.assertEqual(rec["token_leak_files"], ["out/env.txt"])
        self.assertEqual((dest / "out" / "env.txt").read_text(), "[REDACTED-CREDENTIAL]")


class Plan(Tmp):
    def test_interleaving(self):
        code, doc, _ = self.run_cli("run_answers.py", "plan", "--cases", "a,b,c", "--rounds", "3", "--seed", "7",
                                    "--out", self.tmp / "p.json")
        self.assertEqual(code, 0)
        plan = json.loads((self.tmp / "p.json").read_text())["plan"]
        self.assertEqual(len(plan), 18)
        for r, first in ((1, "baseline"), (2, "candidate"), (3, "baseline")):
            rows = [e for e in plan if e["round"] == r]
            self.assertEqual([e["version"] for e in rows[::2]], [first] * 3)

    def test_credential_function(self):
        creds = self.tmp / "c.json"
        creds.write_text(json.dumps({"claudeAiOauth": {"accessToken": "abc", "refreshToken": "r",
                                                       "expiresAt": 2_000_000_000_000}}))
        self.assertEqual(read_credential("oauth", self.wr, creds, 60, now_s=1_999_990_000),
                         ("CLAUDE_CODE_OAUTH_TOKEN", "abc"))
        with self.assertRaises(CredentialBlocked):
            read_credential("oauth", self.wr, creds, 60, now_s=1_999_999_000)
        with self.assertRaises(CredentialBlocked):
            read_credential("api-key", self.wr, creds, 60)
        key = self.wr / "secrets" / "anthropic-api-key"
        key.parent.mkdir(parents=True)
        key.write_text("k1\n")
        os.chmod(key, 0o644)
        with self.assertRaises(CredentialBlocked):
            read_credential("api-key", self.wr, creds, 60)
        os.chmod(key, 0o600)
        self.assertEqual(read_credential("api-key", self.wr, creds, 60), ("ANTHROPIC_API_KEY", "k1"))

    def test_token_file_credential(self):
        """A long-lived setup-token in WR/secrets/claude-token (mode 600), passed as CLAUDE_CODE_OAUTH_TOKEN; no
        message ever holds the value."""
        tok, none = self.wr / "secrets" / "claude-token", self.tmp / "absent.json"
        with self.assertRaisesRegex(CredentialBlocked, "missing"):
            read_credential("token-file", self.wr, none, 60)
        tok.parent.mkdir(parents=True)
        for text, mode, why in (("t-secret", 0o640, "mode 600"), ("t-secret\nx", 0o600, "one line"), ("", 0o600, "one line")):
            tok.write_text(text)
            os.chmod(tok, mode)
            with self.assertRaisesRegex(CredentialBlocked, why) as cm:
                read_credential("token-file", self.wr, none, 60)
            self.assertNotIn("t-secret", str(cm.exception))
        tok.write_text("t-secret\n")
        self.assertEqual(read_credential("token-file", self.wr, none, 60), ("CLAUDE_CODE_OAUTH_TOKEN", "t-secret"))

    def test_auth_classifier_is_explicit(self):
        from e0.stream import Facts
        for text, want in (("prompt is too long: 250000 tokens", False), ("max_tokens reached", False),
                           ("OAuth token has expired. Please run /login", True), ("Invalid API key", True)):
            f = Facts()
            f.feed(json.dumps({"type": "result", "is_error": True, "subtype": "error", "result": text,
                               "num_turns": 0}))
            self.assertEqual(f.d["auth_error_before_first_turn"], want, text)
        f = Facts()
        f.feed(json.dumps({"type": "assistant", "message": {"content": []}}))
        f.feed(json.dumps({"type": "result", "is_error": True, "result": "Invalid API key", "num_turns": 1}))
        self.assertFalse(f.d["auth_error_before_first_turn"])

    def test_reachability_heuristics(self):
        from e0.stream import Facts
        f = Facts()
        f.feed(json.dumps({"type": "assistant", "parent_tool_use_id": "toolu_1", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "cd /plugin/hep-research/skills/r/scripts && "
                                                                        "python3 review.py x; cat /plugin/hep-"
                                                                        "research/skills/a/references/b.md"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "/case/fig.png"}}]}}))
        self.assertEqual(f.d["scripts_run"], ["skills/r/scripts/review.py"])
        self.assertEqual(f.d["refs_read"], ["skills/a/references/b.md"])
        self.assertEqual(f.d["figures_opened_by"], [{"path": "fig.png", "agent": "toolu_1"}])

    def test_env_allowlist_refuses_forbidden_values(self):
        forb, envf = default_forbidden(self.wr)
        spec = Spec(bwrap="/usr/bin/bwrap", cli=None, interp_prefix=None, plugin=None, case=None,
                    run_dir=self.tmp, forbidden=forb, env_forbidden=envf)
        from e0.common import InputError
        with self.assertRaises(InputError):
            sandbox.session_env(spec, None, {"HEP_REVIEW_HOST_PROFILE": str(self.wr / "x")})
        with self.assertRaises(InputError):
            sandbox.session_env(spec, None, {"OTHER": "1"})
        env = sandbox.session_env(spec, ("CLAUDE_CODE_OAUTH_TOKEN", "t"), {"HEP_REVIEW_HOST_PROFILE": "p"})
        self.assertEqual(env["HEP_REVIEW_HOST_PROFILE"], "p")


if __name__ == "__main__":
    unittest.main()
