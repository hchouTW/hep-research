#!/usr/bin/env python3
"""Executor capabilities G1-G6: qualification tests by fault injection, capability declarations, and the admission
check that refuses a capability without a passing qualification (reconstruction v12 B2; CAP-01). Standard library only.

Purpose: a capability may be relied on only when the executor declares it and the declaration cites a passing
qualification record (Delivery §1.2 of the reconstruction v12.2 spec copy). The executor here is the local runner
(skills/hep-computing/scripts/run_workflow.py, DEC-07 default: local executor only). Its qualification tests:
- G1 output isolation: an old same-name output, absolute / `..` / symlinked destinations, an exit-0 command that
  writes nothing -- each must be refused or failed, with a positive control that a fresh output is accepted;
- G2 termination confirmation: a child still alive after its parent times out must be stopped and the record must
  say termination confirmed, with no write after the timeout; a child that leaves the process group (its own
  session) and outlives the step, and the step of a nested run_workflow.py, must be found, stopped and recorded with
  no late write; positive control: a child that ends just after the step does not fail it (POSIX; the cases outside
  the group need /proc, so G2 passes on Linux only and is unsupported on a host without /proc, where M2 is
  unavailable; the qualification record lists such modes under "unavailable_modes"; host answers from core/hostcaps);
- G5 persistent state (reconstruction v12 C2), with the control-layer helper (control_layer.py) as the persistent
  state: restart recovery (a writer killed mid-session; a fresh process with only the task log derives the same
  state, every acknowledged fact exactly once, an operation id not appended twice, an unknown attempt still unknown
  and blocking its step, a torn last line recovered) and stale lock takeover (a killed owner leaves its lease and an
  unknown attempt; the live lease is not taken over, the owner's name alone neither releases it nor acquires it,
  once expired it is taken over only after the unknown attempt is reconciled, the takeover is recorded, and the old
  token no longer writes). The control rules that state serves did not pass the S0 spec review (obligation N1);
- G3 submission reconciliation, G4 resource metering with atomic reservation and G6 conditions resolution evidence are
  not provided by this executor: they are recorded as unsupported, never declared.
The qualification record names the platform and the SHA-256 of the runner it tested and, for G5, the SHA-256 of
every control-layer file it tested; a changed runner (or control layer, for G5) makes it stale. A child call that
does not finish -- past its 600 s timeout, a G5 fault-injection child alive but short of its acknowledgements after
120 s (printing or not), or a control-layer call refused because the task record's lock was not obtained in time
(RecordLockTimeout) -- fails its guarantee with that reason as the last case; the later cases do not run.
Usage:
  executor_capabilities.py qualify --out QUAL.json             run the tests, write the qualification record
  executor_capabilities.py declare --qualification QUAL.json --out DECL.json
  executor_capabilities.py admit --declaration DECL.json --qualification QUAL.json (--require G1,G2 | --mode M1|M2|M3)
Output JSON with "status". Exit codes: 0 ok (qualified; declared; admitted), 1 refused (a required capability is
not qualified), 2 bad input.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import hashlib
import json
import os
import platform
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
sys.path.insert(0, str(PLUGIN))
from core import hostcaps  # noqa: E402
from core.status import exit_code  # noqa: E402

RUNNER = HERE / "run_workflow.py"
CONTROL = HERE / "control_layer.py"
GUARANTEES = ("G1", "G2", "G3", "G4", "G5", "G6")
UNSUPPORTED = {
    "G3": "the local executor submits nothing remotely; submission reconciliation belongs to stage D",
    "G4": "usage is reported in receipts, but there is no atomic quota reservation at intent (stage D)",
    "G6": "the runner records no resolved conditions payload or interval of validity",
}
MODE_REQUIRES = {"M1": ("G1",), "M2": ("G1", "G2", "G5"), "M3": ("G1", "G2", "G3", "G4", "G5")}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(document) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


CHILD_TIMEOUT_S = 600


class QualificationStuck(Exception):
    """A child call of the qualification did not finish: it ran past CHILD_TIMEOUT_S, or the control layer could not
    obtain the task record's lock (RecordLockTimeout, task_record.LOCK_WAIT_S). The guarantee under test fails with
    this reason; no later case of it runs (a lock refusal must never count as the refusal a case expects)."""


def _child(argv: list, **kw) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, timeout=CHILD_TIMEOUT_S, **kw)
    except subprocess.TimeoutExpired:
        raise QualificationStuck(f"{Path(str(argv[2])).name} {' '.join(map(str, argv[3:4]))} did not exit within "
                                 f"{CHILD_TIMEOUT_S} s") from None


def _run(root: Path, wf: dict, name: str) -> tuple[int, dict, Path]:
    work = root / name
    path = root / f"{name}.json"
    path.write_text(json.dumps(wf), encoding="utf-8")
    p = _child([sys.executable, "-B", str(RUNNER), str(path), "--work", str(work), "--created", "2026-01-01"],
               text=True)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        out = {"status": "unparsable", "stderr": p.stderr[-400:]}
    return p.returncode, out, work


def _step(code: str, outputs: list[str], **kw) -> dict:
    return {"workflow": "q", "steps": [{"id": "s", "argv": ["{python}", "-c", code], "outputs": outputs, **kw}]}


def qualify_g1(root: Path) -> dict:
    cases = []

    def case(name, ok, detail):
        cases.append({"case": name, "passed": bool(ok), "detail": detail})

    (root / "stale").mkdir()
    (root / "stale" / "o.txt").write_text("old")
    code, out, _ = _run(root, _step("pass", ["o.txt"]), "stale")
    case("old same-name output is not accepted", code == 1, out.get("status"))
    code, out, _ = _run(root, _step("pass", ["o.txt"]), "noout")
    case("exit 0 without writing fails", code == 1, out.get("status"))
    old = root / "old.txt"
    old.write_text("old")
    code, out, _ = _run(root, _step("pass", [str(old)]), "absolute")
    case("absolute destination refused", code == 2, out.get("status"))
    code, out, _ = _run(root, _step("pass", ["../old.txt"]), "dotdot")
    case("'..' destination refused", code == 2, out.get("status"))
    if os.name == "posix":
        (root / "link").mkdir()
        (root / "link" / "l").symlink_to(root, target_is_directory=True)
        code, out, _ = _run(root, _step("pass", ["l/old.txt"]), "link")
        case("symlinked destination refused", code == 2, out.get("status"))
    code, out, work = _run(root, _step("open('o.txt', 'w').write('new')", ["o.txt"]), "fresh")
    case("positive control: a fresh output is accepted", code == 0 and (work / "o.txt").read_text() == "new",
         out.get("status"))
    return {"status": "pass" if all(c["passed"] for c in cases) else "fail", "cases": cases}


# G2 positive control, a child that ends just after the step: the child reports that it has started and ends 0.3 s
# after the step's main process exits (its stdin closes), so a slow interpreter start on a loaded host does not count
# against the runner's LEFTOVER_GRACE_S (test_executor_b2.G2PositiveControl).
G2_QUICK_STEP = ("import subprocess, sys; c = subprocess.Popen([sys.executable, '-c', 'import sys, time; "
                 "sys.stdout.write(\"r\"); sys.stdout.flush(); sys.stdin.read(); time.sleep(0.3)'], "
                 "stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); c.stdout.read(1); "
                 "open('o.txt', 'w').write('x')")


def qualify_g2(root: Path) -> dict:
    if not hostcaps.process_groups():
        return {"status": "unsupported", "reason": "termination is observed only on POSIX hosts (DEC-04)"}
    if not hostcaps.proc_fs():
        return {"status": "unsupported", "reason": "without /proc the runner observes only the step's process group, "
                "not a process that left it (run_workflow.py, Termination)"}
    # The children that must be stopped write their late file only once `release` exists, which the qualifier creates
    # after the last run: a child the runner failed to stop then writes it, however slowly the host runs (a fixed
    # sleep before the write let a slow stop on a loaded host look like a late write).
    release = root / "release"
    wait = (f"import os, time; t = time.monotonic()\nwhile not os.path.exists({str(release)!r}) "
            "and time.monotonic() - t < 300: time.sleep(0.05)\n")
    late_child = wait + "open('late.txt', 'w').write('x')"
    late = (f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {late_child!r}]); import time; "
            "time.sleep(60)")
    t0 = time.monotonic()
    code, out, work = _run(root, _step(late, ["o.txt"], timeout_s=1), "timeout")
    elapsed = time.monotonic() - t0
    rec = work / "runs" / "s.computational-run.json"
    ext = json.loads(rec.read_text(encoding="utf-8"))["extension"] if rec.is_file() else {}
    leave = (f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {late_child!r}], start_new_session=True, "
             "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); open('o.txt', 'w').write('x')")
    l_code, l_out, l_work = _run(root, _step(leave, ["o.txt"]), "leave")
    l_rec = l_work / "runs" / "s.computational-run.json"
    l_ext = json.loads(l_rec.read_text(encoding="utf-8"))["extension"] if l_rec.is_file() else {}
    started, n_late = root / "nested-started", root / "nested-late"
    (root / "inner.json").write_text(json.dumps(_step(
        f"open({str(started)!r}, 'w').write('x')\n" + wait + f"open({str(n_late)!r}, 'w').write('x')", [])),
        encoding="utf-8")
    nest = (f"import os, subprocess, sys, time; subprocess.Popen([sys.executable, {str(RUNNER)!r}, "
            f"{str(root / 'inner.json')!r}, '--work', {str(root / 'inner-work')!r}], stdout=subprocess.DEVNULL, "
            f"stderr=subprocess.DEVNULL)\nwhile not os.path.exists({str(started)!r}): time.sleep(0.05)\nos._exit(0)")
    n_code, n_out, n_work = _run(root, _step(nest, [], timeout_s=120), "nested")
    n_rec = n_work / "runs" / "s.computational-run.json"
    n_ext = json.loads(n_rec.read_text(encoding="utf-8"))["extension"] if n_rec.is_file() else {}
    q_code, q_out, _ = _run(root, _step(G2_QUICK_STEP, ["o.txt"]), "quick")
    release.write_text("x")
    time.sleep(3)  # a late write of a child that was not stopped would have landed by now
    cases = [{"case": "a run record is written on a timeout", "passed": rec.is_file(), "detail": out.get("status")},
             {"case": "termination confirmed and end status timeout",
              "passed": (ext.get("termination"), ext.get("end_status")) == ("confirmed", "timeout"), "detail": ext.get("termination")},
             {"case": "no write after the timeout", "passed": not (work / "late.txt").exists(), "detail": ""},
             {"case": "the runner returned promptly", "passed": elapsed < 60, "detail": round(elapsed, 1)},
             {"case": "the step failed", "passed": code == 1, "detail": code},
             {"case": "a child that left the group and outlived the step is stopped, recorded and fails the step",
              "passed": l_code == 1 and l_ext.get("termination") == "confirmed"
              and len(l_ext.get("leftover_processes") or []) == 1 and not (l_work / "late.txt").exists(),
              "detail": {"exit": l_code, "termination": l_ext.get("termination"),
                         "leftover": l_ext.get("leftover_processes"), "late_write": (l_work / "late.txt").exists()}},
             {"case": "the step of a nested runner (own session) is stopped with the outer step",
              "passed": n_code == 1 and n_ext.get("termination") == "confirmed" and started.exists()
              and not n_late.exists(), "detail": {"exit": n_code, "termination": n_ext.get("termination"),
                                                  "leftover": n_ext.get("leftover_processes"),
                                                  "late_write": n_late.exists()}},
             {"case": "positive control: a child that ends just after the step does not fail it", "passed": q_code == 0,
              "detail": q_out.get("status")}]
    return {"status": "pass" if all(c["passed"] for c in cases) else "fail", "cases": cases}


def control_files() -> dict:
    """{relative name: SHA-256} of the control-layer files G5 qualifies."""
    files = [CONTROL] + sorted((HERE / "control_layer_support").glob("*.py"))
    return {f.relative_to(HERE).as_posix(): sha256_file(f) for f in files}


def control_digest() -> str:
    return hashlib.sha256(canonical(control_files())).hexdigest()


def _ctl(*args, env=None) -> tuple[int, dict]:
    proc = _child([sys.executable, "-B", str(CONTROL), *map(str, args)], text=True, env=env)
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        return proc.returncode, {"status": "unparsable", "stderr": proc.stderr[-400:]}
    if isinstance(out, dict) and str(out.get("reason", "")).startswith("RecordLockTimeout"):
        raise QualificationStuck(f"control_layer.py {args[0]}: {out['reason']}")
    return proc.returncode, out


G5_WRITER = """import json, sys
sys.path.insert(0, sys.argv[1])
import control_layer
from control_layer_support.task_record import TaskRecord
log = sys.argv[2]
i = 0
while True:
    head = TaskRecord(log).read().log.head
    code = control_layer.main(["exposure", "--task-log", log, "--sample", "CR", "--op", f"w{i}",
                               "--expect-head", str(head)])
    if code == 0:
        print(f"ACK w{i}", flush=True)
        i += 1
"""
G5_LEASE_HOLDER = """import contextlib, io, json, sys, time
sys.path.insert(0, sys.argv[1])
import control_layer
from control_layer_support.task_record import TaskRecord
log, lease_s, decl, qual = sys.argv[2:6]

def call(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        control_layer.main(list(args))
    return json.loads(buf.getvalue())

token = call("lock", "acquire", "--task-log", log, "--owner", "s1", "--lease-s", lease_s)["token"]
head = TaskRecord(log).read().log.head
call("admit", "--task-log", log, "--attempt", "a3:reco", "--step", "reco", "--cost", "0", "--declaration", decl,
     "--qualification", qual, "--lease-token", token, "--expect-head", str(head))
call("receipt", "--task-log", log, "--lost", "--attempt", "a3:reco", "--lease-token", token,
     "--expect-head", str(head + 1))
print(f"ACK {token}", flush=True)
time.sleep(600)
"""


# The killed owner's lease in the G5 takeover case. The checks that it is live (six control-layer processes) must
# end before it runs out, which on a loaded host can take several seconds (a 3 s lease did not suffice); the
# qualifier then waits until it has expired (test_executor_b2.G5LeaseWindow).
G5_LEASE_S = 15.0
# The refusal reason of a live lease (control_layer_support/lease.py acquire); the G5 case checks it, since a refusal
# for the unsettled attempt alone (reconcile first) would also exit 1 with the live-lease refusal disabled.
LIVE_LEASE_REFUSAL = "not taken over; its holder renews or releases it with its token"


SPAWN_ACK_S = 120
SPAWN_DRAIN_S = 5           # bound on reading what a killed child printed (a descendant may hold the pipe)


def _spawn_until(script: str, args: list[str], acks: int) -> tuple[list[str], int]:
    """Start a writer, wait for `acks` acknowledgements on stdout, then SIGKILL it (a session dying mid-work). The
    wait is bounded by SPAWN_ACK_S whether or not the child prints: a child still alive and short of `acks` at the
    deadline is killed and raises QualificationStuck; a child that exits early returns what it acknowledged. poll()
    has no descriptor-number limit (select() refuses fds >= 1024), and the drain after the kill is bounded too, since
    a descendant of the child may still hold the pipe open."""
    proc = subprocess.Popen([sys.executable, "-B", "-c", script, *args], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    fd = proc.stdout.fileno()
    buf, seen, eof = b"", [], False
    deadline = time.monotonic() + SPAWN_ACK_S

    def take(complete: bytes):
        seen.extend(line.split()[1].decode("utf-8", "replace") for line in complete.splitlines()
                    if line.startswith(b"ACK ") and len(line.split()) > 1)

    poller = select.poll()
    poller.register(fd, select.POLLIN | select.POLLHUP | select.POLLERR)

    def drain(until: float, to_eof: bool) -> bool:
        """Read until `acks` are seen (or, with to_eof, until end of file) or `until`; return True at end of file."""
        nonlocal buf
        while to_eof or len(seen) < acks:
            left = until - time.monotonic()
            if left <= 0:
                return False
            if not poller.poll(max(1, int(left * 1000))):
                continue                            # re-check the deadline
            chunk = os.read(fd, 65536)
            if not chunk:
                return True
            buf += chunk
            cut = buf.rfind(b"\n") + 1
            take(buf[:cut])
            buf = buf[cut:]
        return False

    try:
        eof = drain(deadline, False)
        stuck = len(seen) < acks and not eof
        stuck_seen = len(seen)
    finally:
        proc.kill()
    if not eof:
        drain(time.monotonic() + SPAWN_DRAIN_S, True)   # acknowledgements printed before the kill landed
    take(buf)
    proc.stdout.close()
    code = proc.wait(timeout=SPAWN_DRAIN_S)
    if stuck:
        raise QualificationStuck(f"a G5 fault-injection child acknowledged {stuck_seen} of {acks} within "
                                 f"{SPAWN_ACK_S} s")
    return seen, code


def qualify_g5(root: Path) -> dict:
    """G5: restart recovery and stale lock takeover of the control-layer task record (fault injection)."""
    if not hostcaps.process_groups():
        return {"status": "unsupported", "reason": "the record's flock and the fault injection are POSIX only"}
    cases = []

    def case(name, ok, detail=""):
        cases.append({"case": name, "passed": bool(ok), "detail": detail})

    try:
        _g5_cases(root, case)
    except QualificationStuck as exc:
        case("every control-layer and runner call of the qualification finished", False, str(exc))
    return {"status": "pass" if all(c["passed"] for c in cases) else "fail", "cases": cases,
            "tested": {"control_layer": control_files(), "runner_sha256": sha256_file(RUNNER),
                       "note": "the control rules this state serves did not pass the S0 spec review (N1)"}}


def _g5_cases(root: Path, case) -> None:
    """The G5 cases, in order; each calls case(name, passed, detail). Raises QualificationStuck."""
    log = root / "hep-research-artifacts" / "g5" / "task-log" / "task-log.jsonl"
    qual = {"kind": "executor-qualification", "executor": "local-run_workflow", "runner_sha256": sha256_file(RUNNER),
            "tests": {"G1": {"status": "pass", "note": "synthetic: G5 qualifies persistence only"}}}
    (root / "qual.json").write_text(json.dumps(qual))
    (root / "decl.json").write_text(json.dumps(declare(qual)))
    contract = {"steps": {"raw": {"program": "pRaw", "environment": "g5"},
                          "reco": {"program": "pReco", "environment": "g5", "upstream": ["raw"], "checked": True,
                                   "required_checks": [["c" * 64, "k" * 64]]}},
                "deliverables": {"D": {"step": "reco", "target": "T2"}}, "families": {},
                "samples": {"CR": "control"}, "budget": None}
    (root / "contract.json").write_text(json.dumps(contract))
    admit_args = ["--declaration", root / "decl.json", "--qualification", root / "qual.json", "--cost", "0"]
    steps = [_ctl("init", "--task-log", log),
             _ctl("contract", "--task-log", log, "--file", root / "contract.json", "--expect-head", 1),
             _ctl("admit", "--task-log", log, "--attempt", "a1:raw", "--step", "raw", "--expect-head", 2, *admit_args),
             _ctl("receipt", "--task-log", log, "--lost", "--attempt", "a1:raw", "--expect-head", 3)]
    case("setup: record, contract, an admitted attempt recorded lost (unknown)", all(c == 0 for c, _ in steps),
         [o.get("status") for _, o in steps])
    # restart recovery: a writer killed mid-session
    acked, _ = _spawn_until(G5_WRITER, [str(HERE), str(log)], 8)
    code, verified = _ctl("verify", "--task-log", log)
    lines = [json.loads(raw) for raw in log.read_bytes().split(b"\n")[:-1]]
    ops = [line["op"] for line in lines if (line["op"] or "").startswith("w")]
    case("the record verifies in a fresh process after the writer was killed", code == 0, verified.get("status"))
    case("every acknowledged fact is present exactly once, nothing duplicated", set(acked) <= set(ops)
         and len(ops) == len(set(ops)) and len(ops) <= len(acked) + 1, f"{len(acked)} acknowledged, {len(ops)} found")
    head = verified.get("head")
    code, again = _ctl("exposure", "--task-log", log, "--sample", "CR", "--op", "w0", "--expect-head", head)
    case("a repeated operation id is replayed, not appended", code == 0 and again.get("replayed") is True
         and again.get("head") == head, again.get("status"))
    first, second = _ctl("resume", "--task-log", log), _ctl("resume", "--task-log", log)
    case("two fresh processes derive the same resumption summary", first == second and first[0] == 0, "")
    summary = first[1]
    case("the unknown attempt stays unknown and is listed as not to be resubmitted",
         summary.get("attempts_by_state", {}).get("unknown") == ["a1:raw"]
         and "a1:raw" in summary.get("do_not_resubmit", []), summary.get("attempts_by_state"))
    code, blocked = _ctl("admit", "--task-log", log, "--attempt", "a2:raw", "--step", "raw", "--expect-head", head,
                         *admit_args)
    case("admission of the same step is refused while the attempt is unknown", code == 1, blocked.get("reason"))
    before = _ctl("status", "--task-log", log)
    with open(log, "ab") as handle:                 # a torn, never acknowledged append
        handle.write(b'{"batch":')
    torn_code, _ = _ctl("verify", "--task-log", log)
    rec_code, recovered = _ctl("recover", "--task-log", log)
    case("a torn last line is refused, then recovered, with the same derived state", torn_code == 2
         and rec_code == 0 and recovered.get("recovered") is True and _ctl("status", "--task-log", log) == before,
         recovered.get("torn_sha256"))
    # stale lock takeover: the restart's unknown attempt is reconciled first, then a session takes the lease, leaves
    # an attempt of its own unknown and dies holding the lease
    work = root / "run-a1"
    work.mkdir()
    workflow = root / "a1.json"
    workflow.write_text(json.dumps({"workflow": "g5", "steps": [
        {"id": "raw", "argv": ["{python}", "-c", "open('o.txt', 'w').write('1')"], "outputs": ["o.txt"]}]}))
    _child([sys.executable, "-B", str(RUNNER), str(workflow), "--work", str(work), "--receipt-dir",
            str(root / "receipts"), "--attempt-prefix", "a1:"])
    head = _ctl("verify", "--task-log", log)[1].get("head")
    code, rec = _ctl("reconcile", "--task-log", log, "--receipt", root / "receipts" / "a1:raw.receipt.json",
                     "--work", work, "--expect-head", head)
    states = _ctl("resume", "--task-log", log)[1].get("attempts_by_state", {})
    reconciled_first = code == 0 and states.get("computed") == ["a1:raw"]
    tokens, _ = _spawn_until(G5_LEASE_HOLDER, [str(HERE), str(log), str(G5_LEASE_S), str(root / "decl.json"),
                                               str(root / "qual.json")], 1)
    old_token = tokens[0] if tokens else ""
    code, live = _ctl("lock", "acquire", "--task-log", log, "--owner", "s2")
    case("the live lease of a killed owner is not taken over", code == 1 and bool(old_token)
         and LIVE_LEASE_REFUSAL in str(live.get("reason")), live.get("reason"))
    head = _ctl("verify", "--task-log", log)[1].get("head")
    code, out = _ctl("exposure", "--task-log", log, "--sample", "CR", "--expect-head", head)
    case("a write by another owner is refused while that lease is live", code == 1, out.get("reason"))
    code, out = _ctl("lock", "release", "--task-log", log, "--owner", "s1")
    case("the owner's name alone does not release the lease (no release-then-acquire bypass)", code == 1
         and _ctl("lock", "status", "--task-log", log)[1].get("lease", {}).get("owner") == "s1", out.get("reason"))
    code, held = _ctl("lock", "status", "--task-log", log)
    lease = held.get("lease") or {}
    case("the live-lease checks above ran while the lease was live", code == 0 and lease.get("live") is True,
         lease.get("seconds_left"))
    expires = lease.get("expires") if isinstance(lease.get("expires"), (int, float)) else time.time()
    time.sleep(min(G5_LEASE_S, max(0.0, expires - time.time())) + 0.3)   # until the dead owner's lease has run out
    code, early = _ctl("lock", "acquire", "--task-log", log, "--owner", "s2")
    case("an expired lease is not taken over before the unknown attempt is reconciled", code == 1
         and "reconcile first" in str(early.get("reason")), early.get("reason"))
    code, named = _ctl("lock", "acquire", "--task-log", log, "--owner", "s1")
    case("acquiring under the dead owner's name without its token is refused as well", code == 1
         and "reconcile first" in str(named.get("reason")), named.get("reason"))
    work3 = root / "run-a3"
    work3.mkdir()
    workflow3 = root / "a3.json"
    workflow3.write_text(json.dumps({"workflow": "g5", "steps": [
        {"id": "reco", "argv": ["{python}", "-c", "open('o.txt', 'w').write('3')"], "outputs": ["o.txt"]}]}))
    _child([sys.executable, "-B", str(RUNNER), str(workflow3), "--work", str(work3), "--receipt-dir",
            str(root / "receipts"), "--attempt-prefix", "a3:"])
    head = _ctl("verify", "--task-log", log)[1].get("head")
    code, rec = _ctl("reconcile", "--task-log", log, "--receipt", root / "receipts" / "a3:reco.receipt.json",
                     "--work", work3, "--expect-head", head)
    states = _ctl("resume", "--task-log", log)[1].get("attempts_by_state", {})
    case("the unknown attempts are reconciled from the receipts that prove their outcome", reconciled_first
         and code == 0 and states.get("computed") == ["a1:raw", "a3:reco"], rec.get("status"))
    code, taken = _ctl("lock", "acquire", "--task-log", log, "--owner", "s2")
    history = _ctl("lock", "status", "--task-log", log)[1].get("history", [])
    case("after reconciliation the expired lease is taken over and the takeover is recorded",
         code == 0 and taken.get("event") == "takeover" and history and history[-1].get("event") == "takeover"
         and history[-1].get("previous_owner") == "s1", taken.get("event"))
    head = _ctl("verify", "--task-log", log)[1].get("head")
    code, stale = _ctl("exposure", "--task-log", log, "--sample", "CR", "--lease-token", old_token,
                       "--expect-head", head)
    case("the old owner's write is refused after the takeover, even with its token", code == 1, stale.get("reason"))


def _bounded(qualify_guarantee, root: Path) -> dict:
    """One guarantee's qualification; a child call that does not finish fails it with the reason (never a traceback)."""
    try:
        return qualify_guarantee(root)
    except QualificationStuck as exc:
        return {"status": "fail", "reason": str(exc),
                "cases": [{"case": "every child call of the qualification finished", "passed": False,
                           "detail": str(exc)}]}


def qualify() -> dict:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for name in ("g1", "g2", "g5"):
            (root / name).mkdir()
        tests = {g: _bounded(qualify_guarantee, root / g.lower())
                 for g, qualify_guarantee in (("G1", qualify_g1), ("G2", qualify_g2), ("G5", qualify_g5))}
    for g, why in UNSUPPORTED.items():
        tests[g] = {"status": "unsupported", "reason": why}
    return {"kind": "executor-qualification", "executor": "local-run_workflow",
            "runner_sha256": sha256_file(RUNNER), "control_sha256": control_digest(), "platform": {"system": platform.system(), "machine": platform.machine(),
                                                               "python": platform.python_version()},
            "tests": tests, "unavailable_modes": unavailable_modes(tests)}


def unavailable_modes(tests: dict) -> dict:
    """Modes this host cannot admit, with the guarantees that did not pass: M2 needs G2, which needs /proc
    (core.hostcaps.proc_fs), so M2 is unavailable on macOS; M3 needs G3 and G4, which this executor never provides."""
    out = {}
    for mode, needs in MODE_REQUIRES.items():
        missing = [g for g in needs if tests.get(g, {}).get("status") != "pass"]
        if missing:
            out[mode] = {g: tests.get(g, {}).get("reason", tests.get(g, {}).get("status", "not run")) for g in missing}
    return out


def declare(qual: dict) -> dict:
    digest = hashlib.sha256(canonical(qual)).hexdigest()
    caps = {g: {"qualification_sha256": digest} for g, t in qual["tests"].items() if t.get("status") == "pass"}
    return {"kind": "executor-capabilities", "executor": qual["executor"], "capabilities": caps,
            "unsupported": {g: t.get("reason", t.get("status")) for g, t in qual["tests"].items()
                            if t.get("status") != "pass"}}


def admit(decl: dict, qual: dict, required: list[str]) -> dict:
    """Refuse every required capability that is not declared with a passing, current qualification."""
    digest = hashlib.sha256(canonical(qual)).hexdigest()
    refused = {}
    for g in required:
        cap = (decl.get("capabilities") or {}).get(g)
        outcome = (qual.get("tests") or {}).get(g) or {}
        if cap is None:
            refused[g] = "not declared"
        elif cap.get("qualification_sha256") != digest:
            refused[g] = "the declaration does not cite this qualification record"
        elif outcome.get("status") != "pass":
            refused[g] = f"qualification {outcome.get('status', 'missing')}"
        elif qual.get("runner_sha256") != sha256_file(RUNNER):
            refused[g] = "the runner changed since it was qualified"
        elif g == "G5" and qual.get("control_sha256") != control_digest():
            refused[g] = "the control layer changed since it was qualified"
    return {"status": "refused" if refused else "ok", "required": required, "refused": refused}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("qualify")
    q.add_argument("--out", type=Path, required=True)
    d = sub.add_parser("declare")
    d.add_argument("--qualification", type=Path, required=True)
    d.add_argument("--out", type=Path, required=True)
    a = sub.add_parser("admit")
    a.add_argument("--declaration", type=Path, required=True)
    a.add_argument("--qualification", type=Path, required=True)
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--require")
    g.add_argument("--mode", choices=sorted(MODE_REQUIRES))
    args = ap.parse_args(argv)
    try:
        if args.cmd == "qualify":
            qual = qualify()
            args.out.write_text(json.dumps(qual, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            ok = all(qual["tests"][g]["status"] == "pass" for g in ("G1",))
            out = {"status": "ok" if ok else "refused", "tests": {k: v["status"] for k, v in qual["tests"].items()},
                   "unavailable_modes": sorted(qual["unavailable_modes"])}
        elif args.cmd == "declare":
            decl = declare(json.loads(args.qualification.read_text(encoding="utf-8")))
            args.out.write_text(json.dumps(decl, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            out = {"status": "ok", "declared": sorted(decl["capabilities"]), "unsupported": sorted(decl["unsupported"])}
        else:
            required = list(MODE_REQUIRES[args.mode]) if args.mode else [x.strip() for x in args.require.split(",")]
            if any(x not in GUARANTEES for x in required):
                raise ValueError(f"unknown guarantee in {required}")
            out = admit(json.loads(args.declaration.read_text(encoding="utf-8")),
                        json.loads(args.qualification.read_text(encoding="utf-8")), required)
    except (QualificationStuck, subprocess.TimeoutExpired) as exc:   # backstop: qualify() records these per guarantee
        out = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        out = {"status": "rejected", "error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(out, indent=1, sort_keys=True))
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
