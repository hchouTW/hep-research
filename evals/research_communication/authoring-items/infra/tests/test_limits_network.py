"""EV1: usage limits classified from the stream, pacing to the usage window, API-only network, images shown."""
from __future__ import annotations

import http.server
import json
import shutil
import sys
import threading
import unittest

from tests.fixtures import INFRA, PY, Tmp, make_case, make_fake_claude, make_repo, needs_bwrap, write

sys.path.insert(0, str(INFRA))

from e0 import window as W  # noqa: E402
from e0.cli import prepare_dest  # noqa: E402
from e0.common import python_prefix  # noqa: E402
from e0.stream import Facts  # noqa: E402


def feed(*events) -> dict:
    f = Facts()
    for e in events:
        f.feed(json.dumps(e))
    return f.d


INIT = {"type": "system", "subtype": "init", "plugins": []}
TURN = {"type": "assistant", "message": {"model": "m", "content": []}}
LIMIT = {"type": "assistant", "message": {"model": "<synthetic>", "content": []}, "is_api_error_message": True,
         "api_error": "usage_limit_reached", "api_error_status": 429, "error": "rate_limit"}


class Stream(unittest.TestCase):
    def test_a_synthetic_error_message_is_no_model_turn(self):
        d = feed(INIT, LIMIT)
        self.assertEqual((d["assistant_turns"], d["ended_on_limit"]), (0, True))

    def test_the_main_agent_decides_whether_the_stream_ended_on_a_limit(self):
        sub = {**LIMIT, "parent_tool_use_id": "t1"}
        self.assertFalse(feed(INIT, TURN, sub, TURN)["ended_on_limit"])
        self.assertTrue(feed(INIT, TURN, sub, LIMIT, {**TURN, "parent_tool_use_id": "t2"})["ended_on_limit"])
        self.assertEqual(feed(INIT, TURN, sub, LIMIT)["limit_errors"], 2)

    def test_other_errors_are_no_limit(self):
        other = {**LIMIT, "api_error": "overloaded", "api_error_status": 529, "error": "server_error"}
        d = feed(INIT, TURN, other)
        self.assertEqual((d["ended_on_limit"], d["limit_errors"]), (False, 0))
        self.assertTrue(feed(INIT, TURN, {**other, "api_error_status": 429})["ended_on_limit"])

    def test_the_main_agent_decides_whether_the_stream_ended_without_an_answer(self):
        stall = {**LIMIT, "api_error": "no_response", "api_error_status": None, "error": "server_error"}
        self.assertTrue(feed(INIT, TURN, stall)["ended_without_answer"])
        self.assertFalse(feed(INIT, TURN, stall, TURN)["ended_without_answer"])
        self.assertFalse(feed(INIT, TURN, {**stall, "parent_tool_use_id": "t1"})["ended_without_answer"])
        self.assertFalse(feed(INIT, TURN, {**stall, "api_error": "overloaded"})["ended_without_answer"])
        self.assertFalse(feed(INIT, TURN, stall)["ended_on_limit"])

    def test_images_are_counted_by_what_was_shown(self):
        def read(i, path, kind):
            return ({"type": "assistant", "parent_tool_use_id": "a1", "message": {"model": "m", "content": [
                        {"type": "tool_use", "id": i, "name": "Read", "input": {"file_path": path}}]}},
                    {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": [{"type": kind}]}]}})
        d = feed(INIT, *read("1", "/store/blobs/ab12", "image"), *read("2", "/tmp/v/f.png", "image"), *read("3", "/case/x.png", "text"))
        self.assertEqual([x["path"] for x in d["images_shown"]], ["/store/blobs/ab12", "/tmp/v/f.png"])
        self.assertEqual(d["images_shown"][0]["agent"], "a1")


class Window(Tmp):
    def test_pause_only_while_a_window_is_full(self):
        info = {"unifiedWindows": {"five_hour": {"utilization": 0.9, "resetsAt": 2000}, "seven_day": {"utilization": 0.5, "resetsAt": 9000}}}
        W.note(self.wr, [info], now_s=1000)
        self.assertEqual(W.pause_until(self.wr, 0.85, now_s=1000), 2000)
        self.assertIsNone(W.pause_until(self.wr, 0.95, now_s=1000))
        self.assertIsNone(W.pause_until(self.wr, 0.85, now_s=2001))
        W.note(self.wr, [{"status": "rejected", "rateLimitType": "seven_day", "resetsAt": 9000}], now_s=1100)
        self.assertEqual(W.pause_until(self.wr, 1.1, now_s=1100), 9000)  # a refusal pauses at any threshold

    def test_no_record_means_no_pause(self):
        self.assertIsNone(W.pause_until(self.wr, 0.85))


class Attempts(Tmp):
    def attempt(self, **rec):
        write(self.tmp / "o" / "r1" / "record.json", json.dumps(rec))
        return prepare_dest(self.tmp / "o" / "r1")

    def test_one_repeat_after_an_interruption_and_two_attempts_in_all(self):
        self.assertEqual(self.attempt(status="interrupted", interrupted=True), "run")
        self.assertTrue((self.tmp / "o" / "r1.interrupted-1").is_dir())
        self.assertEqual(self.attempt(status="infra-failure", infra_evidence=True), "blocked")
        self.assertEqual(self.attempt(status="error"), "done")


@needs_bwrap
class Trials(Tmp):
    def setUp(self):
        super().setUp()
        self.repo, self.commit = make_repo(self.tmp)
        self.cli = make_fake_claude(self.tmp)
        self.cases, self.out = self.tmp / "ev" / "public", self.tmp / "ev" / "outputs"
        self.prompt = write(self.tmp / "coord.md", "@CASE_PROMPT@ STORE:@STORE@ CONTEXT:@CONTEXT@")

    def trial(self, *prompts, extra=()):
        for i, p in enumerate(prompts):
            make_case(self.cases, f"q{i}", p)
        write(self.tmp / "plan.json", json.dumps({"plan": [{"case": f"q{i}", "trial": 1} for i in range(len(prompts))]}))
        return self.run_cli("run_trials.py", "run", "--plan", self.tmp / "plan.json", "--cases-root", self.cases, "--outputs", self.out,
                            "--repo", self.repo, "--commit", self.commit, "--model", "m", "--prompt", self.prompt, "--store-root",
                            self.tmp / "stores", "--wr", self.wr, "--work-root", self.work, "--claude-bin", self.cli,
                            "--interp-prefix", python_prefix(), "--credential", "none", *extra)

    def rec(self, name):
        return json.loads((self.out / name / "record.json").read_text())

    def test_limit_before_the_first_turn_is_infrastructure_and_stops_the_plan(self):
        code, doc, _ = self.trial("FAKE:limit-first", "plain")
        self.assertEqual(code, 3)
        r = self.rec("q0__trial1")
        self.assertEqual((r["status"], r["infra_evidence"], r["model_session_started"]), ("infra-failure", True, False))
        self.assertEqual(doc["runs"][-1]["status"], "waiting-for-window")
        self.assertFalse((self.out / "q1__trial1").exists())

    def test_limit_in_mid_session_is_an_interruption(self):
        code, doc, _ = self.trial("FAKE:limit-mid")
        r = self.rec("q0__trial1")
        self.assertEqual((code, r["status"], r["interrupted"], r.get("infra_evidence")), (3, "interrupted", True, None))
        self.assertEqual(doc["spent_usd"], 0.5)  # its usage counts

    def test_limit_after_a_complete_report_counts_as_it_is(self):
        self.trial("FAKE:limit-after")
        r = self.rec("q0__trial1")
        self.assertEqual((r["status"], r["report_complete"], r.get("interrupted")), ("ok", True, None))

    def test_an_unanswered_api_call_is_a_failure_without_the_option(self):
        code, _, _ = self.trial("FAKE:stall-after")
        r = self.rec("q0__trial1")
        self.assertEqual((code, r["status"], r.get("interrupted")), (1, "error", None))

    def test_an_unanswered_api_call_is_rerun_once_with_the_option_whatever_was_written(self):
        for prompt in ("FAKE:stall-mid", "FAKE:stall-after"):
            with self.subTest(prompt):
                shutil.rmtree(self.out, ignore_errors=True)
                shutil.rmtree(self.cases, ignore_errors=True)
                code, _, _ = self.trial(prompt, extra=("--rerun-no-response",))
                r = self.rec("q0__trial1")
                self.assertEqual((code, r["status"], r["interrupted"], r.get("infra_evidence")), (3, "interrupted", True, None))
                again = lambda: self.trial(prompt, extra=("--rerun-no-response",))[1]["runs"][0]["status"]
                self.assertEqual(again(), "interrupted")
                self.assertTrue((self.out / "q0__trial1.interrupted-1" / "record.json").exists())  # the first attempt is kept
                self.assertEqual(again(), "blocked")  # two attempts in all

    def test_a_nearly_full_window_stops_further_launches(self):
        code, doc, _ = self.trial("FAKE:usage=0.91", "plain")
        self.assertEqual([x["status"] for x in doc["runs"]], ["ok", "waiting-for-window"])
        self.assertEqual(code, 3)

    def test_api_only_network(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        ok, bad = f"http://127.0.0.1:{srv.server_port}/", "https://arxiv.org/"
        code, doc, p = self.trial(f"FAKE:net URL:{ok} URL:{bad}", extra=("--network", "api-only"))
        self.assertEqual(code, 0, p.stdout)
        net = json.loads((self.out / "q0__trial1/out/seen.json").read_text())["net"]
        self.assertTrue(all(v != 200 for v in net.values()), net)  # the host's own server is out of reach too
        e = self.rec("q0__trial1")["egress"]
        self.assertEqual((e["mode"], e["allowed_hosts"]), ("api-only", ["api.anthropic.com:443"]))
        self.assertIn("arxiv.org:443", e["denied"])
        self.out = self.tmp / "ev" / "outputs-host"  # control: with the host network the same request succeeds
        self.trial(f"FAKE:net URL:{ok}")
        self.assertEqual(json.loads((self.out / "q0__trial1/out/seen.json").read_text())["net"][f"direct {ok}"], 200)


@needs_bwrap
class Gate(Tmp):
    def test_an_allowed_host_is_reached_through_the_gate(self):
        import socket
        import subprocess
        from e0 import netgate as N
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)

        def echo():
            c, _ = srv.accept()
            c.sendall(b"hello " + c.recv(10))
            c.close()
        threading.Thread(target=echo, daemon=True).start()
        port = srv.getsockname()[1]
        (self.tmp / "s").mkdir()
        with N.Gate(self.tmp / "s" / "n.sock", [f"127.0.0.1:{port}"]) as g:
            code = ("import os,socket;h,p=os.environ['HTTPS_PROXY'].split('//')[1].split(':');"
                    "s=socket.create_connection((h,int(p)),5);"
                    f"s.sendall(b'CONNECT 127.0.0.1:{port} HTTP/1.1\\r\\n\\r\\n');r=s.recv(200);assert b' 200 ' in r,r;"
                    "s.sendall(b'there');print(s.recv(50).decode())")
            r = subprocess.run(["/usr/bin/bwrap", "--ro-bind", "/", "/", "--unshare-net", "--", PY, str(INFRA / "e0/bridge.py"),
                                str(self.tmp / "s/n.sock"), "--", PY, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.stdout.strip(), "hello there", r.stderr[-500:])
        self.assertEqual(g.report()["allowed"], {f"127.0.0.1:{port}": 1})


if __name__ == "__main__":
    unittest.main()
