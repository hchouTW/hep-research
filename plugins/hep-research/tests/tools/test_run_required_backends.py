"""tools/run_required_backends.py --no-skips: a module whose skips are unverified evidence (here the slow-tier
published-table tests run without HEP_SLOW_TESTS) passes without the flag, since no skip names a required backend,
and fails with it; the report lists every skipped test. --allow-skip-reason: a skip meant for the backend's absence
is allowed, any other skip naming the backend still fails. --from-ledger: the ledger's oracle nodes run one by one and
each outcome is classified by the records' requires (environment error, unverified, does not hold, skipped). --shard
runs one part of the modules or nodes and --reconcile accepts only the complete, passing parts of one gate."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "run_required_backends.py"
MODULE = "tests.core.test_published_tables"
WORKFLOWS = ROOT.parents[1] / ".github" / "workflows"


def run(*extra, module=MODULE):
    env = {k: v for k, v in os.environ.items() if k != "HEP_SLOW_TESTS"}
    proc = subprocess.run([sys.executable, str(TOOL), "--require", "json", "--modules", module, *extra], cwd=ROOT,
                          env=env, capture_output=True, text=True, timeout=300)
    return proc.returncode, json.loads(proc.stdout)


class NoSkipsTests(unittest.TestCase):
    def test_skips_pass_unless_no_skips_is_given(self):
        code, report = run()
        self.assertEqual(code, 0, report)
        self.assertGreater(report["skipped"], 0)
        self.assertNotIn("skipped_tests", report)
        code, report = run("--no-skips")
        self.assertEqual(code, 1, report)
        self.assertFalse(report["ok"])
        self.assertEqual(len(report["skipped_tests"]), report["skipped"])
        self.assertTrue(all("HEP_SLOW_TESTS" in s for s in report["skipped_tests"]), report["skipped_tests"])


class AllowSkipReasonTests(unittest.TestCase):
    FIXTURE = "tests.tools.required_backend_fixture"

    def test_only_the_allowed_reason_is_excused(self):
        code, report = run(module=self.FIXTURE)
        self.assertEqual((code, len(report["skipped_for_a_required_backend"])), (1, 2), report)
        code, report = run("--allow-skip-reason", "only meaningful when json is not installed", module=self.FIXTURE)
        self.assertEqual(code, 1, report)
        self.assertEqual([s.split(": ")[0].rsplit(".", 1)[-1] for s in report["skipped_for_a_required_backend"]],
                         ["test_needs_the_backend"])
        self.assertEqual(len(report["skips_allowed_by_reason"]), 1)
        code, report = run("--allow-skip-reason", "only meaningful when json is not installed",
                           "--allow-skip-reason", "json not installed", module=self.FIXTURE)
        self.assertEqual((code, report["ok"]), (0, True), report)

class FromLedgerTests(unittest.TestCase):
    NODE = "tests/tools/ledger_backend_fixture.py::Fixture::"
    EXPECT = {"test_holds": ("pass", [], []), "test_needs_an_absent_core_dependency": (
        "environment-error", ["hep_fixture_absent_core"], []), "test_needs_an_absent_backend": (
        "unverified", [], ["hep_fixture_absent_backend"]), "test_does_not_hold": ("does-not-hold", [], []),
        "test_skips_for_the_slow_tier": ("skipped", [], []),
        "test_imports_an_undeclared_module": ("environment-error", [], [])}

    def run_ledger(self, methods, *extra):
        fixes = [{"id": f"E{i}", "independence": [{"kind": "analytic", "test": self.NODE + m, "basis": "locator",
                                                   "detail": "-", "requires": {"core": self.EXPECT[m][1],
                                                                               "backend": self.EXPECT[m][2]}}]}
                 for i, m in enumerate(methods)]
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.json"
            ledger.write_text(json.dumps({"fixes": fixes}))
            proc = subprocess.run([sys.executable, str(TOOL), "--from-ledger", str(ledger), *extra], cwd=ROOT,
                                  capture_output=True, text=True, timeout=300)
        return proc.returncode, json.loads(proc.stdout)

    def test_each_outcome_is_classified_by_the_records_requires(self):
        code, report = self.run_ledger(list(self.EXPECT))
        self.assertEqual(code, 1, report)
        self.assertEqual({r["node"].rsplit("::", 1)[1]: r["class"] for r in report["node_results"]},
                         {m: e[0] for m, e in self.EXPECT.items()})
        self.assertEqual(report["classes"], {"pass": 1, "environment-error": 2, "unverified": 1, "does-not-hold": 1,
                                             "skipped": 1})
        self.assertEqual(report["modules"], ["tests.tools.ledger_backend_fixture"])
        self.assertEqual(report["modules_not_in_MODULES"], ["tests.tools.ledger_backend_fixture"])
        self.assertEqual(len(report["problems"]), 3, report["problems"])

    def test_unverified_and_skipped_fail_only_with_no_skips(self):
        for methods, extra, want in ((["test_holds"], (), 0), (["test_holds"], ("--no-skips",), 0),
                                     (["test_needs_an_absent_backend", "test_skips_for_the_slow_tier"], (), 0),
                                     (["test_needs_an_absent_backend"], ("--no-skips",), 1),
                                     (["test_skips_for_the_slow_tier"], ("--no-skips",), 1),
                                     (["test_needs_an_absent_backend"], ("--require", "hep_fixture_absent_backend"), 1),
                                     (["test_does_not_hold"], (), 1),
                                     (["test_needs_an_absent_core_dependency"], (), 1)):
            with self.subTest(methods=methods, extra=extra):
                code, report = self.run_ledger(methods, *extra)
                self.assertEqual((code, report["ok"]), (want, want == 0), report)

    def test_the_shipped_ledger_nodes_and_modules(self):
        sys.path.insert(0, str(ROOT / "tools"))
        from run_required_backends import LEDGER, MODULES, ledger_nodes, node_module
        nodes = ledger_nodes(LEDGER)
        doc = json.loads(LEDGER.read_text(encoding="utf-8"))
        self.assertEqual(set(nodes), {r["test"] for f in doc["fixes"] for r in f.get("independence", [])})
        self.assertIn("tests.skills.hep_detector.test_hep_detector_audit", {node_module(n) for n in nodes} - set(MODULES))
        self.assertEqual(nodes["tests/core/test_constants.py::PdgPackageTests::test_pid_tool_masses_equal_the_package"]
                         ["backend"], ["pdg"])

    @unittest.skipUnless((WORKFLOWS / "statistics-validation.yml").is_file(),
                         "repository checkout only (an installed plugin tree has no .github)")
    def test_the_ledger_job_installs_every_backend_the_records_require(self):
        # the job runs on release tags and weekly only: a missing backend is not seen in a pull request
        sys.path.insert(0, str(ROOT / "tools"))
        from run_required_backends import LEDGER, ledger_nodes, parse_require
        needed = {b for info in ledger_nodes(LEDGER).values() for b in info["backend"]}
        job = re.split(r"(?m)^  (?=[a-z][\w-]*:$)", (WORKFLOWS / "statistics-validation.yml").read_text(encoding="utf-8"))
        job = next(part for part in job if part.startswith("ledger-evidence:"))
        required = parse_require(re.search(r"--from-ledger --require (\S+)", job).group(1))
        self.assertEqual(needed - set(required), set())
        for name, version in required.items():
            package = {"sklearn": "scikit-learn"}.get(name, name)  # the import name is not the name to install
            self.assertIn(f'"{package}=={version}"', job)
        self.assertIn(f'"torch=={required["torch"]}"', (WORKFLOWS / "tests.yml").read_text(encoding="utf-8"))


class ShardTests(unittest.TestCase):
    MODULES = ["tests.tools.required_backend_fixture", "tests.tools.ledger_backend_fixture", MODULE]

    def reports(self, folder, n=2):
        """The reports of the n parts, run for real on three small modules."""
        out = []
        for k in range(1, n + 1):
            path = Path(folder) / f"part-{k}" / "gate.json"
            path.parent.mkdir()
            run("--shard", f"{k}/{n}", "--out", str(path), "--allow-skip-reason", "json", module=",".join(self.MODULES))
            out.append(json.loads(path.read_text(encoding="utf-8")))
        return out

    def test_the_parts_are_the_whole_list_and_a_defect_is_refused(self):
        sys.path.insert(0, str(ROOT / "tools"))
        from run_required_backends import digest, reconcile
        with tempfile.TemporaryDirectory() as td:
            made = self.reports(td)
            ran = [m for r in made for m in r["unit_seconds"]]
            self.assertEqual(sorted(ran), sorted(self.MODULES))
            for r in made:  # the fixtures contain tests that fail on purpose
                r.update(ok=True, problems=[], commit="c")
            self.assertEqual(reconcile(made, 2, "c"), [])

            def edited(change):
                docs = json.loads(json.dumps(made))
                change(docs)
                return "; ".join(reconcile(docs, 2, "c"))

            first = made[0]["plan"]["units"][0]
            for change, message in (
                    (lambda d: d.pop(0), "part 1/2: 0 reports"), (lambda d: d.append(d[0]), "part 1/2: 2 reports"),
                    (lambda d: d[1].update(ok=False), "part 2/2 did not pass"),
                    (lambda d: d[1].update(commit="other"), "commit other, not c"),
                    (lambda d: d[1].update(required={"numpy": None}), "different requirements"),
                    (lambda d: d[1]["options"].update(no_skips=True), "different options"),
                    (lambda d: d[0]["unit_seconds"].pop(first), "what ran is not its plan"),
                    (lambda d: (d[0]["plan"]["units"].remove(first), d[0]["unit_seconds"].pop(first)), f"{first} in no part"),
                    (lambda d: (d[1]["plan"]["units"].append(first), d[1]["unit_seconds"].update({first: 1})),
                     f"{first} in two parts"),
                    (lambda d: d[1]["plan"].update(all_units=["x"], all_units_sha256=digest(["x"])), "same list and timings"),
                    (lambda d: d[1].pop("plan"), "part 2/2: 0 reports")):
                with self.subTest(message=message):
                    self.assertIn(message, edited(change))

            def command(*extra):
                proc = subprocess.run([sys.executable, str(TOOL), "--reconcile", td, "--shards", "2", *extra], cwd=ROOT,
                                      capture_output=True, text=True, timeout=300)
                return proc.returncode, json.loads(proc.stdout)

            for k, r in enumerate(made, 1):
                (Path(td) / f"part-{k}" / "gate.json").write_text(json.dumps(r))
            self.assertEqual(command("--sha", "c", "--modules", ",".join(self.MODULES))[0], 0)
            code, rep = command("--folder", "tests/contracts")
            self.assertEqual(code, 1)
            self.assertIn("the parts split another list", rep["problems"][0])

    def test_a_bad_shard_and_an_empty_folder_are_refused(self):
        for extra in (["--modules", MODULE, "--shard", "3/2"], ["--modules", MODULE, "--shard", "x"],
                      ["--folder", "release-manifests"], ["--reconcile", "tests/no-such-folder", "--shards", "2"]):
            proc = subprocess.run([sys.executable, str(TOOL), "--require", "json", *extra], cwd=ROOT,
                                  capture_output=True, text=True, timeout=300)
            self.assertEqual(proc.returncode, 2, proc.stderr[-300:])

    def test_the_tests_keep_the_callers_thread_settings(self):
        """Importing the shard planner of run_all_checks.py must not set one BLAS thread for the tests run here."""
        code = ("import os, sys; sys.path.insert(0, 'tools'); os.environ.pop('OMP_NUM_THREADS', None); "
                "import run_required_backends as r; r._runner(); print(os.environ.get('OMP_NUM_THREADS'))")
        proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=300)
        self.assertEqual(proc.stdout.strip(), "None", proc.stderr[-300:])


class VersionMatchTests(unittest.TestCase):
    def test_a_requirement_without_a_local_label_ignores_the_installed_label(self):
        sys.path.insert(0, str(ROOT / "tools"))
        from run_required_backends import version_matches
        for installed, required, want in (("2.14.1+cpu", "2.14.1", True), ("2.14.1", "2.14.1", True),
                                          ("2.14.1+cpu", "2.14.1+cpu", True), ("2.14.1", "2.14.1+cpu", False),
                                          ("2.14.1+cu124", "2.14.1+cpu", False), ("2.14.10", "2.14.1", False),
                                          ("2.14.1.post1", "2.14.1", False), (None, "2.14.1", False)):
            with self.subTest(installed=installed, required=required):
                self.assertEqual(version_matches(installed, required), want)

if __name__ == "__main__":
    unittest.main()
