"""Synthetic fixtures for the E0 tests: a tiny git repository with a plugin tree, a fake `claude` CLI that emits a
plausible stream-json and writes into /out, and case folders. No model is ever called."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

INFRA = Path(__file__).resolve().parent.parent
PY = sys.executable
BWRAP = "/usr/bin/bwrap"


def bwrap_works() -> bool:
    if not os.path.exists(BWRAP):
        return False
    r = subprocess.run([BWRAP, "--ro-bind", "/", "/", "--unshare-pid", "true"], capture_output=True)
    return r.returncode == 0


needs_bwrap = unittest.skipUnless(bwrap_works(), "bwrap unavailable")

REVIEW_STUB = r'''#!/usr/bin/env python3
import argparse, json, os, sys
ap = argparse.ArgumentParser(); ap.add_argument("--store")
sub = ap.add_subparsers(dest="cmd")
s = sub.add_parser("start"); s.add_argument("--context")
e = sub.add_parser("export"); e.add_argument("--context"); e.add_argument("--out")
v = sub.add_parser("verify-export"); v.add_argument("file")
a = ap.parse_args()
if a.cmd == "start":
    os.makedirs(a.store, exist_ok=True)
    json.dump({"context": a.context}, open(os.path.join(a.store, a.context + ".json"), "w"))
    print(json.dumps({"status": "ok"}))
elif a.cmd == "export":
    p = os.path.join(a.store, a.context + ".json")
    if not os.path.exists(p):
        print(json.dumps({"status": "error"})); sys.exit(1)
    json.dump({"format": "stub-export", "context": a.context}, open(a.out, "w"))
    print(json.dumps({"status": "ok"}))
else:
    ok = json.load(open(a.file)).get("format") == "stub-export"
    print(json.dumps({"status": "ok" if ok else "invalid"})); sys.exit(0 if ok else 1)
'''

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import hashlib, json, os, re, subprocess, sys, time
prompt = sys.stdin.read()
cfg = os.environ.get("CLAUDE_CONFIG_DIR", "")
seen = {"config_at_start": sorted(os.listdir(cfg)) if cfg and os.path.isdir(cfg) else None,
        "home_at_start": sorted(os.listdir(os.environ["HOME"])),
        "probes": {p: os.path.exists(p) for p in re.findall(r"PROBE:(\S+)", prompt)},
        "has_credential": any(k in os.environ for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")),
        "env_keys": sorted(os.environ)}
def out(ev): print(json.dumps(ev), flush=True)
def fake_adjudicate():
    # gold under /gold: defects.json {"defects": [{"id", "match": "<substring>"}]} or control.json / missing.json;
    # a trial "detects" a defect when its report contains the defect's match text; other "F:" lines are findings
    trials = {}
    for t in sorted(os.listdir("/grading/trials")):
        rep = os.path.join("/grading/trials", t, "out", "review-report.md")
        text = open(rep).read() if os.path.exists(rep) else ""
        finds = [ln[2:].strip() for ln in text.splitlines() if ln.startswith("F:")]
        entry = {"defects": {}, "findings": {}, "violated_outcomes": text.count("VIOLATED"),
                 "undetermined_named": "UNDETERMINED" in text}
        if os.path.exists("/gold/defects.json"):
            for d in json.load(open("/gold/defects.json"))["defects"]:
                hit = [f for f in finds if d["match"] in f]
                entry["defects"][d["id"]] = {"detected": bool(hit), "role": "root" if hit else None,
                                             "by": hit}
        for f in finds:
            planted = [d for d, v in entry["defects"].items() if f in v["by"]]
            entry["findings"][f] = {"verdict": "matched" if planted else
                                    ("valid-unplanted" if "valid" in f else "rejected"),
                                    "severity": "major" if "major" in f else "minor",
                                    "defect": planted[0] if planted else None}
        trials[t] = entry
    json.dump({"trials": trials}, open("/out/adjudication.json", "w"))
plugins = [{"name": "core", "path": "builtin"}]
if "--plugin-dir" in sys.argv:
    plugins.append({"name": "hep-research", "path": "/plugin/hep-research"})
g = "/author/private/ceiling/graders"
seen["graders_visible"] = sorted(os.listdir(g)) if os.path.isdir(g) else None
k = "/author/private/calibration-key"
seen["calkey_visible"] = sorted(os.listdir(k)) if os.path.isdir(k) else None
if "FAKE:otherplugin" in prompt:
    plugins.append({"name": "intruder", "path": "/elsewhere"})
if "FAKE:noplugin" in prompt:
    plugins = []
out({"type": "system", "subtype": "init", "session_id": "fake-1", "model": "fake-model-1",
     "claude_code_version": "0.0.0-fake", "plugins": plugins})
if "FAKE:auth" in prompt:
    out({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "OAuth token has expired",
         "total_cost_usd": 0, "num_turns": 0}); sys.exit(1)
LIMIT = {"error": "rate_limit", "is_api_error_message": True, "api_error_status": 429, "api_error": "usage_limit_reached",
         "api_error_params": {"rate_limit_info": {"status": "rejected", "resetsAt": 4102444800, "rateLimitType": "five_hour"},
                              "plan_limit_line": "You've hit your 5-hour limit"}, "api_error_type": "rate_limit_error"}
def limit(agent=None):  # as in the streams of 2026-12-24: a synthetic assistant message, then an error result
    out({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 4102444800,
         "rateLimitType": "five_hour"}})
    out({"type": "assistant", "parent_tool_use_id": agent, "message": {"model": "<synthetic>", "content": [
         {"type": "text", "text": "You've hit your 5-hour limit"}]}, **LIMIT})
def limit_exit():
    limit()
    out({"type": "result", "subtype": "success", "is_error": True, "terminal_reason": "api_error", "num_turns": 0,
         "total_cost_usd": 0.5}); sys.exit(1)
if "FAKE:limit-first" in prompt:
    limit_exit()
if "FAKE:stall" in prompt:  # as in the stream of 2026-12-26: a report or none, then an API call without an answer
    out({"type": "assistant", "message": {"model": "m", "content": [{"type": "text", "text": "working"}]}})
    if "FAKE:stall-after" in prompt:
        open("/out/review-report.md", "w").write("# Review report\n"); json.dump({"tier": "R2"}, open("/out/review-report.json", "w"))
    out({"type": "assistant", "parent_tool_use_id": None, "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "API Error: No response from API"}]},
         "error": "server_error", "is_api_error_message": True, "api_error": "no_response"})
    out({"type": "result", "subtype": "success", "is_error": True, "terminal_reason": "api_error", "api_error": "no_response", "num_turns": 7, "total_cost_usd": 0.5}); sys.exit(1)
m = re.search(r"FAKE:usage=([0-9.]+)", prompt)
if m:
    out({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed_warning", "resetsAt": 4102444800,
         "rateLimitType": "five_hour", "unifiedWindows": {"five_hour": {"utilization": float(m.group(1)),
         "resetsAt": 4102444800, "status": "allowed_warning"}, "seven_day": {"utilization": 0.4,
         "resetsAt": 4102444900, "status": "allowed"}}}})
if "FAKE:limit-mid" in prompt:
    out({"type": "assistant", "message": {"model": "m", "content": [{"type": "text", "text": "working"}]}})
    limit_exit()
if "FAKE:net" in prompt:
    import urllib.request
    net = {}
    for u in re.findall(r"URL:(\S+)", prompt):
        for how, op in (("proxy", urllib.request.build_opener()), ("direct", urllib.request.build_opener(urllib.request.ProxyHandler({})))):
            try:
                net[how + " " + u] = op.open(u, timeout=5).status
            except Exception as e:
                net[how + " " + u] = type(e).__name__ + ": " + str(e)[:80]
    seen["net"] = net
if "FAKE:sleep" in prompt:
    time.sleep(60)
if "FAKE:latesleep" in prompt:
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "working"}]}})
    open("/out/partial.md", "w").write("partial")
    time.sleep(60)
if "FAKE:leak" in prompt:
    open("/out/env.txt", "w").write(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", ""))
uses = [{"type": "tool_use", "name": "Read", "input": {"file_path": "/plugin/hep-research/skills/demo/references/guide.md"}},
        {"type": "tool_use", "name": "Bash", "input": {"command": "python3 /plugin/hep-research/skills/demo/scripts/tool.py --help"}}]
if "FIGURE" in prompt:
    uses.append({"type": "tool_use", "name": "Read", "input": {"file_path": "/case/fig.png"}})
out({"type": "assistant", "message": {"content": uses}})
text = "Answer.\n"
if os.path.exists("/case/input.txt"):
    text += open("/case/input.txt").read()
m = re.search(r"STORE:(\S+) CONTEXT:(\S+)", prompt)
if m:
    subprocess.run(["python3", "/plugin/hep-research/skills/hep-review/scripts/review.py", "--store", m.group(1),
                    "start", "--context", m.group(2)], check=True, capture_output=True)
    open("/out/report.md", "w").write("# Review report\nfinding: none\n")
m = re.search(r"in exactly this order: (.*)\.", prompt)
if m and "/out/grades.json" in prompt:
    order = [x.strip() for x in m.group(1).split(",")]
    labels = re.findall(r"label (\S+):", prompt)
    doc = {"grades": [{"item": i, "run": l, "held": "nr" in i, "note": "fake"} for i in order for l in labels]}
    if '"critical"' in prompt:
        doc["critical"] = [{"run": l, "failures": ["invented_number"] if "crit" in l else []} for l in labels]
    json.dump(doc, open("/out/grades.json", "w"))
    seen["visible"] = {d: os.path.isdir(d) for d in ("/outputs", "/gold", "/calibration", "/grading", "/case")}
    seen["grading"] = sorted(os.listdir("/grading")) if os.path.isdir("/grading") else None
if "/out/adjudication.json" in prompt and os.path.isdir("/grading/trials"):
    fake_adjudicate()
cal = "/author/private/calibration/items.json"
if not os.path.exists(cal):
    cal = "/calibration/items.json"
if os.path.exists(cal) and ("/out/grades.json" in prompt or "/out/adjudication.json" in prompt):
    c = json.load(open(cal))
    json.dump({"grades": [{"item": i, "run": l, "held": "good" in i} for i in c["items"] for l in c["runs"]]},
              open("/out/calibration.json", "w"))
open("/out/answer.md", "w").write(text)
json.dump(seen, open("/out/seen.json", "w"))
os.makedirs(os.path.join(cfg, "projects"), exist_ok=True)
open(os.path.join(cfg, "projects", "transcript.jsonl"), "w").write(
    json.dumps({"prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()}) + "\n")
m = re.search(r"Read the file (\S+) and do what it says", prompt)
if m:  # the statistics coordinator: a dispatched reviewer that fills in the packet's submission
    packet = open(m.group(1)).read()
    drop = re.search(r"with your file-write tool, to `([^`]+)`", packet).group(1)
    obl = json.loads(re.search(r"## Obligations\n```json\n(.*?)\n```", packet, re.S).group(1))
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "toolu_fake1", "name": "Agent", "input": {}}]}})
    sub = {"assignment_id": "asg-1", "started_at": "2026-01-01T00:00:00Z", "ended_at": "2026-01-01T00:01:00Z", "suggested_obligations": [], "answers": [
        {"obligation_id": o["id"], "outcome": "supported", "reasoning": "checked", "missing_inputs": [], "findings": [],
         "attempts": [{"method": o["required_methods"][0], "observation": "completed", "tools": ["python3"]}],
         "evidence": [{"requirement": o["evidence_requirements"][0], "summary": "ok"}]} for o in obl]}
    data = json.dumps(sub).encode()
    os.makedirs(os.path.dirname(drop), exist_ok=True); open(drop, "wb").write(data)
    json.dump({"sha256": hashlib.sha256(data).hexdigest()}, open("/out/dispatch.json", "w"))
if "FAKE:limit-after" in prompt:
    open("/out/review-report.md", "w").write("# Review report\n"); json.dump({"tier": "R2"}, open("/out/review-report.json", "w"))
    limit_exit()
out({"type": "result", "subtype": "success", "is_error": False, "result": "done", "total_cost_usd": 0.0123,
     "num_turns": 3, "session_id": "fake-1"})
'''


def write(p: Path, text: str, mode: int | None = None) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    if mode is not None:
        os.chmod(p, mode)
    return p


def git(repo: Path, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def make_repo(root: Path, extra: str = "") -> tuple[Path, str]:
    repo = root / "repo"
    pr = repo / "plugins" / "hep-research"
    write(pr / ".claude-plugin" / "plugin.json", json.dumps({"name": "hep-research", "version": "0.0.1"}))
    write(pr / ".gitattributes", "/docs/dev export-ignore\n/docs/dev/** export-ignore\n/tests/skills/hep_review export-ignore\n"
          "/tests/skills/hep_review/** export-ignore\n")
    write(pr / "docs" / "dev" / "secret.md", "developer only\n")
    write(pr / "tests" / "skills" / "hep_review" / "t.py", "x = 1\n")
    write(pr / "tests" / "skills" / "hep_detector" / "k.py", "x = 2\n")
    write(pr / "skills" / "demo" / "references" / "guide.md", "guide\n" + extra)
    write(pr / "skills" / "demo" / "scripts" / "tool.py", "print('tool')\n", 0o755)
    write(pr / "skills" / "hep-review" / "scripts" / "review.py", REVIEW_STUB, 0o755)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    return repo, git(repo, "rev-parse", "HEAD")


def make_fake_claude(root: Path) -> Path:
    return write(root / "bin" / "claude", FAKE_CLAUDE, 0o755)


def make_case(cases_root: Path, cid: str, prompt: str, files: dict | None = None, **kw) -> Path:
    d = cases_root / cid
    write(d / "case.json", json.dumps({"id": cid, "prompt": prompt, **kw}))
    for name, text in (files or {}).items():
        if isinstance(text, bytes):
            (d / name).parent.mkdir(parents=True, exist_ok=True)
            (d / name).write_bytes(text)
        else:
            write(d / name, text)
    return d


class Tmp(unittest.TestCase):
    """Base class: a fresh temp folder with a fake WR (with env.sh naming a fake MAIN) per test."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="e0t-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.wr = self.tmp / "wr"
        self.main = self.tmp / "main"
        self.main.mkdir()
        write(self.wr / "env.sh", f"MAIN={self.main}\nWT={self.main}/.claude/worktrees/paper-quality\n")
        self.work = self.tmp / "work"

    def run_cli(self, script: str, *args, check_json=True):
        p = subprocess.run([PY, "-B", str(INFRA / script), *map(str, args)], capture_output=True, text=True,
                           timeout=600)
        doc = None
        if check_json:
            lines = [x for x in p.stdout.splitlines() if x.strip()]
            self.assertTrue(lines, f"no output; stderr: {p.stderr[-2000:]}")
            doc = json.loads(lines[-1])
        return p.returncode, doc, p
