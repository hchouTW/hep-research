"""Arguments shared by the sandboxed commands."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .common import DEFAULT_WR, InputError, python_prefix
from .sandbox import read_credential
from . import window
from .session import ensure_work_root, stale_run_dirs, sweep


def add_common(ap) -> None:
    ap.add_argument("--wr", default=DEFAULT_WR, help="work root (default ~/.local/state/hep-research/paper-quality)")
    ap.add_argument("--bwrap", default="/usr/bin/bwrap")
    ap.add_argument("--claude-bin", default=shutil.which("claude") or "claude")
    ap.add_argument("--interp-prefix", default=python_prefix(),
                    help="interpreter prefix bound read-only at its path (python3 on PATH inside)")
    ap.add_argument("--work-root", default=None,
                    help="node-local folder for per-run folders and snapshots (default /var/tmp/pq-e0-<uid>), mode 0700")
    ap.add_argument("--sweep", action="store_true",
                    help="move run folders left by a killed job beside their destinations, then go on")
    ap.add_argument("--protect", action="append", default=[], help="extra host root that must be absent inside")
    ap.add_argument("--wall-s", type=int, default=3600)
    ap.add_argument("--credential", choices=["oauth", "token-file", "api-key", "none"], default="oauth",
                    help="oauth: access token from the CLI login file; token-file: WR/secrets/claude-token "
                         "(claude setup-token); api-key: WR/secrets/anthropic-api-key; "
                         "none: no credential (tests with a fake CLI only)")
    ap.add_argument("--network", choices=["host", "api-only"], default="host",
                    help="api-only: no network but the model API, through a gate that counts refused hosts")
    ap.add_argument("--window-limit", type=float, default=0.80,
                    help="launch nothing while a usage window is this full (share of the window)")
    ap.add_argument("--wait-window-s", type=int, default=0, help="sleep through a window reset at most this far away")
    ap.add_argument("--credentials-file", default="~/.claude/.credentials.json")
    ap.add_argument("--min-token-minutes", type=int, default=60)


def resolve(a) -> dict:
    wr = Path(os.path.expanduser(a.wr))
    if not os.path.exists(a.bwrap):
        raise InputError("bwrap not found: held-out isolation would be unmet; refusing")
    cli = shutil.which(a.claude_bin) or a.claude_bin
    if not os.path.isfile(cli):
        raise InputError("CLI binary not found")
    work = Path(a.work_root or os.path.join("/var/tmp", f"pq-e0-{os.getuid()}"))
    ensure_work_root(work)
    if a.credential == "none":
        cred = None
    else:  # read at the launch of each session (a long plan outlives a token)
        min_left = max(a.min_token_minutes, a.wall_s / 60 + 15)  # the token must outlive the whole session

        def cred():
            return read_credential(a.credential, wr, Path(os.path.expanduser(a.credentials_file)), min_left)
    stale = stale_run_dirs(work)
    if stale:
        if not a.sweep:
            raise InputError(f"{len(stale)} run folder(s) left by a killed job in the work root; rerun with --sweep")
        swept = sweep(work)
        if any(x.startswith("left:") for x in swept):
            raise InputError("run folders without an owner file remain in the work root; inspect them by hand")
    py_inside = os.path.join(os.path.normpath(a.interp_prefix), "bin", "python3")
    if not os.path.exists(py_inside):
        raise InputError("no bin/python3 under --interp-prefix")
    return {"wr": wr, "cli": os.path.realpath(cli), "work": work, "credential": cred, "python_inside": py_inside}


def summary(rec: dict) -> dict:
    """What a runner prints for one run: status and digests, never content."""
    f = rec.get("facts") or {}
    return {"run_id": rec["run_id"], "status": rec["status"], "run_digest": rec.get("run_digest"),
            "file_digests": rec.get("file_digests"), "cost_usd": f.get("cost_usd")}


def held(a, r: dict, run_id: str):
    """None when a session may be launched, else what the runner reports instead."""
    until = window.hold(a, r)
    return until and {"run_id": run_id, "status": "waiting-for-window", "resets_at": until}


def cost_sum(outputs: Path) -> float:
    """The larger of the list and the sum over the records: parallel jobs on several nodes can lose a line of the list, and a
    session that was killed reports no cost, so it counts with its whole budget."""
    p, listed, recorded = outputs / "_costs.jsonl", 0.0, 0.0
    if p.exists():
        for x in p.read_text(encoding="utf-8").splitlines():
            try:
                listed += float(json.loads(x)["cost_usd"] or 0)
            except (ValueError, KeyError, TypeError):  # a line two nodes wrote at once: the records hold its cost
                continue
    for f in outputs.glob("*/record.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        cost = (r.get("facts") or {}).get("cost_usd")
        recorded += float(cost if cost is not None else (r.get("budget_usd") or 0) if r.get("model_session_started") else 0)
    return round(max(listed, recorded), 6)


def add_cost(outputs: Path, run_id: str, cost) -> float:
    with open(outputs / "_costs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"run_id": run_id, "cost_usd": cost or 0.0}) + "\n")
    return cost_sum(outputs)



MAX_INFRA_ATTEMPTS = 2


def prepare_dest(dest: Path) -> str:
    """'run', 'done' (a session ran: never repeated), 'partial' (output without a record) or 'blocked' (two attempts
    already ended on infrastructure evidence before the first model turn or on a usage limit in mid-session). An
    earlier attempt of either kind is kept beside the destination as <name>.infra-<n> or <name>.interrupted-<n>."""
    rec = dest / "record.json"
    if rec.exists():
        doc = json.loads(rec.read_text(encoding="utf-8"))
        if not (doc.get("infra_evidence") or doc.get("interrupted")):
            return "done"  # a model session ran its course (or failed by itself): never repeated
        n = sum(len(list(dest.parent.glob(f"{dest.name}.{k}-*"))) for k in ("infra", "interrupted"))
        if n + 1 >= MAX_INFRA_ATTEMPTS:
            return "blocked"
        dest.rename(dest.parent / f"{dest.name}.{'infra' if doc.get('infra_evidence') else 'interrupted'}-{n + 1}")
        return "run"
    return "partial" if dest.exists() else "run"
