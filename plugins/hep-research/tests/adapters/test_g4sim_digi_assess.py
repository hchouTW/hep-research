"""Task g4sim-digi WP5 (Validation "WP5", login host): the design-time self-assessment of the g4sim evaluator's digitizer
(adapters/geant4/assets/g4sim_simcal_eval.py): the self-check (build identity, the host grid cached per host key under
core.hostcaps.state_dir, the plan's batch slice never cached), build() with its G5 gate and its test hook, `digi-assess`
(recommendation, rejections, --apply), and the `digitizer` output field. The binaries are built from this checkout
into a temporary folder; the state folder is a temporary XDG_STATE_HOME. Tests that set the G5 hook run in this
process. Without a compiler the binary tests skip (on the task's site they must run). Synthetic."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "core"))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))

import g4sim_digi_support as GS  # noqa: E402
import test_simcal_g4sim_eval_base as TB  # noqa: E402
import g4sim_simcal_eval as E  # noqa: E402
from core.simcal import design_g4sim as DG  # noqa: E402
from core.simulation import digitize  # noqa: E402

DESIGN = ROOT / "skills" / "hep-statistics" / "scripts" / "simcal_design.py"
EVAL = ROOT / "adapters" / "geant4" / "assets" / "g4sim_simcal_eval.py"
THRESHOLD = "/stages/2/parameters/threshold/value"


def contract(**ranges):
    return {"parameters": [{"name": n, "role": "theta", "physical_bounds": list(r), "sampling_bounds": list(r)}
                           for n, r in ranges.items()]}


CONTRACT = contract(light_yield=(150.0, 250.0), gain=(0.8, 1.2))


def snapshot_doc(threshold=0.5) -> dict:
    """A condition-snapshot/1 of the fixture's readout (volumes 1 and 2, channels 0 and 1) with an IOV change at
    event 24 (1000 ns per event)."""
    def row(volume, channel, **values):
        return {"cell": {"volume": volume, "channel": channel}, **values}
    return {"schema": "condition-snapshot/1", "readout": "zdc", "fields": ["volume", "channel"],
            "defaults": {"gain_factor": 1.0},
            "iovs": [{"start_ns": 0, "end_ns": 24000, "rows": [row(1, 0, gain_factor=1.2), row(1, 1, threshold=threshold),
                                                               row(2, 0, dead=True)]},
                     {"start_ns": 24000, "end_ns": 2 ** 62, "rows": [row(1, 0, gain_factor=0.8), row(2, 1, dead=True)]}]}


def conditions_plan(digitizer=..., coupling="g4sim", **kw):
    plan = g4sim_plan(digitizer, **kw)
    plan["evaluator"]["coupling"] = coupling
    plan["evaluator"]["documents"]["conditions"] = snapshot_doc()
    plan["event_time"] = {"kind": "linear", "t0_ns": 0, "ns_per_event": 1000}
    return plan


def g4sim_plan(digitizer=..., events=48, **kw):
    """TB's coupling-g4sim plan, with evaluator.digitizer set unless left out (None is a value: null)."""
    plan = TB._plan("g4sim", events=events, **kw)
    if digitizer is not ...:
        plan["evaluator"]["digitizer"] = digitizer
    return plan


class Isolated(unittest.TestCase):
    """A fresh XDG_STATE_HOME per test, the G5 constant restored after each test."""

    def setUp(self):
        self.state = tempfile.TemporaryDirectory()
        patch = mock.patch.dict(os.environ, {"XDG_STATE_HOME": self.state.name})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.state.cleanup)
        held = E.G5_CONFIRMED_SOURCE_SHA256
        self.addCleanup(setattr, E, "G5_CONFIRMED_SOURCE_SHA256", held)


class Static(Isolated):
    def test_g5_file_holds_the_confirmed_hash_and_is_read_into_the_constant(self):
        # The maintainer confirmed G5 for the source hash of the frozen commit 5bcd52e49 (VALIDATION G4SIM-DIGI-G5);
        # the file is one line, outside sources.txt, so confirming changed no hashed file.
        confirmed = "60a8ab2532dd1536c8afabf904dd360a64acd789b776e15ac6399ba9006c292a"
        self.assertEqual(E.G5_FILE.read_text(encoding="utf-8"), confirmed + "\n")
        self.assertEqual(E._g5_confirmed(), confirmed)
        self.assertEqual(E.G5_CONFIRMED_SOURCE_SHA256, confirmed)
        listed = E.source_paths()
        self.assertNotIn("g4sim_digi/g5_confirmed.txt", listed)
        self.assertFalse(any("g5_confirmed" in f for f in E.HOST_KEY_FILES))

    def test_build_refuses_g4sim_digi_on_an_unvalidated_host(self):
        # G4SIM-DIGI-PLATFORM: only Linux x86_64 is validated; the check comes before the binary, G5 and the batch
        for host in (("Darwin", "arm64"), ("Linux", "aarch64"), ("Windows", "AMD64")):
            with mock.patch.object(E, "host_platform", return_value=host):
                self.assertIn(f"host {host[0]} {host[1]}", E.platform_reason())
                with self.assertRaises(DG.CheckError) as cm:
                    E.build(g4sim_plan("g4sim_digi")["evaluator"], g4sim_plan("g4sim_digi"))
                self.assertEqual(cm.exception.code, "evaluator.digitizer_platform", host)
                self.assertIn("set evaluator.digitizer to python", str(cm.exception))
                plan = g4sim_plan("python")
                self.assertIsInstance(E.build(plan["evaluator"], plan), E.G4simEvaluator)
        with mock.patch.object(E, "host_platform", return_value=("Linux", "x86_64")):
            self.assertIsNone(E.platform_reason())
        self.assertEqual(E.platform_reason() is None, E.host_platform() == ("Linux", "x86_64"))   # this host

    def test_the_source_hash_is_the_test_support_definition(self):
        self.assertEqual(E.source_sha256(), GS.source_sha256())
        self.assertEqual(E.DIGITIZERS, DG.DIGITIZERS)

    def test_no_environment_variable_or_plan_field_reaches_the_hook(self):
        text = EVAL.read_text(encoding="utf-8")
        self.assertEqual(text.count("G5_CONFIRMED_SOURCE_SHA256 ="), 1)        # assigned once, from the file
        self.assertNotIn("environ.get(\"G5", text)
        self.assertNotIn("getenv(\"G5", text)

    def test_grid_coverage(self):
        cases = [case for grid in E.SELF_CHECK_GRIDS for case in grid()]
        covered = {c for case in cases for c in case["covers"]}
        self.assertEqual(sorted(E.REQUIRED_COVERAGE - covered), [])
        self.assertEqual(len({case["name"] for case in cases}), len(cases))
        for case in cases:
            with self.subTest(case["name"]):
                self.assertIn(case["path"], E.SELF_CHECK_PATHS)
                E.eligible_job(case["job"], case["rows"])                      # eligible, never raises
                self.assertEqual(digitize.digitize(case["job"], case["rows"])[0] is not None, True)
        squares = E.square_values()
        self.assertEqual(squares[0], float.fromhex("0x1.83e0b101c793ep+0"))
        if squares[0] ** 2 == squares[0] * squares[0]:
            self.skipTest("this libm squares the literal as x * x: the squares search finds nothing here")
        self.assertGreater(len(squares), 1, "the search finds a value besides the literal on glibc")
        rs = {case["job"]["stage"].get("resolution_scale") for case in cases}
        widths = {case["job"]["stage"].get("yield_relative_width") for case in cases}
        self.assertTrue(set(squares) <= rs)
        self.assertTrue(set(E.square_values(scale=0.5, high=1.0)) <= widths)
        self.assertTrue(all(type(x) is float and x ** 2 != x * x for x in squares))

    def test_host_key_changes_with_every_keyed_file_and_version(self):
        with tempfile.NamedTemporaryFile(dir=self.state.name, delete=False) as fh:
            fh.write(b"binary")
        base = E.host_key(fh.name)
        self.assertEqual(sorted(base["files"]), sorted(E.HOST_KEY_FILES))
        for rel in E.HOST_KEY_FILES:
            real = E.file_sha256

            def other(path, rel=rel):
                return "0" * 64 if str(path) == str(E.ROOT / rel) else real(path)
            with mock.patch.object(E, "file_sha256", other):
                self.assertNotEqual(E.host_key(fh.name), base, rel)
        for module in (E.np, E.scipy):
            with mock.patch.object(module, "__version__", "0.0.0"):
                self.assertNotEqual(E.host_key(fh.name), base, module.__name__)
        with mock.patch.object(E.platform, "libc_ver", return_value=("other", "0")), \
                mock.patch.object(E.socket, "gethostname", return_value="elsewhere"):
            self.assertNotEqual(E.host_key(fh.name), base)
        Path(fh.name).write_bytes(b"rebuilt")
        self.assertNotEqual(E.host_key(fh.name)["binary_sha256"], base["binary_sha256"])

    def test_state_dir_is_isolated(self):
        with tempfile.NamedTemporaryFile(dir=self.state.name) as fh:
            path = E.self_check_cache(fh.name)
            self.assertTrue(str(path).startswith(self.state.name))
            other = E.self_check_cache(fh.name, environ={"XDG_STATE_HOME": "/elsewhere"})
            self.assertTrue(str(other).startswith("/elsewhere/hep-research/g4sim-digi/self-check/"))


@unittest.skipIf(GS.COMPILER is None, "no C++ compiler: g4sim_digi is not built")
@unittest.skipIf(E.platform_reason() is not None, "g4sim_digi is validated only on Linux x86_64 (G4SIM-DIGI-PLATFORM)")
class WithBinary(Isolated):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        folder = Path(cls.tmp.name)
        cls.binary = str(GS.build(folder))                                    # the two definitions CMake passes
        cls.plain = str(GS.build(folder, "plain", defines=()))                # unset / unknown
        cls.wrong = str(GS.build(folder, "wrong", defines=('G4SIM_DIGI_SOURCE_SHA256="' + "1" * 64 + '"',
                                                            "G4SIM_DIGI_FP_CONTRACT=off")))
        cls.nofp = str(GS.build(folder, "nofp", defines=(GS.identity_defines()[0],)))
        cls.hash = GS.source_sha256()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        super().setUp()
        self.use(self.binary)

    def use(self, binary):
        patch = mock.patch.dict(os.environ, {E.DIGI_BIN_ENV: binary})
        patch.start()
        self.addCleanup(patch.stop)

    # ---- the self-check
    def test_identity(self):
        self.assertTrue(E.identity_check(self.binary)["passed"])
        for stale in (self.plain, self.wrong, self.nofp):
            got = E.identity_check(stale)
            self.assertFalse(got["passed"], stale)
            self.assertIn("stale binary", got["reason"])
        self.assertEqual(E.binary_identity(self.plain)["source_sha256"], "unset")
        self.assertEqual(E.binary_identity(self.plain)["fp_contract"], "unknown")
        self.assertFalse(E.self_check(self.plain)["passed"])
        self.assertNotIn("host", E.self_check(self.plain))                    # a stale binary runs no grid

    def test_host_part_passes_and_is_cached(self):
        first = E.host_self_check(self.binary)
        self.assertTrue(first["passed"], first["failures"])
        self.assertFalse(first["cached"])
        self.assertTrue(first["cache_written"])
        self.assertTrue(E.self_check_cache(self.binary).is_file())
        with mock.patch.dict(E.SELF_CHECK_PATHS, {"job": mock.Mock(side_effect=AssertionError("grid ran"))}):
            again = E.host_self_check(self.binary)
        self.assertTrue(again["cached"] and again["passed"])
        held = json.loads(E.self_check_cache(self.binary).read_text())
        self.assertEqual(held["key"], E.host_key(self.binary))
        with mock.patch.object(E.np, "__version__", "0.0.0"):                 # a new key: the grid runs again
            grid = mock.Mock(return_value=None)
            with mock.patch.dict(E.SELF_CHECK_PATHS, {"job": grid}):
                self.assertFalse(E.host_self_check(self.binary)["cached"])
            self.assertTrue(grid.called)

    def test_a_failing_grid_case_fails_the_host_and_is_cached_as_failed(self):
        with mock.patch.dict(E.SELF_CHECK_PATHS, {"job": lambda binary, case: f"{case['name']}: differs"}):
            got = E.host_self_check(self.binary)
        self.assertFalse(got["passed"])
        self.assertIn("the host grid fails", got["reason"])
        self.assertFalse(E.host_self_check(self.binary)["passed"])

    def test_a_concurrent_write_leaves_a_valid_file(self):
        path = E.self_check_cache(self.binary)
        key = E.host_key(self.binary)
        errors = []

        def write(i):
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                E.calib_io.write_json(str(path), {"schema": E.SELF_CHECK_SCHEMA, "key": key,
                                                  "verdict": {"passed": True, "cases": i, "failures": [],
                                                              "reason": None}})
            except Exception as exc:   # noqa: BLE001
                errors.append(exc)
        threads = [threading.Thread(target=write, args=(i,)) for i in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(json.loads(path.read_text())["key"], key)
        self.assertEqual([p.name for p in path.parent.iterdir()], [path.name])   # no temporary file left
        self.assertTrue(E.host_self_check(self.binary)["cached"])

    # ---- build()
    def build(self, plan):
        return E.build(plan["evaluator"], plan)

    def code(self, plan):
        with self.assertRaises(DG.CheckError) as cm:
            self.build(plan)
        return cm.exception.code

    def test_build_refusals(self):
        for bad in ("g4sim-digi", None, 3):
            plan = g4sim_plan(bad)
            plan["evaluator"]["coupling"] = "nonsense"            # digitizer_unknown comes before any other check
            self.assertEqual(self.code(plan), "evaluator.digitizer_unknown", bad)
        E.G5_CONFIRMED_SOURCE_SHA256 = ""
        self.assertEqual(self.code(g4sim_plan("g4sim_digi")), "evaluator.digitizer_unconfirmed")   # empty constant
        E.G5_CONFIRMED_SOURCE_SHA256 = "2" * 64
        self.assertEqual(self.code(g4sim_plan("g4sim_digi")), "evaluator.digitizer_unconfirmed")   # another source
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        with mock.patch.dict(os.environ, {E.DIGI_BIN_ENV: "/nonexistent/g4sim_digi"}):
            self.assertEqual(self.code(g4sim_plan("g4sim_digi")), "evaluator.digitizer_binary")
        with mock.patch.dict(os.environ, {E.DIGI_BIN_ENV: ""}):
            self.assertEqual(self.code(g4sim_plan("g4sim_digi")), "evaluator.digitizer_binary")
        plan = g4sim_plan("g4sim_digi")
        plan["evaluator"]["nominal"] = "absent"
        self.assertEqual(self.code(plan), "evaluator.batch")
        self.assertIsInstance(self.build(g4sim_plan("python")), E.G4simEvaluator)

    def test_hook_works_through_build_and_nothing_else_reaches_it(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = ""                       # as before G5: only the hook confirms
        plan = g4sim_plan("g4sim_digi")
        plan["evaluator"]["G5_CONFIRMED_SOURCE_SHA256"] = self.hash             # a plan field does not reach it
        with mock.patch.dict(os.environ, {"G5_CONFIRMED_SOURCE_SHA256": self.hash}):  # nor a variable
            self.assertEqual(self.code(plan), "evaluator.digitizer_unconfirmed")
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        cpp = self.build(g4sim_plan("g4sim_digi"))
        py = self.build(g4sim_plan("python"))
        self.assertTrue(cpp.self_check["passed"])
        for theta in ({}, {"light_yield": 230.0}, {"gain": 1.2}):
            a, b = py.evaluate(theta), cpp.evaluate(theta)
            self.assertEqual(TB.exact(a), TB.exact(b), theta)
            self.assertEqual(a["digitizer"], {"implementation": "python", "binary_sha256": None})
            self.assertEqual(b["digitizer"], {"implementation": "g4sim_digi",
                                              "binary_sha256": E.file_sha256(self.binary)})

    def test_build_fails_on_a_failing_host(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = "unset"                   # a plain build passes G5 only through the hook
        self.use(self.plain)
        self.assertEqual(self.code(g4sim_plan("g4sim_digi")), "evaluator.digitizer_self_check")
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        self.use(self.binary)
        with mock.patch.dict(E.SELF_CHECK_PATHS, {"job": lambda binary, case: "differs"}):
            self.assertEqual(self.code(g4sim_plan("g4sim_digi")), "evaluator.digitizer_self_check")

    def test_build_fails_on_a_failing_slice_and_the_slice_is_never_cached(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        real = E.G4simEvaluator._digitize_cpp

        def off_by_one(ev, job, rows):
            out = real(ev, job, rows)
            return [(*r[:3], r[3] + 1, *r[4:]) for r in out[:1]] + out[1:]
        with mock.patch.object(E.G4simEvaluator, "_digitize_cpp", off_by_one):
            with self.assertRaises(DG.CheckError) as cm:
                self.build(g4sim_plan("g4sim_digi"))
        self.assertEqual(cm.exception.code, "evaluator.digitizer_self_check")
        self.assertIn("batch slice", str(cm.exception))
        seen = []
        real_inputs = E.slice_inputs

        def spy(ev, batch):
            out = real_inputs(ev, batch)
            seen.append((out[0], out[2], ev.nominal_theta, ev.batches[ev.nominal_batch]))
            return out
        with mock.patch.object(E, "slice_inputs", spy):
            self.build(g4sim_plan("g4sim_digi"))
            self.build(g4sim_plan("g4sim_digi"))
        self.assertEqual(len(seen), 2)                          # run at every build: never cached
        values, part, nominal, batch = seen[0]
        self.assertEqual(values, nominal)                       # the nominal theta
        self.assertEqual((part["logical_run_seed"], part["first_event"], part["events"]),
                         (batch["logical_run_seed"], batch["first_event"], min(2000, batch["events"])))

    def test_the_slice_is_the_first_2000_events(self):
        batch = TB.GE.batch(5, 10, 2100)
        part = E.batch_slice(batch)
        self.assertEqual(part["events"], 2000)
        self.assertEqual({r[0] for r in part["cells"]}, set(range(10, 2010)))
        self.assertEqual(E.batch_slice(TB.GE.batch(5, 0, 30))["events"], 30)

    def test_the_digitizer_field_holds_no_host_data(self):
        py, cpp = (E.G4simEvaluator(p["evaluator"], p) for p in (g4sim_plan(), g4sim_plan("g4sim_digi")))
        out = cpp.evaluate({})
        self.assertEqual(sorted(out["digitizer"]), ["binary_sha256", "implementation"])
        self.assertEqual(py.evaluate({})["digitizer"]["implementation"], "python")

    # ---- digi-assess
    def assess(self, plan, contract_=CONTRACT, batch="nominal", evaluations=1000, extra=(), files=None):
        folder = Path(tempfile.mkdtemp(dir=self.state.name))
        (folder / "plan.json").write_text(json.dumps(plan))
        (folder / "contract.json").write_text(json.dumps(contract_))
        argv = ["digi-assess", "--plan", str(folder / "plan.json"), "--contract", str(folder / "contract.json"),
                "--batch", batch, "--evaluations", str(evaluations), *extra]
        argv = [a.replace("{DIR}", str(folder)) for a in argv]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = E.main(argv)
        return code, json.loads(buf.getvalue()), folder

    def test_recommends_python_without_a_binary(self):
        with mock.patch.dict(os.environ, {E.DIGI_BIN_ENV: ""}):
            code, out, _ = self.assess(g4sim_plan())
        self.assertEqual((code, out["status"], out["recommendation"], out["first_failed"]), (0, "ok", "python", "binary"))
        self.assertGreater(out["projection"]["python_core_minutes"], 0)
        self.assertIn("at most the projected Python", out["reasons"][0]["reason"])

    def test_an_unvalidated_host_is_ineligible(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        with mock.patch.object(E, "host_platform", return_value=("Darwin", "arm64")):
            code, out, _ = self.assess(self.with_jobs(g4sim_plan()), extra=("--threshold-core-min", "0"))
        self.assertEqual((code, out["recommendation"], out["first_failed"]), (0, "python", "eligible"))
        self.assertIn("validated bit-identical to Python only on Linux x86_64", " ".join(out["eligibility"]["reasons"]))
        self.assertEqual(out["self_check"], {"passed": False, "reason": "not run: the plan is not eligible"})

    def test_recommends_python_for_an_ineligible_plan(self):
        plan = g4sim_plan()
        plan["node_binding"]["parameters"]["thr"] = {"document": "pipeline", "pointer": THRESHOLD}
        code, out, _ = self.assess(plan, contract(**{"thr": (-0.5, 3.0)}))         # a range reaching below 0
        self.assertEqual((code, out["recommendation"], out["first_failed"]), (0, "python", "eligible"))
        self.assertIn("below 0", " ".join(out["eligibility"]["reasons"]))
        code, out, _ = self.assess(plan, contract(**{"thr": (0.0, 3.0)}), extra=("--threshold-core-min", "0"))
        self.assertNotEqual(out["first_failed"], "eligible")
        plan = g4sim_plan()
        plan["evaluator"]["documents"]["pipeline"]["stages"][2]["parameters"]["threshold"]["value"] = -1.0
        self.assertEqual(self.assess(plan)[1]["first_failed"], "eligible")
        route1 = g4sim_plan(pde={"parameter": "pde", "route": "1", "component": 1, "nominal": 1.0})
        code, out, _ = self.assess(route1)
        self.assertEqual((out["first_failed"], code), ("eligible", 0))
        self.assertIn("route 1", " ".join(out["eligibility"]["reasons"]))
        quantile = TB._plan("quantile")                      # quantile runs in C++ through the WP1b hybrid
        self.assertEqual(self.assess(quantile)[1]["eligibility"], {"eligible": True, "reasons": []})

    def test_recommends_python_on_a_failed_self_check(self):
        for binary in (self.plain, self.wrong):
            self.use(binary)
            out = self.assess(g4sim_plan(), extra=("--threshold-core-min", "0"))[1]
            self.assertEqual((out["recommendation"], out["first_failed"]), ("python", "self_check"))
            self.assertIn("stale", out["self_check"]["reason"])
        self.use(self.binary)
        real = E.G4simEvaluator._digitize_cpp
        with mock.patch.object(E.G4simEvaluator, "_digitize_cpp",
                               lambda ev, job, rows: [(*r[:3], r[3] + 1, *r[4:]) for r in real(ev, job, rows)]):
            out = self.assess(g4sim_plan(), extra=("--threshold-core-min", "0"))[1]
        self.assertEqual(out["first_failed"], "self_check")
        self.assertIn("batch slice", out["self_check"]["reason"])

    def test_quantile_and_conditions_plans(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        for name, plan in (("quantile", TB._plan("quantile")), ("conditions", conditions_plan()),
                           ("quantile-conditions", conditions_plan(coupling="quantile"))):
            code, out, _ = self.assess(plan, extra=("--threshold-core-min", "0"))
            self.assertEqual((code, out["recommendation"]), (0, "g4sim_digi"), (name, out["reasons"]))
            self.assertTrue(out["self_check"]["plan"]["passed"], name)
        bound = conditions_plan()
        bound["node_binding"]["parameters"]["thr"] = {"document": "conditions", "pointer": "/iovs/0/rows/1/threshold"}
        out = self.assess(bound, contract(thr=(-0.25, 2.0)), extra=("--threshold-core-min", "0"))[1]
        self.assertEqual(out["first_failed"], "eligible")
        self.assertIn("conditions.iovs[0].rows[1].threshold", " ".join(out["eligibility"]["reasons"]))
        out = self.assess(bound, contract(thr=(0.0, 2.0)), extra=("--threshold-core-min", "0"))[1]
        self.assertEqual(out["recommendation"], "g4sim_digi", out["reasons"])
        timed = TB._plan("quantile", timing=True)            # coupled_digitize refuses timing: bad input
        code, out, _ = self.assess(timed)
        self.assertEqual((code, out["status"], out["code"]), (2, "rejected", "evaluator.coupling_timing"))

    def test_build_quantile_and_conditions_plans_through_the_hook(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        def quantile(digitizer):
            plan = TB._plan("quantile")
            if digitizer is not ...:
                plan["evaluator"]["digitizer"] = digitizer
            return plan
        for make in (quantile, conditions_plan, lambda d: conditions_plan(d, coupling="quantile")):
            py, cpp = self.build(make(...)), self.build(make("g4sim_digi"))
            for theta in ({}, {"gain": 1.1}):
                self.assertEqual(TB.exact(py.evaluate(theta)), TB.exact(cpp.evaluate(theta)), theta)

    def test_projection_below_m_and_g5(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        out = self.assess(g4sim_plan(), evaluations=1)[1]
        self.assertEqual((out["recommendation"], out["first_failed"]), ("python", "projection"))
        for constant in ("", "3" * 64):
            E.G5_CONFIRMED_SOURCE_SHA256 = constant
            out = self.assess(g4sim_plan(), extra=("--threshold-core-min", "0"))[1]
            self.assertEqual((out["recommendation"], out["first_failed"]), ("python", "g5"), constant)
            self.assertEqual(out["g5"]["label"], "G5 not confirmed")

    def with_jobs(self, plan, implementation=None):
        """The plan with one digi_jobs entry built from its documents and its evaluation record."""
        spec = plan["evaluator"]
        batch = spec["batches"]["nominal"]
        plan["evaluations"] = [{"run_id": "fit", "use": "fit", "set": "fit", "logical_run_seed": batch["logical_run_seed"],
                                "first_event": batch["first_event"], "events": batch["events"],
                                "run_seed": batch["logical_run_seed"], "replica": 0}]
        job = DG.job_from_documents(spec["documents"]["pipeline"], spec["documents"]["maps"]["light"], "zdc", [0, 1, 2],
                                    batch["logical_run_seed"])
        plan["digi_jobs"] = [{"job": job, "evaluation": "fit", "readout": "zdc", "map": "light",
                              **({"implementation": implementation} if implementation else {})}]
        return plan

    def test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes(self):
        E.G5_CONFIRMED_SOURCE_SHA256 = self.hash
        plan = self.with_jobs(g4sim_plan())
        code, out, folder = self.assess(plan, extra=("--threshold-core-min", "0", "--apply", "{DIR}/applied.json"))
        self.assertEqual((code, out["recommendation"], out["first_failed"]), (0, "g4sim_digi", None), out["reasons"])
        self.assertTrue(out["self_check"]["passed"])
        # both times are measured here, so the sign of the saving depends on the load of the node: its definition is
        # tested here, and its value for given times in tests/core/test_simcal_design_g4sim_digitizer.py
        cost = {k: out["projection"][f"{k}_core_minutes"] for k in ("python", "g4sim_digi", "saving")}
        self.assertGreater(min(cost["python"], cost["g4sim_digi"]), 0)
        self.assertEqual(cost["saving"], cost["python"] - cost["g4sim_digi"])
        for k in ("python", "g4sim_digi"):                # each cost comes from its own measured time
            self.assertAlmostEqual(cost[k] / out["measurement"][f"{k}_ms_per_event"],
                                   out["projection"]["events_per_evaluate"] * out["projection"]["evaluations"] / 60000.0)
        written = json.loads((folder / "applied.json").read_text())
        self.assertEqual(written["evaluator"]["digitizer"], "g4sim_digi")
        self.assertEqual(written["digi_jobs"][0]["implementation"], "g4sim_digi")
        self.assertEqual(written["digi_jobs"][0]["job"], digitize.job_with_keys(plan["digi_jobs"][0]["job"]))
        docs = folder / "docs.json"
        docs.write_text(json.dumps({k: plan["evaluator"]["documents"][k] for k in ("pipeline", "maps")}))
        done = subprocess.run([sys.executable, str(DESIGN), "digi-jobs", "--plan", str(folder / "applied.json"),
                               "--documents", str(docs), "--contract", str(folder / "contract.json")],
                              capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual((done.returncode, json.loads(done.stdout)["findings"]), (0, []), done.stdout)
        # the same plan below M: python, nothing written
        code, out, folder = self.assess(plan, evaluations=1, extra=("--apply", "{DIR}/applied.json"))
        self.assertEqual((out["recommendation"], out["written"]), ("python", None))
        self.assertFalse((folder / "applied.json").exists())

    def test_assesses_a_plan_already_set_to_g4sim_digi_on_a_failing_host(self):
        self.use(self.plain)
        plan = self.with_jobs(g4sim_plan("g4sim_digi"), "g4sim_digi")
        plan["digi_jobs"][0]["job"] = digitize.job_with_keys(plan["digi_jobs"][0]["job"])
        code, out, _ = self.assess(plan)
        self.assertEqual((code, out["status"], out["recommendation"]), (0, "ok", "python"))

    def test_input_rejections(self):
        code, out, _ = self.assess({**g4sim_plan(), "evaluator": {**g4sim_plan()["evaluator"], "kind": "toy-detector"}})
        self.assertEqual((code, out["status"], out["code"]), (2, "rejected", "assess.kind"))
        inline = g4sim_plan()
        inline["evaluator"]["contract"] = contract(gain=(0.5, 2.0))
        self.assertEqual(self.assess(inline)[1]["code"], "assess.contract")
        inline["evaluator"]["contract"] = CONTRACT
        self.assertEqual(self.assess(inline)[1]["status"], "ok")             # an equal inline contract
        replica = self.with_jobs(g4sim_plan())
        replica["digi_jobs"][0]["job"]["replica"] = 1
        code, out, _ = self.assess(replica)
        self.assertEqual((code, out["status"], out["code"]), (2, "rejected", "design.digi_replica"))
        for bad in ("g4sim-digi", None, 3):
            code, out, _ = self.assess(g4sim_plan(bad))
            self.assertEqual((code, out["status"], out["code"]), (2, "rejected", "design.digi_unknown_digitizer"), bad)
        code, out, _ = self.assess(g4sim_plan(), batch="nope")
        self.assertEqual((code, out["status"], out["code"]), (2, "rejected", "evaluator.batch"))
        code, out, _ = self.assess(g4sim_plan(), evaluations=0)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        mismatch = self.with_jobs(g4sim_plan("g4sim_digi"))                 # absent implementation reads python
        code, out, _ = self.assess(mismatch, extra=("--threshold-core-min", "0"))
        self.assertEqual((code, out["status"], out["recommendation"], out["first_failed"]), (0, "ok", "python", "eligible"))
        self.assertIn("design.digi_implementation_mismatch", out["reasons"][0]["reason"])

    def test_a_missing_contract_is_argparse_exit_2_and_every_failure_prints_json(self):
        folder = Path(tempfile.mkdtemp(dir=self.state.name))
        (folder / "plan.json").write_text(json.dumps(g4sim_plan()))
        base = [sys.executable, str(EVAL), "digi-assess", "--plan", str(folder / "plan.json"), "--batch", "nominal",
                "--evaluations", "5"]
        done = subprocess.run(base, capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--contract", done.stderr)
        done = subprocess.run(base + ["--contract", str(folder / "missing.json")], capture_output=True, text=True,
                              timeout=300, check=False)
        self.assertEqual((done.returncode, json.loads(done.stdout)["status"]), (2, "rejected"))
        self.assertNotIn("Traceback", done.stderr)

    def test_errors_in_the_slice_are_rejected_with_their_class(self):
        for value, cls in ((1e155, "OverflowError"),):
            plan = g4sim_plan()
            plan["evaluator"]["documents"]["pipeline"]["stages"][0]["parameters"]["resolution_scale"]["value"] = value
            code, out, _ = self.assess(plan)
            self.assertEqual((code, out["status"], out["class"], out["step"]), (2, "rejected", cls, "measure-python"))
        plan = g4sim_plan()
        plan["evaluator"]["documents"]["pipeline"]["stages"][2]["parameters"]["threshold"]["value"] = "x"
        code, out, _ = self.assess(plan)
        self.assertEqual((code, out["status"], out["class"]), (2, "rejected", "TypeError"))


if __name__ == "__main__":
    unittest.main()
