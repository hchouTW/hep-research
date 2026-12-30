"""Facts from a `claude -p --output-format stream-json --verbose` stream (format as parsed by
evals/research_communication/run_live_eval.py parse_claude; reimplemented).

The reachability facts (references read, SKILL.md files read, plugin scripts run, figures opened) are HEURISTIC:
Read/Grep/Glob inputs are matched, and Bash command text is split into simple commands (on ; && || | and newlines,
outside quotes) while the working directory is tracked per agent across `cd` (also from one Bash call to the next,
as the Bash tool keeps it; start /out). Arguments of file readers (cat, sed, head, tail, less, more, grep, egrep,
rg, awk, nl, wc, bat, cut, sort, diff) and `open('...')` / `Path('...')` literals inside `python3 -c` are resolved
against that directory; a resolved path under the snapshot's skills/*/references/ counts as a reference read, a
skills/*/SKILL.md separately; `python3 x.py` resolved under the snapshot counts as a script run. Absolute snapshot
paths anywhere in the command also count. Paths built at run time (variables, globs, command substitution) and
what a script reads internally are not seen. They decide nothing (TASK §6.5). `recount` recomputes them from a
saved stream."""
from __future__ import annotations

import json
import posixpath
import re
import shlex

from .sandbox import CASE, PLUGIN

REF_RE = re.compile(r"(?:^|/)(skills/[A-Za-z0-9_.-]+/references/[^\s'\"`;|&<>()*?]+)")
SCRIPT_RE = re.compile(re.escape(PLUGIN) + r"/([^\s'\"`;|&<>()]+\.py)\b|(?<![\w/])(skills/[\w.-]+/scripts/[\w./-]+\.py)")
# explicit authentication signals only (a "prompt is too long: N tokens" error must not match)
AUTH_RE = re.compile(r"\b(?:401|403)\b|authentication_error|oauth token (?:has )?expired|invalid (?:api key|bearer "
                     r"token|x-api-key)|please run /login|not logged in|invalid authentication credentials", re.I)
FIGURE_EXT = (".png", ".jpg", ".jpeg", ".pdf", ".svg")
SKILLMD_RE = re.compile(r"(?:^|/)(skills/[A-Za-z0-9_.-]+/SKILL\.md)\b")
READERS = {"cat", "sed", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "awk", "nl", "wc", "bat",
           "cut", "sort", "diff", "view", "tac", "strings", "xxd", "od"}
PYTHONS = {"python", "python3"}
OPEN_RE = re.compile(r"""\b(?:open|Path|read_text)\(\s*[rbuf]*(['"])([^'"]+)\1""")
START_DIR = "/out"


def split_commands(cmd: str) -> list:
    """Simple commands of a shell line: split on ; & | and newlines outside quotes (heuristic, no subshells)."""
    out, cur, q, i = [], [], None, 0
    while i < len(cmd):
        ch = cmd[i]
        if q:
            if ch == "\\" and q == '"' and i + 1 < len(cmd):
                cur.append(cmd[i:i + 2])
                i += 2
                continue
            if ch == q:
                q = None
            cur.append(ch)
        elif ch in "'\"":
            q = ch
            cur.append(ch)
        elif ch == "\\" and i + 1 < len(cmd):
            cur.append(cmd[i:i + 2])
            i += 1
        elif ch in ";&|\n(){}":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur))
    return [c.strip() for c in out if c.strip()]


def words(seg: str) -> list:
    try:
        return shlex.split(seg, comments=False)
    except ValueError:
        return seg.split()


def resolve(cwd: str, path: str) -> str | None:
    if not path or any(ch in path for ch in "$`*?[{~") or path.startswith("-"):
        return None
    return posixpath.normpath(path if path.startswith("/") else posixpath.join(cwd, path))


def snapshot_rel(path: str | None) -> str | None:
    if path and (path == PLUGIN or path.startswith(PLUGIN + "/")):
        return path[len(PLUGIN) + 1:]
    return None


def builtin(p) -> bool:
    return isinstance(p, dict) and (p.get("path") == "builtin" or str(p.get("source", "")).endswith("@builtin"))


class Facts:
    def __init__(self):
        self.d = {"session_id": None, "cli_version": None, "model": None, "plugins": [], "skills": [],
                  "refs_read": [], "scripts_run": [], "figures_opened": [], "tool_uses": {}, "assistant_turns": 0,
                  "cost_usd": None, "turns": None, "is_error": None, "error": None, "result_seen": False,
                  "auth_error_before_first_turn": False, "auth_error_text": None, "events": 0, "init_seen": False,
                  "figures_opened_by": [], "images_shown": [], "ended_on_limit": False, "ended_without_answer": False, "limit_errors": 0,
                  "rate_limits": [], "agent_calls": [], "reachability_method": "heuristic", "skill_md_read": []}
        self.cwd = {}
        self.reads = {}  # tool_use id -> (path, agent) of Read calls

    def feed(self, line: str) -> dict | None:
        """Consume one stream line; return the event when it is the system init event."""
        line = line.strip()
        if not line.startswith("{"):
            return None
        try:
            ev = json.loads(line)
        except ValueError:
            return None
        d = self.d
        d["events"] += 1
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init":
            d["init_seen"] = True
            d["session_id"] = ev.get("session_id")
            d["cli_version"] = ev.get("claude_code_version")
            d["model"] = ev.get("model")
            plugins = [({"name": p.get("name"), "path": p.get("path")} if isinstance(p, dict)
                        else {"name": str(p), "path": None}) for p in ev.get("plugins") or [] if not builtin(p)]
            d["plugins"] = sorted(plugins, key=lambda x: str(x["name"]))
            return ev
        if t == "assistant":
            agent = ev.get("parent_tool_use_id") or "main"
            if ev.get("is_api_error_message"):  # written by the CLI, not by the model
                if ev.get("api_error") == "usage_limit_reached" or ev.get("error") == "rate_limit" or ev.get("api_error_status") == 429:
                    d["limit_errors"] += 1
                    if agent == "main":
                        d["ended_on_limit"] = True
                if agent == "main":
                    d["ended_without_answer"] = ev.get("api_error") == "no_response"
                return None
            d["assistant_turns"] += 1
            if agent == "main":
                d["ended_on_limit"] = d["ended_without_answer"] = False
            for b in (ev.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    self.tool_use(str(b.get("name")), b.get("input") or {}, agent)
                    if b.get("name") in ("Agent", "Task") and agent == "main":
                        d["agent_calls"].append(b.get("id"))
                    if b.get("name") == "Read":
                        self.reads[b.get("id")] = (str((b.get("input") or {}).get("file_path") or ""), agent)
        elif t == "user":
            content = (ev.get("message") or {}).get("content")
            for b in content if isinstance(content, list) else []:
                if isinstance(b, dict) and b.get("tool_use_id") in self.reads and isinstance(b.get("content"), list) and \
                        any(isinstance(x, dict) and x.get("type") == "image" for x in b["content"]):
                    path, agent = self.reads[b["tool_use_id"]]
                    d["images_shown"].append({"path": path, "agent": agent})
        elif t == "rate_limit_event":
            info = ev.get("rate_limit_info") or {}
            keep = {k: info[k] for k in ("status", "rateLimitType", "resetsAt", "unifiedWindows") if k in info}
            d["rate_limits"] = [x for x in d["rate_limits"] if x.get("status") == "rejected"][-1:] + [keep]
        elif t == "result":
            d["result_seen"] = True
            d["cost_usd"] = float(ev.get("total_cost_usd") or 0.0)
            d["turns"] = int(ev.get("num_turns") or 0)
            d["is_error"] = bool(ev.get("is_error")) or ev.get("subtype", "success") != "success"
            if d["is_error"]:
                d["error"] = str(ev.get("subtype"))
                text = " ".join(str(ev.get(k) or "") for k in ("result", "error"))
                m = AUTH_RE.search(text)
                status = ev.get("api_error_status")
                if d["assistant_turns"] == 0 and int(ev.get("num_turns") or 0) == 0 and (m or status in (401, 403)):
                    d["auth_error_before_first_turn"] = True
                    d["auth_error_text"] = m.group(0) if m else f"api_error_status {status}"
        return None

    def tool_use(self, name: str, inp: dict, agent: str = "main") -> None:
        d = self.d
        d["tool_uses"][name] = d["tool_uses"].get(name, 0) + 1
        if name == "Skill":
            d["skills"].append(str(inp.get("skill") or inp.get("command") or ""))
        if name in ("Read", "Grep", "Glob"):
            parts = [str(inp.get(k) or "") for k in ("file_path", "path", "pattern")]
            joined = "/".join(x for x in parts if x)
            if PLUGIN in joined or not joined.startswith("/"):
                for m in REF_RE.finditer(joined):
                    if m.group(1) not in d["refs_read"]:
                        d["refs_read"].append(m.group(1))
            fp = str(inp.get("file_path") or "")
            if name == "Read" and fp.startswith(CASE + "/") and fp.lower().endswith(FIGURE_EXT):
                d["figures_opened"].append(fp[len(CASE) + 1:])
                d["figures_opened_by"].append({"path": fp[len(CASE) + 1:], "agent": agent})
        if name == "Read":
            self._note_path(snapshot_rel(resolve("/", str(inp.get("file_path") or ""))))
        if name == "Bash":
            self.bash(str(inp.get("command") or ""), agent)

    def _note_path(self, rel: str | None, script: bool = False) -> None:
        if not rel:
            return
        d = self.d
        if script:
            if rel.endswith(".py") and rel not in d["scripts_run"]:
                d["scripts_run"].append(rel)
            return
        m = REF_RE.match(rel)
        if m and m.group(1) == rel and rel not in d["refs_read"]:
            d["refs_read"].append(rel)
        m = SKILLMD_RE.match(rel)
        if m and m.group(1) == rel and rel not in d["skill_md_read"]:
            d["skill_md_read"].append(rel)

    def bash(self, cmd: str, agent: str = "main") -> None:
        d = self.d
        for m in SCRIPT_RE.finditer(cmd):  # absolute snapshot scripts and skills/*/scripts/*.py anywhere
            rel = m.group(1) or m.group(2)
            if rel not in d["scripts_run"]:
                d["scripts_run"].append(rel)
        if PLUGIN in cmd:  # absolute snapshot paths anywhere in the command
            for m in REF_RE.finditer(cmd):
                if PLUGIN + "/" + m.group(1) in cmd and m.group(1) not in d["refs_read"]:
                    d["refs_read"].append(m.group(1))
            for m in SKILLMD_RE.finditer(cmd):
                if PLUGIN + "/" + m.group(1) in cmd and m.group(1) not in d["skill_md_read"]:
                    d["skill_md_read"].append(m.group(1))
        cwd = self.cwd.get(agent, START_DIR)
        for seg in split_commands(cmd):
            w = words(seg)
            while w and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w[0]):  # VAR=value prefixes
                w = w[1:]
            if not w:
                continue
            prog = posixpath.basename(w[0])
            if prog in ("cd", "pushd"):
                args = [x for x in w[1:] if not x.startswith("-")]
                if not args:
                    cwd = "/state/home"
                else:
                    new = resolve(cwd, args[0])
                    cwd = new or cwd
            elif prog in READERS:
                for x in w[1:]:
                    self._note_path(snapshot_rel(resolve(cwd, x)))
            elif prog in PYTHONS or re.match(r"^python3\.\d+$", prog):
                rest = w[1:]
                if "-c" in rest:
                    code = rest[rest.index("-c") + 1] if rest.index("-c") + 1 < len(rest) else ""
                    for m in OPEN_RE.finditer(code):
                        self._note_path(snapshot_rel(resolve(cwd, m.group(2))))
                    continue
                args = [x for x in rest if not x.startswith("-")]
                if args:
                    self._note_path(snapshot_rel(resolve(cwd, args[0])), script=True)
        self.cwd[agent] = cwd


def recount(lines) -> dict:
    """Facts recomputed from the lines of a saved stream.jsonl (same heuristics as during the run)."""
    f = Facts()
    for line in lines:
        f.feed(line)
    return f.d


def isolation_problem(facts: dict, plugin_expected: bool) -> str | None:
    """Our plugin, from the snapshot, and no other user plugin (or none at all when none is expected)."""
    names = [p["name"] for p in facts["plugins"]]
    if not plugin_expected:
        return f"plugins loaded: {', '.join(map(str, names))}" if names else None
    if names != ["hep-research"]:
        other = [n for n in names if n != "hep-research"]
        return f"other plugins loaded: {', '.join(map(str, other))}" if other else "hep-research plugin not loaded"
    path = facts["plugins"][0]["path"]
    if path and not (path == PLUGIN or path.startswith(PLUGIN + "/")):
        return "hep-research loaded from outside the snapshot"
    return None
