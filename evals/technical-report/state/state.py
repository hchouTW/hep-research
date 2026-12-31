#!/usr/bin/env python3
"""The progress record of the technical-reports task (execution.md, sections 2, 6, 9 and 10). Only the lead writes it.

WORK is the work folder; it holds charter.json (read only), state.json and lead.lock/. `lock take` and `lock replace` get
a name and print the owner, NAME plus a random part. Every other command that writes needs --owner with exactly that
text, so an earlier lead of the same name cannot write any more. Each command prints one JSON line.

  state.py --work WORK lock take --owner NAME
  state.py --work WORK lock release --owner OWNER
  state.py --work WORK lock replace --owner NAME --words "..."    only with the maintainer's word, quoted
  state.py --work WORK init [--from HAND_KEPT.json] --owner OWNER
  state.py --work WORK resume                 check results by digest; list running tasks of an earlier session
  state.py --work WORK settle TASK --as running|restarted [--limit-hours H] --owner OWNER
  state.py --work WORK settle TASK --as not-started --cause TEXT --owner OWNER
  state.py --work WORK next                   what may start now, open gates, questions, tasks over their time limit
  state.py --work WORK start TASK --limit-hours H [--jobs TEXT] --owner OWNER
  state.py --work WORK finish TASK --check TEXT --exit N (--path P ... | --commit C --repo R) [--cost-usd X] [--ended T]
  state.py --work WORK fail TASK --cause TEXT [--technical CAUSE] [--ask QUESTION] [--cost-usd X] --owner OWNER
  state.py --work WORK retry TASK --words "..." --owner OWNER       one more attempt for a blocked task
  state.py --work WORK gate GATE --answer yes|no --words "..." [--cap-usd X] [--total-cap-usd X] [--date D]
  state.py --work WORK gate GATE --automatic --evidence FILE.json --owner OWNER        see gates.unmet
  state.py --work WORK cap GATE [--cap-usd X] [--total-cap-usd X] --words "..." --owner OWNER       of an open gate
  state.py --work WORK level-none --words "..." --owner OWNER       go on without paid runs; before G3 only
  state.py --work WORK waive-routing --words "..." --owner OWNER
  state.py --work WORK progress --owner OWNER                       add a progress entry
  state.py --work WORK summary [--out STATE.md --owner OWNER]

Exit codes: 0 ok; 1 refused, or a failure was recorded or found; 2 bad input; 3 stop: settle first, or ask the maintainer.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import functools
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gates  # noqa: E402

OK, FAIL, BAD_INPUT, ASK = 0, 1, 2, 3
SCHEMA = "technical-report-state/1"
GRAPH = json.loads((HERE / "graph.json").read_text(encoding="utf-8"))
TASKS = GRAPH["tasks"]
UNPAID_ATTEMPTS, PAID_ATTEMPTS = 3, 2
MAX_HOURS = 1000  # catches a slip of the keyboard; no task takes this long
# Section 4: a paid run is repeated only if it failed before its first model turn or was cut from outside.
TECHNICAL = ("before-first-turn", "usage-limit", "node-loss", "killed", "no-api-answer")
CAPS = {"G1": ("pilot",), "G2": ("development", "decision", "grading"), "G4": ("live-routing",)}  # gate: its paid runs


class Stop(Exception):
    """The command changes nothing and ends with this exit code."""

    def __init__(self, code: int, reason: str):
        super().__init__(reason)
        self.code = code


# ---- files ----------------------------------------------------------------------------------------------------------

def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def moment(text: str) -> dt.datetime:
    """A time, or a date, as UTC."""
    try:
        t = dt.datetime.fromisoformat(text)
    except (TypeError, ValueError):
        raise Stop(BAD_INPUT, f"not a date or time: {text!r}") from None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def write_file(path: Path, text: str) -> None:
    """Write a new file beside PATH and rename it: a reader sees the old text or the new one."""
    new = path.with_name(f".{path.name}.new")
    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        data = text.encode()
        while data:
            data = data[os.write(fd, data):]
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(new, path)


def read_json(path: Path) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Stop(BAD_INPUT, f"cannot read {path}: {exc.__class__.__name__}") from None
    if not isinstance(doc, dict):
        raise Stop(BAD_INPUT, f"{path} is not a JSON object")
    return doc


def digest(path: Path) -> str:
    """SHA-256 of a file, or of the sorted list of digests and names below a folder."""
    if path.is_symlink():
        return hashlib.sha256(b"symlink:" + os.readlink(path).encode()).hexdigest()
    if path.is_dir():
        lines = [f"{digest(p)}  {p.relative_to(path).as_posix()}\n" for p in sorted(path.rglob("*"))
                 if p.is_symlink() or p.is_file()]
        return hashlib.sha256("".join(lines).encode()).hexdigest()
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def git(repo: str, *args) -> str | None:
    r = subprocess.run(["git", "-C", repo, "rev-parse", *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def full_commit(repo: str, commit: str) -> str | None:
    return git(repo, "--verify", "--quiet", "--end-of-options", commit + "^{commit}")


def load_charter(work: Path) -> dict:
    c = read_json(work / "charter.json")
    if c.get("mode") not in ("stepwise", "automatic") or c.get("evaluation_level") not in gates.LEVELS \
            or not isinstance(c.get("auto_gates"), list) or not all(g in gates.AUTOMATIC_GATES for g in c["auto_gates"]):
        raise Stop(BAD_INPUT, "charter.json: mode, evaluation_level or auto_gates is not one of the allowed values")
    if gates.bad_caps(c):
        raise Stop(BAD_INPUT, f"charter.json: not an amount: {', '.join(gates.bad_caps(c))}")
    try:
        gates.end_date(c)
    except (TypeError, ValueError):
        raise Stop(BAD_INPUT, "charter.json: end_date is not a date") from None
    return c


def new_state(charter: dict, charter_sha256: str) -> dict:
    return {"schema": SCHEMA, "base": charter.get("base_commit"), "level": charter["evaluation_level"],
            "charter_sha256": charter_sha256, "routing_waived": None, "tasks": {}, "total_caps": [],
            "level_changes": [], "lock_replacements": [], "progress": []}


def load_state(work: Path) -> dict:
    state = read_json(work / "state.json")
    if state.get("schema") != SCHEMA:
        raise Stop(BAD_INPUT, "state.json was not written by this tool: move it away and use init --from")
    tasks = state.get("tasks")
    if set(new_state({"evaluation_level": None}, "")) - set(state) or state["level"] not in gates.LEVELS \
            or not isinstance(tasks, dict) or not all(
                t in TASKS and isinstance(r, dict) and {"status", "attempt"} <= set(r) for t, r in tasks.items()):
        raise Stop(BAD_INPUT, "state.json is incomplete: ask the maintainer")
    return state


def load(work: Path) -> tuple[dict, dict]:
    """The state and the charter it was started with."""
    state, charter = load_state(work), load_charter(work)
    if digest(work / "charter.json") != state["charter_sha256"]:
        raise Stop(BAD_INPUT, "charter.json changed after init; the signed charter never changes")
    return state, charter


# ---- lock -----------------------------------------------------------------------------------------------------------

def lock_owner(work: Path) -> dict | None:
    """Who holds the lock; None if there is none. A lock without a valid owner.json has no `since` and admits nobody."""
    lock = work / "lead.lock"
    if not lock.is_dir():
        return None
    with contextlib.suppress(OSError, ValueError):
        held = json.loads((lock / "owner.json").read_text(encoding="utf-8"))
        if isinstance(held, dict) and all(isinstance(held.get(k), str) for k in ("owner", "since")):
            return held
    texts = [p.read_text(encoding="utf-8", errors="replace").strip() for p in sorted(lock.iterdir())
             if p.is_file() and not p.name.startswith(".")]
    return {"owner": " ".join(filter(None, texts)) or "unknown", "since": None}


def name_of(held: dict | None) -> str:
    """The owner without the random part, for messages."""
    return "unknown" if held is None else held["owner"].rpartition("-")[0] if held["since"] else held["owner"]


def need_lock(work: Path, owner: str) -> dict:
    held = lock_owner(work)
    if held is None:
        raise Stop(ASK, "no lock: take it first")
    if held["owner"] != owner or not held["since"]:
        raise Stop(ASK, f"the lock belongs to {name_of(held)}, since {held['since']}: change nothing, ask the maintainer")
    return held


@contextlib.contextmanager
def writing(work: Path):
    """One command at a time writes; the system frees this when a command is killed."""
    path = work / "lead.lock" / ".writing"
    try:
        with open(path, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            if not os.path.samestat(os.fstat(f.fileno()), os.stat(path)):
                raise FileNotFoundError
            yield
    except FileNotFoundError as exc:
        if exc.filename not in (None, str(path), path):
            raise
        raise Stop(ASK, "the lock was released meanwhile: look again") from None


@contextlib.contextmanager
def one_writer(work: Path, owner: str):
    need_lock(work, owner)
    with writing(work):
        yield need_lock(work, owner)  # it may have changed while we waited


def cmd_lock(a) -> tuple[dict, int]:
    lock = a.work / "lead.lock"
    if a.action == "release":
        with one_writer(a.work, a.owner):
            away = a.work / f".lead.lock.old-{os.getpid()}"
            os.rename(lock, away)
        shutil.rmtree(away)
        return {"status": "ok"}, OK
    entry = {"owner": f"{a.owner}-{secrets.token_hex(4)}", "host": socket.gethostname(), "since": now()}
    if a.action == "take":
        try:
            os.mkdir(lock)
        except FileExistsError:
            held = name_of(lock_owner(a.work))
            raise Stop(ASK, f"another lead holds the lock: {held}. Change nothing, ask the maintainer") from None
    elif lock_owner(a.work) is None:
        raise Stop(FAIL, "there is no lock to replace")
    with writing(a.work):  # on replacement the folder stays, so the lock is never free in between
        if a.action == "take":
            if (lock / "owner.json").exists():
                raise Stop(ASK, "the lock was replaced meanwhile: ask the maintainer")
            write_file(lock / "owner.json", json.dumps(entry) + "\n")
            return {"status": "ok", "owner": entry["owner"]}, OK
        entry["replaced"] = {"date": now(), "old": lock_owner(a.work)["owner"], "new": entry["owner"], "words": words(a)}
        file = a.work / "state.json"
        ours = file.exists() and "schema" in read_json(file)  # not so in a hand-kept file
        state = load_state(a.work) if ours else None
        write_file(lock / "owner.json", json.dumps(entry, ensure_ascii=False) + "\n")
        if state:
            state["lock_replacements"].append(entry["replaced"])
            save(a.work, state)
    return {"status": "ok", "owner": entry["owner"]}, OK


# ---- the graph ------------------------------------------------------------------------------------------------------

def left_out(state: dict) -> set:
    waived = GRAPH["left_out_if_routing_waived"] if state["routing_waived"] else []
    return set(GRAPH["left_out"][state["level"]]) | set(waived)


def record(state: dict, task: str) -> dict:
    return state["tasks"].get(task, {"status": "open", "attempt": 0})


def is_done(state: dict, task: str) -> bool:
    """Done, or left out with all its own predecessors done."""
    return record(state, task)["status"] == "done" or (
        task in left_out(state) and all(is_done(state, p) for p in TASKS[task]["after"]))


def is_ready(state: dict, task: str) -> bool:
    return (record(state, task)["status"] in ("open", "failed", "waiting", "refused") and task not in left_out(state)
            and all(is_done(state, p) for p in TASKS[task]["after"]))


def with_status(state: dict, status: str) -> list:
    return [t for t in TASKS if record(state, t)["status"] == status and not (
        status == "blocked" and t in left_out(state))]


def spent(state: dict, tasks=TASKS) -> float:
    return sum(record(state, t).get("cost_usd", 0) for t in tasks)


def over_limit(r: dict, at: str) -> bool:
    return bool(r.get("start") and r.get("limit_hours")) and (
        moment(at) - moment(r["start"]) > dt.timedelta(hours=r["limit_hours"]))


def to_settle(state: dict, session: str | None) -> list:
    """Tasks that an earlier session left running. Without a lock every running task is one."""
    return [t for t in with_status(state, "running") if session is None or record(state, t).get("session") != session]


def session_of(held: dict | None) -> str | None:
    return held["owner"] if held and held["since"] else None


def past_end(charter: dict) -> str | None:
    end = gates.end_date(charter)
    return f"the end date {end} has passed: nothing new starts" if end and moment(now()).date() > end else None


def needs_answer(state: dict, charter: dict, gate: str) -> str | None:
    """Why GATE opens only with the maintainer's answer; None if its conditions may open it."""
    r = record(state, gate)
    asked = "the maintainer was asked" if r.get("question") else "the maintainer said no" if r.get("answers") else None
    return gates.only_human(gate, charter, state["level"]) or asked


def view(state: dict, charter: dict, session: str | None) -> dict:
    ready = [t for t in TASKS if is_ready(state, t)]
    questions = {t: record(state, t)["question"] for t in TASKS if record(state, t).get("question")
                 and t not in left_out(state)}
    settle = to_settle(state, session)
    stopped = past_end(charter) or ("settle the tasks of the earlier session first" if settle else None)
    return {
        "start": [] if stopped else [t for t in ready if "gate" not in TASKS[t]],
        "gates": [{"gate": t, "opens_by": "maintainer" if needs_answer(state, charter, t) else "conditions"}
                  | ({"refused": True} if record(state, t)["status"] == "refused" else {})
                  for t in ready if "gate" in TASKS[t]],
        "stopped": stopped, "settle_first": settle, "running": with_status(state, "running"),
        "overdue": [t for t in with_status(state, "running") if over_limit(record(state, t), now())],
        "blocked": with_status(state, "blocked"), "questions": questions, "spent_usd": spent(state),
        "finished": all(is_done(state, t) for t in TASKS)}


# ---- commands that write --------------------------------------------------------------------------------------------

def save(work: Path, state: dict) -> None:
    write_file(work / "state.json", json.dumps(state, indent=1, ensure_ascii=False) + "\n")


def words(a) -> str:
    if not (a.words or "").strip():
        raise Stop(BAD_INPUT, "--words: quote the maintainer's answer")
    return a.words.strip()


def amount(x, what: str):
    if not gates.is_amount(x):
        raise Stop(BAD_INPUT, f"{what} must be an amount of at least 0")
    return x


def time_limit(x) -> float:
    if not 0 < amount(x, "--limit-hours") <= MAX_HOURS:
        raise Stop(BAD_INPUT, f"--limit-hours must be above 0 and at most {MAX_HOURS}")
    return x


def running(state: dict, task: str) -> dict:
    r = record(state, task)
    if r["status"] != "running":
        raise Stop(FAIL, f"{task} is not running but {r['status']}")
    return r


def add_cost(r: dict, a) -> None:
    if a.cost_usd is None and TASKS[a.task].get("paid"):
        raise Stop(BAD_INPUT, "a paid task needs --cost-usd; if the cost is unknown, its full maximum")
    r["cost_usd"] = r.get("cost_usd", 0) + amount(a.cost_usd or 0, "--cost-usd")


def add_failure(r: dict, task: str, cause: str, technical: str | None = None, ask: str | None = None) -> None:
    """Failed: it may start again. Blocked: it may not, and the maintainer is asked."""
    paid = TASKS[task].get("paid")
    limit = (PAID_ATTEMPTS if paid else UNPAID_ATTEMPTS) + r.get("extra_attempts", 0)
    may_repeat = r["attempt"] < limit and not ask and (technical or not paid)
    r.setdefault("failures", []).append({"attempt": r["attempt"], "date": now(), "cause": cause, "technical": technical})
    r["status"] = "failed" if may_repeat else "blocked"
    if not may_repeat:
        r["question"] = [ask or f"{task} is blocked after attempt {r['attempt']}: {cause}"]


def total_cap(state: dict, charter: dict) -> float | None:
    return state["total_caps"][-1]["cap_usd"] if state["total_caps"] else charter.get("total_cap_usd")


def gate_cap(state: dict, charter: dict, gate: str) -> float | None:
    """The cap of this gate's own runs: the last one the maintainer named, at G1 otherwise the charter's pilot cap."""
    named = [x["cap_usd"] for x in record(state, gate).get("answers", []) if x.get("cap_usd") is not None]
    return named[-1] if named else charter.get("pilot_cap_usd") if gate == "G1" else None


def room_in_cap(state: dict, charter: dict, task: str) -> str | None:
    """Why a paid task may not start. The runner checks the caps again for each session, with its reservations."""
    gate, group = next((g, tasks) for g, tasks in CAPS.items() if task in tasks)
    own, total = gate_cap(state, charter, gate), total_cap(state, charter)
    if own is None and (gate == "G1" or total is None):
        return f"no cap for {task}"
    for cap, used in ((own, spent(state, group)), (total, spent(state))):
        if cap is not None and used >= cap:
            return f"the cap of USD {cap:g} is used up: {used:g} spent"
    return None


def add_answer(state: dict, a, answer: str) -> None:
    """Append the maintainer's words, with the caps they name; earlier answers stay."""
    for value, name in ((a.cap_usd, "--cap-usd"), (a.total_cap_usd, "--total-cap-usd")):
        if value is not None:
            amount(value, name)
    day = getattr(a, "date", None) or now()
    moment(day)
    record(state, a.task).setdefault("answers", []).append(
        {"date": day, "by": "maintainer", "answer": answer, "words": words(a), "cap_usd": a.cap_usd,
         "total_cap_usd": a.total_cap_usd})
    if a.total_cap_usd is not None:
        state["total_caps"].append({"date": day, "gate": a.task, "cap_usd": a.total_cap_usd, "words": words(a)})


def cmd_start(a, state, charter, session) -> tuple[dict, int]:
    limit = time_limit(a.limit_hours)
    settle = to_settle(state, session)
    if settle:
        raise Stop(FAIL, f"settle first: {', '.join(settle)}")
    if "gate" in TASKS[a.task]:
        raise Stop(FAIL, f"{a.task} is a gate: it opens with the command gate")
    if not is_ready(state, a.task):
        why = "is left out" if a.task in left_out(state) else f"is {record(state, a.task)['status']}"
        waits = [p for p in TASKS[a.task]["after"] if not is_done(state, p)]
        raise Stop(FAIL, f"{a.task} {why}" + (f", waits for {', '.join(waits)}" if waits else ""))
    no = past_end(charter) or (room_in_cap(state, charter, a.task) if TASKS[a.task].get("paid") else None)
    if no:
        raise Stop(FAIL, no)
    r = state["tasks"].setdefault(a.task, record(state, a.task))
    r.update(status="running", attempt=r["attempt"] + 1, start=now(), end=None, limit_hours=limit, session=session,
             jobs=a.jobs)
    return {"status": "running", "task": a.task, "attempt": r["attempt"]}, OK


def cmd_finish(a, state, charter, session) -> tuple[dict, int]:
    r = running(state, a.task)
    end = a.ended or now()
    if not moment(r["start"] or end) <= moment(end) <= moment(now()):
        raise Stop(BAD_INPUT, "--ended must lie between the start and now")
    if bool(a.commit) != bool(a.repo) or not (a.commit or a.path):
        raise Stop(BAD_INPUT, "name the result: --path, or --commit with --repo, or both")
    commit = full_commit(a.repo, a.commit) if a.commit else None
    if a.commit and not commit:
        raise Stop(BAD_INPUT, f"no commit {a.commit} in {a.repo}")
    for p in a.path:
        if not Path(p).exists():
            raise Stop(BAD_INPUT, f"no result at {p}")
    add_cost(r, a)
    r.update(end=end, check=a.check, exit=a.exit)
    if a.exit != 0 or over_limit(r, end):
        add_failure(r, a.task, "over its time limit" if a.exit == 0 else f"exit code {a.exit}: {a.check}")
        return {"status": r["status"], "task": a.task, "reason": r["failures"][-1]["cause"]}, FAIL
    common = git(a.repo, "--path-format=absolute", "--git-common-dir") if a.repo else None  # outlives a worktree
    r.update(status="done", commit=commit, repo=common,
             digests={os.path.abspath(p): digest(Path(p)) for p in a.path})
    return {"status": "done", "task": a.task}, OK


def result_of(r: dict) -> str:
    """verified, changed, cannot_check or no_digest."""
    try:
        if any(not Path(p).exists() or digest(Path(p)) != d for p, d in (r.get("digests") or {}).items()):
            return "changed"
    except OSError:
        return "cannot_check"
    if not r.get("repo"):
        return "verified" if r.get("digests") else "no_digest"
    if git(r["repo"], "--git-dir") is None:
        return "cannot_check"
    return "verified" if full_commit(r["repo"], r["commit"]) == r["commit"] else "changed"


def cmd_fail(a, state, charter, session) -> tuple[dict, int]:
    r, ask = record(state, a.task), a.ask
    if r["status"] == "done" and result_of(r) == "changed":  # finished work is repeated only if it is lost
        ask = ask or (f"the result of the paid task {a.task} is lost: {a.cause}" if TASKS[a.task].get("paid") else None)
    else:
        r = running(state, a.task)
    add_cost(r, a)
    r["end"] = now()
    add_failure(r, a.task, a.cause, a.technical, ask)
    return {"status": r["status"], "task": a.task, "attempt": r["attempt"]}, OK


def cmd_retry(a, state, charter, session) -> tuple[dict, int]:
    r = record(state, a.task)
    if r["status"] != "blocked":
        raise Stop(FAIL, f"{a.task} is not blocked but {r['status']}")
    r.setdefault("answers", []).append({"date": now(), "by": "maintainer", "words": words(a)})
    limit = PAID_ATTEMPTS if TASKS[a.task].get("paid") else UNPAID_ATTEMPTS
    r.update(status="failed", extra_attempts=max(r.get("extra_attempts", 0), r["attempt"] + 1 - limit))
    r.pop("question", None)
    return {"status": "failed", "task": a.task, "may_start": True}, OK


def cmd_settle(a, state, charter, session) -> tuple[dict, int]:
    r, paid = running(state, a.task), TASKS[a.task].get("paid")
    if a.how == "not-started":
        if not (a.cause or "").strip():
            raise Stop(BAD_INPUT, "--cause: how do you know that nothing was started?")
        before = [x for x in r.setdefault("settled", []) if x["as"] == a.how]
        r["settled"].append({"date": now(), "as": a.how, "attempt": r["attempt"], "cause": a.cause})
        if paid and before:
            add_failure(r, a.task, a.cause, ask=f"{a.task} did not start for the second time: {a.cause}")
        else:
            r.update(status="failed" if r.get("failures") else "open", attempt=max(r["attempt"] - 1, 0), start=None)
        return {"status": r["status"], "task": a.task}, OK
    if a.task not in to_settle(state, session):
        raise Stop(FAIL, f"{a.task} was started in this session: finish or fail it")
    old = r.get("limit_hours")
    limit = old if a.limit_hours is None else time_limit(a.limit_hours)
    if limit is None:
        raise Stop(BAD_INPUT, "this task has no time limit yet: --limit-hours")
    if old is not None and limit > old:
        raise Stop(FAIL, f"the time limit of {old:g} hours cannot be raised")
    if a.how == "restarted":
        if paid or past_end(charter):
            raise Stop(FAIL, past_end(charter) or "a paid task is not restarted: finish or fail it by its records")
        r["start"] = now()
    r.setdefault("settled", []).append({"date": now(), "as": a.how, "attempt": r["attempt"]})
    r.update(session=session, limit_hours=limit, start=r.get("start") or now())
    return {"status": "running", "task": a.task}, OK


def cmd_gate(a, state, charter, session) -> tuple[dict, int]:
    if "gate" not in TASKS[a.task]:
        raise Stop(BAD_INPUT, f"{a.task} is not a gate")
    if bool(a.answer) == a.automatic:
        raise Stop(BAD_INPUT, "either --answer with --words, or --automatic with --evidence")
    if not is_ready(state, a.task):
        raise Stop(FAIL, f"{a.task} is open already, left out, or its predecessors are not done")
    r = state["tasks"].setdefault(a.task, record(state, a.task))
    if a.automatic:
        return automatic_gate(a, state, charter, r)
    if a.answer == "no" and (a.cap_usd is not None or a.total_cap_usd is not None):
        raise Stop(BAD_INPUT, "a cap goes with yes only")
    add_answer(state, a, a.answer)
    if a.answer == "yes" and a.task in CAPS and gate_cap(state, charter, a.task) is None and (
            a.task == "G1" or total_cap(state, charter) is None):
        raise Stop(BAD_INPUT, f"{a.task} opens paid runs and no cap is known: --cap-usd")
    r.pop("question", None)
    r.update(status="done" if a.answer == "yes" else "refused", end=r["answers"][-1]["date"])
    return {"status": "open" if a.answer == "yes" else "refused", "gate": a.task}, OK


def cmd_cap(a, state, charter, session) -> tuple[dict, int]:
    """A new cap for a gate that is open already. It opens nothing."""
    if a.task not in CAPS or (a.cap_usd is None and a.total_cap_usd is None):
        raise Stop(BAD_INPUT, "name G1, G2 or G4 and --cap-usd, --total-cap-usd or both")
    if record(state, a.task)["status"] != "done":
        raise Stop(FAIL, f"{a.task} is not open: name the cap in its answer")
    add_answer(state, a, "new cap")
    return {"status": "ok", "gate": a.task}, OK


def automatic_gate(a, state, charter, r) -> tuple[dict, int]:
    no = needs_answer(state, charter, a.task)
    if no:
        raise Stop(FAIL, f"{no}: {a.task} opens only with the maintainer's answer")
    if not a.evidence:
        raise Stop(BAD_INPUT, "--automatic needs --evidence")
    evidence = read_json(a.evidence)
    stop = [f"the charter has no usable {g}" for g in gates.charter_gaps(charter)] + list(filter(None, [past_end(charter)]))
    missed = stop or gates.unmet(a.task, evidence, total_cap(state, charter), spent(state))
    if not missed:
        r.setdefault("answers", []).append({"date": now(), "by": "charter", "answer": "yes", "evidence": evidence})
        r.update(status="done", end=now())
        return {"status": "open", "gate": a.task}, OK
    r["tries"] = r.get("tries", 0) + 1
    if a.task == "G1" and not stop and r["tries"] < UNPAID_ATTEMPTS:  # section 6: fix the cause first
        return {"status": "fix", "gate": a.task, "missed": missed}, FAIL
    r.update(status="waiting", question=missed)
    return {"status": "ask the maintainer", "gate": a.task, "question": missed}, ASK


def cmd_level_none(a, state, charter, session) -> tuple[dict, int]:
    if state["level"] == "none" or record(state, "G3").get("answers"):
        raise Stop(FAIL, "the level is none already, or G3 was answered")
    state["level_changes"].append({"date": now(), "old": state["level"], "new": "none", "words": words(a)})
    return leave_out(state, {"level": "none"})


def cmd_waive_routing(a, state, charter, session) -> tuple[dict, int]:
    return leave_out(state, {"routing_waived": {"date": now(), "words": words(a)}})


def leave_out(state: dict, change: dict) -> tuple[dict, int]:
    state.update(change)
    active = [t for t in with_status(state, "running") if t in left_out(state)]
    if active:
        raise Stop(FAIL, f"still running: {', '.join(active)}")
    return {"status": "ok", "left_out": [t for t in TASKS if t in left_out(state)]}, OK


def cmd_progress(a, state, charter, session) -> tuple[dict, int]:
    v = view(state, charter, session)
    entry = {"date": now(), "done": with_status(state, "done"), "running": v["running"], "blocked": v["blocked"],
             "spent_usd": v["spent_usd"], "next": v["start"] + [g["gate"] for g in v["gates"]]}
    state["progress"].append(entry)
    return {"status": "ok", **entry}, OK


def cmd_init(a) -> tuple[dict, int]:
    with one_writer(a.work, a.owner):
        if (a.work / "state.json").exists():
            raise Stop(FAIL, "state.json exists; a hand-kept one is moved away first and given with --from")
        charter = load_charter(a.work)
        state = new_state(charter, digest(a.work / "charter.json"))
        no_words = import_by_hand(state, read_json(a.source)) if a.source else []
        save(a.work, state)
    return {"status": "ok", "tasks": len(state["tasks"]), "gates_without_words": no_words}, OK


def import_by_hand(state: dict, hand: dict) -> list:
    """Take over the tasks of a hand-kept file. A gate stays closed: its answer has to be recorded with its words."""
    if hand.get("base") != state["base"] or not isinstance(hand.get("tasks"), dict):
        raise Stop(BAD_INPUT, "the hand-kept file has no tasks, or another base than the charter")
    no_words, names = [], {"started": "start", "ended": "end"}
    known = ("status", "attempt", "commit", "start", "end", "cost_usd", "jobs", "limit_hours")
    for task, given in hand["tasks"].items():
        if task not in TASKS or not isinstance(given, dict):
            raise Stop(BAD_INPUT, f"unknown task in the hand-kept file: {task}")
        r = {names.get(k, k): v for k, v in given.items()}
        status = str(r.get("status"))
        if status.startswith("waiting") or status == "open" or "gate" in TASKS[task]:
            no_words += [task] if status == "done" else []
            continue
        if status not in ("done", "running", "failed", "blocked"):
            raise Stop(BAD_INPUT, f"{task}: unknown status {status!r}")
        for k in ("start", "end"):
            if r.get(k) is not None:
                moment(r[k])
        amount(r.get("cost_usd") or 0, f"{task}: cost_usd")
        new = {"attempt": 1, "start": None, "end": None, "cost_usd": 0} | {
            k: r[k] for k in known if r.get(k) is not None}
        if not isinstance(new["attempt"], int) or new["attempt"] < 1:
            raise Stop(BAD_INPUT, f"{task}: attempt must be a whole number from 1")
        if new.get("limit_hours") is not None:
            time_limit(new["limit_hours"])
        limit = PAID_ATTEMPTS if TASKS[task].get("paid") else UNPAID_ATTEMPTS
        if status == "blocked" or status == "failed" and (new["attempt"] >= limit or TASKS[task].get("paid")):
            new |= {"status": "blocked", "question": [f"{task} was imported after failed attempt {new['attempt']}"]}
        extra = {k: v for k, v in r.items() if k not in known}
        state["tasks"][task] = new | ({"imported": extra} if extra else {})
    return no_words


# ---- commands that only read ----------------------------------------------------------------------------------------

def cmd_next(a) -> tuple[dict, int]:
    return view(*load(a.work), session_of(lock_owner(a.work))), OK


def cmd_resume(a) -> tuple[dict, int]:
    state, _ = load(a.work)
    doc = {"verified": [], "changed": [], "cannot_check": [], "no_digest": []}
    for t in with_status(state, "done"):
        if "gate" not in TASKS[t]:
            doc[result_of(record(state, t))].append(t)
    doc["settle_first"] = [
        {"task": t, "paid": bool(TASKS[t].get("paid")), **{k: record(state, t).get(k) for k in ("attempt", "start", "jobs")}}
        for t in to_settle(state, session_of(lock_owner(a.work)))]
    return doc, FAIL if doc["changed"] else ASK if doc["settle_first"] or doc["cannot_check"] else OK


def cell(x) -> str:
    return " ".join(str("" if x is None else x).split()).replace("|", "\\|")


def summary(state: dict, charter: dict, session: str | None) -> str:
    """STATE.md. It names no paths: the repository must not show where the held-out cases lie."""
    v, out = view(state, charter, session), left_out(state)
    lines = ["# State", "", "Generated by `evals/technical-report/state/state.py summary`; do not edit.", "",
             f"- Written: {now()}", f"- Base: `{state['base']}`", f"- Mode: {charter['mode']}; level: {state['level']}",
             f"- Spent: USD {v['spent_usd']:.2f}; total cap: {total_cap(state, charter) or 'none'}",
             f"- Running: {', '.join(v['running']) or 'nothing'}", f"- Blocked: {', '.join(v['blocked']) or 'nothing'}",
             f"- Next: {', '.join(v['start'] + [g['gate'] for g in v['gates']]) or 'nothing'}"]
    lines += [f"- Stopped: {v['stopped']}"] if v["stopped"] else []
    lines += ["", "| Task | Status | Attempt | Commit or digest | Start | End | Cost (USD) |", "|---|---|---|---|---|---|---|"]
    for t in TASKS:
        r = record(state, t)
        status = "left out" if t in out and r["status"] not in ("done", "running") else r["status"]
        marks = [x[:12] for x in [r.get("commit") or "", *(r.get("digests") or {}).values()] if x]
        lines.append("| " + " | ".join(map(cell, (t, status, r["attempt"] or "", " ".join(marks), r.get("start"),
                                                  r.get("end"), r.get("cost_usd")))) + " |")
    answers = [("level", x | {"by": "maintainer", "answer": x["new"]}) for x in state["level_changes"]]
    answers += [(t, x) for t in TASKS for x in record(state, t).get("answers", [])]
    if answers:
        lines += ["", "## Answers", "", "| Task | Date | By | Answer | Cap (USD) | Total cap (USD) |", "|---|---|---|---|---|---|"]
        lines += ["| " + " | ".join(map(cell, (t, x["date"], x["by"], x.get("answer", "one more attempt"),
                                               x.get("cap_usd"), x.get("total_cap_usd")))) + " |" for t, x in answers]
    if v["questions"]:
        lines += ["", "## Questions for the maintainer", ""]
        lines += [f"- {t}: {cell('; '.join(q))}" for t, q in v["questions"].items()]
    failures = [(t, f) for t in TASKS for f in record(state, t).get("failures", [])]
    if failures:
        lines += ["", "## Failed attempts", ""]
        lines += [f"- {t}, attempt {f['attempt']}, {f['date']}: {cell(f['cause'])}" for t, f in failures]
    if state["progress"]:
        lines += ["", "## Progress", ""]
    for e in state["progress"]:
        lines.append(f"- {e['date']}: done {', '.join(e['done']) or 'nothing'}; running {', '.join(e['running']) or 'nothing'}; "
                     f"blocked {', '.join(e['blocked']) or 'nothing'}; spent USD {e['spent_usd']:.2f}; "
                     f"next {', '.join(e['next']) or 'nothing'}")
    return "\n".join(lines) + "\n"


def cmd_summary(a) -> tuple[dict, int]:
    if not a.out:
        return {"text": summary(*load(a.work), session_of(lock_owner(a.work)))}, OK
    with one_writer(a.work, a.owner) as held:
        write_file(Path(a.out), summary(*load(a.work), session_of(held)))
    return {"status": "ok"}, OK


# ---- command line ---------------------------------------------------------------------------------------------------

CHANGES = {"start": cmd_start, "finish": cmd_finish, "fail": cmd_fail, "retry": cmd_retry, "settle": cmd_settle,
           "gate": cmd_gate, "cap": cmd_cap,
           "level-none": cmd_level_none, "waive-routing": cmd_waive_routing, "progress": cmd_progress}
OTHERS = {"lock": cmd_lock, "init": cmd_init, "next": cmd_next, "resume": cmd_resume, "summary": cmd_summary}


def change(a) -> tuple[dict, int]:
    """One command, one write of the state file."""
    with one_writer(a.work, a.owner) as held:
        state, charter = load(a.work)
        doc, code = CHANGES[a.cmd](a, state, charter, session_of(held))
        save(a.work, state)
    return doc, code


@functools.cache
def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True, type=Path)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = {name: sub.add_parser(name) for name in (*OTHERS, *CHANGES)}
    for name, q in p.items():
        if name not in ("next", "resume"):
            q.add_argument("--owner", required=name != "summary", default="")
    for name in ("start", "finish", "fail", "retry", "settle", "gate", "cap"):
        p[name].add_argument("task", choices=TASKS, metavar="GATE" if name in ("gate", "cap") else "TASK")
    for name in ("lock", "retry", "gate", "cap", "level-none", "waive-routing"):
        p[name].add_argument("--words")
    for name in ("finish", "fail"):
        p[name].add_argument("--cost-usd", type=float)
    p["lock"].add_argument("action", choices=("take", "release", "replace"))
    p["init"].add_argument("--from", dest="source", type=Path)
    p["summary"].add_argument("--out")
    p["start"].add_argument("--limit-hours", type=float, required=True)
    p["start"].add_argument("--jobs", help="job name, job list or agent, to settle the task by")
    p["settle"].add_argument("--as", dest="how", required=True, choices=("running", "restarted", "not-started"))
    p["settle"].add_argument("--limit-hours", type=float)
    p["settle"].add_argument("--cause")
    p["finish"].add_argument("--check", required=True, help="the test or schema that decided")
    p["finish"].add_argument("--exit", type=int, required=True, help="its exit code")
    p["finish"].add_argument("--path", action="append", default=[])
    p["finish"].add_argument("--commit")
    p["finish"].add_argument("--repo")
    p["finish"].add_argument("--ended")
    p["fail"].add_argument("--cause", required=True)
    p["fail"].add_argument("--technical", choices=TECHNICAL)
    p["fail"].add_argument("--ask", help="stop here with this question")
    p["gate"].add_argument("--answer", choices=("yes", "no"))
    for name in ("gate", "cap"):
        p[name].add_argument("--cap-usd", type=float, help="for the runs that this gate opens")
        p[name].add_argument("--total-cap-usd", type=float, help="for all paid runs, instead of the charter's")
    p["gate"].add_argument("--date")
    p["gate"].add_argument("--automatic", action="store_true")
    p["gate"].add_argument("--evidence", type=Path)
    return ap


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        doc, code = OTHERS[a.cmd](a) if a.cmd in OTHERS else change(a)
    except Stop as exc:
        doc, code = {"status": {FAIL: "refused", BAD_INPUT: "bad-input", ASK: "stop"}[exc.code], "reason": str(exc)}, exc.code
    except OSError as exc:
        doc, code = {"status": "bad-input", "reason": f"{exc.__class__.__name__}: {exc.filename}"}, BAD_INPUT
    print(json.dumps(doc, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
