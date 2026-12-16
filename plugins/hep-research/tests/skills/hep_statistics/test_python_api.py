"""hep-statistics R9: the Python API (skills/hep-statistics/scripts/hep_statistics) gives the CLI's output byte for byte.

- Every Step 0 default tool has an entry point: the frozen list of the R4 record (development record; source
  repository only; skipped where absent) and every tool in the Default column of the SKILL.md Step 0 table (so T2's
  re-pointed efficiency default is covered when it lands).
- Oracle: for every entry point, on the tiny inputs of the routing test (ROUTES of test_core_stats_guide) or a stated
  input, the API result (exit code, stdout bytes) equals a subprocess run of the CLI command the Result names.
- Negative benchmarks: a refused input (exit 2 JSON), an argparse error (exit 2, usage on stderr) and a missing
  optional dependency (RooFitResult without PyROOT, exit 3) are identical too, stderr included.
- Label and ledger propagation: the status label, applicability block and assumption ledger are the tool's own (the
  bytes are equal); the provenance block names the tool's modules, never this package; HEP_RESEARCH_REPRODUCIBLE=1
  rounds in both.
- Isolation: the caller's plugin modules, sys.path and sys.argv are unchanged after a call.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))
import hep_statistics as hs  # noqa: E402
from hep_statistics import api  # noqa: E402
from tests.skills.hep_statistics.test_core_stats_guide import ROUTES  # noqa: E402

RECORD = PLUGIN / "docs" / "dev" / "hep-statistics-plan" / "R4.md"
AMS_C90 = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets" / "positron-to-electron-ratio-br-2018.json"
try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAVE_SCIPY = True
except ImportError:
    HAVE_SCIPY = False

# entry points whose input is not in ROUTES: (args, input document or None)
EXTRA = {
    "efficiency_interval": (["--k", "3", "--n", "10"], None),
    "c90_fit": ([], {"status": "synthetic", "measurement": str(AMS_C90),
                     "start": {"c": 0.5, "t_half_days": 0.0, "transition_days": 600.0}}),
    "roofit_result": (["--file", "absent.root", "--name", "fit", "--edm-max", "1e-3"], None),
}


def cli(argv, env=None, cwd=PLUGIN):
    cmd = [sys.executable, str(PLUGIN / argv[1]), *argv[2:]]
    return subprocess.run(cmd, capture_output=True, cwd=str(cwd), env=env, timeout=600)


def frozen_list() -> list[str]:
    text = RECORD.read_text(encoding="utf-8")
    section = text.split("## Step 0 default tools", 1)[1].split("### First 10 to migrate", 1)[0]
    return [line.split("`")[1] for line in section.splitlines() if line[:1].isdigit() and "`" in line]


def named(spec) -> str:
    return spec.tool + (f" {spec.subcommand}" if spec.subcommand else "")


def call_for(name: str, scratch_dir: Path):
    """(args, input) for one entry point: the ROUTES arguments with '@IN' turned into the API's input."""
    spec = hs.ENTRY_POINTS[name]
    if name in EXTRA:
        args, doc = EXTRA[name]
        if doc is None:
            return list(args), None
        path = scratch_dir / "in.json"     # a file, so that the CLI rerun reads the same path
        path.write_text(json.dumps(doc), encoding="utf-8")
        return list(args), str(path)
    route = ROUTES.get((spec.tool, spec.subcommand))
    if route is None:
        return None
    args, doc = route
    args = list(args)
    path = None
    if doc is not None:
        path = scratch_dir / "in.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
    if "@IN" in args:
        i = args.index("@IN")
        if spec.input_option == "positional":
            del args[i]
        else:
            assert args[i - 1] == spec.input_option, (name, args)
            del args[i - 1:i + 1]
    elif spec.input_option == "positional" and args and not args[0].startswith("-"):
        path = PLUGIN / args.pop(0)     # combine_measurements: a committed example file
    elif spec.input_option and spec.input_option in args:
        i = args.index(spec.input_option)
        path = PLUGIN / args[i + 1]     # simcal_chain --contract <committed file>
        del args[i:i + 2]
    return args, (str(path) if path is not None else None)


class EveryStep0ToolHasAnEntryPoint(unittest.TestCase):
    def test_frozen_list_of_the_r4_record(self):
        if not RECORD.is_file():
            self.skipTest("the R4 record is not shipped (upload package)")
        listed = frozen_list()
        self.assertEqual(len(listed), 26)
        have = {named(s) for s in hs.ENTRY_POINTS.values() if s.step0}
        self.assertEqual(sorted(set(listed) - have), [])

    def test_default_column_of_the_step0_table(self):
        from tests.skills.hep_statistics.test_step0_decision_tree import default_tools
        have = {(s.tool, s.subcommand) for s in hs.ENTRY_POINTS.values() if s.step0}
        # `projection` is a label in the Default column, not a subcommand (R4 record)
        routed = {t for t in default_tools() if t[1] != "projection"}
        self.assertGreaterEqual(len(routed), 20)
        self.assertEqual(sorted((named(hs.api.EntryPoint(*t, None)) for t in routed if t not in have)), [])

    def test_every_entry_point_is_a_function_and_a_file(self):
        for name, spec in hs.ENTRY_POINTS.items():
            self.assertTrue(callable(getattr(hs, name)), name)
            self.assertTrue((PLUGIN / spec.tool).is_file(), spec.tool)
            self.assertIn(spec.input_option, (None, "positional", "--input", "--contract", "--cli-output"), name)

    def test_options_become_flags(self):
        self.assertEqual(api.options_to_flags({"sigma_b": 0.5, "plain_construction": True, "seed": None,
                                               "prior": ["a=flat", "b=flat"], "x": False}),
                         ["--sigma-b", "0.5", "--plain-construction", "--prior", "a=flat", "--prior", "b=flat"])
        self.assertEqual(float(api.options_to_flags({"b": 0.1 + 0.2})[1]), 0.1 + 0.2)  # str(float) round-trips


@unittest.skipUnless(HAVE_SCIPY, "NumPy and SciPy are needed by several Step 0 tools")
class ApiEqualsCli(unittest.TestCase):
    """The oracle: identical exit code and stdout bytes for every entry point."""

    def test_every_entry_point(self):
        covered, absent = [], []
        for name in hs.ENTRY_POINTS:
            if name == "c90_fit" and not AMS_C90.is_file():
                absent.append(name)     # the AMS-02 dataset records are absent (no-AMS run)
                continue
            with self.subTest(entry=name), tempfile.TemporaryDirectory() as td:
                plan = call_for(name, Path(td))
                if name == "result_artifact":
                    first = hs.cls_limit(n=2, b=3.7, cl=0.95)
                    out = str(Path(td) / "artifact.json")
                    r = hs.result_artifact(input=first, poi="mu", construction="asymptotic", test_statistic="q",
                                           label="synthetic", artifact_id="api-check", out=out,
                                           created="2026-12-10")
                    api_artifact = Path(out).read_bytes()
                    argv = list(r.argv)
                    argv[argv.index("--cli-output") + 1] = str(Path(td) / "cli.json")
                    Path(td, "cli.json").write_bytes(first.stdout_bytes)
                    cp = cli(argv)
                    self.assertEqual(Path(out).read_bytes(), api_artifact)   # the written artifact too
                else:
                    self.assertIsNotNone(plan, f"{name}: no input in ROUTES or EXTRA")
                    args, inp = plan
                    r = getattr(hs, name)(*args, input=inp)
                    cp = cli(r.argv)
                self.assertEqual((r.exit_code, r.stdout_bytes), (cp.returncode, cp.stdout),
                                 (name, r.argv, r.stderr[-600:], cp.stderr.decode()[-600:]))
                self.assertNotIn("Traceback", r.stderr)
                self.assertIsNotNone(r.json, name)
                covered.append(name)
        self.assertEqual(len(covered) + len(absent), len(hs.ENTRY_POINTS))

    def test_provenance_names_the_tool_not_the_api(self):
        r = hs.fc_interval(n=2, b=1, cl=0.9)
        paths = r.json["trace"]["code_paths"]
        self.assertIn("core/stats/poisson_diagnostics.py", paths)
        self.assertFalse([p for p in paths if "hep_statistics" in p], paths)

    def test_applicability_and_ledger_are_the_tools_own(self):
        r = hs.cls_limit(n=2, b=3.7, cl=0.95)
        doc = r.json
        cp = cli(r.argv)
        self.assertEqual(json.loads(cp.stdout)["assumption_ledger"], doc["assumption_ledger"])
        self.assertIn("applicability", json.dumps(doc))

    def test_dict_input_equals_a_file_input(self):
        doc = ROUTES[("skills/hep-statistics/scripts/split_consistency.py", None)][1]
        a = hs.split_consistency(input=doc)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "in.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            b = hs.split_consistency(input=str(p))
        tmp_a = a.argv[a.argv.index("--input") + 1]

        def masked(out: str, path: str) -> str:   # the path as JSON writes it (non-ASCII escaped), then as given
            return out.replace(json.dumps(path)[1:-1], "@IN").replace(path, "@IN")

        self.assertEqual(masked(a.stdout, tmp_a), masked(b.stdout, str(p)))
        self.assertEqual(a.exit_code, b.exit_code)

    def test_reproducible_switch_rounds_in_both(self):
        env = dict(os.environ, HEP_RESEARCH_REPRODUCIBLE="1")
        old = os.environ.get("HEP_RESEARCH_REPRODUCIBLE")
        os.environ["HEP_RESEARCH_REPRODUCIBLE"] = "1"
        try:
            r = hs.li_ma_significance(on=30, off=100, alpha=0.1)
        finally:
            if old is None:
                del os.environ["HEP_RESEARCH_REPRODUCIBLE"]
            else:
                os.environ["HEP_RESEARCH_REPRODUCIBLE"] = old
        cp = cli(r.argv, env=env)
        self.assertEqual((r.exit_code, r.stdout_bytes), (cp.returncode, cp.stdout))


class FailuresAreIdentical(unittest.TestCase):
    """Negative benchmarks: refusals, usage errors and missing dependencies, stderr included."""

    def assert_same(self, r):
        cp = cli(r.argv)
        self.assertEqual((r.exit_code, r.stdout_bytes, r.stderr_bytes), (cp.returncode, cp.stdout, cp.stderr))
        return cp

    def test_refused_input_exit_2(self):
        r = hs.cls_limit(n=-1, b=3.7)
        self.assertEqual(r.exit_code, 2)
        self.assertEqual(r.status, "rejected")
        self.assert_same(r)

    def test_usage_error_exit_2(self):
        r = hs.cls_limit(b=3.7)            # --n missing: argparse prints the usage on stderr
        self.assertEqual(r.exit_code, 2)
        self.assertIn("poisson_diagnostics.py", r.stderr)
        self.assert_same(r)

    def test_missing_dependency_or_file(self):
        r = hs.roofit_result(file="absent.root", name="fit", edm_max=1e-3)
        self.assertIn(r.exit_code, (2, 3))
        self.assert_same(r)

    def test_input_where_none_is_taken(self):
        with self.assertRaises(TypeError):
            hs.cls_limit(input={"n": 2})
        with self.assertRaises(FileNotFoundError):
            hs.run("core/stats/no_such_tool.py")


class CallerStateIsKept(unittest.TestCase):
    def test_modules_path_and_argv(self):
        import core.status as caller_status
        before_path, before_argv = list(sys.path), list(sys.argv)
        hs.li_ma_significance(on=30, off=100, alpha=0.1)
        self.assertIs(sys.modules["core.status"], caller_status)
        self.assertIs(sys.modules["hep_statistics.api"], api)
        self.assertEqual(sys.path, before_path)
        self.assertEqual(sys.argv, before_argv)


if __name__ == "__main__":
    unittest.main()
