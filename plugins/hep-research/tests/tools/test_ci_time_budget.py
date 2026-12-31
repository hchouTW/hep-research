"""No job of the workflows should need more than 30 minutes, even on a slow runner. For every job that may run that long
the expected worst time of each of its parts is computed here from the measured seconds in tools/module_timings.json,
with the planner that CI uses, the number of parts read from the workflow, and the speed of the slowest runners seen.
When a part passes the limit the message names it: give the job more shards (its matrix, the command, the job that
reconciles them) or make its slowest modules faster; do not raise a number here without a measurement. More shards do
not help one module: the 600 s limit of a module (HEP_MODULE_TIMEOUT) is checked too, with a warning above 70% of it.

`python3 -m tests.tools.test_ci_time_budget` prints the table."""
from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import re
import unittest
import warnings
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT.parents[1] / ".github" / "workflows"
LIMIT = 30.0  # minutes, for the whole job
SLOW = 1.61  # the slowest of 152 units, AMS-optionality and optional jobs in 19 runs (2026-12-29 and 30), over the mean
# Seconds not measured on a CI runner ("not_from_ci" in the timings file; backend_seconds, ledger_seconds and
# slow_seconds, except "slow_from_ci") were scaled by a median ratio. The single ratios spread from 0.48 to 2.35, so
# such seconds count half as much again.
ESTIMATE = 1.5

# job: (workflow, job, what it runs, minutes of set-up and upload on a slow runner, test processes at once, factor).
# What it runs: units and slow-units (the shards of all modules, without and with the slow tier), gate and slow-gate (the
# shards of run_required_backends.py), folder (the same for --folder), ledger (for --from-ledger), hostile-subset (the
# pull-request subset of the packaging leg), extras (one part per optional extra, with its listed modules), ams (the shards of the AMS-optionality check), or measured minutes at the
# mean speed. The factor is the measured time over the one expected from the seconds of the timings file; for ams it was
# measured on the whole check (43 min, 63 in latest with the slow tier), so its seconds get no further margin.
# What the measured minutes cannot show: new or slower tests and checks in static, stats-backends, old-python, published,
# combine, macos-g4sim-digi and guard. Measure those again when they grow.
JOBS = {
    "checks (units)": ("tests.yml", "checks", "units", 1.5, 4, 1.0),
    "checks (AMS optional)": ("tests.yml", "checks", "ams", 1.5, 4, 1.02),
    "checks (static)": ("tests.yml", "checks", 9.0, 1.5, 1, 1.0),
    "stats-backends": ("tests.yml", "stats-backends", 5.8, 1.5, 1, 1.0),
    "torch-backend": ("tests.yml", "torch-backend", "gate", 3.0, 1, 1.0),
    "bdt-backend": ("tests.yml", "bdt-backend", "gate", 1.5, 1, 1.0),
    "optional-python": ("tests.yml", "optional-python", "units", 2.0, 4, 1.18),
    "optional-root": ("tests.yml", "optional-root", "units", 3.0, 4, 1.05),
    "optional-python (selected)": ("tests.yml", "optional-python", "extras", 2.0, 4, 1.18),
    "optional-root (selected)": ("tests.yml", "optional-root", "extras", 3.0, 4, 1.05),
    "hostile-paths (units)": ("tests.yml", "hostile-paths", "units", 1.5, 4, 1.0),
    "hostile-paths (AMS optional)": ("tests.yml", "hostile-paths", "ams", 1.5, 4, 1.02),
    "hostile-paths (static)": ("tests.yml", "hostile-paths", 8.0, 1.5, 1, 1.0),
    "hostile-paths (packaging)": ("tests.yml", "hostile-paths", "hostile-subset", 2.0, 4, 1.0),
    "hostile-units": ("tests.yml", "hostile-units", "units", 1.5, 4, 1.0),
    "old-python": ("tests.yml", "old-python", 2.5, 1.5, 1, 1.0),
    "latest (units)": ("tests.yml", "latest", "slow-units", 1.5, 4, 1.0),
    "latest (AMS optional)": ("tests.yml", "latest", "ams", 1.5, 4, 1.5),
    "latest (static)": ("tests.yml", "latest", 9.0, 1.5, 1, 1.0),
    "campaigns": ("statistics-validation.yml", "campaigns", "slow-gate", 1.5, 1, 1.0),
    "slow-evidence": ("statistics-validation.yml", "slow-evidence", "slow-gate", 1.5, 1, 1.0),
    "ledger-evidence": ("statistics-validation.yml", "ledger-evidence", "ledger", 3.0, 1, 1.0),
    "published": ("statistics-validation.yml", "published", 3.0, 2.0, 1, 1.0),
    "combine": ("statistics-validation.yml", "combine", 1.0, 1.0, 1, 1.0),
    "macos": ("platforms.yml", "macos", "units", 1.5, 3, 0.65),
    "macos-g4sim-digi": ("platforms.yml", "macos-g4sim-digi", 3.0, 1.0, 1, 1.0),
    "windows": ("platforms.yml", "windows", "folder", 4.0, 1, 1.0),
    "guard": ("guard.yml", "guard", 1.0, 0.5, 1, 1.0),
}
SHARDS = {  # the number of parts in the text of the job
    "units": r"--part units --shard \"?(?:\$SHARD|\d+)/(\d+)|format\('--shard \{0\}/(\d+)', matrix.part\)"
             r"|shard: \"\d+/(\d+)\", part: units",
    "ams": r"--part ams-optional --shard \d+/(\d+)|shard: \"\d+/(\d+)\", part: ams-optional",
    "gate": r"--shard \$\{\{ matrix.shard \}\}/(\d+)", "folder": r"--shard \"\$SHARD/(\d+)\"",
}
SHARDS |= {"slow-units": SHARDS["units"], "slow-gate": SHARDS["gate"], "ledger": SHARDS["gate"]}
SUBSET = ("tests.contracts.", "tests.tools.", "tests.core.test_partition", "tests.core.test_blinding", "tests.core.test_r5")


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ):  # run_all_checks sets one thread per process
        spec.loader.exec_module(mod)
    return mod


CHECKS, GATES, AMS = load("run_all_checks"), load("run_required_backends"), load("check_ams_optional")


@contextlib.contextmanager
def tier(slow: bool):
    """The timings of the fast or the slow tier, whatever the job that runs this test has in its environment."""
    with mock.patch.dict(os.environ, {"HEP_SLOW_TESTS": "1" if slow else "0"}):
        os.environ.pop("HEP_TIMINGS_EXTRA", None)
        yield


def job_text(workflow: str, job: str) -> str:
    text = (WORKFLOWS / workflow).read_text(encoding="utf-8")
    return re.search(rf"(?ms)^  {job}:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)", text).group(1)


def shard_count(kind: str, text: str) -> int:
    found = {int(n) for m in re.finditer(SHARDS[kind], text) for n in m.groups() if n}
    if len(found) != 1:
        raise AssertionError(f"{kind}: one number of shards expected in the job, found {sorted(found)}")
    return found.pop()


def makespan(seconds: list[float], jobs: int) -> float:
    """Seconds until the last module ends: each starts, the slowest first, on the process that is free first."""
    free = [0.0] * jobs
    for s in sorted(seconds, reverse=True):
        free[free.index(min(free))] += s
    return max(free)


def with_margin(seconds: dict[str, float], doc: dict) -> dict[str, float]:
    """Seconds for the worst case: those not measured on a CI runner half as much again."""
    measured = {m: s for m, s in doc["seconds"].items() if m not in set(doc.get("not_from_ci", []))}
    measured |= {m: doc["slow_seconds"][m] for m in doc.get("slow_from_ci", []) if seconds.get(m) == doc["slow_seconds"][m]}
    return {m: s if measured.get(m) == s else ESTIMATE * s for m, s in seconds.items()}


def extra_seconds(job: str) -> list[dict[str, float]]:
    """The seconds, with their margin, of the modules listed for each extra of the job: its run on pull requests and main."""
    listed = json.loads(CHECKS.OPTIONAL_MODULES.read_text(encoding="utf-8"))["extras"]
    out = []
    for extra in sorted(listed):
        if (extra == "ROOT") == (job == "optional-root"):
            with tier(slow=False), mock.patch.dict(os.environ, {"HEP_TIMINGS_EXTRA": extra}):
                plan = CHECKS.expected_seconds(listed[extra], CHECKS.load_timings())
            out.append(with_margin(plan, json.loads(CHECKS.TIMINGS.read_text(encoding="utf-8"))))
    return out


def worst_minutes(name: str, shards: int | None = None) -> list[float]:
    """The expected worst minutes of every part of a job; shards: with this many parts instead of the workflow's."""
    workflow, job, what, setup, jobs, factor = JOBS[name]
    text = job_text(workflow, job)
    if not isinstance(what, str):
        return [setup + SLOW * what]
    if what == "extras":
        return [setup + SLOW * factor * makespan(list(seconds.values()), jobs) / 60 for seconds in extra_seconds(job)]
    with tier(what.startswith("slow")):
        units, n = AMS.all_modules() if what == "ams" else CHECKS.test_modules(), shards or (1 if what == "hostile-subset" else shard_count(what, text))
        if what == "hostile-subset":
            units = [m for m in units if m.startswith(SUBSET)]
        elif what == "folder":
            folder = re.search(r"--folder tests/(\w+)", text).group(1)
            units = [m for m in units if m.startswith(f"tests.{folder}.")]
        elif what == "ledger":
            units = list(GATES.ledger_nodes(GATES.LEDGER))
        elif what in ("gate", "slow-gate"):
            units = re.search(r"--modules (\S+)", text).group(1).split(",")
        if what in ("folder", "ledger", "gate", "slow-gate"):
            units, plan = sorted(units), GATES.gate_seconds(units)
        else:
            plan = CHECKS.expected_seconds(units, CHECKS.load_timings())
        parts = [CHECKS.shard_modules(units, k, n, plan) for k in range(1, n + 1)]
    worst = plan if what == "ams" else with_margin(plan, json.loads(CHECKS.TIMINGS.read_text(encoding="utf-8")))
    return [setup + SLOW * factor * makespan([worst[m] for m in part], jobs) / 60 for part in parts]


def too_long(name: str, shards: int | None = None) -> list[str]:
    parts = worst_minutes(name, shards)
    return [f"{name}, part {k}/{len(parts)}: {minutes:.1f} min expected on a slow runner, more than {LIMIT:g}. Give the job "
            "more shards, or make its slowest modules faster" for k, minutes in enumerate(parts, 1) if minutes > LIMIT]


@unittest.skipUnless(WORKFLOWS.is_dir(), "repository checkout only (an installed plugin tree has no .github)")
class TimeBudget(unittest.TestCase):
    def test_every_part_stays_below_the_limit(self):
        self.assertEqual([line for name in JOBS for line in too_long(name)], [])

    def test_every_job_that_may_run_that_long_is_in_the_table(self):
        known = {(workflow, job) for workflow, job, *_ in JOBS.values()}
        for path in sorted(WORKFLOWS.glob("*.yml")):
            jobs = path.read_text(encoding="utf-8").split("\njobs:\n", 1)[1]
            for job in re.findall(r"(?m)^  ([A-Za-z0-9_-]+):$", jobs):
                limit = re.search(r"(?m)^    timeout-minutes: (.+?)(?:  #.*)?$", job_text(path.name, job))
                minutes = limit.group(1) if limit else "360 (no limit given)"
                if not (minutes.isdigit() and int(minutes) < LIMIT):
                    self.assertIn((path.name, job), known, f"{path.name}: {job} may run {minutes} min; add it to JOBS")

    def test_too_few_shards_are_reported(self):
        lines = too_long("checks (units)", 3)
        self.assertEqual(len(lines), 3)
        self.assertRegex(lines[0], r"^checks \(units\), part 1/3: [45]\d\.\d min expected on a slow runner, more than 30")
        self.assertTrue(too_long("bdt-backend", 1))

    def test_a_slow_new_module_is_reported(self):
        """One module of 20 minutes at the mean speed is too long whatever the shards."""
        with tier(slow=False):
            seconds = {**CHECKS.load_timings(), CHECKS.test_modules()[0]: 1200.0}
        with mock.patch.object(CHECKS, "load_timings", lambda: seconds):
            self.assertEqual(len(too_long("checks (units)")), 1)

    def test_new_modules_without_a_time_do_not_fail_it(self):
        """Until the next refresh of the timings a new module counts as the median, in every job that runs it."""
        every, suites = CHECKS.test_modules(), AMS.all_modules()
        for folder in ("contracts", "core", "tools"):
            added = [f"tests.{folder}.test_new_{i}" for i in range(80)]
            with (self.subTest(folder=folder), mock.patch.object(CHECKS, "test_modules", return_value=sorted(every + added)),
                  mock.patch.object(AMS, "all_modules", return_value=sorted(suites + added))):
                self.assertEqual([line for name in JOBS for line in too_long(name)], [])

    def test_every_pull_request_that_changes_a_test_module_runs_this_test(self):
        from contracts.rule_registry import impact
        registry = json.loads((ROOT / "contracts" / "rules" / "registry.json").read_text(encoding="utf-8"))
        plan = impact(["tests/skills/hep_authoring/test_new.py"], registry)
        self.assertFalse(plan["full"])
        self.assertIn("tests.tools.test_ci_time_budget", plan["modules"])


class ModuleLimit(unittest.TestCase):
    def test_no_module_of_the_fast_tier_comes_near_its_own_limit(self):
        """The units jobs stop a module after 600 s, whatever the number of shards."""
        with tier(slow=False):
            seconds = CHECKS.load_timings()
        limit = 600.0
        margin = with_margin(seconds, json.loads(CHECKS.TIMINGS.read_text(encoding="utf-8")))
        near = {m: round(SLOW * s) for m, s in margin.items() if SLOW * s > 0.7 * limit}
        if near:
            warnings.warn(f"test modules that may take more than {0.7 * limit:g} s of their {limit:g} s on a slow runner: "
                          f"{dict(sorted(near.items(), key=lambda x: -x[1]))}; split them or make them faster", stacklevel=1)
        self.assertEqual({m: round(SLOW * s) for m, s in seconds.items() if SLOW * s > limit}, {})


if __name__ == "__main__":
    for job_name in JOBS:
        values = worst_minutes(job_name)
        print(f"{job_name:30} {len(values):2} parts, worst {max(values):5.1f} min")
    unittest.main()
