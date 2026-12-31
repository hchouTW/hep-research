"""tools/ci_plan.py (which checks a pull request runs) and its use by tools/run_all_checks.py --plan and the gate
tools/reconcile_check_runs.py --plan. A plan narrows the run only when every changed path is inside the plugin, is not
CI tooling and is bounded by the impact map; otherwise it is the full run. Skipping is never silent: an unselected part
still writes a record, every run names the plan's digest, and the gate fails a run that ran under another plan, a
part whose selection disagrees with the plan, or shards that do not cover exactly the selected modules."""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(ROOT))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PLAN = _load("ci_plan")
REC = _load("reconcile_check_runs")
REGISTRY = json.loads((ROOT / "contracts" / "rules" / "registry.json").read_text(encoding="utf-8"))
EVERY = PLAN._runner().test_modules()
AMS = PLAN.ams_modules()
P = "plugins/hep-research/"


def plan(*paths):
    return PLAN.plan_for(list(paths), EVERY, REGISTRY)


class Planning(unittest.TestCase):
    def test_a_bounded_change_selects_its_modules_and_parts(self):
        p = plan(P + "contracts/permit.py", P + "CHANGELOG.md")
        self.assertFalse(p["full"], p["reasons"])
        self.assertIn("tests.contracts.test_permits", p["modules"])
        self.assertLess(len(p["modules"]), len(EVERY))
        self.assertEqual(p["parts"], ["static", "ams-optional"])  # its contracts modules are in the AMS suites

    def test_the_ams_optional_check_runs_only_the_selected_modules_of_its_suites(self):
        p = plan(P + "contracts/permit.py")
        self.assertEqual(p["ams_optional_modules"], sorted(set(p["modules"]) & set(AMS)))
        self.assertTrue(0 < len(p["ams_optional_modules"]) < len(AMS))
        none = plan(P + "CHANGELOG.md")                                  # no selected module is in its suites
        self.assertEqual((none["ams_optional_modules"], none["parts"]), ([], ["static"]))
        named = plan(P + "profiles/registry.json")                       # the impact map names the part: all of it
        self.assertEqual((named["ams_optional_modules"], "ams-optional" in named["parts"]), (AMS, True))
        self.assertEqual(plan(P + "tools/check_ams_optional.py")["ams_optional_modules"], AMS)  # CI tooling: full
        self.assertIn("tests.core.test_constants", AMS)
        self.assertIn("tests.examples.test_qed_prediction", AMS)

    def test_a_changed_test_module_selects_itself(self):
        p = plan(P + "tests/contracts/test_registry_keys_and_semver.py")
        self.assertFalse(p["full"], p["reasons"])
        self.assertIn("tests.contracts.test_registry_keys_and_semver", p["modules"])

    def test_what_cannot_be_bounded_is_the_full_run(self):
        cases = {"outside the plugin": [".github/workflows/tests.yml"], "outside the plugin ": ["evals/routing/run.py"],
                 "CI tooling": [P + "tools/run_all_checks.py"], "CI tooling ": [P + "requirements-ci.lock"],
                 "no impact group covers": [P + "core/stats/poisson.py"],
                 "no changed path": []}
        for reason, paths in cases.items():
            with self.subTest(reason=reason.strip()):
                p = plan(*paths)
                self.assertTrue(p["full"])
                self.assertEqual((sorted(p["modules"]), p["parts"]), (sorted(EVERY), ["static", "ams-optional"]))
                self.assertEqual(p["ams_optional_modules"], AMS)
                self.assertTrue(any(reason.strip() in r for r in p["reasons"]), p["reasons"])

    def test_a_changed_test_helper_selects_every_module_that_imports_it(self):
        p = plan(P + "tests/contracts/design_fixtures.py")
        self.assertFalse(p["full"], p["reasons"])
        importers = PLAN.helper_importers("tests/contracts/design_fixtures.py", EVERY)
        for m in ("tests.contracts.test_design_aggregation", "tests.contracts.test_design_contracts",
                  "tests.contracts.test_design_verdicts"):
            self.assertIn(m, importers)
        self.assertLessEqual(set(importers), set(p["modules"]))

    def test_a_helper_no_test_module_imports_is_the_full_run(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "tests" / "x").mkdir(parents=True)
            (root / "tests" / "x" / "test_a.py").write_text("import json\n")
            self.assertEqual(PLAN.helper_importers("tests/x/lonely_helper.py", ["tests.x.test_a"], root), [])
            self.assertEqual(PLAN.helper_importers("tests/x/json.py", ["tests.x.test_a"], root), ["tests.x.test_a"])
            reg = copy.deepcopy(REGISTRY)  # an impact group covers the helper, so only the importer search decides
            reg["impact"].append({"id": "x", "change": "x", "patterns": ["tests/x/*.py"], "checks": [], "full": False,
                                  "not_available": []})
            p = PLAN.plan_for([P + "tests/x/lonely_helper.py"], ["tests.x.test_a"], reg, root)
            self.assertTrue(p["full"])
            self.assertIn("no test module imports it", " ".join(p["reasons"]))

    def test_one_unbounded_path_makes_the_whole_plan_full(self):
        self.assertTrue(plan(P + "contracts/permit.py", P + "core/stats/poisson.py")["full"])

    def test_a_deleted_test_module_is_dropped_and_recorded(self):
        p = PLAN.plan_for([P + "tests/contracts/test_gone_module.py"], EVERY, REGISTRY)
        self.assertNotIn("tests.contracts.test_gone_module", p["modules"])
        self.assertEqual(p["dropped"], ["tests.contracts.test_gone_module"])

    def test_the_plan_is_deterministic_and_tamper_evident(self):
        a, b = plan(P + "contracts/permit.py"), plan(P + "contracts/permit.py")
        self.assertEqual(a["plan_sha256"], b["plan_sha256"])
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "plan.json"
            f.write_text(json.dumps(a))
            self.assertEqual(PLAN.load_plan(f), a)
            f.write_text(json.dumps(dict(a, modules=a["modules"][:1])))
            with self.assertRaises(ValueError):
                PLAN.load_plan(f)

    def test_selects(self):
        p = plan(P + "contracts/permit.py", P + "CHANGELOG.md")
        self.assertTrue(PLAN.selects(p, "static"))
        self.assertTrue(PLAN.selects(p, "ams-optional"))
        self.assertFalse(PLAN.selects(plan(P + "CHANGELOG.md"), "ams-optional"))
        self.assertTrue(any(PLAN.selects(p, "units", (k, 3)) for k in (1, 2, 3)))
        empty = PLAN._finish(dict(p, modules=[], parts=[]))
        self.assertFalse(any(PLAN.selects(empty, "units", (k, 3)) for k in (1, 2, 3)))


class RunnerRecord(unittest.TestCase):
    def test_an_unselected_part_runs_nothing_and_still_writes_its_record(self):
        runner = _load("run_all_checks")
        p = plan(P + "CHANGELOG.md")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "plan.json"
            f.write_text(json.dumps(p))
            code = runner.main(["--no-cli", "--part", "ams-optional", "--plan", str(f), "--out", td])
            rec = json.loads(next(Path(td).glob("check-run-*.json")).read_text())
        self.assertEqual(code, 0)
        self.assertEqual((rec["checks"], rec["selection"]),
                         ([], {"plan_sha256": p["plan_sha256"], "full": False, "selected": False}))

    def test_a_tampered_plan_is_refused(self):
        runner = _load("run_all_checks")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "plan.json"
            f.write_text(json.dumps(dict(plan(P + "contracts/permit.py"), parts=["static", "ams-optional"])))
            self.assertEqual(runner.main(["--no-cli", "--part", "ams-optional", "--plan", str(f)]), 2)

    def test_the_ams_optional_command_carries_the_plan(self):
        runner = _load("run_all_checks")
        f = Path("ci-plan") / "plan.json"
        (name, cmd), = runner.planned_scripts("ams-optional", "py", 4, True, f)
        self.assertEqual((name, cmd[-2:]), ("ams_optional", ["--plan", str(f.resolve())]))
        self.assertNotIn("--plan", runner.planned_scripts("ams-optional", "py", 4, True)[0][1])

    def test_check_ams_optional_runs_only_the_planned_modules(self):
        ams = _load("check_ams_optional")
        p = PLAN._finish(dict(plan(P + "CHANGELOG.md"), ams_optional_modules=["tests.core.test_constants"],
                              parts=["static", "ams-optional"]))
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "plan.json"
            f.write_text(json.dumps(p))
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ams.main(["--jobs", "2", "--plan", str(f)])
        doc = json.loads(buf.getvalue())
        self.assertEqual(code, 0, doc)
        self.assertEqual(doc["modules_run"], ["tests.core.test_constants"])
        self.assertEqual(doc["selection"], {"plan_sha256": p["plan_sha256"], "full": False})
        rows = {c["name"]: c for c in doc["checks"]}
        self.assertEqual((rows["tests_core"]["status"], rows["tests_core"]["modules"]), ("pass", 1))
        self.assertEqual(rows["tests_contracts"]["status"], "skip")
        for fixed in ("ams_profile_absent", "registry", "path_b", "path_c"):  # always run
            self.assertEqual(rows[fixed]["status"], "pass", rows[fixed])


    def test_check_ams_optional_shard_runs_its_part_of_the_planned_modules_and_every_fixed_step(self):
        ams = _load("check_ams_optional")
        runner = _load("run_all_checks")
        mods = ["tests.core.test_constants", "tests.examples.test_qed_prediction"]
        p = PLAN._finish(dict(plan(P + "CHANGELOG.md"), ams_optional_modules=mods, parts=["static", "ams-optional"]))
        mine = runner.shard_modules(mods, 2, 2, runner.load_timings())
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "plan.json"
            f.write_text(json.dumps(p))
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ams.main(["--jobs", "2", "--plan", str(f), "--shard", "2/2"])
        doc = json.loads(buf.getvalue())
        self.assertEqual(code, 0, doc)
        self.assertEqual(len(mine), 1)
        self.assertEqual(doc["modules_run"], mine)
        self.assertEqual({k: doc["shard"][k] for k in ("shard", "modules", "all_modules")},
                         {"shard": "2/2", "modules": mine, "all_modules": mods})
        rows = {c["name"]: c for c in doc["checks"]}
        for fixed in ("ams_profile_absent", "registry", "path_b", "path_c",
                      "profile-tests:experiments/synthetic-collider", "profile-tests:theory/qed-benchmark"):
            self.assertEqual(rows[fixed]["status"], "pass", rows[fixed])  # in every shard
        other = "tests_core" if mine[0].startswith("tests.examples.") else "tests_paths_b_c"
        self.assertEqual((rows[other]["status"], rows[other]["reason"]), ("skip", "no module of this suite in shard 2/2"))


SHA = "a" * 40
MODULES = ["tests.a", "tests.b", "tests.c", "tests.d", "tests.e"]
CHECKS = {"static": ["check_layering"], "ams-optional": ["ams_optional"]}


def ci_plan(modules, parts, ams=()):
    return PLAN._finish({"plan_version": PLAN.PLAN_VERSION, "full": False, "reasons": [], "changed": [], "modules": modules,
                         "parts": parts, "ams_optional_modules": list(ams), "dropped": []})


def runs_for(pl, shards=(["tests.a"], ["tests.c"])):
    sel = {"plan_sha256": pl["plan_sha256"], "full": False, "selected": True}
    out = []
    for k, mods in enumerate(shards, 1):
        rows = [{"module": m, "status": "pass", "counts": {"run": 1, "failures": 0, "errors": 0, "skipped": 0}} for m in mods]
        out.append({"environment": {"python": "3.13.4"}, "git_commit": SHA, "part": "units", "selection": dict(sel),
                    "checks": [{"name": "unittest", "status": "pass", "modules": rows,
                                "plan": {"all_modules": MODULES, "modules": mods, "shard": f"{k}/{len(shards)}",
                                         "selected_modules": pl["modules"]}}]})
    for part in ("static", "ams-optional"):
        chosen = part in pl["parts"]
        out.append({"environment": {"python": "3.13.4"}, "git_commit": SHA, "part": part,
                    "selection": dict(sel, selected=chosen),
                    "checks": [{"name": n, "status": "pass"} for n in CHECKS[part]] if chosen else []})
        if chosen and part == "ams-optional":
            out[-1]["checks"][0]["detail"] = {"modules_run": list(pl["ams_optional_modules"])}
    for i, r in enumerate(out):
        r["_file"] = f"run{i}.json"
    return out


def gate(runs, pl):
    return REC.reconcile(runs, ["3.13"], 2, ["static", "ams-optional"], SHA, MODULES, CHECKS, pl)


class GateWithPlan(unittest.TestCase):
    def setUp(self):
        self.pl = ci_plan(["tests.a", "tests.c"], ["static"])

    def assertFails(self, runs, needle):
        rep = gate(runs, self.pl)
        self.assertFalse(rep["ok"])
        self.assertTrue(any(needle in p for p in rep["problems"]), rep["problems"])

    def test_planned_runs_reconcile(self):
        rep = gate(runs_for(self.pl), self.pl)
        self.assertTrue(rep["ok"], rep["problems"])

    def test_without_the_plan_the_unselected_modules_are_lost(self):
        rep = REC.reconcile(runs_for(self.pl), ["3.13"], 2, ["static", "ams-optional"], SHA, MODULES, CHECKS)
        self.assertFalse(rep["ok"])

    def test_an_unselected_part_still_needs_its_record(self):
        self.assertFails([r for r in runs_for(self.pl) if r["part"] != "ams-optional"], "missing run: Python 3.13, ams-optional")

    def test_a_run_under_another_plan_fails(self):
        runs = runs_for(self.pl)
        runs[0]["selection"]["plan_sha256"] = "0" * 64
        self.assertFails(runs, "not run under this CI plan")

    def test_a_part_selection_must_agree_with_the_plan(self):
        runs = runs_for(self.pl)
        static = next(r for r in runs if r["part"] == "static")
        static["selection"]["selected"], static["checks"] = False, []
        self.assertFails(runs, "selection False disagrees with the plan")

    def test_a_selected_part_must_run_its_checks(self):
        runs = runs_for(self.pl)
        next(r for r in runs if r["part"] == "static")["checks"] = []
        self.assertFails(runs, "checks not run")

    def test_shards_must_cover_the_selected_modules(self):
        self.assertFails(runs_for(self.pl, (["tests.a"], [])), "modules in no shard: ['tests.c']")

    def test_shards_must_name_the_plans_selection(self):
        runs = runs_for(self.pl)
        runs[0]["checks"][0]["plan"]["selected_modules"] = ["tests.a"]
        self.assertFails(runs, "selected modules differ from the CI plan")

    def test_the_ams_optional_run_must_match_the_plans_modules(self):
        pl = ci_plan(["tests.a", "tests.c"], ["static", "ams-optional"], ams=["tests.c"])
        runs = runs_for(pl)
        self.assertTrue(gate(runs, pl)["ok"], gate(runs, pl)["problems"])
        next(r for r in runs if r["part"] == "ams-optional")["checks"][0]["detail"]["modules_run"] = []
        problems = " ".join(gate(runs, pl)["problems"])
        self.assertIn("AMS-optionality modules differ from the CI plan (not run ['tests.c']", problems)

    def test_a_full_plan_is_the_old_gate(self):
        full = PLAN._finish(dict(ci_plan(MODULES, ["static", "ams-optional"]), full=True))
        runs = runs_for(full, (["tests.a", "tests.c", "tests.e"], ["tests.b", "tests.d"]))
        self.assertTrue(gate(runs, full)["ok"], gate(runs, full)["problems"])
        lost = copy.deepcopy(runs)
        lost[1]["checks"][0]["plan"]["modules"] = ["tests.b"]
        lost[1]["checks"][0]["modules"] = lost[1]["checks"][0]["modules"][:1]
        self.assertIn("modules in no shard: ['tests.d']", " ".join(gate(lost, full)["problems"]))

    def test_sharded_ams_optional_runs_must_together_run_the_plans_modules(self):
        pl = ci_plan(["tests.a", "tests.c"], ["static", "ams-optional"], ams=["tests.a", "tests.c"])

        def sharded(split):
            runs = [r for r in runs_for(pl) if r["part"] != "ams-optional"]
            sel = {"plan_sha256": pl["plan_sha256"], "full": False, "selected": True}
            for k, mods in enumerate(split, 1):
                shard = {"shard": f"{k}/2", "modules": mods, "all_modules": ["tests.a", "tests.c"],
                         "all_modules_sha256": REC._runner().modules_digest(["tests.a", "tests.c"]), "timings_sha256": "t"}
                runs.append({"environment": {"python": "3.13.4"}, "git_commit": SHA, "part": "ams-optional",
                             "shard": f"{k}/2", "selection": dict(sel), "_file": f"ams{k}.json",
                             "checks": [{"name": "ams_optional", "status": "pass",
                                         "detail": {"modules_run": mods, "shard": shard}}]})
            return runs

        def sharded_gate(runs, plan_=pl):
            return REC.reconcile(runs, ["3.13"], 2, ["static", "ams-optional"], SHA, MODULES, CHECKS, plan_, ams_shards=2)

        rep = sharded_gate(sharded([["tests.a"], ["tests.c"]]))
        self.assertTrue(rep["ok"], rep["problems"])
        self.assertIn("modules in no shard: ['tests.c']", " ".join(sharded_gate(sharded([["tests.a"], []]))["problems"]))
        narrow = ci_plan(["tests.a", "tests.c"], ["static", "ams-optional"], ams=["tests.a"])
        self.assertIn("AMS-optionality module list differs from the CI plan",
                      " ".join(sharded_gate(sharded([["tests.a"], ["tests.c"]]), narrow)["problems"]))
        unselected = ci_plan(["tests.a", "tests.c"], ["static"])
        runs = [r for r in runs_for(unselected) if r["part"] != "ams-optional"]
        for k in (1, 2):
            runs.append({"environment": {"python": "3.13.4"}, "git_commit": SHA, "part": "ams-optional", "shard": f"{k}/2",
                         "selection": {"plan_sha256": unselected["plan_sha256"], "full": False, "selected": False},
                         "checks": [], "_file": f"ams{k}.json"})
        rep = sharded_gate(runs, unselected)
        self.assertTrue(rep["ok"], rep["problems"])  # an unselected part: both shards write an empty record


WORKFLOWS = ROOT.parents[1] / ".github" / "workflows"


@unittest.skipUnless((WORKFLOWS / "tests.yml").is_file(),
                     "repository checkout only (an installed plugin tree has no .github)")
class ShardsOfTheWorkflows(unittest.TestCase):
    """A matrix that runs K/N for some K only, or a reconciler that expects another N, would lose test modules."""

    def job(self, name, workflow="tests.yml"):
        text = (WORKFLOWS / workflow).read_text(encoding="utf-8")
        return re.search(rf"(?ms)^  {name}:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)", text).group(1)

    def shards(self, entries, pattern):
        """N of the matrix lines whose pattern gives K/N; every K from 1 to N once."""
        found = [tuple(map(int, m)) for m in re.findall(pattern, entries)]
        counts = {n for _, n in found}
        self.assertEqual(len(counts), 1, found)
        self.assertEqual(sorted(k for k, _ in found), list(range(1, counts.copy().pop() + 1)))
        return counts.pop()

    def test_the_checks_shards_are_complete_and_reconciled(self):
        job, gate = self.job("checks"), self.job("checks-complete")
        for part, option in (("units", "--shards"), ("ams-optional", "--ams-optional-shards")):
            n = self.shards(job, rf'args: "--part {part} --shard (\d+)/(\d+)"')
            self.assertEqual(self.shards(job, rf'sel: "--part {part} --shard (\d+)/(\d+)"'), n)
            self.assertEqual(re.findall(rf" {option} (\d+)", gate), [str(n)])
        for args, sel in re.findall(r'args: "([^"]+)", sel: "([^"]+)"', job):
            self.assertEqual(args, sel)
        self.assertEqual(len(re.findall(r'args: "--part static"', job)), 1)

    def matrix(self, job, n):
        """The matrix `shard: [1, ..., n]` of a job whose other shards go on after a failure."""
        self.assertEqual(re.findall(r"        shard: \[([\d, ]+)\]", job), [", ".join(map(str, range(1, n + 1)))])
        self.assertIn("fail-fast: false", job)

    def test_the_hostile_shards_are_complete_and_reconciled(self):
        job = self.job("hostile-paths")
        self.shards(job, r'shard: "(\d+)/(\d+)", part: units')
        self.shards(job, r'shard: "(\d+)/(\d+)", part: ams-optional')
        folder, gate = self.job("hostile-units"), self.job("checks-complete")
        n = int(re.search(r'--shard "\$SHARD/(\d+)"', folder).group(1))
        self.matrix(folder, n)
        self.assertEqual(re.findall(r" --shards (\d+)", self.job("hostile-paths-complete")), [str(n)])
        needs = re.search(r"needs: \[([^\]]+)\]", gate).group(1).split(", ")
        self.assertLessEqual({"checks", "old-python", "hostile-paths", "hostile-units"}, set(needs))
        self.assertIn("UNITS_EXPECTED: ${{ github.event_name == 'pull_request' && 'skipped' || 'success' }}", gate)
        self.assertIn('test "$HOSTILE_UNITS" = "$UNITS_EXPECTED"', gate)

    def test_the_gates_with_required_backends_are_complete_and_reconciled(self):
        for workflow, gate, jobs in (("tests.yml", "backends-complete", ("torch-backend", "bdt-backend")),
                                     ("statistics-validation.yml", "evidence-complete",
                                      ("campaigns", "slow-evidence", "ledger-evidence"))):
            text = self.job(gate, workflow)
            self.assertIn(f"needs: [{', '.join(jobs)}]", text)
            self.assertIn("if: ${{ always() }}", text)
            expected = dict(re.findall(r'"([\w-]+) (\d+)(?: --from-ledger)?"', text))
            self.assertEqual(set(expected), set(jobs))
            for name in jobs:
                with self.subTest(job=name):
                    job = self.job(name, workflow)
                    self.assertEqual(re.findall(r"--shard \$\{\{ matrix.shard \}\}/(\d+)", job), [expected[name]])
                    self.matrix(job, int(expected[name]))
                    self.assertIn(f"name: {name}-${{{{ matrix.shard }}}}\n", job)

    def test_the_windows_parts_are_complete_and_reconciled(self):
        job, gate = self.job("windows", "platforms.yml"), self.job("windows-complete", "platforms.yml")
        n = int(re.search(r'--folder tests/contracts --shard "\$SHARD/(\d+)"', job).group(1))
        self.matrix(job, n)
        self.assertEqual(re.findall(r" --shards (\d+) --folder tests/contracts", gate), [str(n)])

    def test_no_download_puts_the_records_of_several_jobs_into_one_folder(self):
        """A record is named by the second in which its run ended: two shards that end together would overwrite each other."""
        for path in WORKFLOWS.glob("*.yml"):
            self.assertNotIn("merge-multiple", path.read_text(encoding="utf-8"), path.name)

    def test_the_optional_runs_have_every_shard(self):
        for name in ("optional-python", "optional-root"):
            job = self.job(name)
            short = "(github.event_name == 'pull_request' || github.event_name == 'push') && "
            listed = re.search(rf"part: \$\{{\{{ fromJSON\({re.escape(short)}'\[1\]' \|\| "
                               r"'\[([\d, ]+)\]'\) \}\}", job).group(1)
            self.assertRegex(job, rf"--jobs 4 \$\{{\{{ {re.escape(short)}(?:format\('--extra \{{0\}}', matrix.extra\)|'--extra ROOT') \|\| ")
            n = int(re.search(r"\|\| format\('--shard \{0\}/(\d+)', matrix.part\)", job).group(1))
            self.assertEqual([int(k) for k in listed.split(",")], list(range(1, n + 1)), name)
            self.assertIn("fail-fast: false", job)
        listed = set(json.loads((TOOLS / "optional_modules.json").read_text(encoding="utf-8"))["extras"])
        extras = re.search(r"extra: \[([^\]]+)\]", self.job("optional-python")).group(1).split(", ")
        self.assertEqual(set(extras) | {"ROOT"}, listed)  # optional-selection expects a run of each
        # and the form: the listed modules on a push, everything weekly and by hand (a pull request has no such job)
        self.assertIn("verify --form ${{ github.event_name == 'push' && 'selected' || 'full' }} --required",
                      self.job("optional-selection"))

    def test_the_weekly_and_the_macos_shards_are_complete(self):
        latest = self.job("latest")
        for part in ("units", "ams-optional"):
            self.shards(latest, rf'args: "--part {part} --shard (\d+)/(\d+)"')
        macos = self.job("macos", "platforms.yml")
        listed = [int(k) for k in re.search(r"shard: \[([\d, ]+)\]", macos).group(1).split(",")]
        n = int(re.search(r'--shard "\$SHARD/(\d+)"', macos).group(1))
        self.assertEqual(listed, list(range(1, n + 1)))
        self.assertEqual(re.findall(r" --shards (\d+)", self.job("macos-complete", "platforms.yml")), [str(n)])


if __name__ == "__main__":
    unittest.main()
