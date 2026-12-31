#!/usr/bin/env python3
"""The progress record of the technical-reports task (execution.md, sections 2, 6, 9 and 10). Only the lead writes it.

WORK is the work folder; it holds charter.json (read only), state.json and lead.lock/. Commands that write need the lock
and --owner NAME, the name given to `lock take`. Each command prints one JSON line.

  state.py --work WORK lock take|release --owner NAME
  state.py --work WORK lock replace --owner NAME --words "..."    only with the maintainer's word, quoted
  state.py --work WORK init [--from HAND_KEPT.json] --owner NAME
  state.py --work WORK resume                 check results by digest; list running tasks of an earlier session
  state.py --work WORK settle TASK --as running|restarted|not-started [--limit-hours H] --owner NAME
  state.py --work WORK next                   what may start now, open gates, questions, tasks over their time limit
  state.py --work WORK start TASK --limit-hours H [--jobs TEXT] --owner NAME
  state.py --work WORK finish TASK --check TEXT --exit N (--path P ... | --commit C --repo R) [--cost-usd X] [--ended T]
  state.py --work WORK fail TASK --cause TEXT [--technical CAUSE] [--ask QUESTION] [--cost-usd X] --owner NAME
  state.py --work WORK retry TASK --words "..." --owner NAME       one more attempt for a blocked task
  state.py --work WORK gate GATE --answer yes|no --words "..." [--cap-usd X] [--date D] --owner NAME
  state.py --work WORK gate GATE --automatic --evidence FILE.json --owner NAME        see gates.unmet
  state.py --work WORK level-none --owner NAME                     after paid runs were refused at G1 or G2
  state.py --work WORK waive-routing --words "..." --owner NAME
  state.py --work WORK progress --owner NAME                       add a progress entry
  state.py --work WORK summary [--out STATE.md --owner NAME]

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
# Section 4: a paid run is repeated only if it failed before its first model turn or was cut from outside.
TECHNICAL = ("before-first-turn", "usage-limit", "node-loss", "killed", "no-api-answer")
# Paid tasks that share the cap of one gate, and the charter's cap if the gate's answer named none.
CAPS = (("G1", "pilot_cap_usd", ("pilot",)), ("G2", "total_cap_usd", ("development", "decision", "grading")),
        ("G4", "total_cap_usd", ("live-routing",)))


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


def full_commit(repo: str, commit: str) -> str | None:
    r = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", "--end-of-options", commit + "^{commit}"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def load_charter(work: Path) -> dict:
    c = read_json(work / "charter.json")
    if c.get("mode") not in ("stepwise", "automatic") or c.get("evaluation_level") not in gates.LEVELS \
            or not isinstance(c.get("auto_gates"), list) or not set(c["auto_gates"]) <= set(gates.AUTOMATIC_GATES):
        raise Stop(BAD_INPUT, "charter.json: mode, evaluation_level or auto_gates is not one of the allowed values")
    try:
        gates.end_date(c)
    except (TypeError, ValueError):
        raise Stop(BAD_INPUT, "charter.json: end_date is not a date") from None
    return c


def load(work: Path) -> tuple[dict, dict]:
    """The state and the charter it was started with."""
    state = read_json(work / "state.json")
    if state.get("schema") != SCHEMA:
        raise Stop(BAD_INPUT, "state.json was not written by this tool: move it away and use init --from")
    if digest(work / "charter.json") != state["charter_sha256"]:
        raise Stop(BAD_INPUT, "charter.json changed after init; the signed charter never changes")
    return state, load_charter(work)


# ---- lock -----------------------------------------------------------------------------------------------------------

def lock_owner(work: Path) -> dict | None:
    """Who holds the lock; None if there is none. A lock made by hand holds any text file."""
    lock = work / "lead.lock"
    if not lock.is_dir():
        return None
    with contextlib.suppress(OSError, ValueError):
        return json.loads((lock / "owner.json").read_text(encoding="utf-8"))
    texts = [p.read_text(encoding="utf-8", errors="replace").strip() for p in sorted(lock.iterdir())
             if p.is_file() and not p.name.startswith(".")]
    return {"owner": " ".join(filter(None, texts)) or "unknown", "since": None}


def need_lock(work: Path, owner: str) -> dict:
    held = lock_owner(work)
    if held is None:
        raise Stop(ASK, "no lock: take it first")
    if held["owner"] != owner or not held["since"]:
        raise Stop(ASK, f"the lock belongs to {held['owner']}, since {held['since']}: change nothing, ask the maintainer")
    return held


@contextlib.contextmanager
def writing(work: Path):
    """One command at a time writes; the system frees this when a command is killed."""
    with open(work / "lead.lock" / ".writing", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


@contextlib.contextmanager
def one_writer(work: Path, owner: str):
    need_lock(work, owner)
    with writing(work):
        yield need_lock(work, owner)


def cmd_lock(a) -> tuple[dict, int]:
    lock, old = a.work / "lead.lock", lock_owner(a.work)
    entry = {"owner": a.owner, "host": socket.gethostname(), "since": now()}
    if a.action == "release":
        need_lock(a.work, a.owner)
        away = a.work / f".lead.lock.old-{os.getpid()}"
        os.rename(lock, away)
        shutil.rmtree(away)
        return {"status": "ok"}, OK
    if a.action == "take":
        try:
            os.mkdir(lock)
        except FileExistsError:
            held = (lock_owner(a.work) or {"owner": "unknown"})["owner"]
            raise Stop(ASK, f"another lead holds the lock: {held}. Change nothing, ask the maintainer") from None
        write_file(lock / "owner.json", json.dumps(entry) + "\n")
        return {"status": "ok", "owner": a.owner}, OK
    if old is None:
        raise Stop(FAIL, "there is no lock to replace")
    entry["replaced"] = {"date": now(), "old": old["owner"], "new": a.owner, "words": words(a)}
    with writing(a.work):  # the folder stays, so the lock is never free in between
        write_file(lock / "owner.json", json.dumps(entry, ensure_ascii=False) + "\n")
        if (a.work / "state.json").exists():
            state = read_json(a.work / "state.json")
            if state.get("schema") == SCHEMA:  # not yet in a hand-kept file
                state["lock_replacements"].append(entry["replaced"])
                save(a.work, state)
    return {"status": "ok", "owner": a.owner}, OK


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
    return f"{held['owner']} {held['since']}" if held and held["since"] else None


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
    if amount(x, "--limit-hours") == 0:
        raise Stop(BAD_INPUT, "--limit-hours must be above 0")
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


def room_in_cap(state: dict, charter: dict, task: str) -> str | None:
    """Why a paid task may not start. The runner checks the cap again for each session, with its reservations."""
    gate, key, group = next(c for c in CAPS if task in c[2])
    answers = record(state, gate).get("answers") or [{}]
    cap, used = answers[-1].get("cap_usd"), spent(state, group)
    if cap is None:
        cap, used = charter.get(key), used if key == "pilot_cap_usd" else spent(state)
    if cap is None:
        return f"no cap for {task}"
    return f"the cap of USD {cap:g} is used up: {used:g} spent" if used >= cap else None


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
    r.update(status="done", commit=commit, repo=os.path.abspath(a.repo) if a.repo else None,
             digests={os.path.abspath(p): digest(Path(p)) for p in a.path})
    return {"status": "done", "task": a.task}, OK


def result_of(r: dict) -> str:
    """verified, changed or no_digest."""
    if not r.get("commit") and not r.get("digests"):
        return "no_digest"
    good = not (r.get("commit") and r.get("repo")) or full_commit(r["repo"], r["commit"]) == r["commit"]
    for p, d in (r.get("digests") or {}).items():
        good = good and Path(p).exists() and digest(Path(p)) == d
    return ("verified" if r.get("repo") or r.get("digests") else "no_digest") if good else "changed"


def cmd_fail(a, state, charter, session) -> tuple[dict, int]:
    r = record(state, a.task)
    if not (r["status"] == "done" and result_of(r) == "changed"):  # finished work is repeated only if it is lost
        r = running(state, a.task)
    add_cost(r, a)
    r["end"] = now()
    add_failure(r, a.task, a.cause, a.technical, a.ask)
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
    r = running(state, a.task)
    limit = r.get("limit_hours") if a.limit_hours is None else time_limit(a.limit_hours)
    if a.how == "not-started":
        r.update(status="failed" if r.get("failures") else "open", attempt=max(r["attempt"] - 1, 0), start=None)
        return {"status": r["status"], "task": a.task}, OK
    if limit is None:
        raise Stop(BAD_INPUT, "this task has no time limit yet: --limit-hours")
    if a.how == "restarted":
        if TASKS[a.task].get("paid"):
            raise Stop(FAIL, "a paid task is not restarted: finish or fail it by its records")
        if past_end(charter):
            raise Stop(FAIL, past_end(charter))
        r["start"] = now()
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
    quoted = words(a)
    if a.cap_usd is not None:
        amount(a.cap_usd, "--cap-usd")
    key = next((k for g, k, _ in CAPS if g == a.task), None)
    if a.answer == "yes" and key and a.cap_usd is None and charter.get(key) is None:
        raise Stop(BAD_INPUT, f"{a.task} opens paid runs and the charter has no {key}: --cap-usd")
    day = a.date or now()
    moment(day)
    r.setdefault("answers", []).append(
        {"date": day, "by": "maintainer", "answer": a.answer, "words": quoted, "cap_usd": a.cap_usd})
    r.pop("question", None)
    r.update(status="done" if a.answer == "yes" else "refused", end=day)
    return {"status": "open" if a.answer == "yes" else "refused", "gate": a.task}, OK


def automatic_gate(a, state, charter, r) -> tuple[dict, int]:
    no = needs_answer(state, charter, a.task)
    if no:
        raise Stop(FAIL, f"{no}: {a.task} opens only with the maintainer's answer")
    if not a.evidence:
        raise Stop(BAD_INPUT, "--automatic needs --evidence")
    evidence = read_json(a.evidence)
    stop = [f"the charter has no usable {g}" for g in gates.charter_gaps(charter)] + list(filter(None, [past_end(charter)]))
    missed = stop or gates.unmet(a.task, evidence, charter, spent(state))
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
    if not any(record(state, g)["status"] == "refused" for g in ("G1", "G2")):
        raise Stop(FAIL, "the level becomes none only after the maintainer refused paid runs at G1 or G2")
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
        state = {"schema": SCHEMA, "base": charter.get("base_commit"), "level": charter["evaluation_level"],
                 "charter_sha256": digest(a.work / "charter.json"), "routing_waived": None, "tasks": {},
                 "lock_replacements": [], "progress": []}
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
        extra = {k: v for k, v in r.items() if k not in known}
        state["tasks"][task] = new | ({"imported": extra} if extra else {})
    return no_words


# ---- commands that only read ----------------------------------------------------------------------------------------

def cmd_next(a) -> tuple[dict, int]:
    return view(*load(a.work), session_of(lock_owner(a.work))), OK


def cmd_resume(a) -> tuple[dict, int]:
    state, _ = load(a.work)
    doc = {"verified": [], "changed": [], "no_digest": []}
    for t in with_status(state, "done"):
        if "gate" not in TASKS[t]:
            doc[result_of(record(state, t))].append(t)
    doc["settle_first"] = [
        {"task": t, "paid": bool(TASKS[t].get("paid")), **{k: record(state, t).get(k) for k in ("attempt", "start", "jobs")}}
        for t in to_settle(state, session_of(lock_owner(a.work)))]
    return doc, FAIL if doc["changed"] else ASK if doc["settle_first"] else OK


def cell(x) -> str:
    return " ".join(str("" if x is None else x).split()).replace("|", "\\|")


def summary(state: dict, charter: dict, session: str | None) -> str:
    """STATE.md. It names no paths: the repository must not show where the held-out cases lie."""
    v, out = view(state, charter, session), left_out(state)
    lines = ["# State", "", "Generated by `evals/technical-report/state/state.py summary`; do not edit.", "",
             f"- Written: {now()}", f"- Base: `{state['base']}`", f"- Mode: {charter['mode']}; level: {state['level']}",
             f"- Spent: USD {v['spent_usd']:.2f}; total cap in the charter: {charter.get('total_cap_usd') or 'none'}",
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
    answers = [(t, x) for t in TASKS for x in record(state, t).get("answers", [])]
    if answers:
        lines += ["", "## Answers", "", "| Task | Date | By | Answer | Cap (USD) |", "|---|---|---|---|---|"]
        lines += ["| " + " | ".join(map(cell, (t, x["date"], x["by"], x.get("answer", "one more attempt"),
                                               x.get("cap_usd")))) + " |" for t, x in answers]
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
           "gate": cmd_gate, "level-none": cmd_level_none, "waive-routing": cmd_waive_routing, "progress": cmd_progress}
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
    for name in ("start", "finish", "fail", "retry", "settle", "gate"):
        p[name].add_argument("task", choices=TASKS, metavar="GATE" if name == "gate" else "TASK")
    for name in ("lock", "retry", "gate", "waive-routing"):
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
    p["gate"].add_argument("--cap-usd", type=float)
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
    print(json.dumps(doc, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
