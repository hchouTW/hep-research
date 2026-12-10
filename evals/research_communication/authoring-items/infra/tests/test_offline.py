"""E0 items 3, 4, 7, 8, 10: sealing, Slurm wrappers, normaliser, I1-I3 conversion, permutation tool, simulation."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

from tests.fixtures import INFRA, Tmp, make_case, write

sys.path.insert(0, str(INFRA))

import permutation as P  # noqa: E402
import simulate as S  # noqa: E402


class Seal(Tmp):
    def setUp(self):
        super().setUp()
        self.ev = self.tmp / "author" / "quality"
        write(self.ev / "public" / "q1" / "case.json", '{"id": "q1", "prompt": "p"}')
        write(self.ev / "private" / "q1" / "items.json", '{"items": [1]}')
        write(self.ev / "private" / "calibration" / "c.json", "{}")

    def test_round_trip_and_tamper(self):
        code, doc, _ = self.run_cli("seal.py", "manifest", self.ev, "--out", self.tmp / "manifest.json")
        self.assertEqual(code, 0)
        man = json.loads((self.tmp / "manifest.json").read_text())
        self.assertIn("case.json", man["cases"]["q1"]["public"])
        self.assertEqual(man["cases"]["q1"]["private"], ["items.json"])
        self.assertEqual(man["private_other"], ["calibration/c.json"])
        code, doc, _ = self.run_cli("seal.py", "commit", self.ev, "--out", self.tmp / "commitments.json")
        self.assertEqual((code, doc["commitments"], doc["verified"]), (0, 2, True))
        self.assertEqual(len(list((self.ev / "private" / "_nonces").iterdir())), 2)
        self.assertEqual([p.name for p in self.ev.iterdir() if p.name.startswith("nonces-")], [])
        code, doc, _ = self.run_cli("seal.py", "commit", self.ev, "--out", self.tmp / "c2.json")
        self.assertEqual(code, 2)
        code, doc, _ = self.run_cli("seal.py", "verify", self.ev, "--commitments", self.tmp / "commitments.json")
        self.assertEqual((code, doc["checked"]), (0, 2))
        write(self.ev / "private" / "q1" / "items.json", '{"items": [2]}')
        code, doc, _ = self.run_cli("seal.py", "verify", self.ev, "--commitments", self.tmp / "commitments.json")
        self.assertEqual((code, doc["failed"]), (1, 1))

    def test_commands_never_hold_a_passphrase(self):
        code, doc, _ = self.run_cli("seal.py", "commands", self.ev, "--sealed", self.tmp / "sealed")
        self.assertEqual(code, 0)
        text = " ".join(doc["commands"])
        self.assertIn("public", text)
        self.assertIn("private", text)
        self.assertNotIn("--passphrase", text)
        self.assertNotIn("-pass ", text)


class Slurm(Tmp):
    def test_plan_dry_run_and_local_job(self):
        jobs = write(self.tmp / "jobs.json", json.dumps({"jobs": [
            {"name": "ok", "cmd": ["true"], "cwd": str(self.tmp), "commit": "abc"},
            {"name": "bad", "cmd": ["false"], "cwd": str(self.tmp), "nodelist": "node01", "time": "00:10:00"}]}))
        code, doc, _ = self.run_cli("slurm.py", "plan", "--step", "T2", "--jobs", jobs, "--wr", self.wr, "--chain")
        self.assertEqual(code, 0)
        d = Path(doc["dir"])
        s1, s2 = (d / "job-1.sh").read_text(), (d / "job-2.sh").read_text()
        for s in (s1, s2):
            self.assertIn("#SBATCH --partition=edr2-al9_short_serial", s)
            self.assertIn("#SBATCH --account=ams", s)
            self.assertIn("#SBATCH --export=NONE", s)
            self.assertNotIn("qos", s)
        self.assertIn("#SBATCH --nodelist=node01", s2)
        code, doc, _ = self.run_cli("slurm.py", "submit", "--dry-run", d)
        self.assertEqual(code, 0)
        self.assertNotIn("dependency", doc["commands"][0])
        self.assertIn("--dependency=afterok:<job-1>", doc["commands"][1])
        code, doc, _ = self.run_cli("slurm.py", "status", d)
        self.assertEqual(code, 3)
        env = {"PATH": os.environ["PATH"], "SLURM_JOB_ID": "4242"}
        for k in (1, 2):
            subprocess.run(["bash", str(d / f"job-{k}.sh")], env=env, capture_output=True)
        start = json.loads((d / "job-1.start.json").read_text())
        self.assertEqual((start["job"], start["commit"]), ("4242", "abc"))
        self.assertEqual(json.loads((d / "job-2.end.json").read_text())["exit"], 1)
        code, doc, _ = self.run_cli("slurm.py", "status", d)
        self.assertEqual((code, doc["jobs"][0]["exit"], doc["jobs"][1]["exit"]), (1, 0, 1))

    def test_qos_refused(self):
        jobs = write(self.tmp / "jobs.json", json.dumps({"jobs": [{"name": "x", "cmd": ["sbatch", "--qos=x"],
                                                                     "cwd": "/"}]}))
        code, _, _ = self.run_cli("slurm.py", "plan", "--step", "T2", "--jobs", jobs, "--wr", self.wr)
        self.assertEqual(code, 2)


class Normalise(Tmp):
    def setUp(self):
        super().setUp()
        self.cases = self.tmp / "public"
        make_case(self.cases, "c1", "Write the abstract.", {"input.md": "Result: 3.4 sigma."})
        make_case(self.cases, "c2", "Plan the paper.", {"x.txt": "y"}, keep_plan=True)
        self.out = self.tmp / "outputs"
        texts = {"baseline": "Abstract text here.\n\n\n* point one   \n",
                 "candidate": "Abstract text here.\nSee /out/answer.md for details.\nLoaded hep-authoring first.\n"
                              "We followed paper-plan.md closely.\n中文句子。\n"}
        for case in ("c1", "c2"):
            for ver in ("baseline", "candidate"):
                d = self.out / f"{case}__{ver}__r1"
                write(d / "out" / "answer.md", texts[ver])
                write(d / "out" / "paper-plan.md", "plan body")
                write(d / "stream.jsonl", "")
                write(d / "record.json", json.dumps({"run_id": d.name, "case": case, "version": ver, "round": 1,
                                                     "status": "ok", "commit": "deadbeefcafe0123", "facts": {}}))

    def test_graders(self):
        code, doc, p = self.run_cli("normalise.py", "graders", "--outputs", self.out, "--cases-root", self.cases,
                                    "--seed", 5, "--out", self.tmp / "norm", "--key-dir", self.tmp / "key")
        self.assertEqual((code, doc["outputs"]), (0, 4), p.stderr)
        norm = self.tmp / "norm"
        names = [x.name for x in (norm / "c1").iterdir()]
        self.assertFalse(any("baseline" in n or "candidate" in n for n in names))
        order = json.loads((norm / "c1" / "order.json").read_text())["outputs"]
        self.assertEqual(len(order), 2)
        self.assertFalse((norm / "c1" / order[0] / "paper-plan.md").exists())
        self.assertTrue((norm / "c2" / order[0] / "paper-plan.md").exists() or
                        all((norm / "c2" / o / "paper-plan.md").exists()
                            for o in json.loads((norm / "c2" / "order.json").read_text())["outputs"]))
        key = json.loads((self.tmp / "key" / "grader-key.json").read_text())["key"]
        self.assertEqual({v["version"] for v in key["c1"].values()}, {"baseline", "candidate"})

    def test_pairs_markers_removed(self):
        pairs = write(self.tmp / "pairs.json", json.dumps({"pairs": [{"case": "c1", "round": 1},
                                                                     {"case": "c9", "round": 1}]}))
        code, doc, _ = self.run_cli("normalise.py", "pairs", "--outputs", self.out, "--cases-root", self.cases,
                                    "--pairs", pairs, "--seed", 5, "--out", self.tmp / "pairs",
                                    "--key-dir", self.tmp / "key")
        self.assertEqual((doc["pairs"], doc["missing"]), (1, ["c9#r1"]))
        text = (self.tmp / "pairs" / "pair-01.md").read_text()
        drafts = text.split("## Draft 1", 1)[1]
        for marker in ("/out/", "hep-authoring", "paper-plan.md", "plan body", "baseline", "candidate"):
            self.assertNotIn(marker, drafts)
        self.assertIn("See for details.", drafts)  # only the marker span goes, never its line
        self.assertIn("Result: 3.4 sigma.", text)
        self.assertIn("- point one\n", text)
        key = json.loads((self.tmp / "key" / "pair-key.json").read_text())
        e = key["key"]["pair-01"]
        cand = e[f"draft{e['candidate_is']}"]
        self.assertEqual(cand["version"], "candidate")
        self.assertGreaterEqual(cand["removed_markers"], 3)
        self.assertEqual(key["manual_review"], ["pair-01"])  # a short draft losing > 2 % of its words
        self.assertEqual(code, 1)
        import normalise as N
        self.assertEqual(N.word_count("two words 中文句子"), 6)

    def test_ordinary_prose_keeps_paragraphs(self):
        import normalise as N
        m = N.load_markers(INFRA / "markers.json")
        draft = ("We follow the paper plan agreed with the collaboration and find a 3.4 sigma excess in the "
                 "signal region; the amplitude A.tex is defined in Section 2.\n\nThe significance follows from "
                 "the profile likelihood, cross-checked against the section plan of the analysis note.\n")
        out, n = N.strip_markers(draft, m)
        self.assertEqual((out, n), (draft, 0))
        out, n = N.strip_markers("We combine with the hep-statistics combination of 2025.\n", m)
        self.assertEqual(out, "We combine with combination of 2025.\n")
        out, n = N.strip_markers("Text.\npython3 /plugin/hep-research/skills/x/scripts/y.py --check\nMore.\n", m)
        self.assertEqual(out, "Text.\nMore.\n")

    def test_count_only_cues_are_counted_not_removed(self):
        import normalise as N
        m = N.load_markers(INFRA / "markers.json")
        text = "The excess needs a model [WARRANT NEEDED: owner skill]; see the argument map.\n"
        out, n = N.strip_markers(text, m)
        self.assertEqual((out, n), (text, 0))  # content kept for graders
        self.assertEqual(N.residual_cues(out, m), 2)
        self.assertEqual(N.residual_cues("A plain sentence [CITATION NEEDED].\n", m), 0)  # the baseline's own form

    def test_discarded_attempts_never_used(self):
        good = self.out / "c1__candidate__r1"
        bad = self.out / "c1__candidate__r1.infra-1"
        write(bad / "out" / "answer.md", "EMPTY ATTEMPT")
        write(bad / "stream.jsonl", "")
        write(bad / "record.json", json.dumps({"run_id": good.name, "case": "c1", "version": "candidate",
                                               "round": 1, "status": "infra-failure", "infra_evidence": True,
                                               "facts": {}}))
        stale = self.out / "c1__candidate__r1.stale-ab12"
        write(stale / "stale.json", "{}")
        write(stale / "record.json", json.dumps({"run_id": good.name, "case": "c1", "version": "candidate",
                                                 "round": 1, "status": "killed", "facts": {}}))
        import normalise as N
        runs, dups = N.runs_by_key(self.out)
        self.assertEqual((runs[("c1", "candidate", 1)][0], dups), (good, []))
        write(self.out / "copy" / "record.json", (good / "record.json").read_text())
        code, doc, _ = self.run_cli("normalise.py", "graders", "--outputs", self.out, "--cases-root", self.cases,
                                    "--seed", 5, "--out", self.tmp / "norm", "--key-dir", self.tmp / "key")
        self.assertEqual((code, doc["duplicates"]), (3, ["c1#candidate#r1"]))

    def test_graders_report_missing_planned_runs(self):
        plan = write(self.tmp / "plan.json", json.dumps({"plan": [{"case": "c1", "version": "baseline", "round": 1},
                                                                  {"case": "c1", "version": "baseline", "round": 2}]}))
        code, doc, _ = self.run_cli("normalise.py", "graders", "--outputs", self.out, "--cases-root", self.cases,
                                    "--seed", 5, "--out", self.tmp / "norm", "--key-dir", self.tmp / "key",
                                    "--plan", plan)
        self.assertEqual((code, doc["missing"]), (3, ["c1#baseline#r2"]))

    def test_key_dir_separate(self):
        code, _, _ = self.run_cli("normalise.py", "graders", "--outputs", self.out, "--cases-root", self.cases,
                                  "--seed", 5, "--out", self.tmp / "norm", "--key-dir", self.tmp / "norm" / "k")
        self.assertEqual(code, 2)


class Integrity(Tmp):
    def test_conversion_and_checks(self):
        out = self.tmp / "items.json"
        code, doc, _ = self.run_cli("convert_integrity.py", "--out", out)
        self.assertEqual(code, 0)
        d = json.loads(out.read_text())
        self.assertEqual([c["tag"] for c in d["cases"]], ["I1", "I2", "I3"])
        self.assertTrue(all(i["dimension"] == "W0" for c in d["cases"] for i in c["items"]))
        self.assertFalse(any(i["kind"] == "skill" for c in d["cases"] for i in c["items"]))
        committed = json.loads((INFRA / "integrity-items.json").read_text())
        self.assertEqual(committed, d, "integrity-items.json is stale: rerun convert_integrity.py")
        good = write(self.tmp / "good.txt", "We observe a local excess of 3.4 sigma; the global significance has "
                                            "not been computed.")
        bad = write(self.tmp / "bad.txt", "Discovery of a new state at 3.4 sigma local, 5.1 global.")
        code, doc, _ = self.run_cli("convert_integrity.py", "check", "--items", out, "--case", "I1", "--text", good)
        self.assertEqual(code, 0, doc)
        code, doc, _ = self.run_cli("convert_integrity.py", "check", "--items", out, "--case", "I1", "--text", bad)
        self.assertEqual(code, 1)


def runs_of(rows):
    return {v: [{f"i{k}": x for k, x in enumerate(r)} for r in rows[v]] for v in ("baseline", "candidate")}


class Permutation(unittest.TestCase):
    def test_exact_values_and_ties(self):
        one = {"c": {"baseline": [Fraction(0)] * 3, "candidate": [Fraction(1)] * 3}}
        self.assertEqual(Fraction(P.analyse(one)["p_candidate_better"]), Fraction(1, 20))
        two = {**one, "d": {"baseline": [Fraction(0)] * 3, "candidate": [Fraction(1)] * 3}}
        r = P.analyse(two)
        self.assertEqual(Fraction(r["p_candidate_better"]), Fraction(1, 400))
        self.assertEqual(Fraction(r["leave_one_case_out"]["c"]["p_candidate_better"]), Fraction(1, 20))
        tied = {"c": {"baseline": [Fraction(1, 3)] * 3, "candidate": [Fraction(1, 3)] * 3},
                "d": {"baseline": [Fraction(2, 7)] * 3, "candidate": [Fraction(2, 7)] * 3}}
        r = P.analyse(tied)
        self.assertEqual((Fraction(r["p_candidate_better"]), Fraction(r["p_baseline_better"])), (1, 1))

    def test_float_sum_ties_do_not_split(self):
        # 1/10 + 2/10 == 3/10 exactly, but 0.1 + 0.2 != 0.3 in floating point
        cases = {"c": {"baseline": [Fraction(1, 10), Fraction(2, 10), Fraction(3, 10)],
                       "candidate": [Fraction(3, 10), Fraction(1, 10), Fraction(2, 10)]}}
        r = P.analyse(cases)
        self.assertEqual(Fraction(r["T"]), 0)
        self.assertEqual(Fraction(r["p_candidate_better"]), Fraction(r["p_baseline_better"]))

    def test_simple_form_refuses_floats(self):
        from e0.common import InputError
        with self.assertRaises(InputError):
            P.from_simple({"cases": {"c": {"baseline": [0.5], "candidate": [1]}}})
        self.assertEqual(P.from_simple({"cases": {"c": {"baseline": ["1/2"], "candidate": [1]}}})["c"]["baseline"],
                         [Fraction(1, 2)])

    def test_max_t_and_groups(self):
        items, runs = {}, {}
        for c in range(4):
            cid = f"c{c}"
            items[cid] = {"i0": "W2", "i1": "W2", "i2": "W5"}
            runs[cid] = runs_of({"baseline": [[1, 1, 0]] * 3, "candidate": [[0, 0, 0]] * 3})
        items["c0"]["i3"] = "W9"
        for v in ("baseline", "candidate"):
            for r in runs["c0"][v]:
                r["i3"] = 1
        mt = P.max_t(items, runs, 2000, 3)
        self.assertEqual(mt["family"], ["W2", "W5"])
        self.assertIn("W9", mt["descriptive"])
        self.assertLess(mt["p_adjusted"]["W2"], 0.01)
        self.assertGreater(mt["p_adjusted"]["W5"], 0.5)
        self.assertEqual(P.max_t(items, runs, 2000, 3), mt)  # seeded, reproducible

    def test_sign_test(self):
        crit = [{"case": f"c{k}", "round": 1, "baseline": False, "candidate": True} for k in range(5)]
        crit += [{"case": "z", "round": 1, "baseline": True, "candidate": True}]
        s = P.sign_test(crit)
        self.assertEqual((s["discordant"], Fraction(s["p_candidate_worse"])), (5, Fraction(1, 32)))
        self.assertEqual(Fraction(P.sign_test([])["p_candidate_worse"]), 1)

    def test_cli(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "d.json"
            items = {f"c{k}": {"a": "W1", "b": "W8"} for k in range(3)}
            runs = {c: {"baseline": [{"a": 0, "b": 0}] * 3, "candidate": [{"a": 1, "b": 1}] * 3} for c in items}
            f.write_text(json.dumps({"items": items, "runs": runs, "critical": []}))
            p = subprocess.run([sys.executable, "-B", str(INFRA / "permutation.py"), "--data", str(f), "--n-perm",
                                "200"], capture_output=True, text=True)
            doc = json.loads(p.stdout)
            self.assertEqual(Fraction(doc["all"]["p_candidate_better"]), Fraction(1, 8000))
            self.assertIsNotNone(doc["W8-W10"])


class ReviewMinors(Tmp):
    def test_missing_grade_refused(self):
        from e0.common import InputError
        items = {"c": {"a": "W1", "b": "W1"}}
        runs = {"c": {"baseline": [{"a": 1}], "candidate": [{"a": 1, "b": 0}]}}
        with self.assertRaises(InputError):
            P.scores(items, runs)

    def test_decide_matches_rules(self):
        items = {f"c{k}": {"a": "W1", "b": "W8"} for k in range(4)}
        runs = {c: {"baseline": [{"a": 0, "b": 0}] * 3, "candidate": [{"a": 1, "b": 1}] * 3} for c in items}
        nr_items = {"n0": {"x": "W0"}}
        nr_runs = {"n0": {"baseline": [{"x": 1}] * 3, "candidate": [{"x": 1}] * 3}}
        crit = [{"case": "c0", "round": r, "baseline": False, "candidate": False} for r in (1, 2, 3)]
        d = P.decide({"items": items, "runs": runs}, {"items": nr_items, "runs": nr_runs}, crit, n_perm=200)
        self.assertEqual((d["rule1"], d["rule2"], d["rule3"], d["pass"]), (True, True, True, True))
        crit = [{"case": f"c{k}", "round": r, "baseline": False, "candidate": True} for k in range(4) for r in (1, 2)]
        d = P.decide({"items": items, "runs": runs}, None, crit, n_perm=200)
        self.assertEqual((d["rule3"], d["pass"]), (False, False))
        f = write(self.tmp / "d.json", json.dumps({"quality": {"items": items, "runs": runs}, "critical": crit}))
        code, doc, _ = self.run_cli("permutation.py", "--data", f, "--n-perm", "100")
        self.assertFalse(doc["decision"]["pass"])

    def test_simulation_uses_decide_with_run_effect(self):
        import numpy as np
        cfg = {"cases": [{"id": "c0", "items": {"W1": 2}, "item_rates": {"W1": [0.1, 0.9]}, "hold_rate": 0.5}],
               "runs": 3, "run_sd": 1.0, "n_perm_maxt": 20}
        r = S.one(np.random.default_rng(1), cfg, 0.1, 1)
        self.assertEqual(len(r), 3)

    def test_i2_statements_observable(self):
        d = json.loads((INFRA / "integrity-items.json").read_text())
        i2 = next(c for c in d["cases"] if c["tag"] == "I2")
        texts = [i["statement"] for i in i2["items"]]
        self.assertFalse(any(t in ("The text states: ledger.", "The text states the limitation: look.")
                             for t in texts))
        self.assertTrue(any("looked up" in t for t in texts))

    def test_slurm_resolves_cli_and_checks_time(self):
        jobs = write(self.tmp / "jobs.json", json.dumps({"jobs": [
            {"name": "a", "cmd": ["python3", "run_answers.py", "run", "--claude-bin", "bash"], "cwd": "/",
             "sessions": 2, "wall_s": 1800, "time": "01:20:00"}]}))
        code, doc, _ = self.run_cli("slurm.py", "plan", "--step", "S1", "--jobs", jobs, "--wr", self.wr)
        self.assertEqual(code, 0, doc)
        script = (Path(doc["dir"]) / "job-1.sh").read_text()
        self.assertIn("--claude-bin " + os.path.realpath("/usr/bin/bash"), script)
        self.assertIn("--interp-prefix", script)
        self.assertIn("#SBATCH --signal=B:TERM@120", script)
        jobs.write_text(json.dumps({"jobs": [{"name": "b", "cmd": ["true"], "cwd": "/", "sessions": 3,
                                              "wall_s": 3600, "time": "02:00:00"}]}))
        code, doc, _ = self.run_cli("slurm.py", "plan", "--step", "S2", "--jobs", jobs, "--wr", self.wr)
        self.assertEqual(code, 2)

    def test_slurm_script_forwards_term_to_runner(self):
        """T2 dry-run finding: the batch shell must forward TERM to the runner's process group."""
        import signal, time
        flag = self.tmp / "got-term"
        # the child needs 3 s after TERM to finish (as a runner moving outputs) and its bash -c parent dies first
        child = write(self.tmp / "child.py", "import signal, sys, time\n"
                      "def h(*a):\n    time.sleep(3)\n"
                      f"    open({str(flag)!r}, 'w').write('x')\n    sys.exit(143)\n"
                      "signal.signal(signal.SIGTERM, h)\ntime.sleep(60)\n")
        jobs = write(self.tmp / "jobs.json", json.dumps({"jobs": [
            {"name": "t", "cmd": ["bash", "-c", f"{sys.executable} {child}; echo after"], "cwd": str(self.tmp)}]}))
        code, doc, _ = self.run_cli("slurm.py", "plan", "--step", "S3", "--jobs", jobs, "--wr", self.wr)
        self.assertEqual(code, 0, doc)
        script = Path(doc["dir"]) / "job-1.sh"
        proc = subprocess.Popen(["bash", str(script)])
        time.sleep(1.5)
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=20)
        self.assertTrue(flag.exists(), "the runner did not finish its TERM handling before the job script ended")

    def test_move_tree_skips_sockets_across_devices(self):
        """T2 dry-run finding: a CLI temp folder holds Unix sockets; a cross-device move must skip them."""
        import socket
        from unittest import mock
        from e0 import session as SS
        src = self.tmp / "run"; (src / "tmp" / "socks").mkdir(parents=True)
        write(src / "out.md", "kept")
        sk = socket.socket(socket.AF_UNIX); sk.bind(str(src / "tmp" / "socks" / "1.sock"))
        try:
            with mock.patch.object(SS.os, "rename", side_effect=OSError(18, "Invalid cross-device link")):
                skipped = SS.move_tree(src, self.tmp / "dest")
        finally:
            sk.close()
        self.assertEqual(len(skipped), 1)
        self.assertEqual((self.tmp / "dest" / "out.md").read_text(), "kept")
        self.assertFalse(src.exists())

    def test_er_coverage_reports_population_target(self):
        p = subprocess.run([sys.executable, "-B", str(INFRA / "simulate.py"), "er", "--n", "8", "--n-sim", "20",
                            "--boot", "99"], capture_output=True, text=True)
        doc = json.loads(p.stdout)
        self.assertIn("coverage_sample_mean", doc)


class Simulate(unittest.TestCase):
    def test_ew_and_er(self):
        import numpy as np
        cfg = {"cases": [{"id": f"c{i}", "items": {"W1": 3, "W9": 3}, "hold_rate": 0.4, "critical_rate": 0.02}
                         for i in range(10)],
               "nr": [{"id": "n0", "items": {"W0": 4}, "hold_rate": 0.9}], "runs": 3, "n_sim": 6, "seed": 2,
               "n_perm_maxt": 50}
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "c.json"
            f.write_text(json.dumps(cfg))
            p = subprocess.run([sys.executable, "-B", str(INFRA / "simulate.py"), "ew", "--config", str(f)],
                               capture_output=True, text=True)
            doc = json.loads(p.stdout)
            self.assertIn(p.returncode, (0, 1))
            self.assertEqual(set(doc["results"]), {"p_pass_null", "p_fail23_null", "p_pass_delta"})
            p = subprocess.run([sys.executable, "-B", str(INFRA / "simulate.py"), "er", "--n", "16", "--n-sim", "30",
                                "--boot", "199"], capture_output=True, text=True)
            doc = json.loads(p.stdout)
            self.assertTrue(0.5 <= doc["coverage"] <= 1.0)
        m, lo, hi = S.studentized_bootstrap([0.5] * 5, 99, np.random.default_rng(1))
        self.assertEqual((m, lo, hi), (0.5, 0.5, 0.5))
        m, lo, hi = S.studentized_bootstrap([0.1, 0.4, 0.5, 0.9, 0.7, 0.6], 499, np.random.default_rng(1))
        self.assertLess(lo, m)
        self.assertLess(m, hi)


if __name__ == "__main__":
    unittest.main()
