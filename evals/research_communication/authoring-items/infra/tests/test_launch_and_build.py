"""launch_trials.py and author_build.py: order, what is left, and what never leaves the private part. No model, no Slurm."""
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

INFRA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(INFRA))

import author_build as A  # noqa: E402
import check_run as R  # noqa: E402
import launch_trials as L  # noqa: E402
from e0.cli import cost_sum  # noqa: E402
from e0.common import InputError, digest_tree, sha256_file  # noqa: E402
from tests.fixtures import Tmp, write  # noqa: E402


def out(main, *argv):
    f = io.StringIO()
    with redirect_stdout(f):
        rc = main([str(x) for x in argv])
    return rc, f.getvalue()


class Launch(Tmp):
    def setUp(self):
        super().setUp()
        t = Path(self.tmp)
        order = [{"arm": "B", "case": "r1", "trial": 1}, {"arm": "A", "case": "r1", "trial": 1}, {"arm": "B", "case": "r2", "trial": 1}]
        write(t / "order.json", json.dumps({"order": order}))
        arms = {}
        for arm in "AB":
            write(t / f"{arm}.json", json.dumps({"held_out": True, "plan": [{"case": e["case"], "trial": 1} for e in sorted(order, key=lambda e: e["case"], reverse=True) if e["arm"] == arm]}))
            arms[arm] = {"script": "run_trials.py", "plan": str(t / f"{arm}.json"), "outputs": str(t / arm), "args": ["--network", "api-only"]}
        self.doc = {"order": str(t / "order.json"), "arms": arms}
        self.launch = write(t / "launch.json", json.dumps(self.doc)) or t / "launch.json"
        self.launch = t / "launch.json"

    def test_order_is_kept_and_maps_to_the_plans(self):
        self.assertEqual(L.reviews(self.doc), [{"arm": "B", "start": 1}, {"arm": "A", "start": 0}, {"arm": "B", "start": 0}])

    def test_other_reviews_in_the_order_are_refused(self):
        write(Path(self.tmp) / "order.json", json.dumps({"order": [{"arm": "B", "case": "r1", "trial": 1}]}))
        with self.assertRaises(InputError):
            L.reviews(self.doc)

    def test_first_alone_then_only_what_is_left(self):
        rc, s = out(L.main, "submit", "--launch", self.launch, "--step", "s1", "--wr", self.tmp, "--dry-run")
        self.assertEqual((rc, json.loads(s)["submitted"], json.loads(s)["first_alone"]), (0, 3, True))
        write(Path(self.tmp) / "B" / "r1__trial1" / "record.json", json.dumps({"status": "ok"}))
        write(Path(self.tmp) / "A" / "r1__trial1" / "record.json", json.dumps({"status": "interrupted", "interrupted": "limit"}))
        rc, s = out(L.main, "submit", "--launch", self.launch, "--step", "s2", "--wr", self.tmp, "--dry-run")
        self.assertEqual((json.loads(s)["submitted"], json.loads(s)["first_alone"]), (2, False))
        (Path(self.tmp) / "A" / "r1__trial1.interrupted-1").mkdir()
        rc, s = out(L.main, "status", "--launch", self.launch)
        self.assertEqual((rc, json.loads(s)["reviews"]), (3, {"B:ok": 1, "A:failed": 1, "B:left": 1}))
        self.assertNotIn("r1", s)


    def test_a_lost_job_is_an_interrupted_attempt_and_old_jobs_block(self):
        d = Path(self.tmp) / "B" / "r1__trial1"
        write(d / "stream.jsonl", "{}")
        rc, s = out(L.main, "submit", "--launch", self.launch, "--step", "s1", "--wr", self.tmp, "--dry-run")
        self.assertEqual((json.loads(s)["submitted"], json.loads(s)["lost_jobs"]), (3, 1))
        self.assertTrue(json.loads((d / "record.json").read_text())["interrupted"])
        write(Path(self.tmp) / "launch-jobs.txt", "77\n")
        with mock.patch.object(L.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="12\n77\n")):
            rc, s = out(L.main, "submit", "--launch", self.launch, "--step", "s2", "--wr", self.tmp)
        self.assertEqual((rc, "still run" in s), (2, True))


class Check(Tmp):
    """check_run.py: outputs tied to arm, list and frozen inputs."""

    def setUp(self):
        super().setUp()
        t = Path(self.tmp)
        write(t / "prompt.md", "p")
        self.rec = {"status": "ok", "commit": "c1", "model_requested": "m", "coordinator_prompt_sha256": sha256_file(t / "prompt.md")}
        write(t / "p.json", json.dumps({"held_out": True, "plan": [{"case": "r1", "trial": 1}]}))
        write(t / "launch.json", json.dumps({"order": None, "arms": {"B": {"script": "run_trials.py", "plan": str(t / "p.json"), "outputs": str(t / "B"),
                                                                              "args": ["--commit", "c1", "--model", "m", "--prompt", str(t / "prompt.md")]}}}))
        self.put()

    def put(self, **other):
        d = Path(self.tmp) / "B/r1__trial1"
        write(d / "record.json", json.dumps({**self.rec, **other}))
        digest_tree(d)

    def check(self, *extra):
        rc, s = out(R.main, "reviews", "--launch", Path(self.tmp) / "launch.json", "--list", Path(self.tmp) / "list", *extra)
        return rc, json.loads(s)

    def test_a_change_after_the_list_or_another_commit_is_found(self):
        self.assertEqual(self.check("--write")[0], 0)
        self.assertEqual(self.check()[0], 0)
        write(Path(self.tmp) / "B/r1__trial1/extra", "x")
        self.assertEqual(self.check()[1]["differences"], {"B: changed after its end": 1})
        (Path(self.tmp) / "B/r1__trial1/extra").unlink()
        self.put(commit="c2")
        self.assertEqual(self.check()[1]["differences"], {"B: other commit": 1, "reviews that differ from the list": 2})
        self.assertEqual(self.check("--write")[0], 2)

    def test_symlinks_are_checked_by_their_target(self):
        d = Path(self.tmp) / "B/r1__trial1"
        (d / "sub").mkdir()
        (d / "file-link").symlink_to("record.json")
        (d / "folder-link").symlink_to("sub")
        self.put()
        self.assertEqual(self.check("--write")[0], 0)
        self.assertEqual(self.check()[0], 0)
        for name, was in (("file-link", "record.json"), ("folder-link", "sub")):
            (d / name).unlink()
            (d / name).symlink_to("elsewhere")
            self.assertEqual(self.check()[1]["differences"], {"B: changed after its end": 1}, name)
            (d / name).unlink()
            (d / name).symlink_to(was)
        (d / "new-link").symlink_to("record.json")
        self.assertEqual(self.check()[1]["differences"], {"B: changed after its end": 1})

    def test_reviews_that_are_left_stop_it(self):
        (Path(self.tmp) / "B/r1__trial1/record.json").unlink()
        self.assertEqual(self.check("--write")[0], 3)

    def test_cost_counts_lost_lines_and_killed_sessions(self):
        self.put(facts={"cost_usd": 4.0})
        write(Path(self.tmp) / "B/r2__trial1/record.json", json.dumps({"model_session_started": True, "budget_usd": 15, "facts": {}}))
        write(Path(self.tmp) / "B/_costs.jsonl", '{"run_id": "a", "cost_usd": 4.0}\n{"run_id"')
        self.assertEqual(cost_sum(Path(self.tmp) / "B"), 19.0)


class Build(Tmp):
    def config(self, **k):
        c = json.loads((INFRA.parent / "manuscript-review-2" / "build.json").read_text(encoding="utf-8"))
        write(Path(self.tmp) / "cfg.json", json.dumps({**c, **k}))
        return Path(self.tmp) / "cfg.json"

    def args(self, stage, **k):
        return [stage, "--config", self.config(**k), "--root", Path(self.tmp) / "author", "--work", Path(self.tmp) / "work", "--wr", self.tmp, "--local"]

    def test_unknown_field_is_refused(self):
        self.assertEqual(out(A.main, *self.args("er2-draft", surprise=1))[0], 2)

    def test_seed_and_step_output_stay_private(self):
        seen = []

        def talk(argv):
            seen.append(argv)
            print("paper 2607.00001 changed")
            return 0
        with mock.patch.object(A.Build, "jobs", lambda self, name, script, args, *r: seen.append([name, *map(str, args)])), \
                mock.patch.object(A.E, "main", side_effect=lambda argv: talk(argv) if argv[0] != "merge-vet" else 1):
            rc, s = out(A.main, *self.args("er2-draft"))
        self.assertEqual(rc, 1)
        w = Path(self.tmp) / "work" / "er2"
        seed = json.loads((w / "secret.json").read_text())["seed"]
        self.assertEqual((len(seed), (w / "secret.json").stat().st_mode & 0o777), (64, 0o600))
        self.assertNotIn(seed, s)
        self.assertNotIn("2607", s)
        self.assertIn("2607.00001", (w / "log.txt").read_text())
        self.assertFalse(any(seed in x for call in seen if call[0] in ("fetch", "latex-vet") for x in call))
        self.assertTrue((w / "done" / "latex-propose").exists())  # a rerun starts after it
        self.assertFalse((w / "done" / "latex-merge").exists())

    def test_final_stage_needs_the_draft(self):
        self.assertEqual(out(A.main, *self.args("er2-final"))[0], 2)
        self.assertEqual(out(A.main, *self.args("g4-final"))[0], 2)

    def test_a_confirmed_mistake_stops_the_statistics_suite(self):
        w, ev = Path(self.tmp) / "work" / "g4", Path(self.tmp) / "author" / "statistics-multi-step-g4"
        write(w / "done" / "sheets", "")
        write(ev / "private" / "audit" / "index.json", json.dumps([{"sheet": "01-control.txt", "kind": "control", "case": "q1", "candidate": "q1-a1"}]))
        write(ev / "private" / "audit" / "01-control.txt", "ANSWER: yes\n")
        rc, s = out(A.main, *self.args("g4-final"))
        self.assertEqual(rc, 1)
        self.assertIn("cannot be used", s)
        self.assertEqual(out(A.main, *self.args("g4-final"), "--discard")[0], 0)
        self.assertFalse(ev.exists())


if __name__ == "__main__":
    unittest.main()
