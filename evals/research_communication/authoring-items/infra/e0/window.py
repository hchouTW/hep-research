"""Pacing to the subscription's usage windows (EV1). Every session's stream reports how full the windows are; the
latest state is kept in WR/usage-window.json, shared by all steps, and no session is launched while a window is above
the limit or has refused a request, until that window resets."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .common import write_json

FILE = "usage-window.json"


def load(wr: Path) -> dict:
    try:
        return json.loads((Path(wr) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def note(wr: Path, infos: list, now_s: float | None = None) -> None:
    """Take over the windows of rate_limit_info objects, in stream order."""
    state, now_s = load(wr), time.time() if now_s is None else now_s
    before = json.dumps(state, sort_keys=True)
    for i in infos:
        for name, w in (i.get("unifiedWindows") or {}).items():
            state[name] = {"utilization": w.get("utilization"), "resets_at": w.get("resetsAt"), "refused": False}
        if i.get("status") == "rejected" and i.get("resetsAt"):
            name = i.get("rateLimitType") or "unknown"
            state[name] = {**state.get(name, {}), "resets_at": i["resetsAt"], "refused": True}
    state = {k: v for k, v in state.items() if (v.get("resets_at") or 0) > now_s}
    if json.dumps(state, sort_keys=True) != before:
        tmp = Path(wr) / f"{FILE}.{os.getpid()}"
        write_json(tmp, state)
        os.replace(tmp, Path(wr) / FILE)


def pause_until(wr: Path, limit: float, now_s: float | None = None):
    """The reset time (epoch seconds) of the last window that stands in the way of a launch, or None."""
    now_s = time.time() if now_s is None else now_s
    stops = [w["resets_at"] for w in load(wr).values()
             if (w.get("resets_at") or 0) > now_s and (w.get("refused") or (w.get("utilization") or 0) >= limit)]
    return max(stops) if stops else None


def hold(a, r: dict):
    """Before a launch: None when it may go ahead, else the time to wait for. Sleeps through a reset that is at most
    --wait-window-s away."""
    until = pause_until(r["wr"], a.window_limit)
    if until and until - time.time() + 60 <= a.wait_window_s:
        time.sleep(max(0, until - time.time() + 60))
        until = pause_until(r["wr"], a.window_limit)
    return until
