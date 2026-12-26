"""EV8: the statistics-review adapter on a dummy instance, and its grading steps on the committed G2 records."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.fixtures import INFRA, Tmp, make_fake_claude, needs_bwrap, write

sys.path.insert(0, str(INFRA))

import stats_review  # noqa: E402
from e0.common import python_prefix  # noqa: E402

REPO = INFRA.parents[3]
DEV = REPO / "plugins/hep-research/docs/dev/hep-review"
G2 = DEV / "pilot/g2"


@needs_bwrap
class Run(Tmp):
    def test_one_trial_from_prepare_to_a_scored_result(self):
        gen = subprocess.run([sys.executable, "-B", str(DEV / "pilot/make_pilot_instances.py"), "--seed", "dummy", "--out", str(self.tmp / "g"), "--per-type", "1"], capture_output=True)
        self.assertEqual(gen.returncode, 0)
        gold = {p.stem: json.loads(p.read_text()) for p in (self.tmp / "g/expected").glob("*.json")}
        ctrl = next(k for k, v in gold.items() if v["type"] == "C02")
        plan = write(self.tmp / "plan.json", json.dumps({"plan": [{"case": ctrl, "trial": 1}, {"case": ctrl, "trial": 2}]}))
        common = ("--suite", "g2", "--repo", REPO, "--commit", "HEAD")
        stores = tempfile.TemporaryDirectory(dir="/var/tmp")
        self.addCleanup(stores.cleanup)
        code, doc, p = self.run_cli("stats_review.py", "run", *common, "--plan", plan, "--instances", self.tmp / "g/instances", "--outputs", self.tmp / "o", "--count", 1,
                                    "--model", "m", "--store-root", stores.name, "--wr", self.wr, "--work-root", self.work, "--claude-bin", make_fake_claude(self.tmp),
                                    "--interp-prefix", python_prefix(), "--credential", "none", "--network", "api-only")
        rec = json.loads((self.tmp / f"o/{ctrl}__trial1/record.json").read_text())
        self.assertEqual((code, rec["review"]["state"]), (0, "completed"), (rec.get("after_error"), p.stdout[-600:]))
        self.assertEqual((rec["review"]["fidelity"], rec["review"]["tier"], rec["review"]["agent_calls"]), ("digest-bound", "R2", 1))
        self.assertEqual(list(Path(stores.name).iterdir()), [])  # the store is gone, its export kept
        self.assertTrue(list((self.tmp / f"o/{ctrl}__trial1/review-run/exports").glob("s1-*.json")))
        self.assertIn("toolu_fake1", (self.tmp / f"o/{ctrl}__trial1/review-run/dispatch.txt").read_text())
        code, doc, _ = self.run_cli("stats_review.py", "collect", "--plan", plan, "--outputs", self.tmp / "o", "--run", self.tmp / "r")
        self.assertEqual((code, doc["not_run"]), (3, [f"{ctrl}-t2"]))
        write(self.tmp / "s/grades-by-trial.json", "{}")
        code, _, p = self.run_cli("stats_review.py", "score", *common, "--run", self.tmp / "r", "--gold", self.tmp / "g/expected", "--out", self.tmp / "s")
        rows = json.loads((self.tmp / "s/score.json").read_text())["rows"]
        self.assertEqual({k: v["success"] for k, v in rows.items()}, {f"{ctrl}-t1": True, f"{ctrl}-t2": False})


@needs_bwrap
class NoResponse(Tmp):
    def test_an_unanswered_api_call_is_rerun_once_only_with_the_option(self):
        gen = subprocess.run([sys.executable, "-B", str(DEV / "pilot/make_pilot_instances.py"), "--seed", "dummy", "--out", str(self.tmp / "g"), "--per-type", "1"], capture_output=True)
        self.assertEqual(gen.returncode, 0)
        case = sorted(p.stem for p in (self.tmp / "g/expected").glob("*.json"))[0]
        plan = write(self.tmp / "plan.json", json.dumps({"plan": [{"case": case, "trial": 1}]}))
        prompt = write(self.tmp / "stall.md", "FAKE:stall-mid @PACKET@")
        stores = tempfile.TemporaryDirectory(dir="/var/tmp")
        self.addCleanup(stores.cleanup)

        def run(out, *extra):
            code, doc, _ = self.run_cli("stats_review.py", "run", "--suite", "g2", "--repo", REPO, "--commit", "HEAD", "--plan", plan, "--instances", self.tmp / "g/instances", "--outputs", self.tmp / out,
                                        "--model", "m", "--prompt", prompt, "--store-root", stores.name, "--wr", self.wr, "--work-root", self.work, "--claude-bin", make_fake_claude(self.tmp),
                                        "--interp-prefix", python_prefix(), "--credential", "none", "--network", "api-only", *extra)
            return code, doc["runs"][0]["status"]
        self.assertEqual(run("o1"), (1, "error"))
        self.assertEqual([run("o2", "--rerun-no-response") for _ in range(3)], [(3, "interrupted"), (3, "interrupted"), (3, "blocked")])
        self.assertTrue((self.tmp / f"o2/{case}__trial1.interrupted-1/record.json").exists())


class Prefix(Tmp):
    def test_every_driver_gets_the_prefix_of_its_evaluation(self):
        gen = subprocess.run([sys.executable, "-B", str(DEV / "pilot/make_pilot_instances.py"), "--seed", "p", "--out", str(self.tmp / "g"), "--per-type", "1"], capture_output=True)
        self.assertEqual(gen.returncode, 0)
        _, tree = stats_review.driver_tree(REPO, "HEAD", self.tmp / "snap")
        for suite, (_, prefix) in stats_review.SUITES.items():
            run = self.tmp / suite
            run.mkdir()
            stats_review.drive(tree, suite, "prepare", "--instances", self.tmp / "g/instances", "--run", run, "--store", run / "store", "--trials", 1)
            self.assertEqual({t["context"].split("-")[0] for t in json.loads((run / "trials.json").read_text())}, {prefix}, suite)


class Grading(Tmp):
    def grader(self, slot, flip=(), bad_cal=False, only=None):
        labels = {k: {"grade": v} for k, v in json.loads((G2 / "calibration-labels.json").read_text()).items() if k[0] != "_"}
        if bad_cal:
            labels["K1"] = {"grade": "reject"}
        keys = only or json.loads((self.tmp / "s/items-key.json").read_text())
        write(self.tmp / f"gr/{slot}/out/calibration.json", json.dumps(labels))
        write(self.tmp / f"gr/{slot}/out/scoring.json", json.dumps({k: {"grade": "reject" if k in flip else "accept"} for k in keys}))

    def combine(self):
        return self.run_cli("stats_review.py", "combine", "--out", self.tmp / "s", "--runs", self.tmp / "gr", "--calibration", G2)

    def test_committed_g2_records_give_the_committed_score(self):
        (self.tmp / "r").mkdir()
        write(self.tmp / "r/results.json", (G2 / "results.json").read_text())
        common = ("--suite", "g2", "--repo", REPO, "--commit", "HEAD", "--run", self.tmp / "r", "--gold", G2 / "expected", "--out", self.tmp / "s")
        code, doc, _ = self.run_cli("stats_review.py", "items", *common, "--calibration", G2)
        self.assertEqual((code, doc["items"]), (0, 12))  # the 12 defect trials the original graders judged
        self.grader("g1")
        self.grader("g2", flip=("D003",))
        code, doc, _ = self.combine()
        self.assertEqual((code, doc["status"], doc["open"]), (3, "needs-third", 1))
        self.assertEqual([x["item"] for x in json.loads((self.tmp / "s/items-third.json").read_text())], ["D003"])
        self.grader("g3", only=["D003"])
        self.assertEqual(self.combine()[0], 0)
        self.assertEqual(self.run_cli("stats_review.py", "score", *common)[0], 0)
        got, want = (json.loads(p.read_text()) for p in (self.tmp / "s/score.json", G2 / "score.json"))
        for k in ("task_level", "known_defect_level", "engineering_gate", "scientific_gate", "per_type_instances"):
            self.assertEqual(got[k], want[k], k)

        # D003 was decided by the third grader, so it counts for two of three and not for both sonnet graders
        rec = {"commits": [{"objects": [{"record_kind": "record", "answers": [{"reasoning": "ok\n[query: material] which level?\n[observation] fine"}]}]}]}
        ctrl = next(t for t, r in got["rows"].items() if r["type"] == "C02")
        case, k = ctrl.rsplit("-t", 1)
        write(self.tmp / f"o/{case}__trial{k}/review-run/exports/s1-x.json", json.dumps(rec))
        code, doc, p = self.run_cli("stats_review.py", "extra", "--out", self.tmp / "s", "--runs", self.tmp / "gr", "--outputs", self.tmp / "o")
        self.assertEqual((code, doc["two_of_three"], doc["both_sonnet"], doc["with_a_material_query"]), (0, {"k": 12, "n": 12}, {"k": 11, "n": 12}, 1), p.stderr[-500:])
        self.assertIsNotNone(json.loads((self.tmp / "s/extra.json").read_text())["both_sonnet"]["over_instances"]["low"])

    def test_a_grader_that_misses_a_label_fails(self):
        write(self.tmp / "s/items-key.json", json.dumps({"D001": {"kind": "defect", "trial": "x-t1", "defect_id": "D1"}}))
        self.grader("g1")
        self.grader("g2", bad_cal=True)
        code, doc, _ = self.combine()
        self.assertEqual((code, doc["status"]), (1, "calibration-failed"))
        self.assertLess(max(doc["constant_answer_scores"].values()), 1.0)
