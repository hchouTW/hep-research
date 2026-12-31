"""Lane G: search_hyperparameters.py. Oracles: a stub objective with a known optimum, explicit sums over pairs of events, the
numbers that train_bdt.py itself reports, and searches in which nothing can be gained. All inputs are SYNTHETIC. The toy
studies (selection effect, verdict rates) are too long for a test; their script is kept with the development records."""
import contextlib
import importlib.util
import io
import itertools
import json
import math
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "scripts"))
from core.stats import _caps  # noqa: E402,F401  (the plugin root is importable)
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402
import search_hyperparameters as tool  # noqa: E402
import fold_rules  # noqa: E402
try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

SCRIPT = ROOT / "skills" / "hep-ml" / "scripts" / "search_hyperparameters.py"
HAS_XGBOOST, HAS_TORCH = (importlib.util.find_spec(name) is not None for name in ("xgboost", "torch"))
# best point width 3, depth 5, rate 0.1; a larger budget raises every point by the same amount
STUB = """
import json, os, sys, time
p, budget = json.load(open(sys.argv[1])), float(sys.argv[2] or 9)
time.sleep(float(os.environ.get("STUB_SLEEP", "0")))
if p["width"] == p.get("broken"):
    sys.exit("this width does not work")
if p["width"] == p.get("endless"):
    time.sleep(60)
if p["width"] == p.get("undefined"):
    print("nan")
elif p["width"] == p.get("wordy"):
    print("value 3")
else:
    print(1.0 - abs(p["width"] - 3) / 10 - abs(p["depth"] - 5) / 20 - abs(p["rate"] - 0.1) - 0.5 / budget)
"""
GRID = {"width": [1, 3, 9], "depth": [2, 5, 6], "rate": [0.01, 0.1, 0.4]}


class Workspace(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="search"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def call(self, *arguments, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                found = tool.main([str(a) for a in arguments])
            except SystemExit as exc:
                found = exc.code
        report = json.loads(out.getvalue())
        if code is not None:  # None: the verdict of a small sample is not the point of the test
            self.assertEqual(found, code, report)
        return report

    def configuration(self, config, name="config.json"):
        path = self.folder / name
        path.write_text(json.dumps(config))
        return path

    def planned(self, config, out="out", **options):
        """Plan a search; the path of its manifest."""
        self.call("plan", "--config", self.configuration(config), "--out-dir", self.folder / out, **options)
        return self.folder / out / "search.json"

    def stub(self, **changed):
        (self.folder / "stub.py").write_text(STUB)
        return {"trainer": "none", "method": "grid", "objective": "command", "direction": "maximize", "ranges": GRID,
                "command": f"{shlex.quote(sys.executable)} stub.py {{params}} '{{budget}}'", **changed}

    def halving(self, **changed):
        return self.stub(method="halving", halving={"min_budget": 1, "max_budget": 9, "candidates": "grid"}, **changed)

    def events(self, name="events.npz", groups=100, first_group=0, seed=3, per_group=3, product=True, **extra):
        """Rows in groups. The label follows the product of a and b (a tree of depth 1 cannot see it), or a alone."""
        rng = np.random.default_rng(seed)
        rows = groups * per_group
        a, b, c = rng.normal(size=(3, rows))
        y = ((a * b if product else a) + 0.4 * rng.normal(size=rows) > 0).astype(int)
        table = {"a": a, "b": b, "c": c, "kind": y, "weight": np.where(rng.random(rows) < 0.15, -1.0, 1.0),
                 "run": first_group + np.repeat(np.arange(groups), per_group), "event": np.arange(rows) + 1000 * first_group, **extra}
        np.savez(self.folder / name, **table)
        return table

    def bdt(self, **changed):
        return {"trainer": "train_bdt", "events": "events.npz", "features": ["a", "b", "c"], "label": "kind", "weight": "weight",
                "group": "run", "id": "event", "folds": 2, "method": "grid", "objective": "auc", "ranges": {"max_depth": [1, 3]},
                "fixed": {"n_estimators": 10}, "trainer_options": {"negative_weights": "abs-train-signed-eval"},
                "reference": {"max_depth": 1}, "confirm": {"replicas": 2, "smallest_effect": 0.01}, **changed}


class SearchWithAStub(Workspace):
    """Trainer none: the search itself, without a backend."""

    def test_halving_finds_the_optimum_with_a_third_of_the_budget(self):
        manifest = self.planned(self.halving())
        self.call("run", "--manifest", manifest, "--jobs", 4)
        report = self.call("collect", "--manifest", manifest)
        self.assertEqual(report["searches"]["all"]["winner"]["params"], {"width": 3, "depth": 5, "rate": 0.1})
        self.assertEqual([(r["points"], r["budget"]) for r in report["rounds"]], [(27, 1), (9, 3), (3, 9)])
        spent = sum(t["budget"] for t in report["trials"])
        self.assertEqual((spent, report["budget"]["planned"], report["budget"]["every_point_at_full_budget"]), (81, 81, 243))
        self.assertLessEqual(report["budget"]["fraction"], 0.5)
        self.assertEqual(report["counts"], {"planned": 39, "ok": 39, "failed": 0, "timed-out": 0, "missing": 0, "eliminated": 24})
        self.assertIn("optimization-biased", report["status_labels"])
        full = self.planned(self.stub(), out="grid")
        self.call("run", "--manifest", full, "--jobs", 4)
        self.assertEqual(self.call("collect", "--manifest", full)["searches"]["all"]["winner"]["params"], {"width": 3, "depth": 5, "rate": 0.1})

    def test_winner_comes_from_the_last_round_and_minimize_turns_the_order(self):
        """With the budget taking away from the value, every early value is larger than the late ones."""
        manifest = self.planned(self.halving(command=self.stub()["command"].replace("'{budget}'", "'-{budget}'")))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        report = self.call("collect", "--manifest", manifest)
        self.assertEqual((report["searches"]["all"]["winner"]["id"][:6], report["searches"]["all"]["winner"]["params"]["width"]), ("all-r2", 3))
        self.assertGreater(max(t["objective"] for t in report["trials"]), report["searches"]["all"]["winner"]["objective"])
        lowest = self.planned(self.halving(direction="minimize"), out="lowest")
        self.call("run", "--manifest", lowest, "--jobs", 4)
        found = self.call("collect", "--manifest", lowest)["searches"]["all"]
        self.assertEqual(found["winner"]["params"], {"width": 9, "depth": 2, "rate": 0.4})
        self.assertEqual(found["at_the_edge_of_its_range"], ["depth", "rate", "width"])

    def test_failed_trials_are_recorded_counted_and_never_promoted(self):
        config = self.halving(fixed={"broken": 3, "undefined": 1})
        manifest = self.planned(config)
        self.call("run", "--manifest", manifest, "--jobs", 4)
        report = self.call("collect", "--manifest", manifest)
        self.assertEqual((report["counts"]["failed"], report["counts"]["ok"]), (18, 9 + 9 + 3))
        self.assertEqual(len(report["failures"]), 18)
        reasons = {f["reason"] for f in report["failures"]}
        self.assertEqual(reasons, {"the command ended with exit code 1: this width does not work", "the objective is nan, not a finite number"})
        self.assertTrue(all(t["params"]["width"] == 9 for t in report["trials"] if t["round"] > 0))
        self.assertEqual(self.call("run", "--manifest", manifest)["trials_run_now"], 0)
        self.assertIn("already planned", self.call("run", "--manifest", manifest, "--retry-failed", code=2)["error"])

    def test_timeout_and_text_instead_of_a_number(self):
        manifest = self.planned(self.stub(ranges={"width": [1, 3, 9], "depth": [5], "rate": [0.1]}, trial_timeout_s=1.5,
                                          fixed={"endless": 1, "wordy": 9}))
        started = time.monotonic()
        self.assertEqual(self.call("run", "--manifest", manifest, "--jobs", 3)["counts"]["timed-out"], 1)
        self.assertLess(time.monotonic() - started, 30)
        report = self.call("collect", "--manifest", manifest)
        self.assertEqual({t["params"]["width"]: t["status"] for t in report["trials"]}, {1: "timed-out", 3: "ok", 9: "failed"})
        self.assertIn("must print one number", report["failures"][1]["reason"])
        self.assertEqual(self.call("run", "--manifest", manifest, "--retry-failed", "--jobs", 2)["trials_run_now"], 2)

    def test_no_successful_trial_is_a_failed_search(self):
        manifest = self.planned(self.stub(command=f"{shlex.quote(sys.executable)} -c 'raise SystemExit(4)'"))
        self.assertEqual(self.call("run", "--manifest", manifest, "--jobs", 4, code=1)["counts"]["failed"], 27)
        self.assertEqual(self.call("collect", "--manifest", manifest, code=1)["status"], "failed")

    def test_killed_and_resumed_gives_the_same_table(self):
        manifest = self.planned(self.halving())
        self.call("run", "--manifest", manifest, "--jobs", 4)
        whole = self.call("collect", "--manifest", manifest)
        shutil.move(self.folder / "out", self.folder / "first")
        self.planned(self.halving())
        search_run = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "run", "--manifest", str(manifest), "--jobs", "2"],
                                      env={**os.environ, "STUB_SLEEP": "0.2"}, stdout=subprocess.DEVNULL, start_new_session=True)
        deadline = time.monotonic() + 60
        while len(list((self.folder / "out").glob("trials/all-*.json"))) < 5 and time.monotonic() < deadline:
            time.sleep(0.02)
        os.killpg(search_run.pid, signal.SIGKILL)
        search_run.wait(timeout=60)
        before = len(list((self.folder / "out").glob("trials/all-*.json")))  # not .part-*.json, a record that was not finished
        self.assertTrue(5 <= before < 39, before)
        self.assertEqual(self.call("collect", "--manifest", manifest, code=3)["counts"]["missing"], 27 - before)
        self.assertEqual(self.call("run", "--manifest", manifest, "--jobs", 4)["trials_run_now"], 39 - before)
        self.assertEqual(self.call("collect", "--manifest", manifest), whole)

    def test_missing_trials_are_named_until_they_are_declared_failed(self):
        manifest = self.planned(self.halving())
        self.call("run", "--manifest", manifest, "--round", 0, "--jobs", 4)
        report = self.call("collect", "--manifest", manifest, code=3)
        self.assertEqual((report["counts"]["missing"], report["next_step"]), (0, "plan --round 1"))
        (self.folder / "out" / "trials" / "all-r0-p00004.json").unlink()
        report = self.call("collect", "--manifest", manifest, code=3)
        self.assertEqual(report["missing"], ["all-r0-p00004"])
        self.assertEqual(self.call("plan", "--config", self.folder / "config.json", "--out-dir", self.folder / "out", "--round", 1,
                                   code=3)["missing"], ["all-r0-p00004"])
        report = self.call("collect", "--manifest", manifest, "--missing-as-failed", code=3)
        self.assertEqual((report["counts"]["failed"], report["counts"]["missing"]), (1, 0))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        self.assertEqual(self.call("collect", "--manifest", manifest)["counts"]["failed"], 1)

    def test_damaged_files_are_refused(self):
        manifest = self.planned(self.stub(ranges={"width": [1, 3], "depth": [5], "rate": [0.1]}))
        self.call("run", "--manifest", manifest)
        path = self.folder / "out" / "trials" / "all-r0-p00001.json"
        good = json.loads(path.read_text())
        for damage in ("", "[]", "{", '{"objective": NaN}', json.dumps({**good, "params": {"width": 1}}), json.dumps({**good, "objective": None}),
                       json.dumps({**good, "plan": "sha256:0"}), json.dumps({**good, "status": "fine"}), json.dumps({**good, "objective": "1"})):
            path.write_text(damage)
            with self.subTest(damage=damage[:40]):
                self.assertIn("all-r0-p00001", self.call("collect", "--manifest", manifest, code=2)["error"])
        path.write_text(json.dumps(good))
        document = json.loads(manifest.read_text())
        for damage in ([], {}, {**document, "format": "other"}, {**document, "config": {**document["config"], "seed": 5}}):
            manifest.write_text(json.dumps(damage))
            self.call("run", "--manifest", manifest, code=2)

    def test_another_configuration_does_not_take_over_a_folder(self):
        self.planned(self.stub())
        self.planned(self.stub())
        error = self.call("plan", "--config", self.configuration(self.stub(seed=1)), "--out-dir", self.folder / "out", code=2)["error"]
        self.assertIn("another configuration", error)

    def test_random_points_follow_the_ranges_and_do_not_move_when_trials_are_added(self):
        ranges = {"width": {"kind": "integer", "low": 2, "high": 4}, "depth": {"kind": "linear", "low": -1.0, "high": 1.0},
                  "rate": {"kind": "log", "low": 1e-4, "high": 1.0}, "pool": ["sum", "mean", None]}
        cfg = {"ranges": {k: tool.check_range(k, r) for k, r in sorted(ranges.items())}, "method": "random", "trials": 3000, "seed": 7}
        points = tool.candidates_of(cfg)
        self.assertEqual(tool.candidates_of({**cfg, "trials": 10}), points[:10])
        self.assertNotEqual(tool.candidates_of({**cfg, "trials": 10, "seed": 8}), points[:10])
        for value in (2, 3, 4):  # each a third: 1000 expected, standard deviation 26
            self.assertLess(abs(sum(p["width"] == value for p in points) - 1000), 5 * 26)
        self.assertLess(abs(sum(p["rate"] < 1e-2 for p in points) - 1500), 5 * 27.4)
        self.assertLess(abs(sum(p["depth"] for p in points) / 3000), 5 * 0.5774 / math.sqrt(3000))
        self.assertTrue(all(isinstance(p["width"], int) and -1 <= p["depth"] <= 1 and 1e-4 <= p["rate"] <= 1 for p in points))
        self.assertEqual({p["pool"] for p in points}, {"sum", "mean", None})

    def test_confirm_without_events_is_incomplete(self):
        manifest = self.planned(self.stub(ranges={"width": [1, 3], "depth": [5], "rate": [0.1]}))
        self.assertEqual(self.call("confirm", "--manifest", manifest, code=3)["verdict"], "inconclusive")
        self.call("run", "--manifest", manifest)
        report = self.call("confirm", "--manifest", manifest, code=3)
        self.assertEqual((report["status"], report["verdict"]), ("incomplete", "inconclusive"))
        self.assertIn("optimization-biased", report["status_labels"])
        self.assertIn("no events are left", report["reason"])

    def test_signals_end_the_trainings_and_leave_no_record(self):
        for number in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(signal=number.name):
                out = f"out{number}"
                manifest = self.planned(self.stub(ranges={"width": [1, 3, 9], "depth": [5], "rate": [0.1]}), out=out)
                (self.folder / "stub.py").write_text("import os, time\nopen(f'started-{os.getpid()}', 'w').close()\ntime.sleep(40)\n")
                search_run = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "run", "--manifest", str(manifest), "--jobs", "2"],
                                              stdout=subprocess.PIPE, text=True)
                deadline = time.monotonic() + 60
                while len(started := list(self.folder.glob("started-*"))) < 2 and time.monotonic() < deadline:
                    time.sleep(0.05)
                search_run.send_signal(number)
                report = json.loads(search_run.communicate(timeout=10)[0])
                self.assertEqual((search_run.returncode, report["status"]), (3, "incomplete"))
                self.assertIn(number.name, report["reason"])
                for path in started:
                    with self.assertRaises(ProcessLookupError):
                        os.kill(int(path.name.split("-")[1]), 0)
                    path.unlink()
                self.assertEqual(list((self.folder / out).glob("trials/*")), [])
                self.assertEqual(list(self.folder.glob("started-*")), [])  # the third trial was never started
                (self.folder / "stub.py").write_text(STUB)
                self.assertEqual(self.call("run", "--manifest", manifest)["counts"]["ok"], 3)

    def test_the_beginning_of_an_option_is_refused(self):
        for given in ({"ranges": {"see": [1, 2]}}, {"ranges": {"drop": [0.1, 0.2]}}, {"trainer_options": {"output_di": "elsewhere"}},
                      {"fixed": {"conf": "x"}}, {"reference": {"hidden": 8}}):
            with self.subTest(given=given):
                config = {"trainer": "train_classifier", "events": "e.csv", "features": ["a"], "label": "y", "group": "g", "folds": 2,
                          "method": "grid", "objective": "auc", "ranges": {"lr": [0.1, 0.2]}, **given}
                error = self.call("plan", "--config", self.configuration(config), "--out-dir", self.folder / "o", code=2)["error"]
                self.assertIn("beginning of", error)
        tool.check_full_names("fixed", {"lr": 0.1, "weight-decay": 0.0, "hidden_dim": 8, "loss": "mse", "model": "mlp"})

    def test_bad_configurations_are_refused(self):
        table = {**self.bdt(), "events": "events.csv"}
        (self.folder / "events.csv").write_text("a,b,c,kind,weight,run,event\n1,2,3,1,1,1,1\n")
        bad = [
            [], {}, {**self.stub(), "extra": 1}, self.stub(trainer="other"), self.stub(ranges={}), self.stub(ranges={"width": []}),
            self.stub(ranges={"width": [1, 1]}), self.stub(ranges={"width": [[1]]}), self.stub(ranges={"width": 3}),
            self.stub(ranges={"width": {"kind": "linear", "low": 0, "high": 1}}), self.stub(ranges={"a b": [1]}),
            self.stub(method="random"), self.stub(method="random", trials=0), self.stub(method="random", trials=True), self.stub(trials=3),
            self.stub(method="random", trials=2, ranges={"width": {"kind": "log", "low": 0, "high": 1}}),
            self.stub(method="random", trials=2, ranges={"width": {"kind": "integer", "low": 0.5, "high": 3}}),
            self.stub(method="random", trials=2, ranges={"width": {"kind": "linear", "low": 2, "high": 1}}),
            self.stub(method="halving"), self.stub(halving={}), self.stub(method="halving", halving={"min_budget": 5, "max_budget": 9}),
            self.halving(fixed={"budget": 3}), self.stub(fixed={"width": 1}), self.stub(direction=None), self.stub(direction="up"),
            self.stub(command="x {scores}"), self.stub(command="x '"), self.stub(command=""), self.stub(command="x {params!r}"),
            self.stub(objective="auc"), self.stub(nested=True), self.stub(seed=-1), self.stub(seed=2 ** 31), self.stub(trial_timeout_s=0),
            {**table, "folds": 1}, {**table, "features": []}, {**table, "features": ["a", "a"]}, {**table, "features": ["a", "run"]},
            {**table, "group": []}, {**table, "objective": "rmse", "task": "classification"}, {**table, "direction": "minimize"},
            {**table, "outer_folds": 3}, {**table, "nested": 1}, {**table, "trainer_options": {}},
            {**table, "trainer_options": {"negative_weights": "drop", "folds": 3}}, {**table, "confirm": {"replicas": 1}},
            {**table, "confirm": {"vary": "all"}}, {**table, "confirm": {"level": 95}}, {**table, "confirm": {"smallest_effect": 0}},
            {**table, "asimov_min_background_neff": 5}, {**table, "events": "absent.csv"}, {**table, "events": 3}, {**table, "label": "absent"},
            {**table, "split_manifest": "absent.json"}, table]
        for i, config in enumerate(bad):
            with self.subTest(config=str(config)[:200], number=i):
                report = self.call("plan", "--config", self.configuration(config), "--out-dir", self.folder / f"bad{i}", code=2)
                self.assertEqual(report["status"], "rejected")
                self.assertFalse((self.folder / f"bad{i}" / "search.json").exists())
        (self.folder / "events.csv").write_text("a,b,c,kind,weight,run,event\n" + "".join(f"{i},2,3,{'s' if i % 2 else 'b'},1,{i},{i}\n" for i in range(40)))
        report = self.call("plan", "--config", self.configuration(table), "--out-dir", self.folder / "bad", code=2)
        self.assertIn("no event has the signal_label 1", report["error"])
        self.call("plan", "--config", self.configuration({**table, "signal_label": "s"}), "--out-dir", self.folder / "texts")
        texts = self.folder / "events.csv"
        for other in ("S", "b"):  # a signal in capitals stays background, with a warning
            texts.write_text(texts.read_text().replace(",s,1,1,1\n", f",{other},1,1,1\n").replace(",S,1,1,1\n", f",{other},1,1,1\n"))
            report = self.call("plan", "--config", self.configuration({**table, "signal_label": "s"}), "--out-dir", self.folder / f"capital{other}")
            named = [w for w in report["warnings"] if "events.csv: 1 event(s) count as background" in w and "'S'" in w]
            self.assertEqual(len(named), 1 if other == "S" else 0, report["warnings"])
        for last, code, words in (("1", 0, "^$"), ("", 2, "1 event.s. have an empty label, first in row 40 "), ("nan", 2, "first in row 40 ")):
            kinds = ["0", "1", "01", "1.0"] * 9 + ["0", "1", "0", last]  # numbers of one value are one class, as in train_bdt.py
            (self.folder / "events.csv").write_text("a,b,c,kind,weight,run,event\n" + "".join(f"{i},2,3,{kind},1,{i},{i}\n" for i, kind in enumerate(kinds)))
            report = self.call("plan", "--config", self.configuration({**table, "signal_label": "1.0"}), "--out-dir", self.folder / f"labels{last}", code=code)
            self.assertRegex(report.get("error") or "", words)
            self.assertEqual([w for w in report.get("warnings", []) if "events.csv: 3 ways to write the label" in w and "'01', '1', '1.0'" in w] != [], code == 0)
        for text in ("", "{", '{"seed": NaN}', '{"seed": 1, "seed": 2}'):
            (self.folder / "config.json").write_text(text)
            self.call("plan", "--config", self.folder / "config.json", "--out-dir", self.folder / "bad", code=2)
        self.call("plan", "--config", self.folder / "absent.json", "--out-dir", self.folder / "bad", code=2)
        manifest = self.planned(self.stub())
        for options in (["--jobs", 0], ["--round", 1], ["--start", 0], ["--round", 0, "--start", 0, "--stop", 28, "--out", self.folder / "x.json"],
                        ["--round", 0, "--start", 2, "--stop", 2, "--out", self.folder / "x.json"], ["--rou", 0]):
            with self.subTest(options=options):
                self.call("run", "--manifest", manifest, *options, code=2)


class BatchCampaign(Workspace):
    """The planned chunks through the fake scheduler of tests/adapters/batch_shims."""

    def test_chunks_and_local_run_give_the_same_table(self):
        from tests.adapters.batch_harness import Harness
        local = self.planned(self.halving(fixed={"broken": 9}), out="local")
        self.call("run", "--manifest", local, "--jobs", 4)
        expected = self.call("collect", "--manifest", local)
        self.assertEqual(expected["counts"]["failed"], 9)
        manifest = self.planned(self.halving(fixed={"broken": 9}))
        harness = Harness("slurm")
        self.addCleanup(harness.cleanup)
        for number, chunks in ((0, 7), (1, 3), (2, 1)):
            plan = self.call("plan", "--config", self.folder / "config.json", "--out-dir", self.folder / "out", "--round", number, "--chunk-size", 4)
            again = self.call("plan", "--config", self.folder / "config.json", "--out-dir", self.folder / "out", "--round", number)
            self.assertEqual(again["batch"], plan["batch"])  # the command of this campaign, not one with another chunk size
            harness.cfg["campaign_dir"] = f"campaign{number}"
            harness.write_config()
            code, report = harness.cli("plan", "--manifest", plan["batch"]["campaign_manifest"], "--cmd", plan["batch"]["worker_command"])
            self.assertEqual((code, report.get("chunks")), (0, chunks), report)
            self.assertEqual(harness.cli("submit", "--submit")[0], 0)
            code, report = harness.cli("status")
            self.assertEqual(code, 0, report)
            for path in (self.folder / "out" / "trials").glob(f"*-r{number}-*"):
                path.unlink()  # only the chunks hold the records now
            campaign = harness.dir / f"campaign{number}"
            report = self.call("collect", "--manifest", manifest, "--campaign", campaign, code=0 if number == 2 else 3)
            self.assertEqual(report["records_from_campaign"], [27, 9, 3][number])
            self.assertEqual(self.call("collect", "--manifest", manifest, "--campaign", campaign, code=0 if number == 2 else 3)
                             ["records_from_campaign"], 0)
        self.assertEqual(self.call("collect", "--manifest", manifest), expected)
        self.call("collect", "--manifest", local, "--campaign", harness.dir, code=2)
        chunk = next((campaign / "chunks").glob("*.json"))
        content = json.loads(chunk.read_text())
        content["result"]["trials"][0]["objective"] = 0.123
        chunk.write_text(json.dumps(content))
        self.assertIn("different results", self.call("collect", "--manifest", manifest, "--campaign", campaign, code=2)["error"])
        content["result"]["trials"].pop()
        chunk.write_text(json.dumps(content))
        self.call("collect", "--manifest", manifest, "--campaign", campaign, code=2)

    def test_a_success_replaces_a_recorded_failure(self):
        """A trial fails in a campaign and is retried here; then the campaign is collected again. The reverse as well."""
        from tests.adapters.batch_harness import Harness
        (self.folder / "once.py").write_text("import json, os, sys\np = json.load(open(sys.argv[1]))\n"
                                             "if p['width'] == 1 and not os.path.exists('repaired'):\n    sys.exit('disk full')\nprint(p['width'])\n")
        manifest = self.planned(self.stub(ranges={"width": [1, 2]}, command=f"{shlex.quote(sys.executable)} once.py {{params}}"))
        plan = self.call("plan", "--config", self.folder / "config.json", "--out-dir", self.folder / "out")
        harness = Harness("slurm")
        self.addCleanup(harness.cleanup)
        harness.cli("plan", "--manifest", plan["batch"]["campaign_manifest"], "--cmd", plan["batch"]["worker_command"])
        harness.cli("submit", "--submit")
        harness.cli("status")
        campaign = harness.dir / harness.cfg["campaign_dir"]
        self.assertEqual(self.call("collect", "--manifest", manifest, "--campaign", campaign)["counts"]["failed"], 1)
        (self.folder / "repaired").touch()
        self.assertEqual(self.call("run", "--manifest", manifest, "--retry-failed")["counts"]["failed"], 0)
        report = self.call("collect", "--manifest", manifest, "--campaign", campaign)
        self.assertEqual((report["counts"]["ok"], report["failures_replaced"]), (2, 0))
        (self.folder / "out" / "trials" / "all-r0-p00001.json").unlink()  # declared failed, then its chunk arrives
        self.assertEqual(self.call("collect", "--manifest", manifest, "--missing-as-failed")["counts"]["failed"], 1)
        report = self.call("collect", "--manifest", manifest, "--campaign", campaign)
        self.assertEqual((report["counts"]["ok"], report["failures_replaced"]), (2, 1))

    def test_a_chunk_lost_by_the_scheduler_is_missing(self):
        from tests.adapters.batch_harness import Harness
        manifest = self.planned(self.stub(ranges={"width": [1, 3], "depth": [5], "rate": [0.1]}))
        plan = self.call("plan", "--config", self.folder / "config.json", "--out-dir", self.folder / "out")
        harness = Harness("slurm")
        self.addCleanup(harness.cleanup)
        harness.cli("plan", "--manifest", plan["batch"]["campaign_manifest"], "--cmd", plan["batch"]["worker_command"])
        harness.set_faults({"c0001": [{"kind": "vanish"}]})
        harness.cli("submit", "--submit")
        harness.cli("status")
        report = self.call("collect", "--manifest", manifest, "--campaign", harness.cdir, code=3)
        self.assertEqual(report["missing"], ["all-r0-p00001"])


@unittest.skipUnless(np, "NumPy not installed")
class NumbersAndFolds(Workspace):
    def test_objectives_against_explicit_sums(self):
        rng = np.random.default_rng(5)
        y, w = rng.integers(0, 2, 300).astype(float), np.where(rng.random(300) < 0.2, -0.7, 1.3)
        s, fold = np.round(rng.normal(size=300) + 0.8 * y, 1), rng.integers(0, 3, 300)  # rounded: many ties
        s = s + 3.0 * fold  # the models of the folds have different offsets, so a pooled AUC is another number
        cfg = {"objective": "auc", "asimov_scale": 1.0, "asimov_min_background_neff": None, "command": None}

        def pairs(rows):
            up = [i for i in rows if y[i] == 1]
            down = [i for i in rows if y[i] == 0]
            total = sum(w[i] * w[j] * ((s[i] > s[j]) + 0.5 * (s[i] == s[j])) for i in up for j in down)
            return total / (sum(w[i] for i in up) * sum(w[j] for j in down))
        scores = {"y": y, "s": s, "w": w, "fold": fold}
        value, per_fold = tool.objective_of(cfg, None, scores, 3, {}, 0, None, None)
        expected = [pairs(np.flatnonzero(fold == k)) for k in range(3)]
        np.testing.assert_allclose(per_fold, expected, rtol=1e-9)
        self.assertAlmostEqual(value, sum(expected) / 3, delta=1e-9)
        self.assertGreater(abs(value - pairs(range(300))), 0.01)
        value, _ = tool.objective_of({**cfg, "objective": "rmse"}, None, scores, 3, {}, 0, None, None)
        self.assertAlmostEqual(value, math.sqrt(sum(w[i] * (s[i] - y[i]) ** 2 for i in range(300)) / sum(w)), delta=1e-9)

        def significance(cut):
            a, b = (sum(w[i] for i in range(300) if y[i] == c and s[i] >= cut) for c in (1, 0))
            return math.sqrt(2 * ((a + b) * math.log(1 + a / b) - a)) if a > 0 and b > 0 else 0.0
        tied = tool.best_asimov_cut(np.array([1.0, 1.0, 0.0, 0.0]), np.full(4, 0.7), np.ones(4), 1.0)  # one cut: s = 2, b = 2
        self.assertAlmostEqual(tied[0], math.sqrt(2 * (4 * math.log(2) - 2)), delta=1e-12)
        self.assertEqual(tied[1], 0.7)
        value, _ = tool.objective_of({**cfg, "objective": "asimov"}, None, scores, 3, {}, 0, None, None)
        self.assertAlmostEqual(value, max(significance(c) for c in set(s.tolist())), delta=1e-9)

    def samples(self, folder="out"):
        out = {}
        for path in sorted((self.folder / folder / "samples").glob("*.npz")):
            with np.load(path) as table:
                out[path.stem] = {k: table[k] for k in table.files}
        return out

    def test_groups_stay_together_and_unused_events_stay_out(self):
        table = self.events(groups=240)
        group_of = dict(zip(table["event"].astype(str).tolist(), table["run"].tolist()))
        self.planned(self.bdt(nested=True, outer_folds=3, folds=3))
        samples = self.samples()
        self.assertEqual(sorted(samples), ["all", "outer0", "outer1", "outer2"])
        unused = []
        for name, sample in samples.items():
            groups = np.array([group_of[i] for i in sample["hpsearch_id"].tolist()])
            fold, key = sample["hpsearch_key"] % 3, sample["hpsearch_key"]
            self.assertEqual(len(set(zip(groups.tolist(), fold.tolist()))), len(set(groups.tolist())), name)
            self.assertEqual(len(set(zip(groups.tolist(), key.tolist()))), len(set(groups.tolist())), name)
            self.assertEqual(len(set(key.tolist())), len(set(groups.tolist())), name)
            self.assertTrue(all(abs((fold == k).mean() - 1 / 3) < 0.15 for k in range(3)), name)  # independent of the outer folds
            if name != "all":
                left = set(range(240)) - set(groups.tolist())
                self.assertEqual(len(left) * 3 + len(groups), 720)
                unused.append(left)
        self.assertEqual(sorted(g for part in unused for g in part), list(range(240)))
        self.assertEqual(len(samples["all"]["hpsearch_id"]), 720)

    def test_row_order_and_single_precision_sentinels(self):
        table = self.events()
        table["a"][::7] = -999.9
        table["a"] = table["a"].astype(np.float32)
        np.savez(self.folder / "events.npz", **table)
        options = {"negative_weights": "drop", "missing_values": {"a": -999.9}}
        self.planned(self.bdt(trainer_options=options))
        first = self.samples()["all"]
        self.assertEqual(int((first["a"] == -999.9).sum()), len(table["a"][::7]))
        order = np.random.default_rng(1).permutation(len(table["a"]))
        np.savez(self.folder / "events.npz", **{k: v[order] for k, v in table.items()})
        self.planned(self.bdt(trainer_options=options), out="other")
        second = self.samples("other")["all"]
        for name in first:
            np.testing.assert_array_equal(first[name], second[name], name)
        np.savez(self.folder / "events.npz", **{**table, "run": (table["run"] + 2 ** 24).astype(np.float32)})
        error = self.call("plan", "--config", self.configuration(self.bdt()), "--out-dir", self.folder / "single", code=2)["error"]
        self.assertIn("float32", error)

    def test_split_manifest_gives_the_unused_events_or_the_outer_folds(self):
        table = self.events()
        ids, groups = table["event"].tolist(), table["run"].tolist()

        def manifest(names, name="split.json"):
            split = {n: [i for i, g in zip(ids, groups) if names[g % len(names)] == n] for n in sorted(set(names))}
            (self.folder / name).write_text(json.dumps({**split, "groups": {str(i): str(g) for i, g in zip(ids, groups)}}))
        manifest(["train", "train", "val", "test"])
        plan = self.call("plan", "--config", self.configuration(self.bdt(split_manifest="split.json")), "--out-dir", self.folder / "test")
        self.assertEqual(plan["searches"]["all"], {"rows": 225, "groups": 75, "unused_rows": 75})
        manifest(["fold0", "fold1", "fold2"])
        plan = self.call("plan", "--config", self.configuration(self.bdt(split_manifest="split.json", nested=True)), "--out-dir", self.folder / "outer")
        self.assertEqual({n: s["unused_rows"] for n, s in plan["searches"].items()}, {"all": 0, "outer0": 102, "outer1": 99, "outer2": 99})
        self.assertIn("nested", self.call("plan", "--config", self.configuration(self.bdt(split_manifest="split.json")), "--out-dir",
                                          self.folder / "wrong", code=2)["error"])
        fixture = checks.strict_json(checks.FIXTURES / "split_manifest_hash.json")
        self.assertEqual(checks.manifest_problems(fixture), [])
        own = {str(i): str(i) for i in ids}  # a manifest made without the group column of the search
        for damaged in ({"train": ids[:10], "test": ids[10:], "groups": own}, {"train": ids[:10], "test": ids[10:]}, {"train": ids[:9], "test": ids[9:12]}, fixture):
            (self.folder / "split.json").write_text(json.dumps(damaged))
            error = self.call("plan", "--config", self.configuration(self.bdt(split_manifest="split.json")), "--out-dir", self.folder / "wrong",
                              code=2)["error"]
            if "groups" in damaged and damaged is not fixture:
                self.assertIn("is in two splits", error)

    def test_folds_without_a_class_and_repeated_ids(self):
        self.events(groups=3)
        self.assertIn("fold", self.call("plan", "--config", self.configuration(self.bdt(folds=5)), "--out-dir", self.folder / "o", code=2)["error"])
        table = self.events()
        np.savez(self.folder / "events.npz", **{**table, "event": table["run"]})
        self.assertIn("unique", self.call("plan", "--config", self.configuration(self.bdt()), "--out-dir", self.folder / "o", code=2)["error"])
        self.events()
        options = {"negative_weights": "reject"}
        self.assertIn("negative weights", self.call("plan", "--config", self.configuration(self.bdt(trainer_options=options)), "--out-dir",
                                                    self.folder / "o", code=2)["error"])

    def comparison(self, shift, rows, smallest, widening=1.0, groups=None, weight=None, level=0.95):
        """The verdict for a winner whose signal scores are higher by `shift`, on `rows` unused events."""
        rng = np.random.default_rng(11)
        y, noise = np.tile([0.0, 1.0], rows // 2), rng.normal(size=rows)
        unused = {"y": y, "w": np.ones(rows) if weight is None else weight(rows),
                  "group": np.arange(rows).astype(str) if groups is None else (np.arange(rows) % groups).astype(str)}
        for arm, extra in (("reference", 0.0), ("winner", shift)):
            scores = [{"s": noise + (0.5 + extra) * y + 0.02 * rng.normal(size=rows)} for _ in range(3)]
            tool.write_event_scores(self.folder / f"{arm}-events.npz", {"all": (None, unused, None)}, {"all": scores}, True)
        self.assertEqual(checks.event_score_pair_problems(self.folder / "reference-events.npz", self.folder / "winner-events.npz"), [])
        cfg = {"confirm": {**tool.CONFIRM_DEFAULTS, "smallest_effect": smallest}, "seed": 0}
        effective = tool.effective_groups(unused["group"], y, unused["w"], True)
        return tool.compare_arms(cfg, self.folder, "auc", widening, effective, 0.6, False, level)

    def test_no_better_needs_an_interval_that_excludes_the_smallest_effect(self):
        outcome, comparison = self.comparison(0.0, 4000, 0.05)
        self.assertEqual((outcome["verdict"], outcome["use"]), ("no-better-than-reference", "reference"))
        low, high = comparison["interval"]
        self.assertTrue(low <= 0 < high < 0.05)
        for smallest, verdict in ((high * 1.001, "no-better-than-reference"), (high * 0.999, "inconclusive")):
            outcome, found = self.comparison(0.0, 4000, smallest)
            self.assertEqual((outcome["verdict"], found["interval"]), (verdict, [low, high]))
        # a test that could have seen the gain with 80% probability, but whose interval contains it
        result = {"mean_difference": 0.01, "interval": [-0.01, 0.03], "level": 0.95, "minimum_detectable_effect": 0.02804, "uncertainty": {
            "dof": 1000.0, "test_sample_variance": 0.0001, "seed_variance": 0.0}}
        cfg = {"confirm": {**tool.CONFIRM_DEFAULTS, "smallest_effect": 0.0285}}
        outcome, found = tool.judge(cfg, "auc", result, 1.0, 100.0, 0.6, False)
        self.assertLess(found["detectable_effect"], 0.0285)
        self.assertEqual((outcome["verdict"], outcome["use"]), ("inconclusive", None))

    def test_level_changes_the_interval_and_the_effect_that_is_seen(self):
        """Oracle: the tail of Student's density, integrated numerically."""
        def tail(x, dof):
            grid = np.linspace(x, x + 60.0, 600001)
            density = np.exp(math.lgamma((dof + 1) / 2) - math.lgamma(dof / 2) - (dof + 1) / 2 * np.log1p(grid ** 2 / dof)) / math.sqrt(dof * math.pi)
            return float(((density[1:] + density[:-1]) / 2).sum() * (grid[1] - grid[0]))
        for level in (0.9, 0.95, 0.99, 0.999):
            found = self.comparison(0.0, 4000, 0.05, level=level)[1]
            variance = found["uncertainty"]
            error = math.sqrt(variance["test_sample_variance"] + variance["seed_variance"])
            half = (found["interval"][1] - found["interval"][0]) / 2
            self.assertAlmostEqual(tail(half / error, variance["dof"]) / (0.5 - level / 2), 1.0, delta=1e-4)
            self.assertAlmostEqual(tail((found["detectable_effect"] - half) / error, variance["dof"]), 0.2, delta=1e-5)

    def test_verdicts_and_widening(self):
        comparison = self.comparison(0.0, 4000, 0.05)[1]
        self.assertEqual(self.comparison(0.5, 4000, 0.05)[0]["verdict"], "better-than-reference")
        self.assertEqual(self.comparison(-0.4, 4000, 0.05)[0]["verdict"], "worse-than-reference")
        wide = self.comparison(0.0, 4000, 0.05, widening=2.0)[1]
        self.assertAlmostEqual(wide["interval"][1] - wide["interval"][0], 2 * (comparison["interval"][1] - comparison["interval"][0]), delta=1e-12)
        self.assertAlmostEqual(wide["detectable_effect"], 2 * comparison["detectable_effect"], delta=1e-12)

    def test_validity_follows_groups_and_net_weights_not_rows(self):
        outcome, _ = self.comparison(0.5, 4000, 0.05, groups=8)
        self.assertEqual(outcome["verdict"], "inconclusive")
        self.assertIn("effective groups", outcome["reason"])

        def cancelling(rows):  # 2,000 rows of each class whose weights nearly cancel
            return np.where(np.arange(rows) // 2 % 40 < 21, 1.0, -1.0)
        weights = cancelling(4000)
        self.assertLess(tool.effective_groups(np.arange(4000), np.tile([0.0, 1.0], 2000), weights, True), 10)
        self.assertEqual(self.comparison(0.5, 4000, 0.05, weight=cancelling)[0]["verdict"], "inconclusive")
        one_heavy = np.ones(4000)
        one_heavy[:2] = 1e5
        self.assertLess(tool.effective_groups(np.arange(4000), np.tile([0.0, 1.0], 2000), one_heavy, True), 1.1)

    def test_events_of_the_search_are_no_new_events(self):
        rng = np.random.default_rng(5)
        cfg = {"group": ["run", "event"], "id": "event"}

        def sample(runs, first_id, x=None, rows=60):
            texts = [runs(i) for i in range(rows)]
            return {"group": np.array([fold_rules.event_key([r, str(i % 3)]) for i, r in enumerate(texts)]), "id": np.array([str(first_id + i) for i in range(rows)]),
                    "x": rng.normal(size=(rows, 2)) if x is None else x, "y": np.arange(rows) % 2.0, "w": np.ones(rows)}
        searched = sample(lambda i: str(i // 6), 0)
        for name, runs in {"zeros": lambda i: f"{i // 6:04d}", "decimal": lambda i: f"{i // 6}.0", "noise": lambda i: repr(i // 6 + 1e-9),
                           "same": lambda i: str(i // 6)}.items():
            with self.subTest(groups=name):
                with self.assertRaisesRegex(tool.InputError, "groups of"):
                    tool.check_new_events(cfg, "table", searched, sample(runs, 1000))
        with self.assertRaisesRegex(tool.InputError, "^1 ids of"):
            tool.check_new_events(cfg, "table", searched, sample(lambda i: str(100 + i), 59))
        for x in (searched["x"], searched["x"].astype(np.float32)):
            with self.assertRaisesRegex(tool.InputError, "60 rows"):
                tool.check_new_events(cfg, "table", searched, sample(lambda i: str(100 + i), 1000, x))
        found = tool.check_new_events({**cfg, "id": None}, "table", searched, sample(lambda i: str(100 + i), 0))
        self.assertEqual(found["identical_rows"], 0)
        self.assertIn("no id column", found["not_checked"][0])

    @staticmethod
    def rows_table(x, first=0, per_group=1):
        rows = len(x)
        return {"x": np.asarray(x, dtype=float), "y": np.zeros(rows), "w": np.ones(rows), "id": np.array([str(first + i) for i in range(rows)]),
                "group": np.array([str(first + i // per_group) for i in range(rows)])}

    def test_identical_rows_are_refused_when_chance_does_not_explain_them(self):
        rng = np.random.default_rng(6)
        cfg = {"group": ["event"], "id": None}
        x, fresh = rng.normal(size=(300, 2)), rng.normal(size=(300, 2))
        searched = self.rows_table(x)
        for copies in (1, 9, 10, 300):
            other = self.rows_table(np.vstack([x[:copies].astype(np.float32), fresh[copies:]]), 10 ** 6)
            found, values, probability = tool.identical_rows(searched, other)
            self.assertEqual((found, values), (copies, copies))
            self.assertAlmostEqual(math.log2(probability), -copies, delta=0.003 * copies)  # as if every pair fell in the two tables by a coin
            if copies < 10:
                report = tool.check_new_events(cfg, "table", searched, other)
                self.assertEqual(report["identical_rows"], copies)
                self.assertIn(f"content: {copies} rows", report["not_checked"][1])
                self.assertIn("proves no copy and excludes none", report["not_checked"][1])
                self.assertIn("cannot tell them from values that repeat inside the tables", report["not_checked"][1])
            else:
                with self.assertRaisesRegex(tool.InputError, f"^{copies} rows of table .*Independent rows do not explain") as caught:
                    tool.check_new_events(cfg, "table", searched, other)
                self.assertNotIn("other names", str(caught.exception))
        # one frequent value is one value, however many rows have it
        zeros = [self.rows_table(np.where(np.arange(300)[:, None] % 10 == 0, 0.0, v), f) for v, f in ((x, 0), (fresh, 10 ** 6))]
        self.assertEqual(tool.identical_rows(*zeros)[:2], (30, 1))
        self.assertGreater(tool.identical_rows(*zeros)[2], 0.99)
        for rows, per_group, evidence in ((300, 60, 30), (27, 3, 9)):  # rows that follow from their event: 5 events of 60 rows, 9 of 3
            event = np.column_stack([np.arange(rows) // per_group, np.arange(rows) % per_group])
            probability = tool.identical_rows(self.rows_table(event, 0, per_group), self.rows_table(event, 10 ** 6, per_group))[2]
            self.assertAlmostEqual(math.log2(probability), evidence * math.log2(tool.chance_of_both(2, rows, rows)), delta=1e-6)
        # repetitions inside the new table alone show that the values repeat by chance
        repeated = self.rows_table(np.vstack([x[:12], np.repeat(fresh[:60], 2, axis=0)]), 10 ** 6)
        self.assertEqual(tool.check_new_events(cfg, "table", searched, repeated)["identical_rows"], 12)

    def test_one_row_for_each_channel_of_a_run(self):
        """A value can occur once in a run at most, so chance repeats it in other runs only: in the same table and in the other one."""
        def table(first, runs, mean, rng, channels=1000):
            channel = np.tile(np.arange(channels), runs)
            made = self.rows_table(np.column_stack([channel, np.round(mean[channel] + rng.normal(size=len(channel)))]), first)
            return {**made, "group": (first + np.repeat(np.arange(runs), channels)).astype(str)}
        for searched, other in ((2, 2), (3, 3), (10, 10), (10, 1), (3, 10)):
            with self.subTest(searched=searched, other=other):
                for toy in range(5):
                    rng = np.random.default_rng([searched, other, toy])
                    mean = rng.uniform(0, 100, 1000)
                    found = tool.check_new_events({"group": ["run"], "id": None}, "table", table(0, searched, mean, rng),
                                                  table(10 ** 6, other, mean, rng))
                    self.assertGreater(found["identical_rows"], 300)
        for searched, other in ((2, 1), (1, 2)):  # a constant of each channel, repeated in one of the two tables only
            rng = np.random.default_rng(1)
            mean = np.round(rng.uniform(0, 100, 1000)) + 0.0
            tables = []
            for first, runs in ((0, searched), (10 ** 6, other)):
                made = self.rows_table(np.tile(np.column_stack([np.arange(1000), mean]), (runs, 1)), first)
                tables.append({**made, "group": (first + np.repeat(np.arange(runs), 1000)).astype(str)})
            found = tool.check_new_events({"group": ["run"], "id": None}, "table", *tables)
            self.assertEqual(found["identical_rows"], 1000 * other)

    def test_a_copied_run_is_refused_although_a_value_repeats_between_runs(self):
        """One value that two searched runs share by chance does not make 200 copied events of one run a matter of chance."""
        x = np.random.default_rng(12).normal(size=(2000, 3))
        x[200] = x[0]
        searched, copied = self.rows_table(x), self.rows_table(x[400:600], 10 ** 6)
        searched["group"], copied["group"] = (np.arange(2000) // 200).astype(str), np.full(200, "another name")
        with self.assertRaisesRegex(tool.InputError, "^200 rows of table .* with nested: true; contents are not compared there$"):
            tool.check_new_events({"group": ["run"], "id": None}, "table", searched, copied)

    def test_a_copied_run_with_some_events_written_twice_is_refused(self):
        """300 of 1,000 events have two equal rows. These values repeat inside their group, so a group is not a place that holds a value once."""
        x = np.random.default_rng(13).normal(size=(2800, 3))
        run = np.concatenate([x[:1000], x[:300]])
        searched, copied = self.rows_table(np.concatenate([run, x[1000:]])), self.rows_table(run, 10 ** 6)
        searched["group"], copied["group"] = np.repeat(np.arange(10), [1300] + 9 * [200]).astype(str), np.full(1300, "another name")
        with self.assertRaisesRegex(tool.InputError, "^1300 rows of table"):
            tool.check_new_events({"group": ["run"], "id": None}, "table", searched, copied)

    def test_records_are_compared_without_time_and_threads(self):
        record = {"id": "a", "objective": 0.5, "seconds": 1.0, "threads": "1"}
        self.assertEqual(tool.without_time(record), tool.without_time({**record, "seconds": 2.0, "threads": "4"}))
        self.assertNotEqual(tool.without_time(record), tool.without_time({**record, "objective": 0.6}))

    def test_only_successful_trials_count_for_the_warning_on_threads(self):
        records = [{"status": "ok", "threads": "OMP 1, MKL 1"}, {"status": "failed", "threads": "OMP 4, MKL 4"}, {"status": "ok"}]
        self.assertEqual(tool.threads_warning(records), [])
        self.assertEqual(len(tool.threads_warning([*records, {"status": "ok", "threads": "OMP 1, MKL 3"}])), 1)

    def test_a_refused_split_manifest_says_what_is_wrong(self):
        path, groups = self.folder / "split.json", {"1": "a", "2": "a", "3": "b"}
        for manifest, message in (
                ({"train": ["1", "2"], "test": ["3"]}, '3 of 3 events have no group, first \'1\': add "groups": {id: group} for every event'),
                ({"train": ["1", "2"], "test": ["3"], "groups": {"1": "a", "2": "a"}}, '1 of 3 events have no group, first \'3\': add "groups"'),
                ({"train": ["1", "2"], "val": [], "test": ["3"], "groups": groups}, "no event in the split val: leave out a split that is not used"),
                ({"train": ["1", "2"], "test": ["3"], "groups": {**groups, "2": "b"}}, "1 groups are in more than one split, first 'b' in test and train"),
                ({"train": ["1", "2"], "test": ["2", "3"], "groups": groups}, "events are in more than one split, first '2' in test and train"),
                ({"train": ["2", "1", "2", "1"], "test": ["3", "3"], "groups": groups}, "3 ids are listed more than once in one split, first '3' in test"),
                ({"train": ["1", "2"], "test": 3}, "split 'test' must be a list of IDs")):
            path.write_text(json.dumps(manifest))
            with self.subTest(message), self.assertRaises(tool.InputError) as raised:
                tool.manifest_parts({}, path, {})
            self.assertIn(message, str(raised.exception))
            self.assertNotIn("{\n", str(raised.exception))

    def test_the_messages_on_signed_weights_offer_resampling(self):
        table = self.events()
        table["weight"][:3] = -1.0
        np.savez(self.folder / "events.npz", **table)
        for options, wanted in (({}, "trainer_options needs negative_weights: .*resample"), ({"negative_weights": "reject"}, "Choose resample, ")):
            config = self.configuration(self.bdt(trainer_options=options))
            self.assertRegex(self.call("plan", "--config", config, "--out-dir", self.folder / "o", code=2)["error"], wanted)

    def test_fresh_samples_of_discrete_features_are_accepted(self):
        rng = np.random.default_rng(7)
        laws = {"100 values": lambda n: rng.integers(0, 100, (n, 3)), "10 values": lambda n: rng.integers(0, 10, (n, 3)),
                "rounded": lambda n: np.round(rng.normal(size=(n, 2)), 3),
                "no hits": lambda n: np.where(rng.random((n, 1)) < 0.99, rng.normal(size=(n, 2)), 0.0)}
        for name, law in laws.items():
            for searched, other in ((300, 300), (1000, 20000), (20000, 1000)):
                with self.subTest(law=name, searched=searched, other=other):
                    for _ in range(5):
                        tool.check_new_events({"group": ["event"], "id": None}, "table", self.rows_table(law(searched)), self.rows_table(law(other), 10 ** 6))

    def test_chance_of_both_is_the_largest_one_of_all_subsets(self):
        chances = np.linspace(0.02, 0.98, 49)
        for first, second in ((1, 1), (2, 3), (3, 3), (5, 2), (5, 5)):
            inside = np.array(list(itertools.product((0, 1), repeat=first + second)))  # which places hold the value
            ours, theirs = inside[:, :first].sum(axis=1), inside[:, first:].sum(axis=1)
            p, q = (v.ravel()[:, None] for v in np.meshgrid(chances, chances))
            weight = p ** ours * (1 - p) ** (first - ours) * q ** theirs * (1 - q) ** (second - theirs)
            for times in range(2, first + second + 1):
                rows = ours + theirs == times
                true = (weight[:, rows & (ours > 0) & (theirs > 0)].sum(axis=1) / weight[:, rows].sum(axis=1)).max()
                limit = tool.chance_of_both(times, first, second)
                self.assertLessEqual(true, limit + 1e-4)
                if times <= min(first, second):
                    self.assertLess(limit - true, 1e-3)
        self.assertAlmostEqual(tool.chance_of_both(2, 12, 12), 12 / 23, delta=1e-9)
        self.assertAlmostEqual(tool.chance_of_both(4, 10 ** 6, 10 ** 3), 1 - 2.0 ** -3, delta=1e-3)
        self.assertEqual(tool.chance_of_both(200, 10 ** 6, 10 ** 6), 1.0)

    def test_fresh_samples_with_few_or_unequal_groups_are_accepted(self):
        rng = np.random.default_rng(9)
        laws = {"rounded": lambda n: np.round(rng.normal(size=(n, 3)), 1), "30 values": lambda n: rng.integers(0, 30, (n, 3))}
        falling = np.maximum(10000 * 0.5 ** np.arange(20), 1).astype(int)
        sizes = {"12 runs": ([3000] * 12,) * 2, "20 runs": ([3000] * 20,) * 2, "5 and 50": ([3000] * 5, [1000] * 50), "falling": (falling, falling),
                 "1 and 100": ([30000], [100] * 100), "100 and 1": ([100] * 100, [30000]), "one large run": ([20000] + [100] * 50,) * 2}
        for law, runs in itertools.product(laws, sizes):
            with self.subTest(law=law, runs=runs):
                tables = []
                for first, rows in zip((0, 10 ** 6), sizes[runs]):
                    tables.append(self.rows_table(laws[law](sum(rows)), first))
                    tables[-1]["group"] = (first + np.repeat(np.arange(len(rows)), rows)).astype(str)
                found = tool.check_new_events({"group": ["run"], "id": None}, "table", *tables)
                self.assertGreater(found["identical_rows"], 300)

    def test_names_that_are_only_near_each_other_are_different(self):
        rng = np.random.default_rng(8)
        fractions = [{repr(v) for v in rng.random(1000)} for _ in range(2)]
        self.assertEqual(tool.same_names(*fractions), {})
        times = [{repr(1.7e9 + 10.0 * i + shift) for i in range(1000)} for shift in (0.25, 3.5)]
        self.assertEqual(tool.same_names(*times), {})
        self.assertEqual(tool.same_names({"0.12345678"}, {"0.12345679"}), {})
        stamps = (1.7e9 + np.cumsum(rng.exponential(5.0, 2000))).tolist()  # neighbours are closer than the tolerance
        full, cut = [repr(v) for v in stamps], [f"{v:.3f}" for v in stamps]
        self.assertEqual(tool.same_names(set(full), set(cut)), dict(zip(cut, full)))
        self.assertEqual(tool.same_names(set(cut), set(full)), dict(zip(full, cut)))
        for known, name in (("0.1", repr(float(np.float32(0.1)))), ("0.12345678901", repr(float(np.float32(0.12345678901)))),
                            ("0.12345678", "0.1234568"), ("0.3", "0.30000000000000004"), ("7", "7.0000001"), ("7", "007"), ("0", "1e-17")):
            self.assertEqual(tool.same_names({known}, {name}), {name: known})
            self.assertEqual(tool.same_names({name}, {known}), {known: name})
        self.assertEqual(tool.same_names({"Run1"}, {"RUN1"}), {"RUN1": "Run1"})
        self.assertEqual(tool.same_names({"aB3", "Ab3"}, {"AB3"}), {})  # the case tells names apart
        self.assertEqual(tool.same_names({"AB3"}, {"aB3", "Ab3"}), {})
        x = rng.normal(size=(3, 2))
        searched, other = self.rows_table(x), self.rows_table(x + 1)
        searched["group"], other["group"] = np.array(["Run1", "RUN1", "Run2"]), np.array(["run2", "x", "y"])
        report = tool.check_new_events({"group": ["run"], "id": None}, "table", searched, other)
        self.assertIn("one table holds 'RUN1' in two spellings", report["not_checked"][1])
        searched["group"][1] = "Run3"
        with self.assertRaisesRegex(tool.InputError, "^1 groups"):
            tool.check_new_events({"group": ["run"], "id": None}, "table", searched, other)

    def test_ranks_and_cross_fitted_significance(self):
        np.testing.assert_allclose(tool.ranks(np.array([5.0, 1.0, 5.0, 2.0])), np.array([3.5, 1.0, 3.5, 2.0]) / 4)
        rng = np.random.default_rng(2)
        rows = 20000
        y, s = np.repeat([1.0, 0.0], [rows // 10, rows - rows // 10]), rng.random(rows)  # the score knows nothing
        unused = {"y": y, "w": np.ones(rows), "group": np.arange(rows).astype(str)}
        cfg = {"confirm": {"replicas": 1}, "seed": 0, "asimov_scale": 1.0, "asimov_min_background_neff": None}
        found = tool.cross_fitted_asimov(cfg, {"all": (None, unused, None)}, {"all": [{"s": s}]})
        everything = float(tool.asimov_significance(rows / 10, rows * 0.9)[0])
        best = tool.best_asimov_cut(y, s, np.ones(rows), 1.0)[0]
        self.assertGreaterEqual(best, everything)
        self.assertLessEqual(found, best)


@unittest.skipUnless(np is not None and HAS_XGBOOST, "xgboost not installed")
class SearchOfABdt(Workspace):
    def test_trials_have_the_numbers_that_the_trainer_reports(self):
        self.events(groups=150, product=False)
        for objective in ("auc", "asimov"):
            manifest = self.planned(self.bdt(objective=objective, ranges={"max_depth": [2]}, asimov_scale=3.0), out=objective)
            self.call("run", "--manifest", manifest)
            trial = self.call("collect", "--manifest", manifest)["trials"][0]
            config = {"features": ["a", "b", "c"], "label": "hpsearch_label", "weight": "hpsearch_weight", "id": "hpsearch_id",
                      "event_number": "hpsearch_key", "folds": 2, "backend": "xgboost", "objective": objective,
                      "hyperparameters": {"max_depth": [2], "n_estimators": [10]}, **({"asimov_scale": 3.0} if objective == "asimov" else {})}
            done = subprocess.run([sys.executable, "-B", str(tool.TRAIN_BDT), "--data", str(self.folder / objective / "samples" / "all.npz"),
                                   "--config", str(self.configuration(config, "bdt.json")), "--negative-weights", "abs-train-signed-eval",
                                   "--out-dir", str(self.folder / "by-hand")], capture_output=True, text=True, timeout=300)
            reported = json.loads(done.stdout)["metrics"]["test"]
            if objective == "auc":
                np.testing.assert_allclose(trial["fold_objectives"], reported["auc_weighted_per_fold"], rtol=1e-9)
                self.assertAlmostEqual(trial["objective"], sum(reported["auc_weighted_per_fold"]) / 2, delta=1e-9)
            else:
                self.assertAlmostEqual(trial["objective"], reported["asimov_z_best_cut"], delta=1e-9)

    def test_search_and_confirmation_on_new_events(self):
        self.events(groups=200)
        unused = self.events("unused.npz", groups=200, first_group=5000, seed=4)
        spelled = np.where(unused["kind"] == 0, "0", np.where(unused["event"] % 2, "01", "1"))  # the signal, written in two ways
        np.savez(self.folder / "unused.npz", **{**unused, "kind": spelled})
        manifest = self.planned(self.bdt(objective="asimov"))
        self.call("run", "--manifest", manifest, "--jobs", 2)
        self.assertEqual(self.call("confirm", "--manifest", manifest, code=3)["verdict"], "inconclusive")
        report = self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz", "--jobs", 4)
        self.assertEqual((report["verdict"], report["use"]), ("better-than-reference", "winner"))
        self.assertEqual(len([w for w in report["warnings"] if "unused.npz: 2 ways to write the label" in w and "'01', '1'" in w]), 1, report["warnings"])
        self.assertNotIn("optimization-biased", report["status_labels"])
        self.assertIn("optimization-biased", report["selected"]["status_labels"])
        self.assertEqual(report["unused_events"]["groups"], 200)
        self.assertGreater(report["performance"]["value"], 0.7)
        self.assertLess(abs(report["performance"]["reference"]["value"] - 0.5), 0.1)
        self.assertGreater(report["performance"]["asimov"]["winner"], report["performance"]["asimov"]["reference"])
        self.assertEqual(checks.event_score_pair_problems(*report["event_scores"].values()), [])
        files = sorted((self.folder / "out").glob("confirmation-*/all-*.npz"))
        self.assertEqual(len(files), 4)
        files[0].unlink()  # a stopped confirmation: the missing training is done again, with the same result
        self.assertEqual(self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz"), report)
        files[0].write_bytes(b"cut")
        self.assertIn("damaged", self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz", code=2)["error"])
        self.events("unused.npz", groups=200, first_group=199, seed=4)
        self.assertIn("1 groups", self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz", code=2)["error"])

    def test_later_confirmations_are_numbered_and_stricter(self):
        self.events()
        manifest = self.planned(self.bdt(confirm={"replicas": 2, "smallest_effect": 0.02, "level": 0.9}))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        self.assertEqual(self.call("collect", "--manifest", manifest)["confirmations"], [])

        def confirm(number):
            path = self.folder / f"unused{number}.npz"
            if not path.exists():
                self.events(path.name, groups=60, first_group=5000 * number, seed=40 + number)
            found = self.call("confirm", "--manifest", manifest, "--confirm-data", path, "--jobs", 4, code=None)
            return found
        first = confirm(1)
        self.assertEqual((first["confirmation"]["number"], first["confirmation"]["of"], first["confirmation"]["level"]), (1, 1, 0.9))
        self.assertNotIn("repeated-confirmation", first["status_labels"])
        self.assertFalse(first["reason"].startswith("confirmation"))
        for number in (2, 3):
            found = confirm(number)
            self.assertIn("repeated-confirmation", found["status_labels"])
            self.assertTrue(found["reason"].startswith(f"confirmation {number} of {number} of this search"))
            self.assertAlmostEqual(found["comparison"]["level"], 1 - 0.1 / number, delta=1e-12)
            self.assertEqual([r["number"] for r in found["confirmation"]["others"]], list(range(1, number)))
            self.assertEqual(found["confirmation"]["others"][0]["verdict"], first["verdict"])
        self.assertIn("at most 0.183", found["confirmation"]["note"])  # 0.1 (1 + 1/2 + 1/3)
        again = confirm(1)
        self.assertEqual((again["confirmation"]["number"], again["confirmation"]["of"], again["comparison"]), (1, 3, first["comparison"]))
        self.assertIn("repeated-confirmation", again["status_labels"])
        listed = self.call("collect", "--manifest", manifest)["confirmations"]
        self.assertEqual([(r["number"], r["table"], r["outcome"]) for r in listed], [(k, f"unused{k}.npz", "compared") for k in (1, 2, 3)])
        (self.folder / "out" / "confirmations" / "0001.json").unlink()
        self.assertIn("missing", self.call("collect", "--manifest", manifest, code=2)["error"])

    def failed_winner(self):
        """A finished search whose best trial is recorded as failed, so another point wins until it is replaced."""
        self.events()
        self.events("unused.npz", groups=60, first_group=5000, seed=4)
        manifest = self.planned(self.bdt(ranges={"max_depth": [1, 4]}, reference={"max_depth": 2}, confirm={"replicas": 2, "smallest_effect": 0.02}))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        best = self.call("collect", "--manifest", manifest)["searches"]["all"]["winner"]
        path = self.folder / "out" / "trials" / f"{best['id']}.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "status": "failed", "objective": None, "reason": "node lost"}))
        return manifest, best["params"]

    def check_second_winner(self, manifest, best, replace):
        arguments = ["confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz", "--jobs", 4]
        first = self.call(*arguments, code=None)
        self.assertNotEqual(first["selected"]["params"], best)
        replace()
        second = self.call(*arguments, code=None)
        self.assertEqual(second["selected"]["params"], best)
        self.assertEqual((second["confirmation"]["number"], second["confirmation"]["of"]), (2, 2))
        self.assertAlmostEqual(second["comparison"]["level"], 0.975, delta=1e-12)
        self.assertIn("repeated-confirmation", second["status_labels"])
        self.assertEqual(second["confirmation"]["others"][0]["verdict"], first["verdict"])
        listed = self.call("collect", "--manifest", manifest)["confirmations"]
        self.assertEqual([(r["verdict"], r["difference"], r["winners"]["all"]) for r in listed],
                         [(r["verdict"], r["comparison"]["difference"], r["selected"]["params"]) for r in (first, second)])

    def test_another_winner_after_a_retry_is_the_next_confirmation(self):
        manifest, best = self.failed_winner()
        self.check_second_winner(manifest, best, lambda: self.call("run", "--manifest", manifest, "--retry-failed"))

    def test_another_winner_from_a_campaign_is_the_next_confirmation(self):
        from tests.adapters.batch_harness import Harness
        manifest, best = self.failed_winner()
        plan = self.call("plan", "--config", self.folder / "config.json", "--out-dir", self.folder / "out")
        harness = Harness("slurm")
        self.addCleanup(harness.cleanup)
        harness.cli("plan", "--manifest", plan["batch"]["campaign_manifest"], "--cmd", plan["batch"]["worker_command"])
        failed = next(p for p in (self.folder / "out" / "trials").glob("*.json") if json.loads(p.read_text())["status"] == "failed")
        content = failed.read_text()
        failed.unlink()  # the campaign trains this trial itself
        harness.cli("submit", "--submit")
        harness.cli("status")
        failed.write_text(content)
        campaign = harness.dir / harness.cfg["campaign_dir"]

        def replace():
            self.assertEqual(self.call("collect", "--manifest", manifest, "--campaign", campaign)["failures_replaced"], 1)
        self.check_second_winner(manifest, best, replace)

    def test_verdicts_stay_and_removed_records_are_noticed(self):
        self.events()
        manifest = self.planned(self.bdt(confirm={"replicas": 2, "smallest_effect": 0.02}))
        self.call("run", "--manifest", manifest, "--jobs", 4)

        def confirm(number, **more):
            path = self.folder / f"unused{number}.npz"
            if not path.exists():
                self.events(path.name, groups=60, first_group=5000 * number, seed=40 + number)
            return self.call("confirm", "--manifest", manifest, "--confirm-data", path, "--jobs", 4, **{"code": None, **more})
        first = confirm(1)
        self.assertEqual(first["warnings"], ["only 2 replicas: the interval can be too narrow; use 5 or more"])
        record = self.folder / "out" / "confirmations" / "0001.json"
        stored = json.loads(record.read_text())
        for path in (self.folder / "out").glob("confirmation-*/all-*.npz"):  # another training gave other scores
            with np.load(path) as kept:
                scores = {**kept}
            scores["s"] = np.random.default_rng(len(path.name) + int(path.stem[-1])).random(len(scores["s"]))
            np.savez(path, **scores)
        self.assertIn(f"recorded as {stored['verdict']}", confirm(1, code=2)["error"])
        with mock.patch.object(tool, "write_whole") as writer:
            tool.record_result(self.folder / "out", stored, outcome="trainings failed, no comparison")
        writer.assert_not_called()
        self.assertEqual(json.loads(record.read_text()), stored)
        record.unlink()
        listed = self.call("collect", "--manifest", manifest)
        self.assertEqual(listed["confirmations"], [])
        self.assertIn("1 confirmations have scores but no record", listed["warnings"][0])
        found = confirm(2)
        self.assertEqual((found["confirmation"]["number"], found["confirmation"]["without_record"], found["comparison"]["level"]), (1, 1, 0.975))
        self.assertIn("repeated-confirmation", found["status_labels"])
        self.assertIn("no record", found["warnings"][0])
        self.assertIn("1 without a record", found["confirmation"]["note"])
        self.assertIn("at most 0.075", found["confirmation"]["note"])

    def test_few_unused_events_and_a_large_child_weight(self):
        """The model trained the other way round has too few events for a split; it must not decide."""
        self.events(groups=1000, product=False, weight=np.ones(3000))
        self.events("unused.npz", groups=40, first_group=5000, seed=4, product=False, weight=np.ones(120))
        manifest = self.planned(self.bdt(fixed={"n_estimators": 10, "min_child_weight": 30}, trainer_options={"negative_weights": "reject"}))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        report = self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz", "--jobs", 4, code=None)
        self.assertNotIn("confirmation_failures", report)
        self.assertGreater(report["performance"]["value"], 0.7)
        with mock.patch.object(tool, "train", side_effect=tool.TrialError("the selected model of fold 0 has no split")) as training:
            with self.assertRaisesRegex(tool.TrialError, "second model"):
                self.train_copies()
            self.assertEqual(training.call_count, tool.OTHER_MODEL_ATTEMPTS)
        with mock.patch.object(tool, "train", side_effect=tool.TrialError("the selected model of fold 0, 1 has no split")) as training:
            with self.assertRaisesRegex(tool.TrialError, "fold 0, 1"):
                self.train_copies()
            self.assertEqual(training.call_count, 1)

    def train_copies(self):
        cfg, _ = tool.load_config(self.folder / "config.json")
        events = tool.read_events(cfg, self.folder / "unused.npz")
        return tool.train_beside_copies(cfg, events, np.arange(120) // 60, {}, 0, "salt")

    def test_signal_during_a_confirmation(self):
        self.events()
        self.events("unused.npz", groups=60, first_group=5000, seed=4)
        manifest = self.planned(self.bdt(confirm={"replicas": 5, "smallest_effect": 0.02}))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        arguments = ["confirm", "--manifest", str(manifest), "--confirm-data", str(self.folder / "unused.npz")]
        judge = subprocess.Popen([sys.executable, "-B", str(SCRIPT), *arguments], stdout=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 60
        while not list((self.folder / "out").glob("confirmation-*/all-*.npz")) and time.monotonic() < deadline:
            time.sleep(0.02)
        judge.send_signal(signal.SIGINT)
        report = json.loads(judge.communicate(timeout=10)[0])
        self.assertEqual((judge.returncode, report["status"]), (3, "incomplete"))
        self.assertIn("SIGINT", report["reason"])
        self.assertIn("no result", self.call("collect", "--manifest", manifest)["confirmations"][0]["outcome"])
        self.assertEqual(self.call(*arguments, "--jobs", 4, code=None)["confirmation"]["number"], 1)

    def test_unused_events_do_not_reach_the_training(self):
        """Changing the labels of the unused events must not change a single score."""
        table = self.events("unused.npz", groups=60, first_group=5000, seed=4)
        self.events()
        cfg, _ = tool.load_config(self.configuration(self.bdt()))
        searched, unused = (tool.read_events(cfg, self.folder / name) for name in ("events.npz", "unused.npz"))
        with mock.patch.object(tool, "train", wraps=tool.train) as training:
            first = tool.replica_scores(cfg, self.folder / "x", "all", searched, unused, {"max_depth": 3}, 0)
        self.assertEqual(training.call_count, 1)
        second = tool.replica_scores(cfg, self.folder / "y", "all", searched, {**unused, "y": 1 - unused["y"]}, {"max_depth": 3}, 0)
        np.testing.assert_array_equal(first["s"], second["s"])
        self.assertEqual(first["model_hash"], second["model_hash"])
        self.assertEqual(len(first["s"]), len(table["a"]))
        found = ({"id": np.array([f"u{i}" for i in range(180)]), "s": np.zeros(180)}, ["other model", "wanted model"])
        with mock.patch.object(tool, "train", return_value=found):
            self.assertEqual(tool.replica_scores(cfg, self.folder / "w", "all", searched, unused, {"max_depth": 3}, 0)["model_hash"], "wanted model")
        groups = tool.replica_scores({**cfg, "confirm": {**cfg["confirm"], "vary": "groups"}}, self.folder / "z", "all", searched, unused,
                                     {"max_depth": 3}, 1)
        self.assertNotEqual(groups["model_hash"], first["model_hash"])

    def test_the_same_model_for_every_seed_is_refused(self):
        self.events()
        self.events("unused.npz", groups=60, first_group=5000, seed=4)
        manifest = self.planned(self.bdt(confirm={"replicas": 2, "vary": "seed"}))
        self.call("run", "--manifest", manifest, "--jobs", 2)
        error = self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz", "--jobs", 4, code=2)["error"]
        self.assertIn("are the same model", error)

    def test_nothing_to_gain_is_not_called_a_gain(self):
        """A searched parameter without influence: the best trial equals the reference, whatever its name says."""
        self.events(groups=150, product=False)
        ranges = {"min_child_weight": [1e-9, 1e-8, 1e-7]}
        manifest = self.planned(self.bdt(ranges=ranges, reference={"min_child_weight": 0}, nested=True, outer_folds=2))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        report = self.call("confirm", "--manifest", manifest, "--jobs", 4)
        self.assertEqual((report["verdict"], report["use"]), ("no-better-than-reference", "reference"))
        self.assertEqual(report["comparison"]["difference"], 0.0)
        self.assertAlmostEqual(report["comparison"]["widened_by"], math.sqrt(3), delta=1e-12)
        self.assertEqual(sorted(report["performance"]["per_sample"]), ["outer0", "outer1"])

    def test_regression(self):
        table = self.events(product=False)
        np.savez(self.folder / "events.npz", **{**table, "kind": 2.0 * table["a"] + 5.0, "weight": np.ones(300)})
        manifest = self.planned(self.bdt(objective="rmse", reference={"max_depth": 1, "learning_rate": 0.01}, nested=True, outer_folds=2))
        self.call("run", "--manifest", manifest, "--jobs", 4)
        found = self.call("collect", "--manifest", manifest)
        trials = [t for t in found["trials"] if t["search"] == "all"]
        self.assertEqual(found["searches"]["all"]["winner"]["objective"], min(t["objective"] for t in trials))
        report = self.call("confirm", "--manifest", manifest, "--jobs", 4)
        self.assertEqual((report["verdict"], report["performance"]["metric"]), ("better-than-reference", "rmse"))
        self.assertLess(report["performance"]["value"], report["performance"]["reference"]["value"])

    def test_missing_backend_stops_without_a_record(self):
        self.events()
        manifest = self.planned(self.bdt())
        (self.folder / "blocked").mkdir()
        (self.folder / "blocked" / "xgboost.py").write_text("raise ImportError('blocked in this test')")
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), "run", "--manifest", str(manifest)], capture_output=True, text=True,
                              env={**os.environ, "PYTHONPATH": str(self.folder / "blocked")}, timeout=300)
        self.assertEqual((done.returncode, json.loads(done.stdout)["status"]), (3, "missing-dependency"), done.stdout + done.stderr)
        self.assertIn("pip install", json.loads(done.stdout)["install"])
        self.assertEqual(list((self.folder / "out").glob("trials/*")), [])

    def test_a_trial_the_trainer_refuses_is_a_failed_trial(self):
        self.events()
        manifest = self.planned(self.bdt(ranges={"max_depth": [2, "deep"]}))
        self.call("run", "--manifest", manifest)
        report = self.call("collect", "--manifest", manifest)
        self.assertEqual((report["counts"]["ok"], report["counts"]["failed"]), (1, 1))
        self.assertEqual(report["searches"]["all"]["winner"]["params"]["max_depth"], 2)

    def test_command_reads_the_scores_of_the_trainer(self):
        self.events()
        (self.folder / "count.py").write_text("import csv, sys\nrows = list(csv.DictReader(open(sys.argv[1])))\n"
                                              "print(sum(float(r['weight']) for r in rows) + len(set(r['fold'] for r in rows)))\n")
        manifest = self.planned(self.bdt(objective="command", direction="maximize", command=f"{shlex.quote(sys.executable)} count.py {{scores}}"))
        self.call("run", "--manifest", manifest)
        with np.load(self.folder / "events.npz") as table:
            expected = float(table["weight"].sum()) + 2
        self.assertEqual([t["objective"] for t in self.call("collect", "--manifest", manifest)["trials"]], [expected, expected])

    def test_independent_runs_with_a_common_offset_have_a_way_to_a_confirmation(self):
        """One row for each channel of a run, integer signal, every run with its own offset: --confirm-data refuses the second sample.
        The two ways that the message names give a verdict on the same events."""
        rng = np.random.default_rng([5, 9])  # about one in ten such pairs is refused
        mean, samples = rng.uniform(0, 200, 2000), []
        for first, runs in ((0, 10), (100, 12)):
            channel, run = np.tile(np.arange(2000), runs), np.repeat(np.arange(runs), 2000)
            signal = np.round(mean[channel] + rng.normal(size=len(run)) + 5 * rng.normal(size=runs)[run])
            samples.append({"channel": channel * 1.0, "signal": signal, "kind": (rng.random(len(run)) < 1 / (1 + np.exp((100 - signal) / 20))).astype(int),
                            "run": first + run, "event": first * 10 ** 5 + np.arange(len(run))})
        for name, table in (("events", samples[0]), ("second", samples[1]), ("both", {k: np.concatenate([s[k] for s in samples]) for k in samples[0]})):
            np.savez(self.folder / f"{name}.npz", **table)
        split = {part: s["event"].tolist() for part, s in zip(("train", "test"), samples)}
        split["groups"] = {str(e): str(g) for s in samples for e, g in zip(s["event"].tolist(), s["run"].tolist())}
        (self.folder / "split.json").write_text(json.dumps(split))
        config = {k: v for k, v in self.bdt().items() if k != "weight"}
        config.update(features=["channel", "signal"], folds=2, method="grid", objective="auc", ranges={"max_depth": [1, 3]}, fixed={"n_estimators": 10},
                      reference={"max_depth": 1, "n_estimators": 1}, trainer_options={"negative_weights": "reject", "validation_fraction": 0.4},
                      confirm={"replicas": 5})
        config.pop("trials", None)
        manifest = self.planned(config, out="second")
        self.call("run", "--manifest", manifest, "--jobs", 4)
        error = self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "second.npz", code=2)["error"]
        self.assertRegex(error, "a run shifts all its channels.*split_manifest.*nested: true")
        for out, extra, source in (("split", {"split_manifest": "split.json"}, "split manifest"), ("outer", {"nested": True, "outer_folds": 3}, "outer folds")):
            manifest = self.planned({**config, "events": "both.npz", **extra}, out=out)
            self.call("run", "--manifest", manifest, "--jobs", 4)
            report = self.call("confirm", "--manifest", manifest, "--jobs", 4)
            self.assertEqual((report["verdict"], report["unused_events"]["source"]), ("better-than-reference", source))
            self.assertEqual(report["unused_events"]["groups"], 12 if out == "split" else 22)


@unittest.skipUnless(np is not None and HAS_TORCH, "PyTorch not installed")
class SearchOfANetwork(Workspace):
    def test_halving_over_epochs_and_confirmation(self):
        """The reference is a network that has learned nothing. With three features its AUC depends on the random start, so
        the verdict on 4 replicas was chance (it was missing for 1 of 11 seeds on the CPU and 3 of 11 on a GPU). 12 columns of noise keep it near 0.5."""
        noise = [f"n{i}" for i in range(12)]
        for name, first, seed in (("events.npz", 0, 3), ("unused.npz", 5000, 4)):
            columns = {n: np.random.default_rng([seed, i]).normal(size=360) for i, n in enumerate(noise)}
            self.events(name, groups=120, first_group=first, seed=seed, product=False, **columns)
        config = {k: v for k, v in self.bdt().items() if k not in ("fixed", "trainer_options")}
        config.update(trainer="train_classifier", method="halving", halving={"min_budget": 1, "max_budget": 2, "factor": 2, "candidates": "grid"},
                      features=["a", "b", "c", *noise], ranges={"lr": [1e-7, 0.05]}, trainer_options={"hidden_dim": 8, "batch_size": 32, "num_workers": 0},
                      reference={"lr": 1e-7, "epochs": 1}, confirm={"replicas": 4})
        manifest = self.planned(config)
        for path in (self.folder / "out" / "samples").glob("all-fold*.json"):
            split = json.loads(path.read_text())
            of = {p: {split["groups"][i] for i in split[p]} for p in ("train", "val", "test")}
            self.assertTrue(all(of.values()))
            self.assertFalse(of["train"] & of["val"] or of["train"] & of["test"] or of["val"] & of["test"])
        with mock.patch.dict(os.environ, {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}):
            self.assertNotIn("warnings", self.call("run", "--manifest", manifest, "--round", 0, "--jobs", 3))
        with mock.patch.dict(os.environ, {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "2"}):  # continued with another setting
            self.assertIn("(OMP 1, MKL 1; OMP 1, MKL 2)", self.call("run", "--manifest", manifest, "--jobs", 3)["warnings"][0])
        report = self.call("collect", "--manifest", manifest)
        self.assertEqual([t["threads"] for t in report["trials"]], ["OMP 1, MKL 1", "OMP 1, MKL 1", "OMP 1, MKL 2"])
        self.assertIn("(OMP 1, MKL 1; OMP 1, MKL 2)", report["warnings"][0])
        self.assertEqual([(t["params"]["epochs"], t["status"]) for t in report["trials"]], [(1, "ok"), (1, "ok"), (2, "ok")], report["failures"])
        self.assertEqual(report["searches"]["all"]["winner"]["params"], {"lr": 0.05, "epochs": 2})
        report = self.call("confirm", "--manifest", manifest, "--confirm-data", self.folder / "unused.npz", "--jobs", 4)
        self.assertEqual(report["verdict"], "better-than-reference")


if __name__ == "__main__":
    unittest.main()
