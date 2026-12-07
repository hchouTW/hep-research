"""Facts from a `claude -p --output-format stream-json --verbose` stream (format as parsed by
evals/research_communication/run_live_eval.py parse_claude; reimplemented).

The reachability facts (references read, plugin scripts run, figures opened) are HEURISTIC: Read/Grep/Glob inputs and
Bash command text are pattern-matched (Bash: plugin paths, `cd` into a plugin folder followed by `python3 x.py`);
what a script reads internally, or a path built at run time, is not seen. They decide nothing (TASK §6.5)."""
from __future__ import annotations

import json
import re

from .sandbox import CASE, PLUGIN

REF_RE = re.compile(r"(?:^|/)(skills/[A-Za-z0-9_.-]+/references/[^\s'\"`;|&<>()*?]+)")
SCRIPT_RE = re.compile(re.escape(PLUGIN) + r"/([^\s'\"`;|&<>()]+\.py)\b|(?<![\w/])(skills/[\w.-]+/scripts/[\w./-]+\.py)")
# explicit authentication signals only (a "prompt is too long: N tokens" error must not match)
AUTH_RE = re.compile(r"\b(?:401|403)\b|authentication_error|oauth token (?:has )?expired|invalid (?:api key|bearer "
                     r"token|x-api-key)|please run /login|not logged in|invalid authentication credentials", re.I)
CD_RE = re.compile(r"(?:^|[;&|]\s*)cd\s+(" + re.escape(PLUGIN) + r"[^\s;&|]*)")
PYREL_RE = re.compile(r"\bpython3?\s+(?:-\S+\s+)*([\w.-][\w./-]*\.py)\b")
FIGURE_EXT = (".png", ".jpg", ".jpeg", ".pdf", ".svg")


def builtin(p) -> bool:
    return isinstance(p, dict) and (p.get("path") == "builtin" or str(p.get("source", "")).endswith("@builtin"))


class Facts:
    def __init__(self):
        self.d = {"session_id": None, "cli_version": None, "model": None, "plugins": [], "skills": [],
                  "refs_read": [], "scripts_run": [], "figures_opened": [], "tool_uses": {}, "assistant_turns": 0,
                  "cost_usd": None, "turns": None, "is_error": None, "error": None, "result_seen": False,
                  "auth_error_before_first_turn": False, "auth_error_text": None, "events": 0, "init_seen": False,
                  "figures_opened_by": [], "reachability_method": "heuristic"}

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
            d["assistant_turns"] += 1
            agent = ev.get("parent_tool_use_id") or "main"
            for b in (ev.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    self.tool_use(str(b.get("name")), b.get("input") or {}, agent)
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
        if name == "Bash":
            cmd = str(inp.get("command") or "")
            for m in SCRIPT_RE.finditer(cmd):
                d["scripts_run"].append(m.group(1) or m.group(2))
            for c in CD_RE.finditer(cmd):  # cd <plugin folder> && python3 x.py
                base = c.group(1)[len(PLUGIN):].strip("/")
                for m in PYREL_RE.finditer(cmd[c.end():]):
                    rel = (base + "/" + m.group(1)).strip("/") if not m.group(1).startswith("/") else None
                    if rel and rel not in d["scripts_run"]:
                        d["scripts_run"].append(rel)
            if PLUGIN in cmd:  # references read through cat, sed, head ...
                for m in REF_RE.finditer(cmd):
                    if m.group(1) not in d["refs_read"]:
                        d["refs_read"].append(m.group(1))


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
