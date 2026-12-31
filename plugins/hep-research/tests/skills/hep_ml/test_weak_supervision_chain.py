"""Lane K: weak_supervision_tests.py as a whole, with a classifier that a user gives as a command. The toys, the settings and that classifier are
those of test_weak_supervision_tests.py, which holds the tests of the single steps."""
import csv
import json
import math
import os
import shlex
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from contracts import validate  # noqa: E402
from tests.skills.hep_ml.test_weak_supervision_tests import (SCRIPT, THREADS, UNSUPERVISED, Case, np, settings,  # noqa: E402
                                                             signal_toys, stats, toys)


class ChainTests(Case):
    """The whole script with a classifier that is fast enough for many runs."""

    def test_good_chain_injection_and_jobs(self):
        given = {"background": toys(20, 26_000), "signal_events": signal_toys(21, 4000), "classifier": self.user_chain("folds"), "sculpting": 1.0, "spread_ratio": 3, "error_rate": 0.1,
                 "injection": {"fractions": [0.05, 0.3], "runs": 10}}
        code, report, _ = self.call("--jobs", "2", **given)
        self.assertEqual((code, report["verdict"], report["reason"]), (0, "passed", "no-bump-found"), report.get("detail"))
        points = report["injection"]["points"]
        medians = [p["z_after"]["median"] for p in points]
        self.assertEqual([p["fraction"] for p in points], [0.0, 0.05, 0.3])
        self.assertTrue(medians[0] < medians[1] < medians[2], medians)
        self.assertGreater(medians[2], points[2]["z_before"]["median"] + 2)
        self.assertEqual(report["injection"]["smallest_useful_fraction"], 0.3)
        rows = list(csv.DictReader((self.folder / "out" / "runs.csv").read_text().splitlines()))
        after = [float(row["z"]) for row in rows if row["series"] == "injection" and row["amount"] == "0.3"]
        self.assertAlmostEqual(medians[2], float(np.median(after)) / report["tests"]["width"], places=9)
        before = [float(row["z"]) for row in rows if row["series"] == "injection, no cut" and row["amount"] == "0.3"]
        self.assertAlmostEqual(points[2]["z_before"]["median"], float(np.median(before)), places=9)
        self.assertLess(abs(points[2]["background_alone"]["mean_z"]), 4 * points[2]["background_alone"]["standard_error"])
        self.assertFalse(any("background alone" in n for n in report["notes"]))
        lines = (self.folder / "out" / "runs.csv").read_text().splitlines()
        self.assertEqual(len(lines), 1 + 26 * 4 + 2 * 2 * 10)
        self.assertEqual(json.loads((self.folder / "out" / "report.json").read_text()), report)
        self.assertEqual(sorted(p.name for p in (self.folder / "out").iterdir()), ["report.json", "runs.csv"])
        once = self.call("--jobs", "3", **given)[1]
        self.assertEqual(once, report)
        document = json.loads(UNSUPERVISED.read_text())
        document["extension"]["anomaly_validation"] = report["anomaly_validation"]
        self.assertEqual(validate.validate_artifact(document).findings, [])

    def test_sculpting_and_score_on_the_mass(self):
        code, report, _ = self.call("--jobs", "2", background=toys(22, 20_000, bump=1.0), classifier=self.user_chain("folds"), signal_events=signal_toys(23, 1000),
                                    injection={"fractions": [0.1], "runs": 10})
        self.assertEqual((code, report["verdict"], report["reason"]), (1, "failed", "sculpting"))
        self.assertGreater(report["tests"]["share_of_p_below_0.05"], 0.5)
        self.assertIn("not_run", report["injection"])
        code, report, _ = self.call("--jobs", "2", background=toys(24, 12_000), classifier=self.user_chain("mass"))
        self.assertEqual((code, report["reason"]), (1, "no-k-folding"))
        self.assertIn("uses the resonant variable", report["detail"])

    def test_sculpting_that_comes_with_the_signal(self):
        """0.5% of the background looks like the signal and sits near 150: too few to be learned alone, but the injected signal teaches the classifier to keep them."""
        background, alike = toys(38, 20_000), signal_toys(39, 100)
        rows = np.random.default_rng(38).choice(20_000, 100, replace=False)
        for name in background:
            background[name][rows] = alike[name]
        code, report, _ = self.call("--jobs", "2", background=background, signal_events=signal_toys(40, 4000), classifier=self.user_chain("folds"), error_rate=1e-9,
                                    injection={"fractions": [0.3], "runs": 20})
        self.assertEqual((code, report["reason"]), (3, "too-little-power"), report.get("detail"))  # 20 runs cannot see the null at this error rate; the injection still runs
        alone = report["injection"]["points"][1]["background_alone"]
        self.assertGreater(alone["mean_z"], report["tests"]["mean_calibrated_z"] + 0.2)
        self.assertTrue(any("background alone" in n for n in report["notes"]), report["notes"])

    def test_pooled_cut_is_named(self):
        code, report, _ = self.call("--jobs", "2", background=toys(25, 12_000), classifier=self.user_chain("pooled"))
        self.assertTrue(any("no fold per event" in n for n in report["notes"]), report)
        self.assertEqual((code, report["reason"]), (3, "fold-offset"))

    def test_constant_scores_are_named(self):
        code, report, _ = self.call("--jobs", "2", background=toys(35, 12_000), classifier=self.user_chain("constant"))
        self.assertEqual((code, report["reason"]), (3, "random-cut"))
        self.assertTrue(any("100% of the events" in n for n in report["notes"]), report["notes"])

    def test_correlation_stress(self):
        """x0 that follows the mass with 1 sd per sd makes a bump (the mean mass in the region is above the one of the sidebands); 0.0001 sd per sd makes none."""
        code, report, _ = self.call("--jobs", "2", background=toys(36, 40_000), classifier=self.user_chain("folds"), sculpting=1.0, spread_ratio=3, error_rate=0.05,
                                    correlation_stress={"feature": "x0", "amounts": [0.0001, 1.0], "runs": 20})
        self.assertEqual(code, 0, report.get("detail"))
        weak, strong = report["correlation_stress"]["points"]
        self.assertEqual((weak["runs"], weak["found"], strong["found"]), (20, False, True), (weak, strong))
        self.assertGreater(strong["mean_calibrated_z"], 0.5)
        self.assertLess(abs(weak["mean_calibrated_z"]), 0.5)

    def test_faults_of_the_command(self):
        table = toys(26, 12_000)
        for mode, code, words in (("break", 3, "no licence"), ("gap", 2, "exactly once"), ("nan", 2, "no finite number"), ("nofold", 2, "has no fold"), ("massfold", 2, "the fold depends on mass")):
            with self.subTest(mode=mode):
                found, report, _ = self.call(background=table, classifier=self.user_chain(mode))
                self.assertEqual(found, code)
                self.assertIn(words, report.get("detail", "") + report.get("error", ""))
                self.assert_nothing_left()
        found, report, _ = self.call(background=table, classifier=self.user_chain("wait", "mark"), timeout_s=1.5)
        self.assertEqual((found, report["reason"]), (3, "command-failed"))
        self.assertIn("timeout_s = 1.5", report["detail"])
        self.assertEqual(self.call(background=table, classifier={"command": "/no/such/program {events} {scores}"})[1]["reason"], "command-failed")

    def test_no_shell(self):
        (self.folder / "note.py").write_text("import json, sys\njson.dump(sys.argv[3:], open('arguments.json', 'w'))\nsys.exit(1)\n")
        self.call(background=toys(27, 12_000), classifier={"command": f"{shlex.quote(sys.executable)} note.py {{events}} {{scores}} '; touch made' $HOME `id` > x"})
        self.assertEqual(json.loads((self.folder / "arguments.json").read_text()), ["; touch made", "$HOME", "`id`", ">", "x"])
        self.assertFalse((self.folder / "made").exists())

    def test_the_command_cannot_see_the_injection(self):
        for name, values in signal_toys(28, 2000).items():
            if name == "mass":
                np.save(self.folder / "signal_mass.npy", values)
        np.save(self.folder / "signal_x.npy", np.column_stack([signal_toys(28, 2000)[f] for f in ("x0", "x1")]))
        chain = self.chain(classifier=self.user_chain("folds"), injection={"fractions": [0.5]})
        table = toys(29, 3000)
        sample = {"x": np.column_stack([table["x0"], table["x1"]]), "mass": table["mass"], "event": np.arange(3000)}
        rng = np.random.default_rng(29)
        mixed = chain.shuffled(chain.with_signal(sample, 0.5, rng), rng)
        count = int(mixed["injected"].sum())
        mean = 0.5 * ((table["mass"] >= 140) & (table["mass"] < 160)).sum()
        self.assertAlmostEqual(count, mean, delta=5 * math.sqrt(mean))
        for column in (np.arange(len(mixed["mass"])), mixed["event"]):  # neither the row nor the event number tells
            self.assertGreater(stats.ks_2samp(column[mixed["injected"]], column[~mixed["injected"]]).pvalue, 1e-4)
        written = {}
        chain.call = lambda command, fields, out, name: (written.update(header=Path(fields["events"]).read_text().splitlines()[0]), sys.exit())
        with self.assertRaises(SystemExit):
            chain.scores(mixed, 0, "injection")
        self.assertEqual(written["header"], "row,event,x0,x1,mass,in_signal_region")

    def test_interruption_leaves_nothing(self):
        table = toys(30, 12_000)
        np.savez(self.folder / "background.npz", **table)
        (self.folder / "out").mkdir()
        (self.folder / "out" / "report.json").write_text("earlier")
        mark = self.folder / "mark"
        (self.folder / "config.json").write_text(json.dumps(settings(classifier=self.user_chain("wait", mark))))
        for number in (signal.SIGTERM, signal.SIGINT):
            mark.unlink(missing_ok=True)
            running = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "--background", str(self.folder / "background.npz"), "--config", str(self.folder / "config.json"),
                                        "--out-dir", str(self.folder / "out"), "--jobs", "2"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                       env={**os.environ, **THREADS, "TMPDIR": str(self.folder)})
            limit = time.time() + 60
            while not mark.exists() and running.poll() is None and time.time() < limit:
                time.sleep(0.05)
            if not mark.exists():
                running.terminate()
                self.fail(f"the classifier did not start: {running.communicate(timeout=60)}")
            if Path("/proc").is_dir():
                self.assertTrue(_processes_with(mark))
            running.send_signal(number)
            out, _ = running.communicate(timeout=60)
            self.assertEqual((running.returncode, json.loads(out)["reason"]), (3, "interrupted"))
            self.assertEqual(list(self.folder.glob("weak-supervision-*")), [])
            self.assertEqual([p.name for p in (self.folder / "out").iterdir()], ["report.json"])
            self.assertEqual((self.folder / "out" / "report.json").read_text(), "earlier")
            if Path("/proc").is_dir():
                self.assertEqual(_processes_with(mark), [])


def _processes_with(path):
    """Command lines in /proc that hold the path."""
    return [p for p in Path("/proc").glob("[0-9]*/cmdline") if os.fsencode(path) in _read(p)]


def _read(path):
    try:
        return path.read_bytes()
    except OSError:
        return b""


if __name__ == "__main__":
    unittest.main()
