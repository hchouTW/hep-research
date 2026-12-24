#!/usr/bin/env python3
"""Recount the heuristic reachability facts of finished runs from their saved stream.jsonl (round 3 item 8), with
the current e0/stream.py heuristics (cwd tracked across `cd` in Bash; references and SKILL.md reads; scripts run).
Nothing is rerun and no run folder is changed.

  recount.py --runs DIR [--out FILE]     every run folder DIR/<run>/stream.jsonl (discarded attempts <run>.infra-<n>
                                         and <run>.stale-<hex> are listed as discarded and not counted)
  recount.py --stream FILE [--out FILE]  one stream

Per run: refs_read, skill_md_read, scripts_run, tool_uses, figures_opened, and the refs_read stored in record.json at
run time (for comparison). Stdout carries only status and counts; the per-run detail goes to --out.
Exit codes: 0 ok; 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import OK, InputError, emit, main_guard, write_json  # noqa: E402
from e0.stream import recount  # noqa: E402

KEYS = ("refs_read", "skill_md_read", "scripts_run", "tool_uses", "figures_opened", "figures_opened_by", "images_shown",
        "assistant_turns", "reachability_method")
DISCARDED = re.compile(r"\.(?:infra-\d+|stale-[0-9a-f]+)$")


def one(stream: Path) -> dict:
    with open(stream, encoding="utf-8", errors="replace") as f:
        facts = recount(f)
    out = {k: facts[k] for k in KEYS}
    rec = stream.parent / "record.json"
    if rec.is_file():
        try:
            old = (json.loads(rec.read_text(encoding="utf-8")).get("facts") or {})
            out["record_refs_read"] = old.get("refs_read")
            out["record_scripts_run"] = old.get("scripts_run")
        except ValueError:
            out["record_refs_read"] = None
    return out


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--runs")
    g.add_argument("--stream")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    runs, discarded = {}, []
    if a.stream:
        p = Path(a.stream)
        if not p.is_file():
            raise InputError("stream file not found")
        runs[p.parent.name or "stream"] = one(p)
    else:
        root = Path(a.runs)
        if not root.is_dir():
            raise InputError("--runs must be a folder")
        for d in sorted(x for x in root.iterdir() if x.is_dir()):
            s = d / "stream.jsonl"
            if not s.is_file():
                continue
            if DISCARDED.search(d.name):
                discarded.append(d.name)
                continue
            runs[d.name] = one(s)
    doc = {"method": "heuristic", "runs": runs, "discarded": discarded}
    if a.out:
        write_json(a.out, doc)
    counts = {k: {"refs_read": len(v["refs_read"]), "skill_md_read": len(v["skill_md_read"]),
                  "scripts_run": len(v["scripts_run"]),
                  "record_refs_read": None if v.get("record_refs_read") is None else len(v["record_refs_read"])}
              for k, v in runs.items()}
    return emit({"status": "ok", "runs": len(runs), "discarded": len(discarded), "counts": counts,
                 "out": a.out}, OK)


if __name__ == "__main__":
    sys.exit(main())
