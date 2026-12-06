"""Reconstruction v12 C2: resumption summary, restart reconciliation (reconcile, cancel, lost runs), lease lock with
takeover after reconciliation, torn-tail recovery, and the M2 path once G5 is qualified (Core §6.4, Control §3,
§5.5; CTRL-01, STATE-01, G5). The G5 fault-injection qualification itself runs in test_executor_b2. All inputs are
SYNTHETIC. The control rules did not pass S0 (N1); these tests check the helper, not the rules."""
import json
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_control_layer import SCRIPTS, Base, agent_free_env, contract_json  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import executor_capabilities as caps  # noqa: E402
from control_layer_support import lease as leases  # noqa: E402
from control_layer_support import derivation as dv  # noqa: E402
from control_layer_support import task_record as tr  # noqa: E402

# The live-lease checks of the takeover test start several interpreters; on a loaded host they can take longer than
# a short lease, which then expires under them. They run under this lease; the owner then shortens it with its token.
LIVE_LEASE_S = 600


class C2Base(Base):
    def raw_admitted_and_lost(self):
        self.init_and_contract()
        self.assertEqual(self.admit("a1:raw", "--step", "raw", "--cost", "0")[0], 0)
        code, out = self.write("receipt", "--lost", "--attempt", "a1:raw", "--reason", "session died")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["written"][0]["fields"]["termination"], "unknown")

    def real_receipt(self, prefix="a1:", step="raw"):
        return self.run_step(prefix, step, ["{python}", "-c", "open('o.txt','w').write('1.02')"])


class Resume(C2Base):
    def test_a_fresh_session_learns_what_not_to_resubmit_and_what_to_do(self):
        self.raw_admitted_and_lost()
        code, first = self.call("resume")
        self.assertEqual(code, 0, first)
        self.assertEqual(first, self.call("resume")[1])                    # deterministic, facts only
        self.assertEqual(first["attempts_by_state"], {"unknown": ["a1:raw"]})
        self.assertEqual(first["do_not_resubmit"], ["a1:raw"])
        self.assertIn("did NOT pass the S0", first["limitation"])
        self.assertEqual(first["next_actions"][0]["attempt"], "a1:raw")
        self.assertIn("reconcile", first["next_actions"][0]["do"])
        self.assertEqual(first["contract"]["effective_seq"], 1)
        self.assertEqual(first["deliverables"]["D"]["state"], "not started")
        compute = [a for a in first["next_actions"] if a.get("do") == "compute"]
        self.assertEqual(compute[0]["step"], "raw")
        self.assertIn("same identity", compute[0]["admission"])

    def test_next_actions_follow_the_chain(self):
        self.init_and_contract()
        code, out = self.call("resume")
        self.assertEqual([(a["do"], a["step"], a["admission"]) for a in out["next_actions"]],
                         [("compute", "raw", "would be admitted")])
        self.admit("a1:raw", "--step", "raw", "--cost", "0")
        proc, work, receipt = self.real_receipt()
        self.write("receipt", "--receipt", receipt, "--work", work)
        self.admit("b1:reco", "--step", "reco", "--cost", "0")
        proc, work, receipt = self.run_step("b1:", "reco", ["{python}", "-c", "open('o.txt','w').write('2')"])
        self.write("receipt", "--receipt", receipt, "--work", work)
        code, out = self.call("resume")
        self.assertEqual(out["next_actions"][0]["do"], "admit the missing checks")
        self.assertEqual(out["next_actions"][0]["checks"], [[self.check_d, self.crit_d]])

    def test_pending_contracts_are_listed_for_a_human(self):
        self.init_and_contract()
        loose = contract_json(self.check_d, self.crit_d, required_checks=[[self.check_d, "f" * 64]])
        (self.root / "loose.json").write_text(json.dumps(loose))
        self.write("contract", "--file", self.root / "loose.json")
        code, out = self.call("resume")
        self.assertEqual(out["pending_for_humans"][0], {"kind": "approve_contract", "ref": 2, "why": out[
            "pending_for_humans"][0]["why"]})
        self.assertTrue(any(a["do"] == "ask a human: approve_contract" for a in out["next_actions"]))


class Reconciliation(C2Base):
    def test_reconcile_from_a_confirmed_receipt_after_unknown(self):
        self.raw_admitted_and_lost()
        proc, work, receipt = self.real_receipt()
        code, out = self.write("reconcile", "--receipt", receipt, "--work", work)
        self.assertEqual(code, 0, out)
        self.assertEqual((out["written"][0]["kind"], out["written"][0]["writer"]), ("reconcile", "adapter"))
        code, st = self.call("status")
        self.assertEqual(st["attempts"][0]["state"], "computed")
        self.assertEqual(st["steps"]["raw"]["artifacts"][0]["label"], "ok")
        code, out = self.write("reconcile", "--receipt", receipt, "--work", work)
        self.assertEqual(code, 2, out)                                     # only for unknown or abandoned

    def test_reconcile_after_a_human_abandon_moves_the_cost_to_used(self):
        self.raw_admitted_and_lost()
        code, out = self.write("decide", "--action", "abandon", "--attempt", "a1:raw", "--confirm-human",
                               env=agent_free_env())
        self.assertEqual(code, 0, out)
        proc, work, receipt = self.real_receipt()
        self.assertEqual(self.write("reconcile", "--receipt", receipt, "--work", work)[0], 0)
        code, st = self.call("status")
        self.assertEqual(st["attempts"][0]["state"], "abandoned_reconciled")
        self.assertEqual(st["steps"]["raw"]["artifacts"], [])               # an abandoned attempt is not a producer

    def test_an_unconfirmed_receipt_cannot_reconcile(self):
        self.raw_admitted_and_lost()
        proc, work, receipt = self.real_receipt()
        doc = json.loads(receipt.read_text())
        doc["termination"] = "unconfirmed"
        receipt.write_text(json.dumps(doc))
        code, out = self.write("reconcile", "--receipt", receipt, "--work", work)
        self.assertEqual(code, 2, out)

    def test_a_check_attempt_without_a_result_is_a_failed_check_draw(self):
        self.init_and_contract()
        self.admit("a1:raw", "--step", "raw", "--cost", "0")
        proc, work, receipt = self.real_receipt()
        self.write("receipt", "--receipt", receipt, "--work", work)
        self.admit("b1:reco", "--step", "reco", "--cost", "0")
        proc, work, receipt = self.run_step("b1:", "reco", ["{python}", "-c", "open('o.txt','w').write('2')"])
        reco = self.write("receipt", "--receipt", receipt, "--work", work)[1]["written"][0]["fields"]["outputs"][0]
        self.assertEqual(self.admit("c1:chk", "--check", self.check_d, "--criterion", self.crit_d, "--target", reco,
                                    "--cost", "0", "--read", "CR")[0], 0)
        self.assertEqual(self.write("receipt", "--lost", "--attempt", "c1:chk")[0], 0)
        code, rep = self.call("report")
        self.assertEqual(rep["1_deliverables"]["D"]["failed_check_draws"], [["reco", reco, "c1:chk", "unknown", ["CR"]]])
        self.assertEqual(len(rep["3_scientific_evidence"]["task_history"]["failed_check_draws"]), 1)

    def test_lost_is_only_for_an_unsettled_attempt(self):
        self.init_and_contract()
        code, out = self.write("receipt", "--lost", "--attempt", "never")
        self.assertEqual(code, 2, out)

    def test_cancel_before_start_and_after_end(self):
        self.init_and_contract()
        self.admit("a1:raw", "--step", "raw", "--cost", "0")
        code, out = self.write("cancel", "--attempt", "a1:raw", "--never-started")   # PR #330: stated explicitly
        self.assertEqual((code, out["written"][0]["kind"], out["written"][0]["writer"]), (0, "cancel_request", "C"))
        code, st = self.call("status")
        self.assertEqual(st["attempts"][0]["state"], "cancelled")
        self.assertEqual(self.write("cancel", "--attempt", "a1:raw")[0], 2)
        code, rep = self.call("report")
        self.assertEqual(rep["1_deliverables"]["D"]["failed_draws"], [["raw", "a1:raw", "cancelled"]])


class LeaseLock(C2Base):
    def wait_until_expired(self, deadline_s=60):
        """Poll the lease status until the lease is no longer live (bounded)."""
        end = time.monotonic() + deadline_s
        while True:
            code, out = self.lock("status")
            self.assertEqual(code, 0, out)
            if not out["lease"].get("live"):
                return
            self.assertLess(time.monotonic(), end, f"the lease is still live after {deadline_s} s: {out['lease']}")
            time.sleep(0.1)

    def lock(self, action, owner=None, lease_s=None, token=None):
        args = ["lock", action] + (["--owner", owner] if owner else []) + (["--lease-s", lease_s] if lease_s else []) \
            + (["--lease-token", token] if token else [])
        return self.call(*args)

    def test_a_live_lease_serializes_writers_but_not_compare_and_set(self):
        self.init_and_contract()
        code, out = self.lock("acquire", "s1")
        self.assertEqual((code, out["event"]), (0, "acquire"))
        token = out["token"]
        code, out = self.write("exposure", "--sample", "CR", "--lease-token", "f" * 32)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertIn("lease", out["reason"])
        code, out = self.write("exposure", "--sample", "CR")
        self.assertEqual(code, 1, out)                                     # no token: also refused
        code, out = self.write("exposure", "--sample", "CR", "--lease-token", token, expect=0)
        self.assertEqual((code, out["status"]), (1, "rerun-required"))     # the lease never replaces the CAS
        self.assertEqual(self.write("exposure", "--sample", "CR", "--lease-token", token)[0], 0)
        code, out = self.write("decide", "--action", "unblind", "--sample", "S", "--confirm-human",
                               env=agent_free_env())
        self.assertEqual(code, 0, out)                                     # a human decision is not blocked
        self.assertEqual(self.lock("acquire", token=token)[1]["event"], "renew")
        self.assertEqual(self.lock("release", "s1")[0], 1)                 # the name alone does not release
        self.assertEqual(self.lock("release", token=token)[1]["event"], "release")
        events = [e["event"] for e in self.lock("status")[1]["history"]]
        self.assertEqual(events, ["acquire", "renew", "release"])

    def test_takeover_only_when_expired_and_after_reconciliation(self):
        self.raw_admitted_and_lost()
        code, out = self.lock("acquire", "s1", 1)
        self.assertIn("reconcile first", out["reason"])                   # PR #330: no new lease while unsettled
        proc, work, receipt = self.real_receipt()
        self.assertEqual(self.write("reconcile", "--receipt", receipt, "--work", work)[0], 0)
        code, out = self.lock("acquire", "s1", LIVE_LEASE_S)
        self.assertEqual(code, 0, out)
        token = out["token"]
        code, out = self.lock("acquire", "s2")
        self.assertEqual(code, 1, out)
        self.assertIn("live lease", out["reason"])
        self.assertEqual(self.admit("a2:raw", "--step", "raw", "--cost", "0")[0], 1)   # leased: no write
        self.assertEqual(self.lock("acquire", token=token, lease_s=0.5)[1]["event"], "renew")  # the owner shortens it
        self.wait_until_expired()
        self.assertEqual(self.admit("b1:reco", "--step", "reco", "--cost", "0")[0], 0)  # expired: writes again
        code, out = self.lock("acquire", "s2")
        self.assertEqual(code, 1)
        self.assertIn("reconcile first", out["reason"])                   # b1 is admitted: unsettled
        self.assertEqual(self.write("receipt", "--lost", "--attempt", "b1:reco")[0], 0)
        self.assertEqual(self.write("decide", "--action", "abandon", "--attempt", "b1:reco", "--confirm-human",
                                    env=agent_free_env())[0], 0)
        code, out = self.lock("acquire", "s2")
        self.assertEqual((code, out["event"], out["owner"]), (0, "takeover", "s2"))
        last = self.lock("status")[1]["history"][-1]
        self.assertEqual((last["event"], last["previous_owner"]), ("takeover", "s1"))

    def test_m2_writes_need_the_lease(self):
        self.assertEqual(self.call("init", "--mode", "M2")[0], 0)
        (self.root / "c.json").write_text(json.dumps(contract_json(self.check_d, self.crit_d)))
        code, out = self.write("contract", "--file", self.root / "c.json")
        self.assertIn("under M2 every write holds a live lease", out["reason"])

    def test_a_tampered_lease_history_is_refused(self):
        self.init_and_contract()
        token = self.lock("acquire", "s1")[1]["token"]
        self.lock("release", token=token)
        path = leases.history_path(self.task_log)
        path.write_bytes(path.read_bytes().replace(b'"s1"', b'"sX"', 1))
        code, out = self.lock("status")
        self.assertEqual(code, 2, out)


class TornTail(C2Base):
    def test_a_torn_last_line_is_recovered_and_kept_aside(self):
        self.init_and_contract()
        code, before = self.call("status")
        with open(self.task_log, "ab") as handle:
            handle.write(b'{"batch":3,"fields"')
        self.assertEqual(self.call("verify")[0], 2)
        code, out = self.call("recover")
        self.assertEqual((code, out["recovered"], out["torn_bytes"]), (0, True, 19))
        self.assertEqual(self.call("status")[1], before)
        self.assertEqual((self.task_log.parent / f"task-log.jsonl.torn-{out['torn_sha256']}").read_bytes(),
                         b'{"batch":3,"fields"')
        self.assertEqual(self.call("recover")[1]["recovered"], False)


class M2Path(C2Base):
    """With G5 qualified, M2 works through the session fact, a human approval of the first contract and the lease;
    receipts must carry usage (Control §2). M3 stays refused (G3, G4 unsupported)."""

    def setUp(self):
        super().setUp()
        qual = json.loads(self.qual.read_text())
        qual["tests"]["G5"] = {"status": "pass", "cases": [], "note": "synthetic for this test; the real G5 "
                                                                       "qualification runs in test_executor_b2"}
        qual["control_sha256"] = caps.control_digest()
        self.qual.write_text(json.dumps(qual))
        self.decl.write_text(json.dumps(caps.declare(qual)))

    def test_m2_admits_after_approval_and_receipts_carry_usage(self):
        code, out = self.init_and_contract(mode="M2")
        self.assertEqual(out["contract_status"], "pending_approval")
        self.assertEqual(self.write("decide", "--action", "approve_contract", "--ref", 1, "--confirm-human",
                                    env=agent_free_env())[0], 0)
        code, out = self.admit("a1:raw", "--step", "raw", "--cost", "600", "--lease-token", self.lease_token)
        self.assertEqual(code, 0, out)
        proc, work, receipt = self.real_receipt()
        code, out = self.write("receipt", "--receipt", receipt, "--work", work, "--lease-token", self.lease_token)
        self.assertEqual(code, 0, out)
        self.assertGreaterEqual(out["written"][0]["fields"]["usage"], 0)   # --usage auto: wall_s under M2
        code, st = self.call("status")
        self.assertEqual(st["steps"]["raw"]["artifacts"][0]["label"], "ok")

    def test_m3_stays_refused(self):
        self.init_and_contract(mode="M3")
        self.write("decide", "--action", "approve_contract", "--ref", 1, "--confirm-human", env=agent_free_env())
        code, out = self.admit("a1:raw", "--step", "raw", "--cost", "600", "--lease-token", self.lease_token)
        self.assertEqual(code, 1, out)
        self.assertIn("G3", out["reason"])
        self.assertIn("G4", out["reason"])


# Holds the record's flock from another process, then stops itself (SIGSTOP) or sleeps: the lock of a writer that
# never lets go, as a network file system client leaves a SIGKILLed writer's lock (CephFS, G-FLOCK).
LOCK_HOLDER = """import fcntl, os, signal, sys, time
handle = open(sys.argv[1], 'a+b')
fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
print('HELD', flush=True)
if sys.argv[2] == 'stop':
    os.kill(os.getpid(), signal.SIGSTOP)
time.sleep(float(sys.argv[2]) if sys.argv[2] != 'stop' else 0)
"""
# control_layer.main in a child with a short lock wait (the 60 s default would make the test slow).
SHORT_WAIT_CLI = """import sys
sys.path.insert(0, sys.argv[1])
from control_layer_support import task_record
task_record.LOCK_WAIT_S = float(sys.argv[2])
import control_layer
sys.exit(control_layer.main(sys.argv[3:]))
"""


class LockWait(C2Base):
    """A writer waits a bounded time for the record's flock and then refuses, writing nothing (G-FLOCK)."""

    def hold_lock(self, how="stop"):
        lock = str(self.task_log) + ".lock"
        holder = subprocess.Popen([sys.executable, "-B", "-c", LOCK_HOLDER, lock, how], stdout=subprocess.PIPE,
                                  text=True)

        def release():
            if holder.poll() is None:
                holder.kill()                   # SIGKILL also ends a stopped process; a local flock goes with it
            holder.wait(timeout=30)
            holder.stdout.close()
        self.addCleanup(release)
        self.assertEqual(holder.stdout.readline().strip(), "HELD", lock)
        return release

    def test_a_stuck_lock_ends_as_a_named_refusal_and_the_record_is_unchanged(self):
        self.init_and_contract()
        before = self.task_log.read_bytes()
        release = self.hold_lock("stop")
        started = time.monotonic()
        proc = subprocess.run([sys.executable, "-B", "-c", SHORT_WAIT_CLI, str(SCRIPTS), "1.0", "exposure",
                               "--task-log", str(self.task_log), "--sample", "CR", "--expect-head", "2"],
                              capture_output=True, text=True, timeout=60)  # before the fix: blocked here forever
        waited = time.monotonic() - started
        out = json.loads(proc.stdout)
        self.assertEqual((proc.returncode, out["status"]), (1, "rerun-required"), out)
        self.assertTrue(out["reason"].startswith("RecordLockTimeout: "), out)
        self.assertIn("nothing was read or written", out["reason"])
        self.assertLess(waited, 30)
        self.assertEqual(self.task_log.read_bytes(), before)          # no partial write
        release()
        code, out = self.write("exposure", "--sample", "CR")            # once the lock is free the write goes through
        self.assertEqual(code, 0, out)

    def test_the_library_raises_a_stale_write_after_the_bounded_wait(self):
        self.init_and_contract()
        before = self.task_log.read_bytes()
        self.hold_lock("stop")
        record = tr.TaskRecord(self.task_log)
        with mock.patch.object(tr, "LOCK_WAIT_S", 0.5):
            started = time.monotonic()
            with self.assertRaises(tr.RecordLockTimeout) as caught:
                record.transact(lambda log: log.append("exposure", "agent", log.head, sample="CR"),
                                expect_head=2)
            waited = time.monotonic() - started
            with self.assertRaises(tr.RecordLockTimeout):
                with record.locked():                                   # the lease commands' lock as well
                    self.fail("the lock was taken while another process holds it")
        self.assertIsInstance(caught.exception, dv.StaleWrite)          # control_layer.py: rerun-required, exit 1
        self.assertGreaterEqual(waited, 0.5)
        self.assertLess(waited, 10)
        self.assertEqual(self.task_log.read_bytes(), before)

    def test_a_lock_released_within_the_wait_is_taken(self):
        self.init_and_contract()
        self.hold_lock("1.0")                                           # a slow but live writer
        started = time.monotonic()
        with mock.patch.object(tr, "LOCK_WAIT_S", 30.0):
            with tr.TaskRecord(self.task_log).locked():
                waited = time.monotonic() - started
        self.assertLess(waited, 30)                                     # taken when the holder let go, not refused
        self.assertEqual(self.write("exposure", "--sample", "CR")[0], 0)


if __name__ == "__main__":
    unittest.main()
