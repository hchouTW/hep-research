"""tools/optional_selection.py: the modules each optional CI extra needs, from check-run records (SYNTHETIC records).
A module with a test the required runs skip and the extra unlocks must be selected; verify fails when it is not. A weekly
run wants full optional runs, a push to main one run of the listed modules per extra: the other form is refused."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools" / "optional_selection.py"


def record(folder: Path, modules, skipped, extra=None, shard="1/1", pool=None, timings="t"):
    folder.mkdir(parents=True, exist_ok=True)
    check = {"name": "unittest", "modules": [{"module": m, "status": "pass", "seconds": 1.0} for m in modules],
             "skipped": skipped, "plan": {"extra": extra, "shard": shard, "modules": sorted(modules),
                                         "all_modules": sorted(modules if pool is None else pool),
                                         "timings_sha256": timings}}
    (folder / "check-run-2026-10-21T000000Z.json").write_text(json.dumps({"checks": [check]}))


def run(*args):
    p = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=60)
    return p.returncode, json.loads(p.stdout)


class OptionalSelection(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = Path(self._t.name)
        mods = ["tests.a.test_x", "tests.a.test_y", "tests.b.test_z"]
        skip_x = "test_fit (tests.a.test_x.Fit.test_fit): pyhf not installed"
        skip_slow = "test_slow (tests.b.test_z.Slow.test_slow): slow: set HEP_SLOW_TESTS=1"
        record(self.d / "req1", mods[:2], [skip_x], shard="1/2", pool=mods)
        record(self.d / "req2", mods[2:], [skip_slow], shard="2/2", pool=mods)
        record(self.d / "opt", mods, [skip_slow])  # pyhf unlocks test_fit; the slow test stays skipped
        self.req = [self.d / "req1", self.d / "req2"]

    def tearDown(self):
        self._t.cleanup()

    def test_generate_selects_the_module_with_the_unlocked_test(self):
        out = self.d / "sel.json"
        code, rep = run("generate", "--required", *self.req, "--optional", f"pyhf={self.d / 'opt'}", "--out", out)
        self.assertEqual(code, 0, rep)
        self.assertEqual(json.loads(out.read_text())["extras"], {"pyhf": ["tests.a.test_x"]})
        code, rep = run("verify", "--required", *self.req, "--optional", f"pyhf={self.d / 'opt'}", "--selection", out)
        self.assertEqual((code, rep["status"]), (0, "ok"), rep)

    def test_verify_fails_when_the_module_is_not_listed(self):
        sel = self.d / "sel.json"
        sel.write_text(json.dumps({"extras": {"pyhf": ["tests.a.test_y"]}}))
        code, rep = run("verify", "--required", *self.req, "--optional", f"pyhf={self.d / 'opt'}", "--selection", sel)
        self.assertEqual(code, 1, rep)
        self.assertIn("tests.a.test_x", rep["unlisted"]["pyhf"])

    def test_a_selective_optional_run_is_not_evidence(self):
        record(self.d / "sel-run", ["tests.a.test_x"], [], extra="pyhf")
        code, rep = run("generate", "--required", *self.req, "--optional", f"pyhf={self.d / 'sel-run'}")
        self.assertEqual(code, 2, rep)
        self.assertIn("full run", rep["error"])

    def test_a_missing_required_shard_is_refused(self):
        # without the shard that holds test_x nothing looks unlocked, so verify would pass
        sel = self.d / "sel.json"
        sel.write_text(json.dumps({"extras": {"pyhf": ["tests.a.test_y"]}}))
        code, rep = run("verify", "--required", self.d / "req2", "--optional", f"pyhf={self.d / 'opt'}", "--selection", sel)
        self.assertEqual(code, 2, rep)
        self.assertIn("required run must be a full run", rep["error"])

    def test_an_extra_without_a_record_is_refused(self):
        sel = self.d / "sel.json"
        sel.write_text(json.dumps({"extras": {"pyhf": ["tests.a.test_x"], "ROOT": []}}))
        code, rep = run("verify", "--required", *self.req, "--optional", f"pyhf={self.d / 'opt'}", "--selection", sel)
        self.assertEqual(code, 2, rep)
        self.assertIn("['ROOT']", rep["error"])

    def verify_push(self, listed, *folders, required=None):
        sel = self.d / "sel.json"
        sel.write_text(json.dumps({"extras": listed}))
        return run("verify", "--form", "selected", "--required", *(required or self.req), "--optional",
                   *(f"{name}={self.d / folder}" for name, folder in folders), "--selection", sel)

    def test_a_push_wants_one_run_of_the_listed_modules_per_extra(self):
        x, y = "tests.a.test_x", "tests.a.test_y"
        record(self.d / "short", [x, y], [], extra="pyhf")
        record(self.d / "less", [x], [], extra="pyhf")
        record(self.d / "root", [y], [], extra="ROOT")
        self.assertEqual(self.verify_push({"pyhf": [x, y], "ROOT": [y]}, ("pyhf", "short"), ("ROOT", "root"))[0], 0)
        for name, listed, folders, error in (
                ("an extra has no run", {"pyhf": [x, y], "ROOT": [y]}, [("pyhf", "short")], "['ROOT']"),
                ("a full run", {"pyhf": [x, y]}, [("pyhf", "opt")], "found ['full']"),
                ("the run of another extra", {"pyhf": [y]}, [("pyhf", "root")], "found ['ROOT']"),
                ("two runs", {"pyhf": [x, y]}, [("pyhf", "short"), ("pyhf", "less")], "one selective run"),
                ("a listed module did not run", {"pyhf": [x, y]}, [("pyhf", "less")], f"not run ['{y}']"),
                ("a module that is not listed ran", {"pyhf": [x]}, [("pyhf", "short")], f"not listed ['{y}']")):
            with self.subTest(name):
                code, rep = self.verify_push(listed, *folders)
                self.assertEqual(code, 2, rep)
                self.assertIn(error, rep["error"])
        code, rep = self.verify_push({"pyhf": [x, y]}, ("pyhf", "short"), required=[self.d / "req2"])
        self.assertEqual(code, 2, rep)  # a missing shard of the required run

    def test_a_weekly_run_refuses_the_short_form(self):
        record(self.d / "short", ["tests.a.test_x"], [], extra="pyhf")
        sel = self.d / "sel.json"
        sel.write_text(json.dumps({"extras": {"pyhf": ["tests.a.test_x"]}}))
        for form in ([], ["--form", "full"]):
            code, rep = run("verify", *form, "--required", *self.req, "--optional", f"pyhf={self.d / 'short'}", "--selection", sel)
            self.assertEqual(code, 2, rep)
            self.assertIn("full run", rep["error"])

    def test_a_push_finds_an_unlisted_module_in_the_skip_reasons(self):
        """No run has shown what the extra unlocks there; the reason of the skip names its package."""
        record(self.d / "short", ["tests.a.test_y"], [], extra="pyhf")
        code, rep = self.verify_push({"pyhf": ["tests.a.test_y"]}, ("pyhf", "short"))
        self.assertEqual((code, list(rep["unlisted"]["pyhf"])), (1, ["tests.a.test_x"]), rep)

    def test_the_package_named_in_a_reason_decides_the_extra(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("optional_selection", TOOL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        skips = ["test_a (tests.a.test_x.Fit.test_a): needs Uproot", "setUpClass (tests.a.test_y.Io): uproot/awkward not installed",
                 "setUpModule (tests.b.test_z): no PyTorch here", "test_b (tests.a.test_x.Fit.test_b) (half='uproot'): slow",
                 "test_c (tests.b.test_z.Os.test_c): running as root", "test_d (tests.a.test_x.Fit.test_d): no PyROOT here"]
        required = [{"modules": [{"module": m} for m in ("tests.a.test_x", "tests.a.test_y", "tests.b.test_z")], "skipped": skips}]
        found = {extra: sorted(mod.named(required, extra)) for extra in mod.PACKAGES}
        self.assertEqual(found, {"pyhf": [], "root-uproot": ["tests.a.test_x", "tests.a.test_y"], "hepdata": [],
                                 "columnar": ["tests.a.test_x", "tests.a.test_y"], "torch-cpu": ["tests.b.test_z"],
                                 "ROOT": ["tests.a.test_x"]})
        listed = json.loads(mod.SELECTION.read_text(encoding="utf-8"))["extras"]
        self.assertEqual(set(mod.PACKAGES), set(listed))

    def verify_shards(self, *shards):
        """shards: (name of the folder, modules, skipped, shard, keyword arguments of record)."""
        pool = ["tests.a.test_x", "tests.a.test_y", "tests.b.test_z"]
        folders = []
        for name, modules, skipped, shard, more in shards:
            record(self.d / name, modules, skipped, shard=shard, **{"pool": pool, **more})
            folders.append(f"pyhf={self.d / name}")
        sel = self.d / "sel.json"
        sel.write_text(json.dumps({"extras": {"pyhf": ["tests.a.test_y"]}}))
        return run("verify", "--required", *self.req, "--optional", *folders, "--selection", sel)

    def test_the_shards_of_a_full_run_are_evidence_together(self):
        """Like the whole run: the unlocked test is found, and the slow test, skipped in the other shard, is not."""
        slow = "test_slow (tests.b.test_z.Slow.test_slow): slow: set HEP_SLOW_TESTS=1"
        for first, second in ((["tests.a.test_x"], ["tests.a.test_y", "tests.b.test_z"]),
                              (["tests.a.test_y"], ["tests.a.test_x", "tests.b.test_z"])):
            code, rep = self.verify_shards(("one", first, [], "1/2", {}), ("two", second, [slow], "2/2", {}))
            self.assertEqual((code, rep["unlisted"]),
                             (1, {"pyhf": {"tests.a.test_x": ["test_fit (tests.a.test_x.Fit.test_fit)"]}}), rep)

    def test_an_incomplete_split_is_not_evidence(self):
        one, two = ["tests.a.test_x"], ["tests.a.test_y", "tests.b.test_z"]
        whole = ("two", two, [], "2/2", {})
        cases = {"a shard is missing": [whole],
                 "a shard twice": [("one", one, [], "2/2", {}), whole],
                 "a shard of another split": [("one", one, [], "1/3", {}), whole],
                 "two whole runs": [("one", one + two, [], "1/1", {}), ("two", one + two, [], "1/1", {})],
                 "a module in no shard": [("one", one, [], "1/2", {}), ("two", two[:1], [], "2/2", {})],
                 "a module in two shards": [("one", one + two[:1], [], "1/2", {}), whole],
                 "other timings": [("one", one, [], "1/2", {"timings": "u"}), whole],
                 "another module list": [("one", one, [], "1/2", {"pool": one + two + ["tests.c.test_new"]}), whole],
                 "a selective run beside a shard": [("one", one, [], "1/2", {"extra": "pyhf"}), whole]}
        for name, shards in cases.items():
            with self.subTest(name):
                code, rep = self.verify_shards(*shards)
                self.assertEqual((code, rep["status"]), (2, "rejected"), rep)


if __name__ == "__main__":
    unittest.main()
