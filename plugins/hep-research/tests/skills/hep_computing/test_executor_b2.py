"""Reconstruction v12 B2: receipts, checks executed through the runner with their result bound to the run, and the
G1-G6 qualification tests with capability declarations refused at admission unless qualified (CAP-01, VAL-06,
STATE-01 receipt fields). All inputs are SYNTHETIC."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import contextlib
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-computing" / "scripts"
RUNNER = SCRIPTS / "run_workflow.py"
CAPS = SCRIPTS / "executor_capabilities.py"
sys.path.insert(0, str(PLUGIN))
from core import hostcaps  # noqa: E402
from tests._platform import needs  # noqa: E402

HAS_PROC = hostcaps.proc_fs()  # G2 needs /proc to see processes that left the group
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canonical(d) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def run(*args, timeout=600):
    p = subprocess.run([sys.executable, "-B", *map(str, args)], capture_output=True, text=True, timeout=timeout)
    return p.returncode, json.loads(p.stdout)


CHECK_PY = """import hashlib, json, sys
crit = json.load(open('criteria.json'))
val = float(open('target.txt').read())
res = 'pass' if abs(val - crit['expected']) < crit['tolerance'] else 'fail'
json.dump({'check_digest': sys.argv[1], 'criterion_digest': sys.argv[2], 'target_artifact_digest': sys.argv[3],
           'result': res, 'reason': f'|{val} - expected| vs tolerance', 'samples': sys.argv[4:]}, open('result.json', 'w'))
"""


class Base(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.work = self.root / "work"
        self.work.mkdir()

    def tearDown(self):
        self._t.cleanup()

    def write_workflow(self, steps):
        p = self.root / "wf.json"
        p.write_text(json.dumps({"workflow": "b2", "steps": steps}), encoding="utf-8")
        return p


class Receipts(Base):
    def test_receipt_fields_and_records_unchanged(self):
        steps = [{"id": "s", "argv": ["{python}", "-c", "open('o.txt','w').write('1')"], "outputs": ["o.txt"]}]
        code, out = run(RUNNER, self.write_workflow(steps), "--work", self.work, "--created", "2026-10-29",
                        "--receipt-dir", self.root / "receipts", "--attempt-prefix", "w1/")
        self.assertEqual(code, 0, out)
        rec = json.loads((self.root / "receipts" / "w1" / "s.receipt.json").read_text())
        self.assertEqual((rec["attempt"], rec["end_status"], rec["termination"]), ("w1/s", "success", "confirmed"))
        self.assertEqual(rec["outputs"], [{"logical": "o.txt", "location": "o.txt", "location_kind": "attempt-owned",
                                           "sha256": sha(b"1")}])
        self.assertEqual(rec["artifact_digest"], sha(canonical({"o.txt": sha(b"1")})))
        self.assertEqual(rec["observed_inputs"]["observable"], False)
        self.assertIsNone(rec["conditions_resolution"])
        self.assertEqual(rec["environment_ref"]["sha256"],
                         sha((self.work / "runs" / "s.computational-run.json").read_bytes()))
        self.assertGreaterEqual(rec["usage"]["wall_s"], 0)
        self.assertGreaterEqual(rec["usage"]["cpu_s"], 0)
        self.assertFalse(any(self.work.rglob("*.receipt.json")))  # receipts stay out of the work folder

    def test_an_attempt_id_is_used_once(self):
        """A receipt identifies one attempt: a rerun with the same prefix is refused before it runs and the earlier
        receipt is kept; a new prefix runs (positive control)."""
        receipts = self.root / "receipts"
        steps = [{"id": "s", "argv": ["{python}", "-c", "open('o.txt','w').write('1')"], "outputs": ["o.txt"]}]
        self.assertEqual(run(RUNNER, self.write_workflow(steps), "--work", self.work, "--receipt-dir", receipts,
                             "--attempt-prefix", "a1:")[0], 0)
        first = (receipts / "a1:s.receipt.json").read_bytes()
        steps[0]["argv"][-1] = "open('o.txt','w').write('2')"
        code, out = run(RUNNER, self.write_workflow(steps), "--work", self.work, "--receipt-dir", receipts,
                        "--attempt-prefix", "a1:")
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn("a1:s", out["error"])
        self.assertEqual((receipts / "a1:s.receipt.json").read_bytes(), first)
        self.assertEqual((self.work / "o.txt").read_text(), "1")  # the second attempt did not run
        code, out = run(RUNNER, self.write_workflow(steps), "--work", self.work, "--receipt-dir", receipts,
                        "--attempt-prefix", "a2:")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads((receipts / "a2:s.receipt.json").read_text())["attempt"], "a2:s")

    def test_no_receipt_without_the_option(self):
        steps = [{"id": "s", "argv": ["{python}", "-c", "open('o.txt','w').write('1')"], "outputs": ["o.txt"]}]
        self.assertEqual(run(RUNNER, self.write_workflow(steps), "--work", self.work)[0], 0)
        self.assertFalse(any(self.root.rglob("*.receipt.json")))


class CheckBinding(Base):
    """A check runs through the runner; its result counts only when bound to the run (VAL-06)."""

    def setUp(self):
        super().setUp()
        (self.work / "check.py").write_text(CHECK_PY)
        (self.work / "criteria.json").write_text(json.dumps({"expected": 1.0, "tolerance": 0.1}))
        (self.work / "target.txt").write_text("1.02")
        self.check_d = sha((self.work / "check.py").read_bytes())
        self.crit_d = sha((self.work / "criteria.json").read_bytes())
        self.target_d = sha(canonical({"value.txt": sha(b"1.02")}))

    def step(self, args=None, **over):
        chk = {"check_digest": self.check_d, "criterion_digest": self.crit_d, "target_artifact_digest": self.target_d,
               "criteria_file": "criteria.json", "result_file": "result.json",
               "target_manifest": {"value.txt": "target.txt"}, "role": "closure", "type": "performance-estimate",
               "samples": ["CR"]}
        chk.update(over)
        argv = ["{python}", "check.py", *(args or [self.check_d, self.crit_d, self.target_d, "CR"])]
        return [{"id": "chk", "argv": argv, "inputs": ["check.py", "criteria.json", "target.txt"],
                 "outputs": ["result.json"], "check": chk}]

    def runit(self, steps):
        code, out = run(RUNNER, self.write_workflow(steps), "--work", self.work)
        rec = json.loads((self.work / "runs" / "chk.computational-run.json").read_text())
        return code, out, rec["extension"].get("check_result")

    def test_bound_result_counts(self):
        code, out, res = self.runit(self.step())
        self.assertEqual(code, 0, out)
        self.assertEqual((res["bound"], res["result"], res["samples"]), (True, "pass", ["CR"]))

    def test_a_check_digest_of_another_program_is_not_bound(self):
        code, _, res = self.runit(self.step(check_digest="f" * 64))
        self.assertEqual((code, res["bound"]), (1, False))
        self.assertIn("check digest", " ".join(res["problems"]))

    def test_a_criterion_digest_of_another_file_is_not_bound(self):
        code, _, res = self.runit(self.step(criterion_digest="e" * 64))
        self.assertEqual((code, res["bound"]), (1, False))

    def test_a_target_that_was_not_staged_is_not_bound(self):
        code, _, res = self.runit(self.step(target_artifact_digest="d" * 64))
        self.assertEqual((code, res["bound"]), (1, False))

    def test_a_sample_outside_the_read_list_is_not_bound(self):
        code, _, res = self.runit(self.step(args=[self.check_d, self.crit_d, self.target_d, "CONF"]))
        self.assertEqual((code, res["bound"]), (1, False))

    def producer_digest(self, files: dict) -> str:
        """Run a producer step in its own work folder; return the artifact digest its run record holds."""
        prod = self.root / "producer"
        code = ";".join(f"open({n!r}, 'w').write({t!r})" for n, t in files.items())
        steps = [{"id": "reco", "argv": ["{python}", "-c", code], "outputs": sorted(files)}]
        rc, out = run(RUNNER, self.write_workflow(steps), "--work", prod)
        self.assertEqual(rc, 0, out)
        return json.loads((prod / "runs" / "reco.computational-run.json").read_text())["extension"]["artifact_digest"]

    def test_the_producers_artifact_digest_binds(self):
        """Control §4: the artifact is the manifest {logical name: digest}; the runner's logical name of an output is
        its path in the producer's work folder, and target_manifest maps those names to the staged copies. A digest
        copied from the producer's record binds, whatever the staged file is called."""
        digest = self.producer_digest({"value.txt": "1.02"})
        self.assertEqual(digest, self.target_d)
        code, out, res = self.runit(self.step(args=[self.check_d, self.crit_d, digest, "CR"],
                                              target_artifact_digest=digest))
        self.assertEqual((code, res["bound"]), (0, True), out)

    def test_a_target_staged_in_part_does_not_bind(self):  # every output of the target must be staged
        digest = self.producer_digest({"value.txt": "1.02", "extra.txt": "x"})
        code, _, res = self.runit(self.step(args=[self.check_d, self.crit_d, digest, "CR"],
                                            target_artifact_digest=digest))
        self.assertEqual((code, res["bound"]), (1, False))

    def test_a_failing_check_is_a_bound_fail(self):  # the result is recorded as it is, never upgraded
        (self.work / "target.txt").write_text("1.5")
        target_d = sha(canonical({"value.txt": sha(b"1.5")}))
        code, _, res = self.runit(self.step(args=[self.check_d, self.crit_d, target_d, "CR"],
                                            target_artifact_digest=target_d))
        self.assertEqual((code, res["bound"], res["result"]), (0, True, "fail"))


# The G2 positive control before the start-up fix: the child slept 0.3 s after its own interpreter start, which a loaded host
# can stretch past the runner's 1 s grace period (the step then failed and G2, hence M2, was not qualified).
G2_QUICK_STEP_BEFORE = ("import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(0.3)'], "
                        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); open('o.txt', 'w').write('x')")
# Injected start-up delay: a sitecustomize that makes only the positive control's child (a `-c` interpreter whose code
# sleeps 0.3 s and starts no subprocess) start 1.5 s late, longer than the runner's 1 s grace period.
SLOW_CHILD_SITE = """import os, time
if os.environ.get("G2_SLOW_CHILD_START") and os.path.exists("/proc/self/cmdline"):
    with open("/proc/self/cmdline", "rb") as f:
        cmd = f.read()
    if b"time.sleep(0.3)" in cmd and b"subprocess" not in cmd:
        time.sleep(float(os.environ["G2_SLOW_CHILD_START"]))
"""


@needs("proc_fs")
class G2PositiveControl(Base):
    """The G2 positive control holds when the child's interpreter starts late (a loaded host), reproduced
    deterministically by a start-up delay injected into that child only."""

    def run_quick(self, code: str, delay: str):
        site = self.root / "site"
        site.mkdir(exist_ok=True)
        (site / "sitecustomize.py").write_text(SLOW_CHILD_SITE, encoding="utf-8")
        wf = self.write_workflow([{"id": "s", "argv": ["{python}", "-c", code], "outputs": ["o.txt"]}])
        env = dict(os.environ, PYTHONPATH=str(site), G2_SLOW_CHILD_START=delay)
        p = subprocess.run([sys.executable, "-B", str(RUNNER), str(wf), "--work", str(self.work), "--created",
                            "2026-01-01"], capture_output=True, text=True, timeout=300, env=env)
        rec = json.loads((self.work / "runs" / "s.computational-run.json").read_text(encoding="utf-8"))["extension"]
        return p.returncode, rec

    def test_the_old_control_fails_when_the_child_starts_late(self):
        code, ext = self.run_quick(G2_QUICK_STEP_BEFORE, "1.5")      # negative control: emulates the pre-fix probe
        self.assertEqual(code, 1, ext)
        self.assertEqual(len(ext["leftover_processes"]), 1, ext)              # the late child, stopped

    def test_the_control_passes_when_the_child_starts_late(self):
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import executor_capabilities as caps
        code, ext = self.run_quick(caps.G2_QUICK_STEP, "1.5")
        self.assertEqual(code, 0, ext)
        self.assertEqual((ext["termination"], ext["leftover_processes"]), ("confirmed", []))


# Injected start-up delay for G5: once the task log has a lease (the killed owner's), every `control_layer.py`
# process on it starts this many seconds late, so the checks that the lease is live take longer than a 3 s lease
# (the pre-fix value) and still end within G5_LEASE_S.
SLOW_LEASE_SITE = """import os, time
if os.environ.get("G5_SLOW_START") and os.path.exists("/proc/self/cmdline"):
    with open("/proc/self/cmdline", "rb") as f:
        argv = [a.decode("utf-8", "replace") for a in f.read().split(b"\\0")]
    if any(a.endswith("control_layer.py") for a in argv) and "--task-log" in argv[:-1]:
        if os.path.exists(argv[argv.index("--task-log") + 1] + ".lease.json"):
            time.sleep(float(os.environ["G5_SLOW_START"]))
"""
G5_SLOW_START_S = 1.5
# control-layer calls on the leased log up to the check that the lease is still live, each G5_SLOW_START_S late
G5_DELAYED_CALLS = 6
# the cases that time the delayed calls against the lease; any other failing case is a failure on any host
G5_TIMED_CASES = {"the live lease of a killed owner is not taken over",
                  "a write by another owner is refused while that lease is live",
                  "the owner's name alone does not release the lease (no release-then-acquire bypass)",
                  "the live-lease checks above ran while the lease was live"}
G5_LEASE_HEADROOM = 0.8  # the delayed calls must fit in this fraction of the lease for the host to time it


def control_layer_call_seconds(caps, calls: int = 3) -> float:
    """The slowest of `calls` control-layer children on this host now (a task log without a lease: no injected delay).
    On a packed batch node with the tree on a network file system one call took over a second (campaigns h-ledger-1,
    h-jor-1, 2026-11-30); on the login host 0.14 s at load 41."""
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "hep-research-artifacts" / "probe" / "task-log" / "task-log.jsonl"
        caps._ctl("init", "--task-log", log)
        worst = 0.0
        for _ in range(calls):
            start = time.monotonic()
            caps._ctl("lock", "status", "--task-log", log)
            worst = max(worst, time.monotonic() - start)
    return worst


def caps_module():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import executor_capabilities as caps
    return caps


@needs("process_groups")
@unittest.skipUnless(SLOW, "slow (two G5 qualifications with injected delays, about 75 s on the login host; the "
                           "default tier qualifies G5 in Capabilities): set HEP_SLOW_TESTS=1")
class G5LeaseWindow(unittest.TestCase):
    """The G5 takeover case holds when the live-lease checks are slow (a loaded host), reproduced deterministically by
    a start-up delay injected into the control-layer calls on the leased task log; with the pre-fix 3 s lease the same
    run fails as it did on a loaded host. The positive case needs a host that can time the lease: when the delayed
    calls plus the measured call time do not fit in the lease with headroom, before or after a failing run, it is
    skipped with the measured seconds (a host too loaded to tell a slow lease check from a broken one)."""

    def qualify_g5(self, lease_s=None):
        caps = caps_module()
        saved_env, saved_lease = dict(os.environ), caps.G5_LEASE_S
        with tempfile.TemporaryDirectory() as d:
            site = Path(d) / "site"
            site.mkdir()
            (site / "sitecustomize.py").write_text(SLOW_LEASE_SITE, encoding="utf-8")
            (Path(d) / "g5").mkdir()
            os.environ.update(PYTHONPATH=str(site), G5_SLOW_START=str(G5_SLOW_START_S))
            try:
                if lease_s is not None:
                    caps.G5_LEASE_S = lease_s
                result = caps.qualify_g5(Path(d) / "g5")
            finally:
                caps.G5_LEASE_S = saved_lease
                os.environ.clear()
                os.environ.update(saved_env)
        return {c["case"]: c["passed"] for c in result["cases"]}, result["status"]

    def skip_unless_the_host_can_time_the_lease(self, when: str):
        caps = caps_module()
        call_s = control_layer_call_seconds(caps)
        need = G5_DELAYED_CALLS * (G5_SLOW_START_S + call_s)
        if need > G5_LEASE_HEADROOM * caps.G5_LEASE_S:
            self.skipTest(f"host too loaded to time the {caps.G5_LEASE_S:g} s lease ({when}): a control-layer call "
                          f"took {call_s:.2f} s, so the {G5_DELAYED_CALLS} calls delayed by {G5_SLOW_START_S:g} s need "
                          f"about {need:.1f} s, over {G5_LEASE_HEADROOM:g} of the lease")

    def test_slow_live_lease_checks_with_a_3_s_lease_fail(self):
        cases, status = self.qualify_g5(lease_s=3.0)                     # negative control: the pre-fix lease
        self.assertEqual(status, "fail", cases)
        self.assertFalse(cases["the live-lease checks above ran while the lease was live"], cases)
        self.assertFalse(cases["a write by another owner is refused while that lease is live"], cases)  # the pre-fix failure

    def test_slow_live_lease_checks_pass(self):
        self.skip_unless_the_host_can_time_the_lease("before the run")
        cases, status = self.qualify_g5()
        failed = {name for name, passed in cases.items() if not passed}
        if failed and failed <= G5_TIMED_CASES:                           # load may have risen during the run
            self.skip_unless_the_host_can_time_the_lease(f"after the run, which failed {sorted(failed)}")
        self.assertEqual(status, "pass", cases)


# H-G5-LEASE-REFUSAL-UNDETECTED: the defect injected into a copy of the control layer -- lease.acquire no longer refuses
# a live lease. The acquire is then still refused (exit 1) for the unsettled attempt the killed owner left, so only the
# refusal reason tells the two apart.
LIVE_LEASE_CHECK = """    if state["held"] and state["live"]:
        raise LeaseRefused("""


@needs("process_groups")
class G5LiveLeaseReason(unittest.TestCase):
    """The G5 case "the live lease of a killed owner is not taken over" checks the refusal reason, not exit 1 alone."""

    def test_the_expected_reason_is_the_one_the_lease_gives(self):
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import executor_capabilities as caps
        from control_layer_support import lease
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "task-log.jsonl"
            lease.acquire(log, "s1", 60, [])
            with self.assertRaises(lease.LeaseRefused) as live:
                lease.acquire(log, "s2", 60, ["a3:reco"])
        self.assertIn(caps.LIVE_LEASE_REFUSAL, str(live.exception))

    def test_g5_fails_when_the_live_lease_refusal_is_disabled(self):
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d) / "plugin"
            scripts = copy / "skills" / "hep-computing" / "scripts"
            shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
            for entry in PLUGIN.iterdir():                  # the rest of the plugin, as the scripts find it
                if entry.name != "skills":
                    (copy / entry.name).symlink_to(entry, target_is_directory=entry.is_dir())
            lease_py = scripts / "control_layer_support" / "lease.py"
            source = lease_py.read_text(encoding="utf-8")
            self.assertEqual(source.count(LIVE_LEASE_CHECK), 1)
            lease_py.write_text(source.replace(LIVE_LEASE_CHECK, LIVE_LEASE_CHECK.replace(
                'state["live"]:', 'state["live"] and False:  # injected defect')), encoding="utf-8")
            spec = importlib.util.spec_from_file_location("executor_capabilities_defect",
                                                          scripts / "executor_capabilities.py")
            caps = importlib.util.module_from_spec(spec)
            saved_path = list(sys.path)
            try:
                spec.loader.exec_module(caps)                         # it puts the copy's plugin root on sys.path
            finally:
                sys.path[:] = saved_path
            # TMPDIR may be a symlink (hostile-paths CI), so compare resolved paths
            self.assertEqual(Path(caps.CONTROL).resolve(), (scripts / "control_layer.py").resolve())
            (Path(d) / "g5").mkdir()
            result = caps.qualify_g5(Path(d) / "g5")
        cases = {c["case"]: c for c in result["cases"]}
        live = cases["the live lease of a killed owner is not taken over"]
        self.assertEqual(result["status"], "fail")
        self.assertFalse(live["passed"], live)
        self.assertIn("reconcile first", str(live["detail"]))      # still refused, for the unsettled attempt only
        self.assertTrue(cases["the unknown attempts are reconciled from the receipts that prove their outcome"]
                        ["passed"], result["cases"])                 # the copy runs: only the defect fails the case


# G-FLOCK: every control_layer.py child waits at most G5_LOCK_WAIT_S for the record's flock (the 60 s default would
# make the test slow); the module is the one control_layer.py then imports.
SHORT_LOCK_WAIT_SITE = """import os, sys
if os.environ.get("G5_LOCK_WAIT_S") and os.path.exists("/proc/self/cmdline"):
    with open("/proc/self/cmdline", "rb") as f:
        argv = [a.decode("utf-8", "replace") for a in f.read().split(b"\\0")]
    if any(a.endswith("control_layer.py") for a in argv):
        sys.path.insert(0, os.environ["G5_SCRIPTS"])
        from control_layer_support import task_record
        task_record.LOCK_WAIT_S = float(os.environ["G5_LOCK_WAIT_S"])
"""
# The flock a network file system client keeps for a SIGKILLed writer (CephFS): held, then stopped, never released.
STUCK_LOCK_HOLDER = """import fcntl, os, signal, sys
handle = open(sys.argv[1], 'a+b')
fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
print('HELD', flush=True)
os.kill(os.getpid(), signal.SIGSTOP)
"""


class BoundedChildren(unittest.TestCase):
    """A qualification child that does not finish fails its guarantee with a reason instead of hanging or ending in a
    traceback (G-FLOCK): a control-layer lock refusal, a child past its timeout, and main's backstop."""

    @classmethod
    def setUpClass(cls):
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import executor_capabilities as caps
        cls.caps = caps

    def test_a_lock_refusal_of_the_control_layer_is_never_an_expected_refusal(self):
        stuck = json.dumps({"status": "rerun-required", "reason": "RecordLockTimeout: the task record's lock ..."})
        done = subprocess.CompletedProcess([], 1, stdout=stuck, stderr="")
        with mock.patch.object(self.caps, "_child", return_value=done):
            with self.assertRaises(self.caps.QualificationStuck) as caught:
                self.caps._ctl("lock", "acquire", "--task-log", "x", "--owner", "s2")
        self.assertIn("control_layer.py lock: RecordLockTimeout", str(caught.exception))

    def test_a_child_past_its_timeout_is_named(self):
        with mock.patch.object(self.caps, "CHILD_TIMEOUT_S", 1):
            with self.assertRaises(self.caps.QualificationStuck) as caught:
                self.caps._child([sys.executable, "-B", "-c", "import time; time.sleep(30)"])
        self.assertIn("did not exit within 1 s", str(caught.exception))

    def test_a_silent_fault_injection_child_is_bounded(self):
        """_spawn_until's deadline holds for a live child that prints nothing (it used to block in readline)."""
        started = time.monotonic()
        with mock.patch.object(self.caps, "SPAWN_ACK_S", 1):
            with self.assertRaises(self.caps.QualificationStuck) as caught:
                self.caps._spawn_until("import time; time.sleep(60)", [], 1)
        self.assertLess(time.monotonic() - started, 30)
        self.assertIn("acknowledged 0 of 1 within 1 s", str(caught.exception))

    def test_a_child_that_stops_short_of_its_acknowledgements_is_bounded(self):
        script = "import time\nprint('ACK t0', flush=True)\nprint('noise', flush=True)\ntime.sleep(60)\n"
        with mock.patch.object(self.caps, "SPAWN_ACK_S", 2):
            with self.assertRaises(self.caps.QualificationStuck) as caught:
                self.caps._spawn_until(script, [], 2)
        self.assertIn("acknowledged 1 of 2", str(caught.exception))

    def test_acknowledgements_are_collected_and_the_child_killed(self):
        script = "import sys, time\nsys.stdout.write('ACK a\\nACK b\\n'); sys.stdout.flush()\ntime.sleep(60)\n"
        seen, code = self.caps._spawn_until(script, [], 2)
        self.assertEqual((seen, code), (["a", "b"], -9))
        seen, code = self.caps._spawn_until("print('ACK only', flush=True)", [], 3)   # ends early: not stuck
        self.assertEqual((seen, code), (["only"], 0))

    def test_a_descendant_holding_the_pipe_does_not_extend_the_wait(self):
        """V-H-EXEC V1: the drain after the kill is bounded too (a grandchild keeps the pipe open)."""
        script = ("import subprocess, sys, time\n"
                  "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                  "time.sleep(60)\n")
        started = time.monotonic()
        with mock.patch.object(self.caps, "SPAWN_ACK_S", 1), mock.patch.object(self.caps, "SPAWN_DRAIN_S", 1):
            with self.assertRaises(self.caps.QualificationStuck):
                self.caps._spawn_until(script, [], 1)
        self.assertLess(time.monotonic() - started, 15)

    def test_a_high_descriptor_number_is_accepted(self):
        """V-H-EXEC V2: select() refuses fds >= 1024; the wait must not."""
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        if hard != resource.RLIM_INFINITY and hard < 1200:
            self.skipTest("the descriptor limit is below 1200")
        if soft != resource.RLIM_INFINITY and soft < 1200:
            resource.setrlimit(resource.RLIMIT_NOFILE, (1200, hard))
            self.addCleanup(resource.setrlimit, resource.RLIMIT_NOFILE, (soft, hard))
        held = []
        try:
            while not held or held[-1] < 1100:
                held.append(os.open(os.devnull, os.O_RDONLY))
            seen, code = self.caps._spawn_until("print('ACK x', flush=True)", [], 1)
        finally:
            for fd in held:
                os.close(fd)
        self.assertEqual(seen, ["x"])

    def test_a_stuck_guarantee_fails_with_its_reason(self):
        def stuck(root):
            raise self.caps.QualificationStuck("control_layer.py exposure: RecordLockTimeout: ...")
        result = self.caps._bounded(stuck, Path("unused"))
        self.assertEqual(result["status"], "fail")
        self.assertIn("RecordLockTimeout", result["reason"])
        self.assertFalse(result["cases"][0]["passed"])

    def test_main_reports_a_timeout_as_a_failure_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as printed:
            timeout = subprocess.TimeoutExpired(["control_layer.py"], 600)
            with mock.patch.object(self.caps, "qualify", side_effect=timeout):
                code = self.caps.main(["qualify", "--out", str(Path(d) / "qual.json")])
        out = json.loads(printed.getvalue())
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertIn("TimeoutExpired", out["error"])

    @needs("process_groups", "proc_fs")
    def test_g5_with_a_lock_the_killed_writer_never_released_fails_named_and_ends(self):
        caps, holders = self.caps, []
        spawn = caps._spawn_until

        def spawn_then_stick(script, args, acks):
            seen, code = spawn(script, args, acks)
            if script == caps.G5_WRITER:        # the writer was SIGKILLed: its flock stays, as on CephFS
                holder = subprocess.Popen([sys.executable, "-B", "-c", STUCK_LOCK_HOLDER, args[1] + ".lock"],
                                          stdout=subprocess.PIPE, text=True)
                holders.append(holder)
                self.assertEqual(holder.stdout.readline().strip(), "HELD")
            return seen, code

        saved_env = dict(os.environ)
        with tempfile.TemporaryDirectory() as d:
            site = Path(d) / "site"
            site.mkdir()
            (site / "sitecustomize.py").write_text(SHORT_LOCK_WAIT_SITE, encoding="utf-8")
            (Path(d) / "g5").mkdir()
            os.environ.update(PYTHONPATH=str(site), G5_LOCK_WAIT_S="1", G5_SCRIPTS=str(SCRIPTS))
            started = time.monotonic()
            try:
                with mock.patch.object(caps, "_spawn_until", spawn_then_stick):
                    result = caps.qualify_g5(Path(d) / "g5")     # before the fix: blocked for good here
            finally:
                os.environ.clear()
                os.environ.update(saved_env)
                for holder in holders:
                    holder.kill()
                    holder.wait(timeout=30)
                    holder.stdout.close()
            took = time.monotonic() - started
        self.assertEqual(len(holders), 1)
        self.assertEqual(result["status"], "fail")
        last = result["cases"][-1]
        self.assertEqual(last["case"], "every control-layer and runner call of the qualification finished")
        self.assertFalse(last["passed"])
        self.assertIn("RecordLockTimeout", last["detail"])
        self.assertTrue(all(c["passed"] for c in result["cases"][:-1]), result["cases"])  # no refusal miscounted
        self.assertLess(took, 120)


class Capabilities(unittest.TestCase):
    """G1-G6 qualification tests; a capability without a passing qualification is refused at admission (CAP-01)."""

    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory()
        cls.root = Path(cls._t.name)
        cls.qual, cls.decl = cls.root / "qual.json", cls.root / "decl.json"
        cls.q_code, cls.q_out = run(CAPS, "qualify", "--out", cls.qual)
        cls.d_code, cls.d_out = run(CAPS, "declare", "--qualification", cls.qual, "--out", cls.decl)

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    @needs("process_groups")  # G1/G2 are qualified on POSIX hosts (tested on Linux)
    def test_g1_g2_g5_pass_and_the_rest_are_unsupported(self):
        # C2 (reconstruction v12): G5 is qualified with the control-layer helper as the persistent state
        self.assertEqual(self.q_code, 0, self.q_out)
        g2 = "pass" if HAS_PROC else "unsupported"
        qual = json.loads(self.qual.read_text())
        failed = [(g, c["case"], c.get("detail")) for g, t in qual["tests"].items() for c in t.get("cases", [])
                  if not c["passed"]]                                       # named in the message on a failure
        self.assertEqual(self.q_out["tests"], {"G1": "pass", "G2": g2, "G3": "unsupported", "G4": "unsupported",
                                               "G5": "pass", "G6": "unsupported"}, failed)
        for g in ("G1", "G5"):
            self.assertTrue(all(c["passed"] for c in qual["tests"][g]["cases"]), qual["tests"][g])
        self.assertIn("control_layer.py", qual["tests"]["G5"]["tested"]["control_layer"])
        self.assertEqual(len(qual["control_sha256"]), 64)
        self.assertEqual(self.d_out["declared"], ["G1", "G2", "G5"] if HAS_PROC else ["G1", "G5"])

    @needs("process_groups")
    def test_modes_this_host_cannot_admit_are_named(self):
        """M3 needs G3 and G4 (never provided); M2 needs G2, so it is unavailable where /proc is missing (macOS)."""
        qual = json.loads(self.qual.read_text())
        self.assertEqual(sorted(qual["unavailable_modes"]), ["M2", "M3"] if not HAS_PROC else ["M3"])
        self.assertEqual(self.q_out["unavailable_modes"], sorted(qual["unavailable_modes"]))
        self.assertLessEqual({"G3", "G4"}, set(qual["unavailable_modes"]["M3"]))
        if not HAS_PROC:
            self.assertIn("/proc", qual["unavailable_modes"]["M2"]["G2"])

    @needs("proc_fs")  # G2 (required by M2) is qualified only on hosts with /proc
    def test_admission(self):
        self.assertEqual(run(CAPS, "admit", "--declaration", self.decl, "--qualification", self.qual,
                             "--require", "G1,G2")[0], 0)
        self.assertEqual(run(CAPS, "admit", "--declaration", self.decl, "--qualification", self.qual,
                             "--mode", "M1")[0], 0)
        self.assertEqual(run(CAPS, "admit", "--declaration", self.decl, "--qualification", self.qual,
                             "--mode", "M2")[0], 0)
        code, out = run(CAPS, "admit", "--declaration", self.decl, "--qualification", self.qual, "--mode", "M3")
        self.assertEqual(code, 1)
        self.assertEqual(sorted(out["refused"]), ["G3", "G4"])
        qual = json.loads(self.qual.read_text())  # G5 is refused when its qualification failed ...
        failed = {**qual, "tests": {**qual["tests"], "G5": {"status": "fail", "cases": []}}}
        failed_q, failed_d = self.root / "failed-q.json", self.root / "failed-d.json"
        failed_q.write_text(json.dumps(failed))
        self.assertEqual(run(CAPS, "declare", "--qualification", failed_q, "--out", failed_d)[0], 0)
        code, out = run(CAPS, "admit", "--declaration", failed_d, "--qualification", failed_q, "--mode", "M2")
        self.assertEqual((code, sorted(out["refused"])), (1, ["G5"]))
        stale = {**qual, "control_sha256": "2" * 64}  # ... and when the control layer changed since
        stale_q, stale_d = self.root / "stale-c-q.json", self.root / "stale-c-d.json"
        stale_q.write_text(json.dumps(stale))
        run(CAPS, "declare", "--qualification", stale_q, "--out", stale_d)
        code, out = run(CAPS, "admit", "--declaration", stale_d, "--qualification", stale_q, "--mode", "M2")
        self.assertEqual((code, out["refused"]), (1, {"G5": "the control layer changed since it was qualified"}))

    @needs("process_groups")  # G1/G2 are qualified on POSIX hosts
    def test_fabricated_or_stale_declarations_are_refused(self):
        decl = json.loads(self.decl.read_text())
        forged = self.root / "forged.json"
        forged.write_text(json.dumps({**decl, "capabilities": {**decl["capabilities"],
                                                               "G5": {"qualification_sha256": "0" * 64}}}))
        code, out = run(CAPS, "admit", "--declaration", forged, "--qualification", self.qual, "--require", "G5")
        self.assertEqual((code, list(out["refused"])), (1, ["G5"]))
        qual = json.loads(self.qual.read_text())
        stale = self.root / "stale.json"
        stale.write_text(json.dumps({**qual, "runner_sha256": "1" * 64}))
        code, out = run(CAPS, "admit", "--declaration", self.decl, "--qualification", stale, "--require", "G1")
        self.assertEqual(code, 1)  # the declaration no longer cites this record
        self.assertEqual(run(CAPS, "admit", "--declaration", self.decl, "--qualification", self.qual,
                             "--require", "G9")[0], 2)


if __name__ == "__main__":
    unittest.main()
