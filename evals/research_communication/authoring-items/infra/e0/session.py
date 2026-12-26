"""One sandboxed session: fresh run folders, self-test, the session, then everything moved to DEST and the run
folder deleted. Shared by the answer runner, the trial runner, the ceiling check and author mode.

Whatever happens (normal end, exception, SIGTERM/SIGINT from Slurm or the user), the run folder's contents are moved
into DEST with a record; they are never deleted unmoved. Only failures before the model session are infrastructure
evidence (retryable once, TASK §3.2, §6.6); a run whose model session started and then failed or was killed counts
as it is and is never repeated. A run folder left by a SIGKILL is found by `sweep` (owner.json names its DEST)."""
from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path

from .common import InputError, Interrupted, digest_tree, infra_digests, now, sha256_bytes, write_json
from .netgate import BRIDGE_INSIDE, SOCK_INSIDE, Gate
from .sandbox import CredentialBlocked, Spec, bwrap_args, selftest, session_env
from .stream import Facts, isolation_problem


def move_tree(src: Path, dst: Path) -> list:
    """Move SRC to DST across filesystems; special files (sockets, FIFOs, devices) are skipped, never copied, and
    returned. A CLI's temp folder can hold Unix sockets, which a plain cross-device move cannot copy (T2 dry run)."""
    import stat as _stat
    skipped = []
    try:
        os.rename(src, dst)
        return skipped
    except OSError:
        pass

    def special(p: str) -> bool:
        try:
            m = os.lstat(p).st_mode
        except OSError:
            return True
        return not (_stat.S_ISREG(m) or _stat.S_ISDIR(m) or _stat.S_ISLNK(m))

    if special(str(src)):
        skipped.append(str(src))
    elif src.is_dir() and not src.is_symlink():
        def ignore(d, names):
            bad = [n for n in names if special(os.path.join(d, n))]
            skipped.extend(os.path.join(d, n) for n in bad)
            return bad
        shutil.copytree(src, dst, symlinks=True, ignore=ignore)
    else:
        shutil.copy2(src, dst, follow_symlinks=False)
    if src.is_dir() and not src.is_symlink():
        shutil.rmtree(src)
    elif os.path.lexists(src):
        os.unlink(src)
    return skipped

TOOLS_ANSWER = ["Skill", "Read", "Glob", "Grep", "Bash", "Write", "Edit"]
NO_TOOLS = ["WebFetch", "WebSearch", "Agent", "Task"]
REDACTED = b"[REDACTED-CREDENTIAL]"


def claude_cmd(cli: str, model: str, max_turns: int, budget: float, allowed: list, disallowed: list,
               plugin: bool) -> list:
    """The headless command; the prompt goes on stdin, never on the command line (host `ps` would show it)."""
    cmd = [cli, "-p", "--model", model, "--output-format", "stream-json", "--verbose", "--max-turns", str(max_turns)]
    if plugin:
        cmd += ["--plugin-dir", "/plugin/hep-research"]
    return cmd + ["--strict-mcp-config", "--setting-sources", "project,local", "--allowedTools", *allowed,
                  "--disallowedTools", *disallowed, "--max-budget-usd", f"{budget:g}", "--no-session-persistence"]


def ensure_work_root(work_root: Path) -> None:
    work_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if work_root.is_symlink() or work_root.stat().st_uid != os.getuid():
        raise InputError("the work root must be a folder owned by the user")
    os.chmod(work_root, 0o700)


def new_run_dir(work_root: Path, dest: Path) -> Path:
    """An opaque per-run folder (its name shows in /proc/self/mountinfo inside the sandbox), owned by this process;
    owner.json (never bound) names the destination for `sweep`."""
    ensure_work_root(work_root)
    rd = work_root / f"run-{secrets.token_hex(8)}"
    rd.mkdir(mode=0o700)
    for n in ("out", "config", "home", "tmp", "side"):
        (rd / n).mkdir(mode=0o700)
    write_json(rd / "owner.json", {"pid": os.getpid(), "host": socket.gethostname(), "dest": str(dest),
                                   "created": now()})
    return rd


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def stale_run_dirs(work_root: Path) -> list:
    """[(folder, owner or None)]: run folders on this host whose owner process is gone (a SIGKILL left them)."""
    out = []
    if not work_root.is_dir():
        return out
    host = socket.gethostname()
    for rd in sorted(work_root.glob("run-*")):
        try:
            owner = json.loads((rd / "owner.json").read_text())
        except (OSError, ValueError):
            out.append((rd, None))
            continue
        if owner.get("host") == host and not _alive(int(owner.get("pid", 0))):
            out.append((rd, owner))
    return out


def sweep(work_root: Path) -> list:
    """Move each stale run folder beside its intended destination as <dest>.stale-<hex> (inside AUTHOR for author
    and ceiling runs, so gold never stays outside it). Folders without an owner file stay and are reported."""
    out = []
    for rd, owner in stale_run_dirs(work_root):
        if owner is None:
            out.append(f"left:{rd.name}")
            continue
        dest = Path(owner["dest"])
        stream = rd / "side" / "stream.jsonl"
        text = stream.read_text(encoding="utf-8", errors="replace") if stream.exists() else ""
        started = '"type": "assistant"' in text or '"type":"assistant"' in text
        target = dest.parent / f"{dest.name}.stale-{secrets.token_hex(4)}"
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        skipped = move_tree(rd, target)
        rec = {"status": "killed", "found": now(), "owner": owner, "model_session_started": started,
               "infra_evidence": not started, "stale_folder": target.name,
               "special_files_skipped": len(skipped)}
        write_json(target / "stale.json", rec)
        if dest.is_dir() and not (dest / "record.json").exists():  # the destination the killed run left
            write_json(dest / "record.json", {"run_id": dest.name, **rec})
            if not started:
                write_json(dest / "infra-evidence.json", rec)
        out.append(target.name)
    return out


def _kill(proc) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _raise_interrupted(signum, _frame):
    raise Interrupted(signal.Signals(signum).name)


def execute(*, run_id: str, spec: Spec, cmd: list, prompt: str, dest: Path, credential, python_inside: str,
            env_extra: dict | None = None, wall_s: int = 3600, plugin_expected: bool = True, meta: dict | None = None,
            after=None, expect_init: bool = True, complete=None, rerun_no_response: bool = False) -> dict:
    """Run one session. DEST must not exist; it receives out/, cli-state/{config,home,tmp}, stream.jsonl,
    stderr.txt, selftest.json, record.json (and infra-evidence.json for a failure before the model session) and
    DIGESTS. AFTER(run_dir, dest, record) runs after the session (E-R export); its errors are recorded, never
    fatal. A stream that ends in a usage-limit error before the first model turn is infrastructure evidence; after it,
    the run is `interrupted` unless COMPLETE(run_dir, record) finds its deliverable whole.
    With RERUN_NO_RESPONSE a session that ends in an error because the API gave no answer is `interrupted` too, whatever it had written. Returns the record; an exception or signal is re-raised after the record is written."""
    if dest.exists():
        raise InputError(f"destination of {run_id} exists already (runs are never repeated)")
    dest.mkdir(parents=True, mode=0o700)
    rd = spec.run_dir
    record = {"run_id": run_id, "run_folder": rd.name, "host": socket.gethostname(),
              "slurm_job": os.environ.get("SLURM_JOB_ID"), "started": now(),
              "prompt_sha256": sha256_bytes(prompt.encode()), "infra_sha256": infra_digests(),
              "command": [c if i else "<cli>" for i, c in enumerate(cmd)], "model_session_started": False,
              **(meta or {})}
    old = {s: signal.signal(s, _raise_interrupted) for s in (signal.SIGTERM, signal.SIGINT)}
    proc, secret, gate = None, None, None
    try:
        if callable(credential):
            try:
                credential = credential()
            except CredentialBlocked as exc:  # before the session: infrastructure evidence
                return _pre_session(rd, dest, record, "blocked", [str(exc)])
        secret = credential[1] if credential else None
        env = session_env(spec, credential, env_extra)
        if spec.network == "api-only":
            shutil.copy2(Path(__file__).resolve().parent / "bridge.py", rd / "side" / "bridge.py")
            gate = Gate(rd / "side" / "net.sock").__enter__()
            cmd = [python_inside, BRIDGE_INSIDE, SOCK_INSIDE, "--", *cmd]
        st = selftest(spec, env, python_inside)
        write_json(dest / "selftest.json", st)
        if not st["ok"]:
            return _pre_session(rd, dest, record, "selftest-failed", st["problems"])
        args, _ = bwrap_args(spec)
        facts = Facts()
        with open(rd / "side" / "stream.jsonl", "w", encoding="utf-8") as stream_f, \
                open(rd / "side" / "stderr.txt", "w", encoding="utf-8") as err_f:
            t0 = time.monotonic()
            proc = subprocess.Popen([spec.bwrap, *args, "--", *cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=err_f, text=True, env=env, start_new_session=True)
            timed_out = threading.Event()

            def on_timeout():
                timed_out.set()
                _kill(proc)
            timer = threading.Timer(wall_s, on_timeout)
            timer.start()
            killed_for = None
            try:
                try:
                    proc.stdin.write(prompt)
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
                for line in proc.stdout:
                    stream_f.write(line)
                    init = facts.feed(line)
                    if facts.d["assistant_turns"]:
                        record["model_session_started"] = True
                    if init is not None:
                        prob = isolation_problem(facts.d, plugin_expected)
                        if prob:  # before the first model turn: infrastructure evidence, the session is stopped
                            killed_for = prob
                            _kill(proc)
                rc = proc.wait()
            finally:
                timer.cancel()
                record["facts"] = facts.d
        f = facts.d
        record.update(exit_code=rc, wall_s=round(time.monotonic() - t0, 1), ended=now())
        if killed_for:
            record.update(status="isolation-stop", infra_evidence=True, problems=[killed_for])
        elif not expect_init:  # a CLI without the Claude stream format (Codex): exit code only
            record.update(status="ok" if rc == 0 else "error", model_session_started=True)
        elif f["ended_on_limit"] and not f["assistant_turns"]:
            record.update(status="infra-failure", infra_evidence=True, problems=["usage limit before the first model turn"])
        elif not f["init_seen"] or f["auth_error_before_first_turn"]:
            record.update(status="infra-failure", infra_evidence=True,
                          problems=["no init event" if not f["init_seen"] else
                                    f"authentication error before the first model turn: {f['auth_error_text']}"])
        else:
            record["model_session_started"] = True
            if timed_out.is_set() and not f["result_seen"]:
                record.update(status="timeout")
            else:
                record.update(status="error" if f["is_error"] or rc else "ok")
        if record.get("infra_evidence"):
            write_json(dest / "infra-evidence.json", {k: v for k, v in record.items() if k != "facts"})
        if after:
            try:
                after(rd, dest, record)
            except Exception as exc:  # noqa: BLE001 - an export failure must never destroy the trial's outputs
                record["after_error"] = f"{exc.__class__.__name__}: {str(exc)[:200]}"
        if f["ended_on_limit"] and not record.get("infra_evidence"):
            record["report_complete"] = bool(complete and complete(rd, record))
            record.update({"status": "ok"} if record["report_complete"] else {"status": "interrupted", "interrupted": True})
        elif rerun_no_response and f["ended_without_answer"] and record["status"] == "error":
            record.update(status="interrupted", interrupted=True, problems=["the API gave no response"])
        return _finish(rd, dest, record, secret, gate)
    except BaseException as exc:
        if proc is None:  # nothing started: infrastructure evidence before the session
            record.update(status="infra-failure", infra_evidence=True, ended=now(),
                          problems=[f"runner stopped before the session: {exc.__class__.__name__}"])
            write_json(dest / "infra-evidence.json", record)
        else:
            _kill(proc)
            started = bool(record["model_session_started"] or (record.get("facts") or {}).get("assistant_turns"))
            record.update(status="killed" if isinstance(exc, Interrupted) else "runner-error",
                          error=exc.__class__.__name__, ended=now(), model_session_started=started)
            if started and isinstance(exc, Interrupted):  # stopped from outside (batch system, node): the attempt may be repeated once
                record["interrupted"] = True
            if not started:  # stopped before the first model turn: still infrastructure evidence
                record["infra_evidence"] = True
                write_json(dest / "infra-evidence.json", {k: v for k, v in record.items() if k != "facts"})
        try:
            _finish(rd, dest, record, secret, gate)
        except Exception:  # noqa: BLE001 - leave the folder for sweep rather than lose it
            pass
        raise
    finally:
        if gate:
            gate.__exit__()
        for s, h in old.items():
            signal.signal(s, h)


def _pre_session(rd: Path, dest: Path, record: dict, status: str, problems: list) -> dict:
    record.update(status=status, infra_evidence=True, problems=problems, ended=now())
    write_json(dest / "infra-evidence.json", record)
    return _finish(rd, dest, record, None)


def scrub_secret(root: Path, secret: str | None) -> list:
    """Replace the credential (raw, base64, urlsafe base64) in every file under ROOT; return the files touched."""
    if not secret:
        return []
    raw = secret.encode()
    forms = sorted({raw, base64.b64encode(raw), base64.urlsafe_b64encode(raw), base64.b64encode(raw).rstrip(b"=")},
                   key=len, reverse=True)
    hit = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            data = p.read_bytes()
            if any(f in data for f in forms):
                for f in forms:
                    data = data.replace(f, REDACTED)
                p.write_bytes(data)
                hit.append(p.relative_to(root).as_posix())
    return hit


def _finish(rd: Path, dest: Path, record: dict, secret: str | None, gate=None) -> dict:
    """Move run folders into DEST, delete the run folder, scrub the credential, digest DEST."""
    skipped = []
    if gate:
        record["egress"] = gate.report()
        gate.__exit__()
    if (rd / "out").exists():
        skipped += move_tree(rd / "out", dest / "out")
    state = dest / "cli-state"
    state.mkdir(exist_ok=True)
    for n in ("config", "home", "tmp"):
        if (rd / n).exists():
            skipped += move_tree(rd / n, state / n)
    if (rd / "side").exists():
        for extra in (rd / "side").iterdir():
            skipped += move_tree(extra, dest / extra.name)
    shutil.rmtree(rd)
    record["special_files_skipped"] = len(skipped)
    record["run_folder_deleted"] = not rd.exists()
    leaks = scrub_secret(dest, secret)
    record["token_leak"] = bool(leaks)
    if leaks:
        record["token_leak_files"] = leaks
    write_json(dest / "record.json", record)
    record["run_digest"], record["file_digests"] = digest_tree(dest)
    return record
