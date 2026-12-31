"""state.py: graph, attempts, gates, lock, resume, import. Everything lives in temporary folders."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import gates  # noqa: E402
import state  # noqa: E402

EXECUTION = HERE.parents[2] / "plugins/hep-research/docs/dev/technical-reports/execution.md"
BASE = "a" * 40
STEPWISE = {
    "mode": "stepwise", "auto_gates": [], "evaluation_level": "full", "base_commit": BASE,
    "models": dict.fromkeys(("writer", "reader", "grader", "judge", "confirmer", "routing")),
    "credential_mode": "token-file", "pilot_cap_usd": 20, "total_cap_usd": None, "agents_phase_a": 40,
    "parallel_agents": 8, "parallel_sessions": 8,
    "slurm": {"partition": "p", "account": "a", "max_jobs": 16, "max_core_hours": 400, "max_hours_per_job": 4,
              "jobs_may_submit": False},
    "push_task_branch": False, "open_draft_pull_request": False, "pass_conditions": "as written",
    "routing": {"cases": "all", "repeats": 3, "reference": "main", "margin": None}, "end_date": None}
AUTOMATIC = {**STEPWISE, "mode": "automatic", "auto_gates": ["G1", "G2", "G3", "G4"], "total_cap_usd": 500,
             "models": dict.fromkeys(STEPWISE["models"], "m"), "routing": {**STEPWISE["routing"], "margin": 0.02},
             "end_date": "2027-03-01"}
HAND_KEPT = {"base": BASE, "note": "nothing after G0 has started", "tasks": {
    "baseline": {"status": "done", "attempt": 1, "ended": "2026-12-31", "cost_usd": 0, "jobs": "1-7 (7 of 10)"},
    "G0": {"status": "waiting for the maintainer"}}}
G1_G4 = {"G1", "G2", "G3", "G4"}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work, self.clock = Path(tmp.name), "2027-01-01T00:00:00Z"
        for patcher in (mock.patch.object(state, "now", lambda: self.clock),
                        mock.patch.object(os, "fsync", lambda fd: None)):  # slow on a busy disk; a kill does not need it
            patcher.start()
            self.addCleanup(patcher.stop)
        (self.work / "out").write_text("result")

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = state.main(["--work", str(self.work), *map(str, args)])
        return code, json.loads(out.getvalue())

    def cli(self, *args, code=0, owner="lead-1"):
        """One writing command of the lead; checks the exit code."""
        got, doc = self.run_cli(*args, "--owner", owner)
        self.assertEqual(got, code, (args, doc))
        return doc

    def read(self, *args, code=0):
        got, doc = self.run_cli(*args)
        self.assertEqual(got, code, (args, doc))
        return doc

    def saved(self):
        return json.loads((self.work / "state.json").read_text())

    def begin(self, charter=STEPWISE, **changes):
        (self.work / "charter.json").write_text(json.dumps({**copy.deepcopy(charter), **changes}))
        self.cli("lock", "take")
        self.cli("init")

    def start(self, task, code=0, owner="lead-1", hours=4):
        return self.cli("start", task, "--limit-hours", hours, code=code, owner=owner)

    def finish(self, task, code=0, owner="lead-1", cost=1, exit_code=0):
        return self.cli("finish", task, "--check", "tests", "--exit", exit_code, "--cost-usd", cost,
                        "--path", self.work / "out", code=code, owner=owner)

    def evidence(self, gate, conditions=None, spent=100, projected=50, reserved=0):
        f = self.work / "evidence.json"
        f.write_text(json.dumps({"conditions": dict.fromkeys(gates.CONDITIONS[gate], True) | (conditions or {}),
                                 "spent_usd": spent, "reserved_usd": reserved, "projected_usd": projected}))
        return f

    def auto(self, gate, code=0, **kw):
        return self.cli("gate", gate, "--automatic", "--evidence", self.evidence(gate, **kw), code=code)

    def human(self, gate, *more, answer="yes", code=0):
        return self.cli("gate", gate, "--answer", answer, "--words", f"{answer} to {gate}", *more, code=code)

    def walk(self, until=None, automatic=False):
        """Do whatever `next` offers until UNTIL is offered or nothing is left. Returns the order."""
        order = []
        while True:
            view = self.read("next")
            offered = view["start"] + [g["gate"] for g in view["gates"]]
            if until in offered or not offered:
                return order
            for t in view["start"]:
                self.start(t)
            for t in view["start"]:
                self.finish(t)
            for g in (g["gate"] for g in view["gates"]):
                if automatic and g in G1_G4:
                    self.auto(g)
                else:
                    self.human(g, *(("--cap-usd", 300) if g in ("G1", "G2", "G4") else ()))
            order += offered


class Graph(Base):
    def test_graph_is_the_one_in_the_specification(self):
        text = EXECUTION.read_text(encoding="utf-8").split("## 10. Task graph")[1]
        self.assertEqual(state.GRAPH["tasks"], json.loads(re.search(r"```json\n(.*?)```", text, re.S).group(1)))
        rows = {k: re.findall(r"`([^`]+)`", re.search(rf"\| `{k}` \| (.*) \|", text).group(1))
                for k in ("development", "none")}
        self.assertEqual(state.GRAPH["left_out"]["development"], rows["development"])
        self.assertEqual(state.GRAPH["left_out"]["none"], rows["development"] + rows["none"])

    def check_order(self, order, left_out):
        self.assertEqual(sorted(order), sorted(set(state.GRAPH["tasks"]) - set(left_out)))

        def real_predecessors(t):
            for p in state.GRAPH["tasks"][t]["after"]:
                yield from real_predecessors(p) if p in left_out else [p]
        for t in order:
            for p in real_predecessors(t):
                self.assertLess(order.index(p), order.index(t), f"{p} before {t}")

    def test_every_level_runs_to_the_end_and_starts_nothing_left_out(self):
        for level, count in (("full", 0), ("development", 11), ("none", 23)):
            with self.subTest(level=level), tempfile.TemporaryDirectory() as tmp:
                self.work = Path(tmp)
                (self.work / "out").write_text("result")
                self.begin(evaluation_level=level)
                left_out = state.GRAPH["left_out"][level]
                self.assertEqual(len(left_out), count)
                self.start("baseline")
                self.finish("baseline")
                for t in left_out:
                    if state.GRAPH["tasks"][t].get("gate"):
                        self.human(t, code=1)
                    else:
                        self.start(t, code=1)
                self.check_order(["baseline"] + self.walk(), left_out)
                self.assertTrue(self.read("next")["finished"])

    def test_automatic_mode_runs_to_the_end(self):
        self.begin(AUTOMATIC)
        self.check_order(self.walk(automatic=True), [])
        by = {g: self.saved()["tasks"][g]["answers"][-1]["by"] for g in ("G0", "G1", "G2", "G3", "G4", "G5")}
        self.assertEqual(by, {"G0": "maintainer", "G5": "maintainer"} | dict.fromkeys(G1_G4, "charter"))

    def test_a_skipped_task_waits_for_its_own_predecessors(self):
        self.begin(evaluation_level="none")
        self.start("baseline")
        self.finish("baseline")
        self.human("G0")
        for t in ("rules", "skeleton", "example", "notes", "state"):
            self.start(t)
            self.finish(t)
        self.start("first-look")
        self.finish("first-look")
        self.assertEqual(self.read("next")["start"], ["show-problem"])
        self.start("integrate-phase-a", code=1)  # runner is left out, but show-problem is not done

    def test_waived_routing_is_left_out(self):
        self.begin()
        self.cli("waive-routing", "--words", "no routing run")
        order = self.walk()
        self.check_order(order, ["G4", "live-routing"])

    def test_level_none_after_a_refused_gate(self):
        self.begin()
        self.walk(until="G2")
        self.cli("level-none", code=1)
        self.human("G2", answer="no")
        self.assertNotIn("development", self.read("next")["start"])
        self.cli("level-none")
        view = self.read("next")
        self.assertEqual((view["start"], view["gates"]), ([], [{"gate": "G3", "opens_by": "maintainer"}]))
        self.assertEqual(self.saved()["tasks"]["pilot"]["status"], "done")
        self.walk()
        self.assertTrue(self.read("next")["finished"])


class Attempts(Base):
    def setUp(self):
        super().setUp()
        self.begin()

    def fail(self, task, *more, code=0, cost=1):
        return self.cli("fail", task, "--cause", "broken", "--cost-usd", cost, *more, code=code)

    def test_three_unpaid_attempts_then_blocked_and_the_others_go_on(self):
        self.walk(until="rules")
        for n in (1, 2, 3):
            self.assertIn("rules", self.read("next")["start"])
            self.assertEqual(self.start("rules")["attempt"], n)
            self.assertEqual(self.fail("rules")["status"], "blocked" if n == 3 else "failed")
        self.start("rules", code=1)
        view = self.read("next")
        self.assertEqual(view["blocked"], ["rules"])
        self.assertIn("notes", view["start"])
        self.cli("retry", "rules", "--words", "once more")
        self.start("rules")
        self.assertEqual(self.fail("rules")["status"], "blocked")
        self.assertEqual(self.saved()["tasks"]["rules"]["cost_usd"], 4)

    def test_a_paid_task_is_repeated_once_and_only_for_a_technical_cause(self):
        self.walk(until="pilot")
        self.start("pilot")
        self.assertEqual(self.fail("pilot", "--technical", "node-loss")["status"], "failed")
        self.start("pilot")
        self.assertEqual(self.fail("pilot", "--technical", "node-loss")["status"], "blocked")
        self.start("pilot", code=1)

    def test_a_paid_task_that_ran_and_failed_is_not_repeated(self):
        self.walk(until="pilot")
        self.start("pilot")
        self.assertEqual(self.fail("pilot")["status"], "blocked")

    def test_a_question_blocks_at_once(self):
        self.walk(until="show-problem")
        self.start("show-problem")
        self.fail("show-problem", "--ask", "the problem does not show: go on?")
        view = self.read("next")
        self.assertEqual(view["questions"], {"show-problem": ["the problem does not show: go on?"]})
        self.assertIn("rules", view["start"])
        self.cli("retry", "show-problem", "--words", "go on")
        self.assertEqual(self.read("next")["questions"], {})
        self.assertIn("show-problem", self.read("next")["start"])

    def test_a_check_that_failed_or_a_passed_time_limit_is_a_failure(self):
        self.start("baseline", hours=0, code=2)
        self.start("baseline", hours=2)
        self.assertEqual(self.finish("baseline", code=1, exit_code=5)["status"], "failed")
        self.start("baseline", hours=2)
        self.clock = "2027-01-01T03:00:00Z"
        self.assertEqual(self.read("next")["overdue"], ["baseline"])
        self.assertEqual(self.finish("baseline", code=1)["status"], "failed")
        self.start("baseline", hours=2)
        self.clock = "2027-01-01T09:00:00Z"  # recorded late, but it ended in time
        self.cli("finish", "baseline", "--check", "t", "--exit", 0, "--path", self.work / "out",
                 "--ended", "2027-01-01T04:00:00Z")

    def test_a_finish_needs_a_digest_and_a_paid_task_its_cost(self):
        self.start("baseline")
        self.cli("finish", "baseline", "--check", "t", "--exit", 0, code=2)
        self.cli("finish", "baseline", "--check", "t", "--exit", 0, "--path", self.work / "absent", code=2)
        self.finish("baseline")
        self.start("baseline", code=1)
        self.human("G0")
        self.walk(until="pilot")
        self.start("pilot")
        self.cli("finish", "pilot", "--check", "t", "--exit", 0, "--path", self.work / "out", code=2)

    def test_a_paid_task_needs_room_in_its_cap(self):
        self.walk(until="G1")
        self.human("G1")  # the charter names 20
        self.start("pilot")
        self.finish("pilot", cost=15)
        self.human("G2", code=2)  # no cap in the charter, none given
        self.human("G2", "--cap-usd", 30)
        self.start("development")
        self.fail("development", "--technical", "killed", cost=30)
        self.assertIn("cap", self.start("development", code=1)["reason"])

    def test_nothing_starts_after_the_end_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.work = Path(tmp)
            (self.work / "out").write_text("result")
            self.begin(end_date="2027-01-01")
            self.start("baseline")
            self.clock = "2027-01-02T00:00:00Z"
            self.finish("baseline", code=1)  # too late for its limit of 4 hours
            view = self.read("next")
            self.assertEqual(view["start"], [])
            self.assertIn("end date", view["stopped"])
            self.start("baseline", code=1)


class Gates(Base):
    def test_a_gate_needs_words_and_its_predecessors(self):
        self.begin()
        self.human("G0", code=1)
        self.start("baseline")
        self.finish("baseline")
        self.cli("gate", "G0", "--answer", "yes", code=2)
        self.cli("gate", "G0", "--answer", "yes", "--words", "  ", code=2)
        self.start("G0", code=1)
        self.human("G0", answer="no")
        self.assertEqual(self.read("next")["start"], [])
        self.human("G0")
        self.assertEqual([a["words"] for a in self.saved()["tasks"]["G0"]["answers"]], ["no to G0", "yes to G0"])
        self.human("G0", code=1)

    def test_g0_and_g5_are_always_human(self):
        self.begin(AUTOMATIC)
        for gate in ("G0", "G5"):
            self.walk(until=gate, automatic=True)
            self.assertEqual(self.read("next")["gates"], [{"gate": gate, "opens_by": "maintainer"}])
            self.cli("gate", gate, "--automatic", "--evidence", self.evidence("G3"), code=1)

    def test_stepwise_mode_and_a_gate_outside_auto_gates_need_the_maintainer(self):
        for charter in (STEPWISE, {**AUTOMATIC, "auto_gates": ["G2"]}):
            with self.subTest(mode=charter["mode"]), tempfile.TemporaryDirectory() as tmp:
                self.work = Path(tmp)
                (self.work / "out").write_text("result")
                self.begin(charter)
                self.walk(until="G1")
                self.auto("G1", code=1)
                self.assertEqual(self.read("next")["gates"], [{"gate": "G1", "opens_by": "maintainer"}])

    def test_below_level_full_automatic_gates_are_refused_and_g3_is_human(self):
        for level in ("none", "development"):
            with self.subTest(level=level), tempfile.TemporaryDirectory() as tmp:
                self.work = Path(tmp)
                (self.work / "out").write_text("result")
                self.begin(AUTOMATIC, evaluation_level=level)
                for gate in ("G1", "G2", "G3", "G4") if level == "development" else ("G3", "G4"):
                    self.walk(until=gate)
                    self.assertEqual(self.read("next")["gates"], [{"gate": gate, "opens_by": "maintainer"}])
                    self.assertIn("level", self.auto(gate, code=1)["reason"])
                    self.human(gate)

    def test_a_missing_cap_or_other_empty_field_stops_with_a_question(self):
        for change in ({"total_cap_usd": None}, {"models": {**AUTOMATIC["models"], "judge": None}}, {"end_date": None}):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                self.work = Path(tmp)
                (self.work / "out").write_text("result")
                self.begin(AUTOMATIC, **change)
                self.walk(until="G1", automatic=True)
                doc = self.auto("G1", code=3)
                self.assertIn(next(iter(change)), " ".join(doc["question"]))
                self.assertIn("G1", self.read("next")["questions"])
                self.assertEqual(self.read("next")["start"], [])

    def test_a_cap_that_is_too_small_stops_with_a_question(self):
        self.begin(AUTOMATIC)
        self.walk(until="G2", automatic=True)
        self.assertIn("cap", " ".join(self.auto("G2", code=3, spent=100, projected=267)["question"]))
        self.assertEqual(self.read("next")["start"], [])
        self.assertIn("asked", self.auto("G2", code=1)["reason"])  # only the maintainer can open it now
        self.human("G2")
        self.assertEqual(self.read("next")["questions"], {})
        self.walk(until="G4", automatic=True)
        self.auto("G4", code=3, spent=450, reserved=10, projected=41)

    def test_the_cap_limits_are_inclusive_and_count_reservations(self):
        c, ev = AUTOMATIC, {"conditions": {}, "spent_usd": 200, "reserved_usd": 0, "projected_usd": 200}
        self.assertEqual(gates.unmet("G2", ev, c, 0), [])
        self.assertEqual(len(gates.unmet("G2", {**ev, "reserved_usd": 1}, c, 0)), 1)
        self.assertEqual(len(gates.unmet("G2", ev, c, 201)), 1)  # below the cost in the state file
        for bad in (None, -1, float("nan"), True, "5"):
            self.assertEqual(len(gates.unmet("G2", {**ev, "spent_usd": bad}, c, 0)), 1, bad)

    def test_a_missed_condition_stops_with_a_question(self):
        self.begin(AUTOMATIC)
        self.walk(until="G1", automatic=True)
        for _ in range(2):  # the cause may be fixed first
            self.assertEqual(self.auto("G1", code=1, conditions={"dry-run-passed": False})["status"], "fix")
        self.auto("G1", code=3, conditions={"dry-run-passed": False})
        self.human("G1")
        self.walk(until="G3", automatic=True)
        self.auto("G3", code=3, conditions={"decision-run-passed": "yes"})  # only a JSON true counts
        self.human("G3", answer="no")
        self.assertEqual(self.read("next")["start"], [])
        self.assertIn("said no", self.auto("G3", code=1)["reason"])

    def test_a_changed_charter_is_refused(self):
        self.begin()
        (self.work / "charter.json").write_text(json.dumps(AUTOMATIC))
        self.start("baseline", code=2)


class Lock(Base):
    def test_a_second_lead_changes_nothing_and_asks(self):
        self.begin()
        before = (self.work / "state.json").read_bytes()
        doc = self.cli("lock", "take", owner="lead-2", code=3)
        self.assertIn("lead-1", doc["reason"])
        self.start("baseline", owner="lead-2", code=3)
        self.cli("lock", "release", owner="lead-2", code=3)
        self.cli("lock", "take", code=3)
        self.assertEqual((self.work / "state.json").read_bytes(), before)

    def test_replacement_needs_the_maintainers_word(self):
        self.begin()
        self.cli("lock", "replace", owner="lead-2", code=2)
        self.cli("lock", "replace", "--words", "you may replace its lock", owner="lead-2")
        self.start("baseline", code=3)
        self.start("baseline", owner="lead-2")
        entry = self.saved()["lock_replacements"][0]
        self.assertEqual((entry["old"], entry["new"], entry["words"]), ("lead-1", "lead-2", "you may replace its lock"))

    def test_a_lock_made_by_hand_or_without_owner_counts(self):
        for name in (None, "owner"):
            (self.work / "lead.lock").mkdir(exist_ok=True)
            if name:
                (self.work / "lead.lock" / name).write_text("host lead stage1\n")
            self.cli("lock", "take", code=3)
        (self.work / "state.json").write_text(json.dumps(HAND_KEPT))
        self.cli("lock", "replace", "--words", "yes")
        self.assertEqual(self.saved(), HAND_KEPT)

    def test_no_write_without_a_lock(self):
        self.begin()
        self.cli("lock", "release")
        self.start("baseline", code=3)
        self.cli("lock", "take", owner="lead-2")


class Resume(Base):
    def next_session(self):
        self.clock = "2027-01-01T01:00:00Z"
        self.cli("lock", "replace", "--words", "go on")

    def test_running_tasks_are_settled_before_anything_starts(self):
        self.begin()
        self.walk(until="rules")
        for t in ("rules", "notes", "example", "skeleton"):
            self.cli("start", t, "--limit-hours", 4, "--jobs", f"job {t}")
        self.next_session()
        doc = self.read("resume", code=3)
        self.assertEqual([t["task"] for t in doc["settle_first"]], ["rules", "skeleton", "example", "notes"])
        self.assertEqual(doc["settle_first"][0]["jobs"], "job rules")
        self.assertEqual(self.read("next")["start"], [])
        self.start("state", code=1)
        self.finish("rules")
        self.cli("settle", "notes", "--as", "running")
        self.cli("settle", "example", "--as", "restarted")
        self.cli("settle", "skeleton", "--as", "not-started")
        doc = self.read("resume")
        self.assertEqual((doc["settle_first"], doc["verified"]), ([], ["baseline", "rules"]))
        self.assertEqual(self.read("next")["start"], ["skeleton", "state", "show-problem"])
        self.start("rules", code=1)
        self.assertEqual(self.start("skeleton")["attempt"], 1)
        tasks = self.saved()["tasks"]
        self.assertEqual((tasks["notes"]["start"], tasks["example"]["start"]),
                         ("2027-01-01T00:00:00Z", "2027-01-01T01:00:00Z"))

    def test_a_paid_task_is_never_restarted_by_settling(self):
        self.begin()
        self.walk(until="pilot")
        self.start("pilot")
        self.next_session()
        self.cli("settle", "pilot", "--as", "restarted", code=1)
        self.cli("settle", "pilot", "--as", "running")
        self.finish("pilot")

    def test_a_changed_or_lost_result_is_found_and_only_then_repeated(self):
        self.begin()
        self.start("baseline")
        self.finish("baseline")
        self.cli("fail", "baseline", "--cause", "x", code=1)
        (self.work / "out").write_text("other")
        self.assertEqual(self.read("resume", code=1)["changed"], ["baseline"])
        self.cli("fail", "baseline", "--cause", "result lost")
        self.assertEqual(self.read("next")["start"], ["baseline"])

    def test_folders_and_commits_are_checked(self):
        repo = self.work / "repo"
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.org"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        folder = self.work / "folder"
        folder.mkdir()
        (folder / "a").write_text("1")
        self.begin()
        self.start("baseline")
        self.cli("finish", "baseline", "--check", "t", "--exit", 0, "--commit", "HEAD", "--repo", repo,
                 "--path", folder)
        self.assertRegex(self.saved()["tasks"]["baseline"]["commit"], r"^[0-9a-f]{40}$")
        self.read("resume")
        (folder / "a").rename(folder / "b")
        self.read("resume", code=1)
        (folder / "b").rename(folder / "a")
        self.read("resume")
        repo.rename(self.work / "gone")
        self.read("resume", code=1)


class Kill(Base):
    """A real SIGKILL before or after every system call by which a command changes the disk."""

    CALLS = ("mkdir", "open", "write", "fsync", "replace", "rename")

    def killed(self, n, args) -> bool:
        """Run the command in a child that dies at its n-th step; False if it ended before that."""
        pid = os.fork()
        if pid == 0:
            seen = 0

            def wrap(real):
                def call(*a, **k):
                    nonlocal seen
                    for step in (lambda: None, lambda: real(*a, **k)):
                        value = step()
                        if seen == n:
                            os.kill(os.getpid(), signal.SIGKILL)
                        seen += 1
                    return value
                return call
            for name in self.CALLS:
                setattr(os, name, wrap(getattr(os, name)))
            with contextlib.suppress(BaseException), contextlib.redirect_stdout(io.StringIO()):
                state.main(["--work", str(self.work), *map(str, args), "--owner", "lead-1"])
            os._exit(0)
        return os.WIFSIGNALED(os.waitpid(pid, 0)[1])

    def test_the_state_is_the_old_or_the_new_one(self):
        self.begin()
        done = ("finish", "baseline", "--check", "t", "--exit", 0, "--path", self.work / "out")
        steps = 0
        for args in (("start", "baseline", "--limit-hours", 1), done,
                     ("gate", "G0", "--answer", "yes", "--words", "go"), ("progress",)):
            before = self.saved()
            self.cli(*args)
            after = self.saved()
            n = 0
            while True:
                state.write_file(self.work / "state.json", json.dumps(before))
                if not self.killed(n, args):
                    break
                self.assertIn(self.saved(), (before, after), (args, n))
                self.run_cli("next")
                n += 1
            self.assertEqual(self.saved(), after)
            self.assertGreaterEqual(n, 6)
            steps += n
        self.assertGreater(steps, 24)

    def test_the_summary_is_whole_and_the_lock_never_free_by_a_kill(self):
        self.begin()
        out = self.work / "STATE.md"
        self.cli("summary", "--out", out)
        whole, n = out.read_text(), 0
        while self.killed(n, ("summary", "--out", out)):
            self.assertEqual(out.read_text(), whole)
            n += 1
        self.cli("lock", "release")
        for n in range(1, 4):  # from the moment the folder exists
            self.assertTrue(self.killed(n, ("lock", "take")))
            self.cli("lock", "take", owner="lead-2", code=3)
            self.cli("lock", "replace", "--words", "yes")
            for k in range(20):  # a killed replacement leaves the lock in place
                if not self.killed(k, ("lock", "replace", "--words", "again")):
                    break
                self.cli("lock", "take", owner="lead-2", code=3)
            self.cli("lock", "release")


class ImportAndSummary(Base):
    def test_import_of_the_hand_kept_state(self):
        (self.work / "charter.json").write_text(json.dumps(STEPWISE))
        hand = self.work / "by-hand.json"
        hand.write_text(json.dumps(HAND_KEPT))
        self.cli("lock", "take")
        self.cli("init", "--from", hand)
        self.cli("init", "--from", hand, code=1)
        t = self.saved()["tasks"]["baseline"]
        self.assertEqual((t["status"], t["end"], t["jobs"], t["cost_usd"]), ("done", "2026-12-31", "1-7 (7 of 10)", 0))
        self.assertEqual(self.read("resume")["no_digest"], ["baseline"])
        self.assertEqual(self.read("next")["gates"], [{"gate": "G0", "opens_by": "maintainer"}])
        self.human("G0", "--date", "2026-12-31")
        self.assertIn("rules", self.read("next")["start"])
        self.assertEqual(json.loads(hand.read_text()), HAND_KEPT)

    def test_import_of_later_entries(self):
        (self.work / "charter.json").write_text(json.dumps(STEPWISE))
        hand = self.work / "by-hand.json"
        self.cli("lock", "take")
        doc = copy.deepcopy(HAND_KEPT)
        doc["tasks"]["G0"] = {"status": "done"}
        doc["tasks"]["rules"] = {"status": "running", "branch": "b"}
        for bad in ({"base": "b" * 40}, {"tasks": {"nonsense": {"status": "done"}}},
                    {"tasks": {"rules": {"status": "nearly"}}}):
            hand.write_text(json.dumps({**doc, **bad}))
            self.cli("init", "--from", hand, code=2)
        hand.write_text(json.dumps(doc))
        self.assertEqual(self.cli("init", "--from", hand)["gates_without_words"], ["G0"])
        self.human("G0")
        self.assertEqual([t["task"] for t in self.read("resume", code=3)["settle_first"]], ["rules"])
        self.cli("settle", "rules", "--as", "running", code=2)
        self.cli("settle", "rules", "--as", "running", "--limit-hours", 8)
        self.assertEqual(self.saved()["tasks"]["rules"]["attempt"], 1)
        self.assertEqual(self.saved()["tasks"]["rules"]["start"], self.clock)
        self.assertEqual(self.saved()["tasks"]["rules"]["imported"], {"branch": "b"})

    def test_summary_and_progress(self):
        self.begin(evaluation_level="development")
        self.walk(until="rules")
        self.start("rules")
        self.cli("fail", "rules", "--cause", "a | b\nc", "--ask", "what now?")
        self.cli("progress")
        out = self.work / "STATE.md"
        self.cli("summary", "--out", out, owner="lead-2", code=3)
        self.cli("summary", "--out", out)
        text = out.read_text()
        for part in ("| baseline | done | 1 |", "| decision | left out |", "| rules | blocked | 1 |", "a \\| b c",
                     "what now?", "## Progress", "Spent"):
            self.assertIn(part, text)
        self.assertNotIn(str(self.work), text)

    def test_a_broken_or_hand_kept_state_file_is_named(self):
        self.begin()
        for text in ("{", json.dumps(HAND_KEPT), "[]"):
            (self.work / "state.json").write_text(text)
            self.read("next", code=2)


if __name__ == "__main__":
    unittest.main()
